"""
API v1 Router for Integration Service.
"""
from fastapi import APIRouter

from app.api.v1.integrations import router as integrations_router

api_router = APIRouter(prefix="/v1")
api_router.include_router(integrations_router)
