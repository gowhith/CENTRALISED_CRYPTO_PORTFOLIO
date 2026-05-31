"""
API v1 Router for Gemini API Service.
"""
from fastapi import APIRouter

from app.api.v1.gemini import router as gemini_router

api_router = APIRouter(prefix="/v1")
api_router.include_router(gemini_router)
