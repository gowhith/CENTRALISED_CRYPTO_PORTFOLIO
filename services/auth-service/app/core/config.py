"""
Auth Service Configuration.
"""
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings


def find_env_file() -> str:
    """Find .env file in current dir or parent directories."""
    current = Path.cwd()
    for _ in range(5):  # Check up to 5 levels
        env_path = current / ".env"
        if env_path.exists():
            return str(env_path)
        current = current.parent
    return ".env"  # Fallback


class Settings(BaseSettings):
    """Auth service settings."""

    # Environment
    ENV: str = "local"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Service
    SERVICE_NAME: str = "auth-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8001

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/auth_db"
    DATABASE_URL_AUTH: str = ""

    @property
    def database_url_effective(self) -> str:
        """Get the effective database URL (prefer service-specific)."""
        if self.DATABASE_URL_AUTH:
            return self.DATABASE_URL_AUTH
        return self.DATABASE_URL

    # JWT
    JWT_SECRET: str = "change-me-in-production-use-strong-secret-key"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TTL_MIN: int = 15
    JWT_REFRESH_TTL_DAYS: int = 30
    JWT_ISSUER: str = "auth-service"

    # Password
    BCRYPT_ROUNDS: int = 12

    # Cloudflare Tunnel URL (for OAuth redirect when using tunnel)
    TUNNEL_URL: str = ""

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

    @property
    def cors_origins_list(self) -> list:
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",")]
        # Add tunnel URL to CORS if configured
        if self.TUNNEL_URL:
            origins.append(self.TUNNEL_URL)
        return origins

    class Config:
        env_file = find_env_file()
        env_file_encoding = "utf-8"
        extra = "ignore"  # Ignore extra fields from shared .env


@lru_cache()
def get_settings() -> Settings:
    return Settings()
