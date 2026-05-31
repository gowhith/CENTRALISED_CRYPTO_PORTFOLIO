"""
API v1 Router for Portfolio Service.
"""
from fastapi import APIRouter

from app.api.v1.portfolio import router as portfolio_router
from app.api.v1.internal import router as internal_router

api_router = APIRouter(prefix="/v1")
api_router.include_router(portfolio_router)
api_router.include_router(internal_router)
