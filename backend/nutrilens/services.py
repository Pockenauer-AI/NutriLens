from io import BytesIO
from uuid import UUID, uuid4

from PIL import Image, ImageStat, UnidentifiedImageError

from .gemini_client import GeminiClient
from .models import Ingredient, MacroTargets, Recipe, RecipeGenerationResult, ScanResult, SessionState, TranscriptResult
from .nutrition import NutritionClient, NutritionUpstreamError
from .repository import SupabaseRepository

COMMAND_WORDS = {"add", "please", "i", "have", "there", "is", "are", "in", "the", "fridge", "also", "some", "with", "ingredient", "ingredients", "bitte", "füge", "fuege", "hinzu", "ich", "habe", "im", "in", "dem", "der", "die", "das", "kühlschrank", "kuehlschrank", "auch", "etwas", "mit", "zutat", "zutaten"}
SEPARATORS = {"and", "plus", "comma", "und", "komma"}


class ImageQualityError(ValueError):
    def __init__(self, message: str, quality_score: float, warnings: list[str]):
        super().__init__(message)
        self.quality_score = quality_score
        self.warnings = warnings


class NutriLensService:
    def __init__(self, repository: SupabaseRepository, gemini: GeminiClient, nutrition: NutritionClient):
        self.repository = repository
        self.gemini = gemini
        self.nutrition = nutrition

    async def create_or_restore_session(self, session_id: UUID | None = None) -> SessionState:
        if session_id:
            existing = await self.repository.get_session(session_id)
            if existing:
                return existing
        state = SessionState(session_id=session_id or uuid4())
        await self.repository.upsert_session(state)
        return state

    async def get_session(self, session_id: UUID) -> SessionState | None:
        return await self.repository.get_session(session_id)

    async def delete_session(self, session_id: UUID) -> None:
        await self.repository.delete_session(session_id)

    async def scan_image(self, image_bytes: bytes, mime_type: str, session_id: UUID | None = None) -> ScanResult:
        quality_score, warnings = image_quality(image_bytes)
        if quality_score < 0.2:
            raise ImageQualityError("The image is too dark, too bright, or too blurry for reliable ingredient detection.", quality_score, warnings)
        state = await self.create_or_restore_session(session_id)
        ingredients = await self.gemini.scan_ingredients(image_bytes, mime_type)
        state.ingredients = ingredients
        await self.repository.upsert_session(state)
        await self.repository.insert_scan(state.session_id, ingredients, quality_score, warnings, self.gemini.settings.gemini_model)
        return ScanResult(session_id=state.session_id, ingredients=ingredients, quality_score=quality_score, warnings=warnings)

    async def update_ingredients(self, session_id: UUID, ingredients: list[Ingredient]) -> SessionState:
        state = await self.create_or_restore_session(session_id)
        state.ingredients = ingredients
        await self.repository.upsert_session(state)
        return state

    async def update_macro_targets(self, session_id: UUID, macro_targets: MacroTargets | None) -> SessionState:
        state = await self.create_or_restore_session(session_id)
        state.macro_targets = macro_targets if macro_targets and macro_targets.has_any_target() else None
        await self.repository.upsert_session(state)
        return state

    def parse_transcript(self, transcript: str, session_id: UUID | None = None) -> TranscriptResult:
        ingredients = extract_voice_ingredients(transcript)
        return TranscriptResult(session_id=session_id, ingredients=ingredients, warnings=[])

    async def generate_recipes(self, session_id: UUID, ingredients: list[Ingredient], macro_targets: MacroTargets | None, language: str = "en") -> RecipeGenerationResult:
        confirmed = [item for item in ingredients if item.confirmed]
        attempts = 0
        valid: list[Recipe] = []
        for attempt in range(1, 4):
            attempts = attempt
            candidates = await self.gemini.generate_recipes(confirmed, macro_targets, language)
            for recipe in candidates:
                if not recipe_uses_enough_available_ingredients(recipe, confirmed):
                    continue
                nutrition_warning = ""
                try:
                    estimated = await self.nutrition.estimate_recipe_macros(recipe.ingredients)
                    recipe.macros = estimated if estimated.calories > 0 else recipe.macros
                except NutritionUpstreamError as exc:
                    nutrition_warning = "Nutrition lookup was skipped because the nutrition provider failed or was rate-limited; AI-estimated macros are shown."
                if macros_match(recipe.macros, macro_targets):
                    recipe.used_ingredients = sorted(set(recipe.used_ingredients or matched_ingredients(recipe, confirmed)))
                    if nutrition_warning and nutrition_warning not in recipe.warnings:
                        recipe.warnings.append(nutrition_warning)
                    valid.append(recipe)
            if valid:
                break
        state = await self.create_or_restore_session(session_id)
        state.ingredients = ingredients
        state.macro_targets = macro_targets if macro_targets and macro_targets.has_any_target() else None
        state.recipes = valid
        if valid:
            await self.repository.upsert_session(state)
            await self.repository.insert_generation(session_id, ingredients, macro_targets, valid, "generated", "Generated recipes aligned with available ingredients and macro targets.")
            return RecipeGenerationResult(session_id=session_id, status="generated", recipes=valid, message="Generated recipes aligned with available ingredients and macro targets.", attempts=attempts)
        message = "No suitable recipes were found. Try relaxing macro targets or adding another protein, carbohydrate, or vegetable."
        await self.repository.insert_generation(session_id, ingredients, macro_targets, [], "no_match", message)
        return RecipeGenerationResult(session_id=session_id, status="no_match", recipes=[], message=message, attempts=attempts)


