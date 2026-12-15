from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./business_rescue.db"
    checkpoint_db_path: str = "./workflow_checkpoints.db"
    synthetic_data_dir: str = "../synthetic_data"
    export_mirrors: bool = True
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    llm_provider: str = "ollama"
    llm_timeout_seconds: float = 8.0
    llm_cooldown_seconds: float = 60.0
    llm_max_tokens: int = 450
    log_level: str = "INFO"
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173", "http://localhost:8501"]

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
