from fastapi.testclient import TestClient
from pydantic import ValidationError

from nutrilens.api import create_app
from nutrilens.gemini_client import GeminiUpstreamError
from nutrilens.models import Ingredient
from nutrilens.nutrition import NutritionUpstreamError
from nutrilens.repository import PersistenceError


def test_localhost_cors_preflight_allows_127_origin():
    client = TestClient(create_app())
    response = client.options("/api/sessions", headers={"Origin": "http://127.0.0.1:5173", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_root_explains_api_entrypoints():
    response = TestClient(create_app()).get("/")
    assert response.status_code == 200
    assert response.json()["health"] == "/api/health"


def test_health_reports_secret_sources_without_values():
    payload = TestClient(create_app()).get("/api/health").json()
    assert "secret_sources" in payload
    assert "SUPABASE_SERVICE_ROLE_KEY" in payload["secret_sources"]
    assert "USDA_API_KEY" in payload["secret_sources"]
    assert "API_NINJAS_API_KEY" in payload["secret_sources"]
    assert "service_role" not in str(payload)


def test_persistence_error_handler_names_supabase_key_problem():
    app = create_app()

    @app.get("/boom")
    async def boom():
        raise PersistenceError("Supabase rejected the configured service role key (401).")

    response = TestClient(app).get("/boom")
    assert response.status_code == 503
    assert "Supabase persistence failed" in response.json()["detail"]


def test_recipe_validation_error_is_returned_as_readable_502():
    class BrokenRecipeService:
        async def generate_recipes(self, *_args):
            try:
                Ingredient(name="")
            except ValidationError as exc:
                raise exc

    response = TestClient(create_app(service=BrokenRecipeService())).post("/api/recipes", json={"session_id": "8d8a9c86-bafa-4b51-88cb-06c1b4b61323", "ingredients": [{"name": "eggs"}, {"name": "spinach"}]})
    assert response.status_code == 502
    assert "Recipe generation failed" in response.json()["detail"]
    assert "expected schema" in response.json()["detail"]


def test_recipe_gemini_upstream_error_names_gemini():
    class BrokenRecipeService:
        async def generate_recipes(self, *_args):
            raise GeminiUpstreamError("Gemini timed out after 60 seconds.")

    response = TestClient(create_app(service=BrokenRecipeService())).post("/api/recipes", json={"session_id": "8d8a9c86-bafa-4b51-88cb-06c1b4b61323", "ingredients": [{"name": "eggs"}, {"name": "spinach"}]})
    assert response.status_code == 502
    assert "Gemini timed out" in response.json()["detail"]


def test_recipe_nutrition_upstream_error_names_nutrition_api():
    class BrokenRecipeService:
        async def generate_recipes(self, *_args):
            raise NutritionUpstreamError("Nutrition API timed out while looking up 'egg'.")

    response = TestClient(create_app(service=BrokenRecipeService())).post("/api/recipes", json={"session_id": "8d8a9c86-bafa-4b51-88cb-06c1b4b61323", "ingredients": [{"name": "eggs"}, {"name": "spinach"}]})
    assert response.status_code == 502
    assert "Nutrition API timed out" in response.json()["detail"]
