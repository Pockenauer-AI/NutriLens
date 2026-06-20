from uuid import uuid4

import pytest
import httpx

from nutrilens.models import Ingredient, SessionState
from nutrilens.repository import PersistenceError, SupabaseRepository
from nutrilens.settings import Settings


class FakeResponse:
    def __init__(self, data=None, status_code=200, text=""):
        self.data = data or []
        self.status_code = status_code
        self.text = text
        self.reason_phrase = "Unauthorized"

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("GET", "https://example.supabase.co/rest/v1/app_sessions")
            response = httpx.Response(self.status_code, text=self.text, request=request)
            raise httpx.HTTPStatusError("error", request=request, response=response)
        return None

    def json(self):
        return self.data


class FakeAsyncClient:
    calls = []

    def __init__(self, *args, **kwargs):
        return None

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def post(self, url, headers=None, json=None):
        self.calls.append(("POST", url, headers, json))
        return FakeResponse()


@pytest.mark.asyncio
async def test_repository_upsert_uses_service_role_headers(monkeypatch):
    import nutrilens.repository as repository_module

    FakeAsyncClient.calls = []
    monkeypatch.setattr(repository_module.httpx, "AsyncClient", FakeAsyncClient)
    repo = SupabaseRepository(Settings(supabase_url="https://example.supabase.co", supabase_service_role_key="secret"))
    await repo.upsert_session(SessionState(session_id=uuid4(), ingredients=[Ingredient(name="eggs")]))
    _, url, headers, payload = FakeAsyncClient.calls[0]
    assert url.endswith("/rest/v1/app_sessions?on_conflict=id")
    assert headers["Authorization"] == "Bearer secret"
    assert payload["ingredients"][0]["name"] == "eggs"


def test_repository_401_mentions_service_role_key():
    repo = SupabaseRepository(Settings(supabase_url="https://example.supabase.co", supabase_service_role_key="bad"))
    response = FakeResponse(status_code=401, text='{"message":"Invalid API key"}')
    with pytest.raises(PersistenceError, match="SUPABASE_SERVICE_ROLE_KEY"):
        repo._raise_for_status(response)
