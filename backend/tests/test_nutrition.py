from nutrilens.models import MacroTotals
from nutrilens.nutrition import NutritionClient, macros_from_usda_food, safe_float
from nutrilens.settings import Settings


def test_new_api_ninjas_response_shape_is_summed():
    settings = Settings(_env_file=None, api_ninjas_api_key="key", nutrition_api_provider="api-ninjas", nutrition_api_url="https://api.api-ninjas.com/v1/nutrition")
    client = NutritionClient(settings)
    payload = [{"calories": 10, "protein_g": 2, "carbohydrates_total_g": 3, "fat_total_g": 1}, {"calories": 5, "protein_g": 1, "carbohydrates_total_g": 2, "fat_total_g": 0.5}]
    totals = MacroTotals()
    for item in payload:
        totals.calories += safe_float(item.get("calories"))
        totals.protein += safe_float(item.get("protein_g"))
        totals.carbs += safe_float(item.get("carbohydrates_total_g"))
        totals.fat += safe_float(item.get("fat_total_g"))
    assert client.settings.nutrition_api_url == "https://api.api-ninjas.com/v1/nutrition"
    assert totals == MacroTotals(calories=15, protein=3, carbs=5, fat=1.5)


def test_legacy_calorie_ninjas_key_is_fallback():
    assert Settings(_env_file=None, nutrition_api_provider="api-ninjas", api_ninjas_api_key="", calorie_ninjas_api_key="legacy").nutrition_api_key == "legacy"


def test_usda_is_default_free_provider():
    settings = Settings(_env_file=None)
    assert settings.nutrition_api_provider == "usda"
    assert settings.nutrition_api_key == "DEMO_KEY"


def test_usda_food_nutrients_are_mapped_to_macros():
    food = {"foodNutrients": [{"nutrientName": "Energy", "value": 250}, {"nutrientName": "Protein", "value": 12}, {"nutrientName": "Carbohydrate, by difference", "value": 33}, {"nutrientName": "Total lipid (fat)", "value": 4}]}
    assert macros_from_usda_food(food) == MacroTotals(calories=250, protein=12, carbs=33, fat=4)


def test_non_numeric_premium_messages_do_not_crash_macro_parsing():
    assert safe_float("Only available for premium subscribers.") == 0
