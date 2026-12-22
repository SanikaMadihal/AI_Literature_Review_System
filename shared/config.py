from __future__ import annotations
from pathlib import Path
from pydantic import (
    AnyHttpUrl,
    Field,
    PostgresDsn,
    RedisDsn,
    SecretStr,
    field_validator,
)
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_env: str = Field("development", env="APP_ENV")
    app_debug: bool = Field(False, env="APP_DEBUG")
    app_host: str = Field("0.0.0.0", env="APP_HOST")
    app_port: int = Field(8000, env="APP_PORT")
    log_level: str = Field("INFO", env="LOG_LEVEL")
    secret_key: SecretStr = Field(..., env="SECRET_KEY")
    database_url: PostgresDsn = Field(..., env="DATABASE_URL")
    redis_url: RedisDsn = Field(..., env="REDIS_URL")
    neo4j_uri: str = Field(..., env="NEO4J_URI")
    neo4j_user: str = Field("neo4j", env="NEO4J_USER")
    neo4j_password: SecretStr = Field(..., env="NEO4J_PASSWORD")
    chroma_db_dir: Path = Field(..., env="CHROMA_DB_DIR")
    chroma_host: str | None = Field(None, env="CHROMA_HOST")
    chroma_port: int = Field(8000, env="CHROMA_PORT")
    grobid_url: AnyHttpUrl = Field(..., env="GROBID_URL")
    ollama_url: AnyHttpUrl = Field(..., env="OLLAMA_URL")
    ollama_model: str = Field("llama3.1:8b", env="OLLAMA_MODEL")
    chroma_collection_name: str = Field("papers", env="CHROMA_COLLECTION_NAME")
    bertopic_model_dir: Path = Field(Path("./data/bertopic"), env="BERTOPIC_MODEL_DIR")
    export_dir: Path = Field(Path("./exports"), env="EXPORT_DIR")
    test_database_url: str = Field("sqlite:///:memory:", env="TEST_DATABASE_URL")

    @field_validator("chroma_db_dir", mode="before")
    @classmethod
    def validate_chroma_db_dir(cls, value: str | Path) -> Path:
        return Path(value).expanduser().resolve()

    @field_validator("export_dir", mode="before")
    @classmethod
    def validate_export_dir(cls, value: str | Path | None) -> Path:
        if value is None:
            value = "./exports"
        p = Path(value).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"
