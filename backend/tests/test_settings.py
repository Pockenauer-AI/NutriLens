from nutrilens.settings import Settings


def test_dotenv_overrides_process_environment_for_supabase_key(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("SUPABASE_SERVICE_ROLE_KEY=from-dotenv\n", encoding="utf-8")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "from-process")
    assert Settings(_env_file=env_file).supabase_service_role_key == "from-dotenv"


def test_gemini_model_list_deduplicates_primary_and_fallbacks():
    settings = Settings(_env_file=None, gemini_model="gemini-3.1-flash-lite", gemini_fallback_models="gemini-3.1-flash-lite, gemini-2.5-flash-lite")
    assert settings.gemini_model_list == ["gemini-3.1-flash-lite", "gemini-2.5-flash-lite"]
