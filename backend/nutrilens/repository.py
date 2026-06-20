from typing import Any
from uuid import UUID

import httpx

from .models import Ingredient, MacroTargets, Recipe, SessionState
from .settings import Settings


class PersistenceError(RuntimeError):
    pass


class SupabaseRepository:
    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def configured(self) -> bool:
        return self.settings.supabase_configured

    def _headers(self) -> dict[str, str]:
        return {"apikey": self.settings.supabase_service_role_key, "Authorization": f"Bearer {self.settings.supabase_service_role_key}", "Content-Type": "application/json", "Prefer": "return=minimal"}

    def _url(self, path: str) -> str:
        return f"{self.settings.supabase_url.rstrip('/')}/rest/v1/{path}"

    def _raise_for_status(self, response: httpx.Response) -> None:
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            body = exc.response.text.strip()
            if exc.response.status_code in {401, 403}:
                raise PersistenceError(f"Supabase rejected the configured service role key ({exc.response.status_code}). Set SUPABASE_SERVICE_ROLE_KEY to the project's secret service_role key, not the anon/publishable key. Details: {body[:500]}") from exc
            raise PersistenceError(f"Supabase persistence request failed ({exc.response.status_code}): {body[:500] or exc.response.reason_phrase}") from exc

    async def get_session(self, session_id: UUID) -> SessionState | None:
        if not self.configured:
            return None
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.get(self._url(f"app_sessions?id=eq.{session_id}&select=*"), headers=self._headers())
            self._raise_for_status(response)
        rows = response.json()
        if not rows:
            return None
        row = rows[0]
        return SessionState(session_id=row["id"], ingredients=[Ingredient.model_validate(item) for item in row.get("ingredients") or []], macro_targets=MacroTargets.model_validate(row["macro_targets"]) if row.get("macro_targets") else None, recipes=[Recipe.model_validate(item) for item in row.get("recipes") or []], updated_at=row["updated_at"])

    async def upsert_session(self, state: SessionState) -> None:
        if not self.configured:
            return
        payload = {"id": str(state.session_id), "ingredients": [item.model_dump() for item in state.ingredients], "macro_targets": state.macro_targets.model_dump() if state.macro_targets else None, "recipes": [item.model_dump() for item in state.recipes]}
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.post(self._url("app_sessions?on_conflict=id"), headers={**self._headers(), "Prefer": "resolution=merge-duplicates,return=minimal"}, json=payload)
            self._raise_for_status(response)

    async def delete_session(self, session_id: UUID) -> None:
        if not self.configured:
            return
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.delete(self._url(f"app_sessions?id=eq.{session_id}"), headers=self._headers())
            self._raise_for_status(response)

    async def insert_scan(self, session_id: UUID, ingredients: list[Ingredient], quality_score: float, warnings: list[str], model: str) -> None:
        if not self.configured:
            return
        payload = {"session_id": str(session_id), "ingredients": [item.model_dump() for item in ingredients], "quality_score": quality_score, "warnings": warnings, "model": model}
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.post(self._url("ingredient_scans"), headers=self._headers(), json=payload)
            self._raise_for_status(response)

    async def insert_generation(self, session_id: UUID, ingredients: list[Ingredient], macro_targets: MacroTargets | None, recipes: list[Recipe], status: str, message: str) -> None:
        if not self.configured:
            return
        payload = {"session_id": str(session_id), "ingredients": [item.model_dump() for item in ingredients], "macro_targets": macro_targets.model_dump() if macro_targets else None, "recipes": [item.model_dump() for item in recipes], "status": status, "message": message}
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.post(self._url("recipe_generations"), headers=self._headers(), json=payload)
            self._raise_for_status(response)

    async def get_cached_nutrition(self, key: str) -> dict[str, Any] | None:
        if not self.configured:
            return None
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.get(self._url(f"nutrition_cache?key=eq.{key}&select=macros_per_100g"), headers=self._headers())
            self._raise_for_status(response)
        rows = response.json()
        return rows[0]["macros_per_100g"] if rows else None

    async def upsert_nutrition_cache(self, key: str, ingredient: str, macros: dict[str, float], provider: str) -> None:
        if not self.configured:
            return
        payload = {"key": key, "ingredient": ingredient, "macros_per_100g": macros, "provider": provider}
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.post(self._url("nutrition_cache?on_conflict=key"), headers={**self._headers(), "Prefer": "resolution=merge-duplicates,return=minimal"}, json=payload)
            self._raise_for_status(response)
