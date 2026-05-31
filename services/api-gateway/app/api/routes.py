"""
API Gateway routes - proxy to internal services.
"""
from fastapi import APIRouter, Request, Depends
from fastapi.responses import Response

from app.core.config import get_settings
from app.core.proxy import proxy

settings = get_settings()
router = APIRouter()


# Auth service routes (public - no JWT required for login/register)
@router.api_route(
    "/v1/auth/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    tags=["Auth"]
)
async def proxy_auth(request: Request, path: str):
    """Proxy requests to auth service."""
    return await proxy.forward_request(
        request=request,
        target_url=settings.AUTH_SERVICE_URL,
        path=f"/v1/auth/{path}",
        additional_headers={"X-Request-ID": getattr(request.state, "request_id", "unknown")}
    )


# Integration service routes (protected - JWT required)
@router.api_route(
    "/v1/integrations/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    tags=["Integrations"]
)
async def proxy_integrations(request: Request, path: str):
    """Proxy requests to integration service."""
    return await proxy.forward_request(
        request=request,
        target_url=settings.INTEGRATION_SERVICE_URL,
        path=f"/v1/integrations/{path}",
        additional_headers={"X-Request-ID": getattr(request.state, "request_id", "unknown")}
    )


# Portfolio service routes (protected - JWT required)
@router.api_route(
    "/v1/portfolio/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    tags=["Portfolio"]
)
async def proxy_portfolio(request: Request, path: str):
    """Proxy requests to portfolio service."""
    return await proxy.forward_request(
        request=request,
        target_url=settings.PORTFOLIO_SERVICE_URL,
        path=f"/v1/portfolio/{path}",
        additional_headers={"X-Request-ID": getattr(request.state, "request_id", "unknown")}
    )


# Gemini API service routes (protected - JWT required)
@router.api_route(
    "/v1/gemini/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    tags=["Gemini"]
)
async def proxy_gemini(request: Request, path: str):
    """Proxy requests to Gemini API service."""
    return await proxy.forward_request(
        request=request,
        target_url=settings.GEMINI_API_SERVICE_URL,
        path=f"/v1/gemini/{path}",
        additional_headers={"X-Request-ID": getattr(request.state, "request_id", "unknown")}
    )


# Coinbase API service routes (protected - JWT required)
@router.api_route(
    "/v1/coinbase/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    tags=["Coinbase"]
)
async def proxy_coinbase(request: Request, path: str):
    """Proxy requests to Coinbase API service."""
    return await proxy.forward_request(
        request=request,
        target_url=settings.COINBASE_API_SERVICE_URL,
        path=f"/v1/coinbase/{path}",
        additional_headers={"X-Request-ID": getattr(request.state, "request_id", "unknown")}
    )


# MetaMask service routes (protected - JWT required)
@router.api_route(
    "/v1/metamask/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    tags=["MetaMask"]
)
async def proxy_metamask(request: Request, path: str):
    """Proxy requests to MetaMask service."""
    return await proxy.forward_request(
        request=request,
        target_url=settings.METAMASK_SERVICE_URL,
        path=f"/v1/metamask/{path}",
        additional_headers={"X-Request-ID": getattr(request.state, "request_id", "unknown")}
    )


# Chatbot service routes (protected - JWT required)
@router.api_route(
    "/v1/chatbot/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    tags=["Chatbot"]
)
async def proxy_chatbot(request: Request, path: str):
    """Proxy requests to chatbot service."""
    return await proxy.forward_request(
        request=request,
        target_url=settings.CHATBOT_SERVICE_URL,
        path=f"/v1/chatbot/{path}",
        additional_headers={"X-Request-ID": getattr(request.state, "request_id", "unknown")}
    )
