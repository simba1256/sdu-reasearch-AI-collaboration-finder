
    
  
from functools import lru_cache
from typing import Literal
from pydantic import Field

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    jwt_secret: str
    redis_url: str = ""
    rabbitmq_url: str = ""
    match_cache_ttl_seconds: int = Field(default=600, ge=30, le=3600)
    access_token_minutes: int = 60
    cors_origins: str = "http://localhost:5173"

    orcid_client_id: str = ""
    orcid_client_secret: str = ""
    orcid_public_token: str = ""
    orcid_sandbox: bool = False
    orcid_redirect_uri: str = "http://localhost:8000/api/v1/academic/orcid/callback"
    frontend_url: str = "http://localhost:5173"
    scopus_api_key: str = ""
    scopus_insttoken: str = ""
    import_max_publications: int = Field(default=100, ge=1, le=500)
    provider_timeout_seconds: float = Field(default=15, ge=1, le=60)
    nlp_backend: Literal["ontology", "sentence-transformers"] = "ontology"
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()

