"""
API v1 Router for MetaMask Service.
"""
from fastapi import APIRouter

from app.api.v1.metamask import router as metamask_router

api_router = APIRouter(prefix="/v1")
api_router.include_router(metamask_router)
