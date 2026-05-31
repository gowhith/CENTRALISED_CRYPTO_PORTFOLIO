"""
Integration Service Configuration.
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
    """Integration service settings."""

    # Environment
    ENV: str = "local"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Service
    SERVICE_NAME: str = "integration-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8002

    # Database - supports both DATABASE_URL and DATABASE_URL_INTEGRATION
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/integration_db"
    DATABASE_URL_INTEGRATION: str = ""

    # JWT (for validating tokens from auth-service)
    JWT_SECRET: str = "change-me-in-production-use-strong-secret-key"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "auth-service"

    # Cloudflare Tunnel URL (for OAuth redirect when using tunnel)
    TUNNEL_URL: str = ""  # e.g., "https://your-subdomain.your-domain.com"

    # Gemini OAuth - Correct endpoints per Gemini docs
    GEMINI_CLIENT_ID: str = "your-gemini-client-id"
    GEMINI_CLIENT_SECRET: str = "your-gemini-client-secret"
    GEMINI_REDIRECT_URI: str = "http://localhost:8002/v1/integrations/gemini/callback"
    GEMINI_SCOPES: str = "balances:read,history:read,orders:read,banks:read"
    # OAuth Authorization endpoint
    GEMINI_AUTH_URL: str = "https://exchange.gemini.com/auth"
    # OAuth Token exchange endpoint
    GEMINI_TOKEN_URL: str = "https://exchange.gemini.com/auth/token"
    # REST API base URL
    GEMINI_API_URL: str = "https://api.gemini.com/v1"

    @property
    def gemini_redirect_uri_effective(self) -> str:
        """Get the effective redirect URI (tunnel URL if set, otherwise default)."""
        if self.TUNNEL_URL:
            return f"{self.TUNNEL_URL}/v1/integrations/gemini/callback"
        return self.GEMINI_REDIRECT_URI

    @property
    def database_url_effective(self) -> str:
        """Get the effective database URL, preferring DATABASE_URL_INTEGRATION if set."""
        if self.DATABASE_URL_INTEGRATION:
            return self.DATABASE_URL_INTEGRATION
        return self.DATABASE_URL

    # Token encryption
    TOKEN_ENCRYPTION_KEY: str = "base64-encoded-32-byte-key-change-me=="

    # OAuth state
    STATE_TTL_MIN: int = 10

    # Portfolio service
    PORTFOLIO_SERVICE_URL: str = "http://localhost:8003"

    # Internal service key for service-to-service communication
    INTERNAL_SERVICE_KEY: str = "internal-service-key-change-in-production"

    # Frontend URL (for OAuth callback redirect)
    FRONTEND_URL: str = "http://localhost:5500"

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

    @property
    def cors_origins_list(self) -> list:
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",")]
        # Add tunnel URL to CORS if configured
        if self.TUNNEL_URL:
            origins.append(self.TUNNEL_URL)
        return origins

    @property
    def gemini_scopes_list(self) -> list:
        return [s.strip() for s in self.GEMINI_SCOPES.split(",")]

    class Config:
        env_file = find_env_file()
        env_file_encoding = "utf-8"
        extra = "ignore"  # Ignore extra fields from shared .env


@lru_cache()
def get_settings() -> Settings:
    return Settings()
