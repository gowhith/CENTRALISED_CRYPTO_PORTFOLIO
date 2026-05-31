"""
Auth API endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import get_db, get_user_service, get_current_user, jwt_handler
from app.models.user import User
from app.schemas.auth import (
    RegisterRequest,
    LoginRequest,
    RefreshRequest,
    AuthResponse,
    UserResponse,
    MessageResponse
)
from app.services.user_service import UserService

import sys
import os
# Add parent directory for local development (Docker has PYTHONPATH set)
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))
if _root not in sys.path:
    sys.path.insert(0, _root)
from shared.common.exceptions import ConflictError, AuthenticationError

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: RegisterRequest,
    user_service: UserService = Depends(get_user_service)
):
    """
    Register a new user.

    - **email**: Valid email address (will be normalized to lowercase)
    - **password**: Strong password (min 8 chars, uppercase, lowercase, digit, special char)
    """
    try:
        # Create user
        user = await user_service.create_user(request.email, request.password)

        # Generate tokens
        access_token, access_expires = jwt_handler.create_access_token(
            user_id=str(user.id),
            email=user.email
        )
        refresh_token, refresh_expires = jwt_handler.create_refresh_token(
            user_id=str(user.id)
        )

        # Store refresh token
        await user_service.store_refresh_token(
            user_id=user.id,
            token=refresh_token,
            expires_at=refresh_expires
        )

        return AuthResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=settings.JWT_ACCESS_TTL_MIN * 60
        )

    except ConflictError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )


@router.post("/login", response_model=AuthResponse)
async def login(
    request: LoginRequest,
    user_service: UserService = Depends(get_user_service)
):
    """
    Authenticate user and return tokens.

    - **email**: User email address
    - **password**: User password
    """
    try:
        # Authenticate user
        user = await user_service.authenticate_user(request.email, request.password)

        # Generate tokens
        access_token, access_expires = jwt_handler.create_access_token(
            user_id=str(user.id),
            email=user.email
        )
        refresh_token, refresh_expires = jwt_handler.create_refresh_token(
            user_id=str(user.id)
        )

        # Store refresh token
        await user_service.store_refresh_token(
            user_id=user.id,
            token=refresh_token,
            expires_at=refresh_expires
        )

        return AuthResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=settings.JWT_ACCESS_TTL_MIN * 60
        )

    except AuthenticationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )


@router.post("/refresh", response_model=AuthResponse)
async def refresh_token(
    request: RefreshRequest,
    user_service: UserService = Depends(get_user_service)
):
    """
    Refresh access token using refresh token.

    - **refresh_token**: Valid refresh token
    """
    try:
        # Verify refresh token
        refresh_token_obj = await user_service.verify_refresh_token(request.refresh_token)

        # Get user
        user = await user_service.get_user_by_id(refresh_token_obj.user_id)
        if not user or not user.is_active:
            raise AuthenticationError("User not found or inactive")

        # Revoke old refresh token
        await user_service.revoke_refresh_token(request.refresh_token)

        # Generate new tokens
        access_token, access_expires = jwt_handler.create_access_token(
            user_id=str(user.id),
            email=user.email
        )
        new_refresh_token, refresh_expires = jwt_handler.create_refresh_token(
            user_id=str(user.id)
        )

        # Store new refresh token
        await user_service.store_refresh_token(
            user_id=user.id,
            token=new_refresh_token,
            expires_at=refresh_expires
        )

        return AuthResponse(
            access_token=access_token,
            refresh_token=new_refresh_token,
            token_type="bearer",
            expires_in=settings.JWT_ACCESS_TTL_MIN * 60
        )

    except AuthenticationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: RefreshRequest,
    user_service: UserService = Depends(get_user_service)
):
    """
    Logout user by revoking refresh token.

    - **refresh_token**: Refresh token to revoke
    """
    await user_service.revoke_refresh_token(request.refresh_token)
    return MessageResponse(message="Successfully logged out")


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """
    Get current authenticated user profile.

    Requires valid access token in Authorization header.
    """
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        is_active=current_user.is_active,
        created_at=current_user.created_at
    )
