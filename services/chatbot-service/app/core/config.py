"""
Chatbot Service Configuration.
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
    """Chatbot service settings."""

    # Environment
    ENV: str = "local"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Service
    SERVICE_NAME: str = "chatbot-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8007

    # JWT (for validating tokens from auth-service)
    JWT_SECRET: str = "change-me-in-production-use-strong-secret-key"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "auth-service"

    # Internal service key (for service-to-service auth)
    INTERNAL_SERVICE_KEY: str = "internal-service-key-change-me"

    # Internal service URLs
    PORTFOLIO_SERVICE_URL: str = "http://localhost:8003"

    # Groq Cloud API (Llama 3.1 8B - free tier)
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.1-8b-instant"
    GROQ_MAX_TOKENS: int = 1024
    GROQ_TEMPERATURE: float = 0.3

    # CoinGecko (free, no key required)
    COINGECKO_BASE_URL: str = "https://api.coingecko.com/api/v3"

    # Financial Modeling Prep (stocks/equity)
    FMP_API_KEY: str = ""
    FMP_BASE_URL: str = "https://financialmodelingprep.com/api/v3"

    # Session memory
    MAX_SESSION_MESSAGES: int = 20
    SESSION_TTL_MINUTES: int = 30
    PORTFOLIO_CACHE_SECONDS: int = 30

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
