# NutriLens Prototype

NutriLens is a React + FastAPI prototype for generating recipe suggestions from fridge ingredients. It uses Gemini for AI image/recipe understanding, USDA FoodData Central for nutrition estimates, and Supabase/Postgres for anonymous session persistence.

The prototype implements the core documented architecture:

- Frontend: React + Vite
- Backend: FastAPI
- AI layer: Gemini API
- Nutrition adapter: USDA FoodData Central by default
- Data layer: Supabase/Postgres with server-side writes through the FastAPI backend

## What You Can Do

- Take a fridge/kitchen photo with the camera or choose an existing image, then detect visible ingredients with Gemini Vision.
- Add, edit, remove, and confirm ingredients manually.
- Add ingredients through browser speech recognition.
- Set or skip macro targets.
- Generate recipes from confirmed ingredients.
- See estimated calories, protein, carbs, and fat.
- Open recipe details with ingredients, instructions, and the required safety disclaimer.
- Read instructions aloud with browser text-to-speech.
- Switch UI, speech recognition, recipe language, and TTS between English and German.
- Restore and delete anonymous browser sessions.

## Project Structure

- `src/main.jsx` - React app and UI workflow.
- `src/styles.css` - Frontend styling.
- `public/nutrilens-preview.svg` - Default preview image.
- `backend/nutrilens/api.py` - FastAPI routes.
- `backend/nutrilens/main.py` - Backend app entrypoint.
- `backend/nutrilens/gemini_client.py` - Gemini API calls and JSON parsing.
- `backend/nutrilens/nutrition.py` - Nutrition API adapter.
- `backend/nutrilens/services.py` - App workflow, validation, fallback logic.
- `backend/nutrilens/repository.py` - Supabase persistence.
- `backend/nutrilens/models.py` - Pydantic request/response models.
- `backend/tests/` - Backend unit tests.
- `supabase/schema.sql` - Database schema and RLS setup.
- `documentation/` and `Seperate_Documents/` - Original system documentation.

## Requirements

Install these before setup:

