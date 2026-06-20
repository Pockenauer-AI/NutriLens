from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator, model_validator

SAFETY_DISCLAIMER = "Please check for ingredient freshness and allergens before cooking."


class MacroTargets(BaseModel):
    calories: float | None = Field(default=None, ge=0)
    protein: float | None = Field(default=None, ge=0)
    carbs: float | None = Field(default=None, ge=0)
    fat: float | None = Field(default=None, ge=0)

    def has_any_target(self) -> bool:
        return any(value is not None and value > 0 for value in [self.calories, self.protein, self.carbs, self.fat])


class MacroTotals(BaseModel):
    calories: float = Field(default=0, ge=0)
    protein: float = Field(default=0, ge=0)
    carbs: float = Field(default=0, ge=0)
    fat: float = Field(default=0, ge=0)

    @model_validator(mode="before")
    @classmethod
    def null_macros_default_to_zero(cls, value):
        if isinstance(value, dict):
            return {key: 0 if item is None else item for key, item in value.items()}
        return value


class Ingredient(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    quantity: str | None = Field(default=None, max_length=80)
    confidence: float = Field(default=1.0, ge=0, le=1)
    source: Literal["vision", "voice", "manual"] = "manual"
    confirmed: bool = True

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return " ".join(value.strip().split())


class Recipe(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str = Field(min_length=1)
    description: str = ""
    ingredients: list[str] = Field(default_factory=list)
    instructions: list[str] = Field(default_factory=list)
    used_ingredients: list[str] = Field(default_factory=list)
    missing_optional_ingredients: list[str] = Field(default_factory=list)
    macros: MacroTotals = Field(default_factory=MacroTotals)
    warnings: list[str] = Field(default_factory=list)
    ai_powered: bool = True
    safety_disclaimer: str = SAFETY_DISCLAIMER

    @model_validator(mode="before")
    @classmethod
    def normalize_llm_recipe_shape(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        if isinstance(normalized.get("ingredients"), dict):
            normalized["ingredients"] = [f"{amount} {name}".strip() if amount else str(name) for name, amount in normalized["ingredients"].items()]
        for key in ["instructions", "used_ingredients", "missing_optional_ingredients"]:
            if isinstance(normalized.get(key), dict):
                normalized[key] = list(normalized[key].values())
        return normalized


class SessionState(BaseModel):
    session_id: UUID = Field(default_factory=uuid4)
    ingredients: list[Ingredient] = Field(default_factory=list)
    macro_targets: MacroTargets | None = None
    recipes: list[Recipe] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ScanResult(BaseModel):
    session_id: UUID
    ingredients: list[Ingredient]
    quality_score: float = Field(ge=0, le=1)
    warnings: list[str] = Field(default_factory=list)


class IngredientUpdateRequest(BaseModel):
    ingredients: list[Ingredient]


class MacroUpdateRequest(BaseModel):
    macro_targets: MacroTargets | None = None


class TranscriptRequest(BaseModel):
    session_id: UUID | None = None
    transcript: str = Field(min_length=1)


class TranscriptResult(BaseModel):
    session_id: UUID | None = None
    ingredients: list[Ingredient]
    warnings: list[str] = Field(default_factory=list)


class RecipeGenerationRequest(BaseModel):
    session_id: UUID
    ingredients: list[Ingredient]
    macro_targets: MacroTargets | None = None
    language: Literal["en", "de"] = "en"


class RecipeGenerationResult(BaseModel):
    session_id: UUID
    status: Literal["generated", "no_match"]
    recipes: list[Recipe] = Field(default_factory=list)
    message: str = ""
    attempts: int = 0


class SessionCreateRequest(BaseModel):
    session_id: UUID | None = None
