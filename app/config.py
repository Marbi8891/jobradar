from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JOBRADAR_", extra="ignore")

    database_url: SecretStr
    # Clave Fernet. Cifra las necesidades de adaptación. Si se pierde, esos datos no se recuperan.
    encryption_key: SecretStr
    allowed_hosts: str = "localhost,127.0.0.1"
    cookie_secure: bool = False  # True en producción, detrás de HTTPS
    session_days: int = 14
    login_max_attempts: int = 5
    login_window_seconds: int = 300
    log_level: str = "INFO"
    ollama_url: str = "http://localhost:11434"
    openai_url: str = "https://api.openai.com/v1"
    openai_api_key: SecretStr = SecretStr("")
    ai_timeout_seconds: int = 600  # un modelo local en CPU puede tardar minutos


@lru_cache
def get_settings() -> Settings:
    return Settings()
