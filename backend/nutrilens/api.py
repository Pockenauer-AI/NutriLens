from json import JSONDecodeError
from uuid import UUID

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from .gemini_client import GeminiClient, GeminiConfigurationError, GeminiUpstreamError
from .models import IngredientUpdateRequest, MacroUpdateRequest, RecipeGenerationRequest, SessionCreateRequest, TranscriptRequest
from .nutrition import NutritionClient, NutritionConfigurationError, NutritionUpstreamError
from .repository import PersistenceError, SupabaseRepository
from .services import ImageQualityError, NutriLensService
from .settings import Settings, get_settings


def create_app(settings: Settings | None = None, service: NutriLensService | None = None) -> FastAPI:
    settings = settings or get_settings()
    repository = SupabaseRepository(settings)
    service = service or NutriLensService(repository, GeminiClient(settings), NutritionClient(settings, repository))
    app = FastAPI(title="NutriLens Prototype API", version="0.1.0")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_origin_regex=settings.cors_origin_regex or None, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(PersistenceError)
    async def persistence_error_handler(_request, exc: PersistenceError):
        return JSONResponse(status_code=503, content={"detail": f"Supabase persistence failed: {exc}"})

    @app.get("/")
    async def root():
        return {"service": "NutriLens Prototype API", "docs": "/docs", "health": "/api/health"}

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon():
        return Response(status_code=204)

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "gemini_configured": settings.gemini_configured, "nutrition_configured": settings.nutrition_configured, "nutrition_api_provider": settings.nutrition_api_provider, "nutrition_api_url": settings.nutrition_api_url, "supabase_configured": settings.supabase_configured, "secret_sources": {"GEMINI_API_KEY": settings.secret_source("GEMINI_API_KEY"), "USDA_API_KEY": settings.secret_source("USDA_API_KEY"), "API_NINJAS_API_KEY": settings.secret_source("API_NINJAS_API_KEY"), "CALORIE_NINJAS_API_KEY": settings.secret_source("CALORIE_NINJAS_API_KEY"), "SUPABASE_SERVICE_ROLE_KEY": settings.secret_source("SUPABASE_SERVICE_ROLE_KEY")}}

    @app.post("/api/sessions")
    async def create_session(request: SessionCreateRequest):
        return await service.create_or_restore_session(request.session_id)

    @app.get("/api/sessions/{session_id}")
    async def get_session(session_id: UUID):
        session = await service.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found.")
        return session

    @app.delete("/api/sessions/{session_id}")
    async def delete_session(session_id: UUID):
        await service.delete_session(session_id)
        return {"deleted": True}

    @app.post("/api/scan-image")
    async def scan_image(file: UploadFile = File(...), session_id: UUID | None = Form(default=None)):
        if file.content_type not in {"image/png", "image/jpeg", "image/webp", "image/heic", "image/heif"}:
            raise HTTPException(status_code=415, detail="Please upload a PNG, JPEG, WEBP, HEIC, or HEIF image.")
        image_bytes = await file.read()
        try:
            return await service.scan_image(image_bytes, file.content_type or "image/jpeg", session_id)
        except ImageQualityError as exc:
            raise HTTPException(status_code=422, detail={"message": str(exc), "quality_score": exc.quality_score, "warnings": exc.warnings}) from exc
        except GeminiConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except GeminiUpstreamError as exc:
            raise HTTPException(status_code=502, detail=f"Ingredient detection failed: {exc}") from exc
        except (JSONDecodeError, ValidationError, TypeError) as exc:
            raise HTTPException(status_code=502, detail=f"Ingredient detection failed: Gemini returned data that did not match the expected ingredient schema. {compact_error_message(exc)}") from exc
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=f"Ingredient detection failed: {upstream_error_message(exc)}") from exc

    @app.put("/api/sessions/{session_id}/ingredients")
    async def update_ingredients(session_id: UUID, request: IngredientUpdateRequest):
        return await service.update_ingredients(session_id, request.ingredients)

    @app.put("/api/sessions/{session_id}/macros")
    async def update_macros(session_id: UUID, request: MacroUpdateRequest):
        return await service.update_macro_targets(session_id, request.macro_targets)

    @app.post("/api/transcript")
    async def parse_transcript(request: TranscriptRequest):
        result = service.parse_transcript(request.transcript, request.session_id)
        if request.session_id and result.ingredients:
            session = await service.create_or_restore_session(request.session_id)
            merged = {item.name.lower(): item for item in session.ingredients}
            for item in result.ingredients:
                merged[item.name.lower()] = item
            await service.update_ingredients(request.session_id, list(merged.values()))
        return result

    @app.post("/api/recipes")
    async def generate_recipes(request: RecipeGenerationRequest):
        try:
            return await service.generate_recipes(request.session_id, request.ingredients, request.macro_targets, request.language)
        except GeminiConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except NutritionConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except GeminiUpstreamError as exc:
            raise HTTPException(status_code=502, detail=f"Recipe generation failed: {exc}") from exc
        except NutritionUpstreamError as exc:
            raise HTTPException(status_code=502, detail=f"Recipe generation failed: {exc}") from exc
        except (JSONDecodeError, ValidationError, TypeError) as exc:
            raise HTTPException(status_code=502, detail=f"Recipe generation failed: Gemini returned recipe data that did not match the expected schema. {compact_error_message(exc)}") from exc
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=f"Recipe generation failed: {upstream_error_message(exc)}") from exc

    return app


def upstream_error_message(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        body = exc.response.text.strip()
        return f"{exc.response.status_code} from upstream service: {body[:700] or exc.response.reason_phrase}"
    return compact_error_message(exc)


def compact_error_message(exc: Exception) -> str:
    message = str(exc).strip()
    if not message:
        return exc.__class__.__name__
    return " ".join(message.split())[:700]
