"""
Portfolio Service Configuration.
"""
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings


def find_env_file() -> str:
    """Find .env file in current dir or parent directories."""
    current = Path.cwd()
    for _ in range(5):
        env_path = current / ".env"
        if env_path.exists():
            return str(env_path)
        current = current.parent
    return ".env"


class Settings(BaseSettings):
    """Portfolio service settings."""

    # Environment
    ENV: str = "local"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Service
    SERVICE_NAME: str = "portfolio-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8003

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/portfolio_db"
    DATABASE_URL_PORTFOLIO: str = ""

    @property
    def database_url_effective(self) -> str:
        """Get the effective database URL (prefer service-specific)."""
        if self.DATABASE_URL_PORTFOLIO:
            return self.DATABASE_URL_PORTFOLIO
        return self.DATABASE_URL

    # JWT (for validating tokens from auth-service)
    JWT_SECRET: str = "change-me-in-production-use-strong-secret-key"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "auth-service"

    # Internal service key (for service-to-service auth)
    INTERNAL_SERVICE_KEY: str = "internal-service-key-change-me"

    # Cloudflare Tunnel URL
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
