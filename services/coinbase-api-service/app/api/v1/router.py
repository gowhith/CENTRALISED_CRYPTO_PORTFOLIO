"""
API v1 Router for Coinbase API Service.
"""
from fastapi import APIRouter

from app.api.v1.coinbase import router as coinbase_router

api_router = APIRouter(prefix="/v1")
api_router.include_router(coinbase_router)
