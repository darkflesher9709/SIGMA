from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    sigma_username: str = ""
    sigma_password_hash: str = ""
    sigma_session_secret: str = ""
    sigma_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    sigma_users_file: str = ""
    sigma_serve_frontend: bool = False
    database_url: str = ""
    siac_knowledge_admin_username: str = ""
    siac_evidence_allowed_users: str = ""
    siac_evidence_enabled: bool = False
    siac_evidence_max_file_mb: int = 25
    siac_evidence_max_batch_mb: int = 250
    siac_evidence_ttl_hours: int = 24
    siac_evidence_storage_dir: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.sigma_cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
