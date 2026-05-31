"""
API Gateway Main Application.
"""
import structlog
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from app.core.config import get_settings
from app.api.routes import router

import sys
import os
# Add parent directory for local development (Docker has PYTHONPATH set)
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _root not in sys.path:
    sys.path.insert(0, _root)
from shared.common.middleware import RequestIDMiddleware, LoggingMiddleware, RateLimitMiddleware
from shared.common.exceptions import AltrionException

settings = get_settings()

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    logger.info("Starting API Gateway", service=settings.SERVICE_NAME)
    yield
    # Shutdown
    logger.info("Shutting down API Gateway")


app = FastAPI(
    title="Altrion API Gateway",
    description="API Gateway for Altrion portfolio tracker - routes requests to internal microservices",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# Middleware (order matters - first added is outermost)
app.add_middleware(RequestIDMiddleware)
app.add_middleware(LoggingMiddleware)
app.add_middleware(
    RateLimitMiddleware,
    requests_per_minute=settings.RATE_LIMIT_PER_MIN
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"]
)


# Exception handlers
@app.exception_handler(AltrionException)
async def altrion_exception_handler(request: Request, exc: AltrionException):
    """Handle custom Altrion exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.message,
            "error": exc.__class__.__name__,
            **exc.detail
        }
    )


# Root redirect to docs
@app.get("/", include_in_schema=False)
async def root():
    """Redirect root to API documentation."""
    return RedirectResponse(url="/docs")


# Health check
@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": settings.SERVICE_NAME,
        "version": "1.0.0"
    }


# Service health aggregation
@app.get("/health/services", tags=["Health"])
async def services_health():
    """Check health of all internal services."""
    import httpx

    services = {
        "auth": settings.AUTH_SERVICE_URL,
        "integration": settings.INTEGRATION_SERVICE_URL,
        "portfolio": settings.PORTFOLIO_SERVICE_URL,
        "gemini-api": settings.GEMINI_API_SERVICE_URL,
        "coinbase-api": settings.COINBASE_API_SERVICE_URL
    }

    results = {}

    async with httpx.AsyncClient(timeout=5.0) as client:
        for name, url in services.items():
            try:
                response = await client.get(f"{url}/health")
                results[name] = {
                    "status": "healthy" if response.status_code == 200 else "unhealthy",
                    "response_time_ms": response.elapsed.total_seconds() * 1000
                }
            except Exception as e:
                results[name] = {
                    "status": "unreachable",
                    "error": str(e)
                }

    overall_status = "healthy" if all(
        r["status"] == "healthy" for r in results.values()
    ) else "degraded"

    return {
        "status": overall_status,
        "services": results
    }


# Include routes
app.include_router(router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.SERVICE_HOST,
        port=settings.SERVICE_PORT,
        reload=settings.ENV == "local"
    )
