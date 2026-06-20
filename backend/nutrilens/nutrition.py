import hashlib

import httpx

from .models import MacroTotals
from .settings import Settings


class NutritionConfigurationError(RuntimeError):
    pass


class NutritionUpstreamError(RuntimeError):
    pass


class NutritionClient:
    def __init__(self, settings: Settings, repository=None):
        self.settings = settings
        self.repository = repository

    def _ensure_configured(self) -> None:
        if not self.settings.nutrition_configured:
            raise NutritionConfigurationError("Nutrition API is not configured. Use USDA with USDA_API_KEY=DEMO_KEY or set a provider-specific key.")

    async def estimate_recipe_macros(self, recipe_ingredients: list[str]) -> MacroTotals:
        self._ensure_configured()
        totals = MacroTotals()
        for ingredient in recipe_ingredients:
            macros = await self.lookup_ingredient(ingredient)
            totals.calories += macros.calories
            totals.protein += macros.protein
            totals.carbs += macros.carbs
            totals.fat += macros.fat
        return totals

    async def lookup_ingredient(self, ingredient: str) -> MacroTotals:
        key = hashlib.sha256(ingredient.strip().lower().encode("utf-8")).hexdigest()
        if self.repository:
            cached = await self.repository.get_cached_nutrition(key)
            if cached:
                return MacroTotals.model_validate(cached)
        totals = await self._lookup_usda(ingredient) if self.settings.nutrition_api_provider == "usda" else await self._lookup_api_ninjas(ingredient)
        if self.repository:
            await self.repository.upsert_nutrition_cache(key, ingredient, totals.model_dump(), self.settings.nutrition_api_provider)
        return totals

    async def _lookup_api_ninjas(self, ingredient: str) -> MacroTotals:
        try:
            async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
                response = await client.get(self.settings.nutrition_api_url, params={"query": ingredient}, headers={"X-Api-Key": self.settings.nutrition_api_key})
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise NutritionUpstreamError(f"Nutrition API timed out while looking up '{ingredient}'.") from exc
        except httpx.HTTPStatusError as exc:
            raise NutritionUpstreamError(format_http_status_error("Nutrition API", exc)) from exc
        except httpx.HTTPError as exc:
            raise NutritionUpstreamError(f"Nutrition API request failed while looking up '{ingredient}': {str(exc).strip() or exc.__class__.__name__}") from exc
        payload = response.json()
        items = payload if isinstance(payload, list) else payload.get("items", [])
        totals = MacroTotals()
        for item in items:
            totals.calories += safe_float(item.get("calories"))
            totals.protein += safe_float(item.get("protein_g"))
            totals.carbs += safe_float(item.get("carbohydrates_total_g"))
            totals.fat += safe_float(item.get("fat_total_g"))
        return totals

    async def _lookup_usda(self, ingredient: str) -> MacroTotals:
        params = {"api_key": self.settings.nutrition_api_key, "query": ingredient, "pageSize": 1}
        try:
            async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
                response = await client.get(self.settings.nutrition_api_url, params=params)
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise NutritionUpstreamError(f"Nutrition API timed out while looking up '{ingredient}'.") from exc
        except httpx.HTTPStatusError as exc:
            raise NutritionUpstreamError(format_http_status_error("Nutrition API", exc)) from exc
        except httpx.HTTPError as exc:
            raise NutritionUpstreamError(f"Nutrition API request failed while looking up '{ingredient}': {str(exc).strip() or exc.__class__.__name__}") from exc
        foods = response.json().get("foods", [])
        return macros_from_usda_food(foods[0]) if foods else MacroTotals()


def safe_float(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def macros_from_usda_food(food: dict) -> MacroTotals:
    totals = MacroTotals()
    for nutrient in food.get("foodNutrients", []):
        name = str(nutrient.get("nutrientName") or nutrient.get("name") or "").lower()
        value = safe_float(nutrient.get("value"))
        if "energy" in name or name == "calories":
            totals.calories = value
        elif "protein" in name:
            totals.protein = value
        elif "carbohydrate" in name:
            totals.carbs = value
        elif "total lipid" in name or "total fat" in name:
            totals.fat = value
    return totals


def format_http_status_error(service: str, exc: httpx.HTTPStatusError) -> str:
    body = " ".join(exc.response.text.strip().split())
    return f"{service} returned {exc.response.status_code}: {body[:700] or exc.response.reason_phrase}"
