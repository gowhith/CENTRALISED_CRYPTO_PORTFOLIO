"""
MetaMask Service Configuration.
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
    """MetaMask service settings."""

    # Environment
    ENV: str = "local"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Service
    SERVICE_NAME: str = "metamask-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8006

    # Database (shares integration_db with Gemini/Coinbase services)
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/integration_db"
    DATABASE_URL_METAMASK: str = ""

    @property
    def database_url_effective(self) -> str:
        """Get the effective database URL (prefer service-specific)."""
        if self.DATABASE_URL_METAMASK:
            return self.DATABASE_URL_METAMASK
        return self.DATABASE_URL

    # JWT (for validating tokens from auth-service)
    JWT_SECRET: str = "change-me-in-production-use-strong-secret-key"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "auth-service"

    # Token encryption (keeps pattern consistent with other services)
    TOKEN_ENCRYPTION_KEY: str = "base64-encoded-32-byte-key-change-me=="

    # Web3 / Blockchain
    INFURA_API_KEY: str = ""
    ETHERSCAN_API_KEY: str = ""

    # Portfolio service (for syncing data)
    PORTFOLIO_SERVICE_URL: str = "http://localhost:8003"

    # Internal service key for service-to-service communication
    INTERNAL_SERVICE_KEY: str = "internal-service-key-change-in-production"

    # Cloudflare Tunnel URL
    TUNNEL_URL: str = ""

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173,http://localhost:5500,http://127.0.0.1:5500,null"

    @property
    def cors_origins_list(self) -> list:
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",")]
        if self.TUNNEL_URL:
            origins.append(self.TUNNEL_URL)
        return origins

    class Config:
        env_file = find_env_file()
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
