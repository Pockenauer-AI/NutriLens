import asyncio
import base64
import json
import re
from typing import Any

import httpx

from .models import Ingredient, MacroTargets, Recipe
from .settings import Settings


class GeminiConfigurationError(RuntimeError):
    pass


class GeminiUpstreamError(RuntimeError):
    pass


class GeminiClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _ensure_configured(self) -> None:
        if not self.settings.gemini_configured:
            raise GeminiConfigurationError("GEMINI_API_KEY is required for live Gemini AI calls.")

    def _url(self, model: str) -> str:
        return f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    async def _generate(self, parts: list[dict[str, Any]], temperature: float = 0.2) -> Any:
        self._ensure_configured()
        payload = {"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": temperature}}
        last_error: GeminiUpstreamError | None = None
        for model in self.settings.gemini_model_list:
            for attempt in range(1, max(1, self.settings.gemini_retry_attempts) + 1):
                try:
                    async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
                        response = await client.post(self._url(model), headers={"x-goog-api-key": self.settings.gemini_api_key, "Content-Type": "application/json"}, json=payload)
                        response.raise_for_status()
                    text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
                    return parse_json_payload(text)
                except httpx.TimeoutException as exc:
                    last_error = GeminiUpstreamError(f"Gemini model {model} timed out after {self.settings.request_timeout_seconds:g} seconds. Try again, or increase REQUEST_TIMEOUT_SECONDS in .env.")
                    if attempt < max(1, self.settings.gemini_retry_attempts):
                        await asyncio.sleep(0.4 * attempt)
                        continue
                    break
                except httpx.HTTPStatusError as exc:
                    last_error = GeminiUpstreamError(format_http_status_error("Gemini", exc, model))
                    if should_try_gemini_again(exc.response, attempt, self.settings.gemini_retry_attempts):
                        await asyncio.sleep(0.4 * attempt)
                        continue
                    if should_try_next_model(exc.response):
                        break
                    raise last_error from exc
                except httpx.HTTPError as exc:
                    raise GeminiUpstreamError(f"Gemini request failed with model {model}: {str(exc).strip() or exc.__class__.__name__}") from exc
            if last_error and should_continue_after_model_error(last_error):
                continue
        raise last_error or GeminiUpstreamError("Gemini request failed before a response was returned.")

    async def scan_ingredients(self, image_bytes: bytes, mime_type: str) -> list[Ingredient]:
        prompt = "You are NutriLens Gemini Vision. Detect visible food ingredients in this fridge or kitchen image. Return JSON only as an array of objects with keys name, quantity, confidence. Use simple ingredient names, estimate quantity only when visually obvious, and exclude non-food objects."
        payload = await self._generate([{"inline_data": {"mime_type": mime_type, "data": base64.b64encode(image_bytes).decode("ascii")}}, {"text": prompt}])
        return [Ingredient(name=item["name"], quantity=item.get("quantity"), confidence=float(item.get("confidence", 0.75)), source="vision") for item in payload if item.get("name")]

    async def generate_recipes(self, ingredients: list[Ingredient], macro_targets: MacroTargets | None, language: str = "en") -> list[Recipe]:
        ingredient_names = [item.name for item in ingredients if item.confirmed]
        target_text = macro_targets.model_dump() if macro_targets else "No macro targets provided"
        language_name = "German" if language == "de" else "English"
        prompt = (
            "You are NutriLens Recipe Generator. Generate 3 affordable recipes using the available fridge ingredients. "
            "Every recipe must use at least two available ingredients, avoid making expensive luxury ingredients mandatory, and may include only common pantry staples as optional additions. "
            f"Write all user-facing recipe text in {language_name}, including name, description, ingredients, instructions, and optional ingredient names. "
            f"Available ingredients: {ingredient_names}. Macro targets: {target_text}. "
            "Return JSON only as an array. Each object must contain name, description, ingredients, instructions, used_ingredients, missing_optional_ingredients, and macros with calories, protein, carbs, fat. "
            "The fields ingredients, instructions, used_ingredients, and missing_optional_ingredients must always be arrays of strings, never objects or maps."
        )
        payload = await self._generate([{"text": prompt}], temperature=0.6)
        return [Recipe.model_validate(item) for item in payload]


def parse_json_payload(text: str) -> Any:
    cleaned = text.strip()
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.DOTALL | re.IGNORECASE)
    if fenced:
        cleaned = fenced.group(1).strip()
    return json.loads(cleaned)


def is_retryable_gemini_status(response: httpx.Response) -> bool:
    content_type = response.headers.get("content-type", "")
    return response.status_code >= 500 or (response.status_code == 400 and "text/html" in content_type)


def should_try_gemini_again(response: httpx.Response, attempt: int, max_attempts: int) -> bool:
    return attempt < max(1, max_attempts) and is_retryable_gemini_status(response)


def should_try_next_model(response: httpx.Response) -> bool:
    return response.status_code in {400, 404, 429} or response.status_code >= 500


def should_continue_after_model_error(error: GeminiUpstreamError) -> bool:
    return bool(str(error))


def format_http_status_error(service: str, exc: httpx.HTTPStatusError, model: str | None = None) -> str:
    try:
        message = exc.response.json().get("error", {}).get("message", "")
    except json.JSONDecodeError:
        message = ""
    body = " ".join((message or exc.response.text).strip().split())
    label = f"{service} model {model}" if model else service
    prefix = f"{label} quota/rate limit exceeded" if exc.response.status_code == 429 else f"{label} returned {exc.response.status_code}"
    return f"{prefix}: {body[:700] or exc.response.reason_phrase}"