- Node.js 20 or newer
- npm
- [uv](https://docs.astral.sh/uv/getting-started/installation/) for Python dependency management
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey) — keys look like `AIzaSy...`
- A Supabase project URL and `service_role` key (create a free project at [supabase.com](https://supabase.com))

On Windows, use `npm.cmd` instead of `npm` if PowerShell blocks `npm.ps1`.

All commands below must be run from the project root (`NutriLens/`) unless stated otherwise.

## Environment Setup

Create a `.env` file in the project root. You can copy `.env.example` as a starting point:

```powershell
Copy-Item .env.example .env
```

Then open `.env` and replace the placeholder values with your own:

```env
GEMINI_API_KEY=AIzaSy...          # your key from aistudio.google.com
GEMINI_MODEL=gemini-2.5-flash
GEMINI_FALLBACK_MODELS=gemini-2.0-flash-lite,gemini-2.5-flash-lite
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your_supabase_service_role_key
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173
API_NINJAS_API_KEY=
NUTRITION_API_URL=https://api.nal.usda.gov/fdc/v1/foods/search
NUTRITION_API_PROVIDER=usda
CORS_ORIGIN_REGEX=^https?://.*(:\d+)?$
USDA_API_KEY=DEMO_KEY
```

Important:

- `.env` is intentionally ignored by git. Do not commit it.
- `GEMINI_API_KEY` must be a real Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey). Keys start with `AIza`. The backend will return a 503 error if the key is missing or empty.
- `GEMINI_MODEL` is the primary model. `GEMINI_FALLBACK_MODELS` are tried if the primary model is unavailable or rate-limited.
- `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` must match your own Supabase project. `SUPABASE_SERVICE_ROLE_KEY` is the secret `service_role` key, not the anon or publishable key.
- `USDA_API_KEY=DEMO_KEY` is enough only for very light testing. For demos, use a free data.gov USDA FoodData Central key because `DEMO_KEY` is limited to 30 requests per IP per hour and 50 requests per IP per day.
- `REQUEST_TIMEOUT_SECONDS` and `GEMINI_RETRY_ATTEMPTS` are optional. If omitted, the backend uses `60` seconds and `2` attempts.
- **Always restart the backend after editing `.env`.** Settings are cached at startup — saving the file alone is not enough. Check `/api/health` to confirm the key is loaded.

## Install Dependencies

Windows PowerShell:

```powershell
$env:UV_CACHE_DIR = ".uv-cache"
$env:UV_PYTHON_INSTALL_DIR = ".uv-python"
uv python install 3.12 --install-dir .uv-python --managed-python --no-registry
uv sync
npm.cmd install
```

macOS/Linux:

```bash
uv sync
npm install
```

## Run The App

Start the backend in one terminal:

```powershell
$env:UV_CACHE_DIR = ".uv-cache"
$env:UV_PYTHON_INSTALL_DIR = ".uv-python"
uv run uvicorn nutrilens.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

Start the frontend in a second terminal:

```powershell
npm.cmd run dev
```

Open:

```text
http://127.0.0.1:5173
```

Backend API docs are available at:

```text
http://127.0.0.1:8000/docs
```

Health check:

```text
http://127.0.0.1:8000/api/health
```

## Normal App Flow

1. Open the frontend at `http://127.0.0.1:5173`.
2. Take a fridge photo with the camera, choose an existing image, or add ingredients manually with the plus button.
3. Confirm at least two ingredients.
4. Optionally set macro targets.
5. Click Generate Recipes.
6. Open recipe details.
7. Use the speaker buttons to read all steps or one step aloud.
8. Switch between EN and DE with the language toggle.
9. Use Reset to delete the current anonymous session and start fresh.

The public UI always displays the safety disclaimer:

```text
Please check for ingredient freshness and allergens before cooking.
```

## Use From A Smartphone

To open the app from a phone on the same Wi-Fi network, run both servers on all interfaces:

Backend:

```powershell
uv run uvicorn nutrilens.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000
```

Frontend:

```powershell
npm.cmd run dev -- --host 0.0.0.0 --port 5173
```

Then open this on the phone:

```text
http://YOUR_PC_LOCAL_IP:5173
```

The frontend automatically calls the backend on the same host, so `http://YOUR_PC_LOCAL_IP:5173` will use `http://YOUR_PC_LOCAL_IP:8000/api`.

On smartphones, the fridge-scan camera button can open the device camera directly. You can also choose an existing image from the gallery or file picker.

If the phone cannot connect, check Windows Firewall and make sure both devices are on the same network. For phone access, `.env` may need a more permissive `CORS_ORIGIN_REGEX`, for example:

```env
CORS_ORIGIN_REGEX=^https?://.*(:\d+)?$
```

Restart the backend after changing `.env`.

## Verification

Run backend tests:

```powershell
$env:UV_CACHE_DIR = ".uv-cache"
$env:UV_PYTHON_INSTALL_DIR = ".uv-python"
uv run pytest
```

Compile backend files:

```powershell
uv run python -m compileall backend
```

Build frontend:

```powershell
npm.cmd run build
```

Expected current result:

- Backend tests pass.
- Backend compile passes.
- Frontend Vite build passes.

## Supabase Database

The schema is stored in `supabase/schema.sql`.

It creates:

- `app_sessions`
- `ingredient_scans`
- `recipe_generations`
- `nutrition_cache`

RLS is enabled for all public tables. Direct `anon` and `authenticated` table access is revoked. The prototype writes through the FastAPI backend with the Supabase `service_role` key.

If you create a fresh Supabase project, apply `supabase/schema.sql` before running the app.

## Troubleshooting

### The frontend opens, but API calls fail

Make sure the backend is running on `http://127.0.0.1:8000`.

Check:

```text
http://127.0.0.1:8000/api/health
```

### Browser shows CORS or OPTIONS errors

Check `CORS_ORIGINS` and `CORS_ORIGIN_REGEX` in `.env`, then restart the backend.

For local desktop use, the default values are enough. For phone testing, use:

```env
CORS_ORIGIN_REGEX=^https?://.*(:\d+)?$
```

### Gemini says the API key is missing

The backend returns `503 GEMINI_API_KEY is required` when the key is empty or not loaded.

1. Check that `.env` contains a real key (from [Google AI Studio](https://aistudio.google.com/apikey), starts with `AIza`):

   ```env
   GEMINI_API_KEY=AIzaSy...
   ```

2. **Restart the backend.** Settings are cached at startup with `@lru_cache` — saving `.env` is not enough, the process must be restarted.

3. Open `http://127.0.0.1:8000/api/health` and confirm `"gemini_configured": true`.

### Recipe generation returns a Gemini upstream error

Confirm:

- The backend was restarted after editing `.env`.
- `GEMINI_MODEL=gemini-2.5-flash`.
- Try `GEMINI_MODEL=gemini-2.0-flash-lite` or another available Gemini model if the current model's daily limit is exhausted.
- The Gemini key works in Google AI Studio.
- Your network allows outgoing HTTPS requests to `generativelanguage.googleapis.com`.
- `REQUEST_TIMEOUT_SECONDS=60` or higher if the network is slow.

### Supabase persistence fails with 401

The backend is using the wrong Supabase key. `SUPABASE_SERVICE_ROLE_KEY` must be the secret `service_role` key for the configured Supabase project.

### Nutrition lookup fails

The app defaults to USDA FoodData Central:

```env
NUTRITION_API_PROVIDER=usda
NUTRITION_API_URL=https://api.nal.usda.gov/fdc/v1/foods/search
USDA_API_KEY=DEMO_KEY
```

`DEMO_KEY` is heavily rate-limited: 30 requests per IP per hour and 50 requests per IP per day. A normal free data.gov key has a higher default FoodData Central limit of 1,000 requests per hour per IP; exceeding that temporarily blocks the key for 1 hour. The app falls back to Gemini's AI-estimated macros if nutrition lookup is temporarily rate-limited.

### Speech recognition does not work

Browser speech recognition is browser-dependent. Chrome or Edge usually work best. It may also require microphone permission and a secure/local origin.

### Text-to-speech sounds wrong

The app selects an English or German system voice based on the language toggle. Voice quality depends on the browser and installed operating-system voices.

## Files You Can Delete Locally

These folders are generated and can be deleted any time:

- `.venv/`
- `.uv-cache/`
- `.uv-python/`
- `node_modules/`
- `dist/`
- `__pycache__/`
- `.pytest_cache/`

Reinstall dependencies after deleting `.venv`, `.uv-python`, or `node_modules`.

Do not delete these if you want the prototype to run:

- `backend/`
- `src/`
- `public/`
- `index.html`
- `package.json`
- `package-lock.json`
- `pyproject.toml`
- `uv.lock`
- `.env`

Keep `documentation/`, `Seperate_Documents/`, `backend/tests/`, and `supabase/schema.sql` for maintenance, and verification.
