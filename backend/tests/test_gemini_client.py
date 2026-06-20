import pytest
import httpx

from nutrilens.gemini_client import GeminiClient, GeminiConfigurationError, format_http_status_error, parse_json_payload
from nutrilens.models import Recipe
from nutrilens.settings import Settings


def test_parse_json_payload_accepts_fenced_json():
    assert parse_json_payload('```json\n[{"name": "eggs"}]\n```') == [{"name": "eggs"}]


def test_recipe_accepts_null_macro_values_from_llm():
    recipe = Recipe.model_validate({"name": "Test", "ingredients": [], "instructions": [], "macros": {"calories": 200, "protein": 10, "carbs": None, "fat": None}})
    assert recipe.macros.carbs == 0
    assert recipe.macros.fat == 0


def test_recipe_accepts_dict_ingredients_from_llm():
    recipe = Recipe.model_validate({"name": "Wurst Salat", "ingredients": {"wurst": "150g", "salat": "100g", "oil": "1 tbsp (optional)"}, "instructions": ["Mix everything."], "macros": {"calories": 350, "protein": 20, "carbs": 5, "fat": 25}})
    assert recipe.ingredients == ["150g wurst", "100g salat", "1 tbsp (optional) oil"]


def test_gemini_requires_api_key():
    with pytest.raises(GeminiConfigurationError, match="GEMINI_API_KEY"):
        GeminiClient(Settings(gemini_api_key=""))._ensure_configured()


def test_gemini_quota_error_is_readable():
    request = httpx.Request("POST", "https://example.test")
    response = httpx.Response(429, request=request, json={"error": {"message": "Quota exceeded. Please retry in 50s."}})
    assert format_http_status_error("Gemini", httpx.HTTPStatusError("bad", request=request, response=response)) == "Gemini quota/rate limit exceeded: Quota exceeded. Please retry in 50s."


def test_gemini_quota_error_can_name_model():
    request = httpx.Request("POST", "https://example.test")
    response = httpx.Response(429, request=request, json={"error": {"message": "RPD exceeded."}})
    assert format_http_status_error("Gemini", httpx.HTTPStatusError("bad", request=request, response=response), "gemini-3.5-flash") == "Gemini model gemini-3.5-flash quota/rate limit exceeded: RPD exceeded."
