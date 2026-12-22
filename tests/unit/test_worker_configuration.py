import traceback

import pytest

from services.worker.celery_app import load_settings


_SETTINGS_ENV_VARS = (
    "APP_ENV",
    "APP_DEBUG",
    "APP_HOST",
    "APP_PORT",
    "LOG_LEVEL",
    "SECRET_KEY",
    "DATABASE_URL",
    "REDIS_URL",
    "NEO4J_URI",
    "NEO4J_USER",
    "NEO4J_PASSWORD",
    "CHROMA_DB_DIR",
    "CHROMA_HOST",
    "CHROMA_PORT",
    "CHROMA_COLLECTION_NAME",
    "GROBID_URL",
    "OLLAMA_URL",
    "OLLAMA_MODEL",
    "BERTOPIC_MODEL_DIR",
    "EXPORT_DIR",
    "TEST_DATABASE_URL",
)

_REQUIRED_SETTINGS = {
    "SECRET_KEY": "unit-test-secret",
    "DATABASE_URL": "postgresql://test-user:test-password@localhost:5432/test_db",
    "REDIS_URL": "redis://localhost:6379/0",
    "NEO4J_URI": "bolt://localhost:7687",
    "NEO4J_PASSWORD": "unit-test-password",
    "GROBID_URL": "http://localhost:8070",
    "OLLAMA_URL": "http://localhost:11434",
}


def _clear_settings_environment(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in _SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def _set_valid_settings_environment(monkeypatch, tmp_path):
    _clear_settings_environment(monkeypatch, tmp_path)
    for name, value in _REQUIRED_SETTINGS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("CHROMA_DB_DIR", str(tmp_path / "chroma"))


def test_load_settings_uses_environment_configuration(monkeypatch, tmp_path):
    _set_valid_settings_environment(monkeypatch, tmp_path)

    settings = load_settings()

    assert settings.app_env == "test"
    assert settings.neo4j_uri == "bolt://localhost:7687"
    assert settings.chroma_db_dir == (tmp_path / "chroma").resolve()


def test_missing_settings_raise_configuration_error(monkeypatch, tmp_path):
    _clear_settings_environment(monkeypatch, tmp_path)

    with pytest.raises(
        RuntimeError, match="Worker configuration is missing or invalid"
    ):
        load_settings()


def test_invalid_settings_raise_without_exposing_values(monkeypatch, tmp_path):
    _set_valid_settings_environment(monkeypatch, tmp_path)
    invalid_database_url = "not-a-postgres-url?password=synthetic-test-secret"
    monkeypatch.setenv("DATABASE_URL", invalid_database_url)

    with pytest.raises(RuntimeError) as error:
        load_settings()

    assert "synthetic-test-secret" not in str(error.value)
    assert "synthetic-test-secret" not in "".join(
        traceback.format_exception(error.value)
    )
