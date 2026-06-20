from uuid import uuid4

import pytest

from nutrilens.models import Ingredient, MacroTargets, MacroTotals, Recipe
from nutrilens.nutrition import NutritionUpstreamError
from nutrilens.services import NutriLensService, macros_match, recipe_uses_enough_available_ingredients


class FakeRepository:
    def __init__(self):
        self.generations = []
        self.sessions = {}

    async def get_session(self, session_id):
        return self.sessions.get(str(session_id))

    async def upsert_session(self, state):
        self.sessions[str(state.session_id)] = state

    async def delete_session(self, session_id):
        self.sessions.pop(str(session_id), None)

    async def insert_scan(self, *args):
        return None

    async def insert_generation(self, *args):
        self.generations.append(args)


class FakeGemini:
    def __init__(self, recipes):
        self.recipes = recipes
        self.settings = type("Settings", (), {"gemini_model": "test-model"})()

    async def scan_ingredients(self, image_bytes, mime_type):
        return [Ingredient(name="eggs", source="vision"), Ingredient(name="spinach", source="vision")]

    async def generate_recipes(self, ingredients, macro_targets, language="en"):
        return self.recipes


class FakeNutrition:
    def __init__(self, macros):
        self.macros = macros

    async def estimate_recipe_macros(self, recipe_ingredients):
        return self.macros


class FailingNutrition:
    async def estimate_recipe_macros(self, recipe_ingredients):
        raise NutritionUpstreamError("Nutrition API returned 429.")


def test_recipe_requires_two_available_ingredients():
    recipe = Recipe(name="Egg Bowl", ingredients=["2 eggs", "spinach", "salt"], used_ingredients=["eggs", "spinach"])
    assert recipe_uses_enough_available_ingredients(recipe, [Ingredient(name="eggs"), Ingredient(name="spinach")])
    assert not recipe_uses_enough_available_ingredients(recipe, [Ingredient(name="eggs"), Ingredient(name="tomato")])


def test_macros_match_ten_percent_tolerance():
    assert macros_match(MacroTotals(calories=450, protein=45, carbs=40, fat=12), MacroTargets(calories=500, protein=50, carbs=40, fat=12))
    assert not macros_match(MacroTotals(calories=650, protein=45, carbs=40, fat=12), MacroTargets(calories=500, protein=50, carbs=40, fat=12))


def test_parse_transcript_extracts_free_form_food_phrases():
    service = NutriLensService(FakeRepository(), FakeGemini([]), FakeNutrition(MacroTotals()))
    result = service.parse_transcript("Please add eggs, spinach and vegan chorizo")
    assert [item.name for item in result.ingredients] == ["eggs", "spinach", "vegan chorizo"]


def test_parse_transcript_accepts_sausage():
    service = NutriLensService(FakeRepository(), FakeGemini([]), FakeNutrition(MacroTotals()))
    result = service.parse_transcript("Please add sausage")
    assert [item.name for item in result.ingredients] == ["sausage"]
    assert result.warnings == []


def test_parse_transcript_accepts_any_food_word_without_dictionary_warning():
    service = NutriLensService(FakeRepository(), FakeGemini([]), FakeNutrition(MacroTotals()))
    result = service.parse_transcript("Please add halloumi")
    assert result.ingredients[0].name == "halloumi"
    assert result.ingredients[0].confidence == 0.9
    assert result.warnings == []


def test_parse_transcript_ignores_german_command_words():
    service = NutriLensService(FakeRepository(), FakeGemini([]), FakeNutrition(MacroTotals()))
    result = service.parse_transcript("Bitte füge Wurst und Käse hinzu")
    assert [item.name for item in result.ingredients] == ["wurst", "käse"]


@pytest.mark.asyncio
async def test_generate_recipes_stores_no_match_when_validation_fails():
    session_id = uuid4()
    recipe = Recipe(name="Luxury Toast", ingredients=["toast", "saffron"], used_ingredients=["bread"], macros=MacroTotals(calories=1000))
    service = NutriLensService(FakeRepository(), FakeGemini([recipe]), FakeNutrition(MacroTotals(calories=1000, protein=10, carbs=10, fat=10)))
    result = await service.generate_recipes(session_id, [Ingredient(name="bread"), Ingredient(name="eggs")], MacroTargets(calories=500))
    assert result.status == "no_match"
    assert "relaxing macro targets" in result.message


@pytest.mark.asyncio
async def test_generate_recipes_accepts_valid_candidate():
    session_id = uuid4()
    recipe = Recipe(name="Egg Spinach Bowl", ingredients=["eggs", "spinach", "rice"], used_ingredients=["eggs", "spinach"], macros=MacroTotals(calories=500, protein=35, carbs=50, fat=16))
    service = NutriLensService(FakeRepository(), FakeGemini([recipe]), FakeNutrition(MacroTotals(calories=500, protein=35, carbs=50, fat=16)))
    result = await service.generate_recipes(session_id, [Ingredient(name="eggs"), Ingredient(name="spinach")], MacroTargets(calories=500))
    assert result.status == "generated"
    assert result.recipes[0].safety_disclaimer == "Please check for ingredient freshness and allergens before cooking."


@pytest.mark.asyncio
async def test_generate_recipes_keeps_ai_macros_when_nutrition_provider_is_rate_limited():
    session_id = uuid4()
    recipe = Recipe(name="Egg Spinach Bowl", ingredients=["eggs", "spinach"], used_ingredients=["eggs", "spinach"], macros=MacroTotals(calories=500, protein=35, carbs=40, fat=16))
    service = NutriLensService(FakeRepository(), FakeGemini([recipe]), FailingNutrition())
    result = await service.generate_recipes(session_id, [Ingredient(name="eggs"), Ingredient(name="spinach")], MacroTargets(calories=500))
    assert result.status == "generated"
    assert result.recipes[0].macros.calories == 500
    assert "Nutrition lookup was skipped" not in result.recipes[0].description
    assert result.recipes[0].warnings == ["Nutrition lookup was skipped because the nutrition provider failed or was rate-limited; AI-estimated macros are shown."]
