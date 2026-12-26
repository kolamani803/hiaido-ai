from enum import StrEnum
from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    PREVIEW = "preview"
    TEST = "test"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Environment = Environment.DEVELOPMENT
    database_url: str
    migration_database_url: str | None = None
    jwt_secret_key: SecretStr | None = None
    jwt_local_issuer: str = "enterprise-ai-ops-local"
    jwt_local_audience: str = "enterprise-ai-ops-api"
    tenant_context_key: SecretStr
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_jwks_uri: str | None = None

    @model_validator(mode="after")
    def validate_authentication_configuration(self) -> "Settings":
        if self.environment is Environment.PRODUCTION:
            missing = [
                name
                for name, value in (
                    ("OIDC_ISSUER", self.oidc_issuer),
                    ("OIDC_AUDIENCE", self.oidc_audience),
                    ("OIDC_JWKS_URI", self.oidc_jwks_uri),
                )
                if not value
            ]
            if missing:
                joined = ", ".join(missing)
                raise ValueError(f"production requires {joined}")
        elif self.jwt_secret_key is None or not self.jwt_secret_key.get_secret_value():
            raise ValueError(f"{self.environment.value} requires JWT_SECRET_KEY")
        if not self.tenant_context_key.get_secret_value():
            raise ValueError("TENANT_CONTEXT_KEY is required")
        return self

    @property
    def is_local_authentication(self) -> bool:
        return self.environment is not Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
