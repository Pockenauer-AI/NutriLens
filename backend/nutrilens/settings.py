import os
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values

from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_fallback_models: str = "gemini-3.1-flash-lite,gemini-2.5-flash-lite"
    api_ninjas_api_key: str = ""
    calorie_ninjas_api_key: str = ""
    usda_api_key: str = "DEMO_KEY"
    nutrition_api_url: str = "https://api.nal.usda.gov/fdc/v1/foods/search"
    nutrition_api_provider: str = "usda"
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173"
    cors_origin_regex: str = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
    request_timeout_seconds: float = 60.0
    gemini_retry_attempts: int = 2
    model_config = SettingsConfigDict(env_file=str(ENV_FILE), env_file_encoding="utf-8-sig", extra="ignore")

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings: PydanticBaseSettingsSource, env_settings: PydanticBaseSettingsSource, dotenv_settings: PydanticBaseSettingsSource, file_secret_settings: PydanticBaseSettingsSource) -> tuple[PydanticBaseSettingsSource, ...]:
        return init_settings, dotenv_settings, env_settings, file_secret_settings

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def nutrition_configured(self) -> bool:
        return self.nutrition_api_provider == "openfoodfacts" or bool(self.nutrition_api_key)

    @property
    def nutrition_api_key(self) -> str:
        if self.nutrition_api_provider == "usda":
            return self.usda_api_key
        return self.api_ninjas_api_key or self.calorie_ninjas_api_key

    @property
    def gemini_model_list(self) -> list[str]:
        models = [self.gemini_model] + [model.strip() for model in self.gemini_fallback_models.split(",") if model.strip()]
        return list(dict.fromkeys(models))

    def secret_source(self, env_name: str) -> str:
        dotenv_has_value = bool(dotenv_values(ENV_FILE, encoding="utf-8-sig").get(env_name))
        if dotenv_has_value and env_name in os.environ:
            return ".env (overrides environment)"
        if dotenv_has_value:
            return ".env"
        if env_name in os.environ:
            return "environment" if os.environ.get(env_name) else "environment-empty"
        return "missing"


@lru_cache
def get_settings() -> Settings:
    return Settings()