def image_quality(image_bytes: bytes) -> tuple[float, list[str]]:
    try:
        image = Image.open(BytesIO(image_bytes)).convert("L")
    except UnidentifiedImageError as exc:
        raise ValueError("Uploaded file is not a readable image.") from exc
    if image.width < 200 or image.height < 200:
        return 0.0, ["Image resolution is too low."]
    sample = image.resize((96, 96))
    stat = ImageStat.Stat(sample)
    brightness = stat.mean[0]
    contrast = stat.stddev[0]
    focus = edge_score(sample)
    warnings = []
    if brightness < 35:
        warnings.append("Image appears too dark.")
    if brightness > 235:
        warnings.append("Image appears too bright.")
    if contrast < 18:
        warnings.append("Image contrast is low.")
    if focus < 6:
        warnings.append("Image may be blurry.")
    brightness_score = max(0, 1 - abs(brightness - 128) / 128)
    contrast_score = min(1, contrast / 55)
    focus_score = min(1, focus / 22)
    return round((brightness_score * 0.35) + (contrast_score * 0.3) + (focus_score * 0.35), 3), warnings


def extract_voice_ingredients(transcript: str) -> list[Ingredient]:
    chunks = transcript.lower().replace(",", " , ").replace(";", " , ").split()
    phrases: list[list[str]] = [[]]
    for token in [item.strip(" .:!?") for item in chunks]:
        if not token or token in COMMAND_WORDS:
            continue
        if token == "," or token in SEPARATORS:
            if phrases[-1]:
                phrases.append([])
            continue
        phrases[-1].append(token)
    seen: set[str] = set()
    ingredients: list[Ingredient] = []
    for phrase in phrases:
        name = " ".join(phrase).strip()
        if name and name not in seen:
            seen.add(name)
            ingredients.append(Ingredient(name=name, confidence=0.9, source="voice"))
    return ingredients


def edge_score(image: Image.Image) -> float:
    pixels = image.load()
    total = 0
    count = 0
    for y in range(1, image.height):
        for x in range(1, image.width):
            total += abs(pixels[x, y] - pixels[x - 1, y]) + abs(pixels[x, y] - pixels[x, y - 1])
            count += 2
    return total / max(count, 1)


def normalize(value: str) -> str:
    return " ".join(value.lower().replace("-", " ").split())


def matched_ingredients(recipe: Recipe, available: list[Ingredient]) -> list[str]:
    haystack = " ".join(recipe.ingredients + recipe.used_ingredients).lower()
    return [item.name for item in available if normalize(item.name) in normalize(haystack)]


def recipe_uses_enough_available_ingredients(recipe: Recipe, available: list[Ingredient]) -> bool:
    return len(set(matched_ingredients(recipe, available))) >= 2


def within_tolerance(actual: float, target: float | None, tolerance: float = 0.1) -> bool:
    if target is None or target <= 0:
        return True
    return target * (1 - tolerance) <= actual <= target * (1 + tolerance)


def macros_match(macros, targets: MacroTargets | None) -> bool:
    if targets is None or not targets.has_any_target():
        return True
    return within_tolerance(macros.calories, targets.calories) and within_tolerance(macros.protein, targets.protein) and within_tolerance(macros.carbs, targets.carbs) and within_tolerance(macros.fat, targets.fat)
