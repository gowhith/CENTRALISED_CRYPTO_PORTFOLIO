"""
API Gateway Configuration.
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
    """API Gateway settings."""

    # Environment
    ENV: str = "local"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Service
    SERVICE_NAME: str = "api-gateway"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8000

    # Internal service URLs
    AUTH_SERVICE_URL: str = "http://localhost:8001"
    INTEGRATION_SERVICE_URL: str = "http://localhost:8002"
    PORTFOLIO_SERVICE_URL: str = "http://localhost:8003"
    GEMINI_API_SERVICE_URL: str = "http://localhost:8004"
    COINBASE_API_SERVICE_URL: str = "http://localhost:8005"
    METAMASK_SERVICE_URL: str = "http://localhost:8006"
    CHATBOT_SERVICE_URL: str = "http://localhost:8007"

    # JWT (for validating tokens)
    JWT_SECRET: str = "change-me-in-production-use-strong-secret-key"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "auth-service"

    # Rate limiting
    RATE_LIMIT_PER_MIN: int = 60

    # Cloudflare Tunnel URL
    TUNNEL_URL: str = ""

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

    @property
    def cors_origins_list(self) -> list:
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",")]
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
