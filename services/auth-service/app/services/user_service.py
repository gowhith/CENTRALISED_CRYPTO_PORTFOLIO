"""
User service for Auth Service.
"""
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.refresh_token import RefreshToken

import sys
import os
# Add parent directory for local development (Docker has PYTHONPATH set)
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
if _root not in sys.path:
    sys.path.insert(0, _root)
from shared.common.security import hash_password, verify_password, hash_token
from shared.common.exceptions import ConflictError, NotFoundError, AuthenticationError


class UserService:
    """Service for user operations."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_user(self, email: str, password: str) -> User:
        """Create a new user."""
        # Check if user exists
        existing = await self.get_user_by_email(email)
        if existing:
            raise ConflictError("User with this email already exists")

        # Create user
        user = User(
            email=email.lower().strip(),
            password_hash=hash_password(password)
        )
        self.db.add(user)
        await self.db.flush()
        await self.db.refresh(user)
        return user

    async def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email."""
        result = await self.db.execute(
            select(User).where(User.email == email.lower().strip())
        )
        return result.scalar_one_or_none()

    async def get_user_by_id(self, user_id: str | UUID) -> Optional[User]:
        """Get user by ID."""
        if isinstance(user_id, str):
            user_id = UUID(user_id)
        result = await self.db.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()

    async def authenticate_user(self, email: str, password: str) -> User:
        """Authenticate user by email and password."""
        user = await self.get_user_by_email(email)
        if not user:
            raise AuthenticationError("Invalid email or password")

        if not verify_password(password, user.password_hash):
            raise AuthenticationError("Invalid email or password")

        if not user.is_active:
            raise AuthenticationError("User account is deactivated")

        return user

    async def store_refresh_token(
        self,
        user_id: UUID,
        token: str,
        expires_at: datetime
    ) -> RefreshToken:
        """Store a refresh token hash."""
        refresh_token = RefreshToken(
            user_id=user_id,
            token_hash=hash_token(token),
            expires_at=expires_at
        )
        self.db.add(refresh_token)
        await self.db.flush()
        return refresh_token

    async def verify_refresh_token(self, token: str) -> RefreshToken:
        """Verify and get refresh token."""
        token_hash = hash_token(token)
        result = await self.db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )
        refresh_token = result.scalar_one_or_none()

        if not refresh_token:
            raise AuthenticationError("Invalid refresh token")

        if not refresh_token.is_valid:
            raise AuthenticationError("Refresh token is expired or revoked")

        return refresh_token

    async def revoke_refresh_token(self, token: str) -> None:
        """Revoke a refresh token."""
        token_hash = hash_token(token)
        result = await self.db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )
        refresh_token = result.scalar_one_or_none()

        if refresh_token:
            refresh_token.revoked_at = datetime.now(timezone.utc)
            await self.db.flush()

    async def revoke_all_user_tokens(self, user_id: UUID) -> int:
        """Revoke all refresh tokens for a user."""
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None)
            )
        )
        tokens = result.scalars().all()
        count = 0
        for token in tokens:
            token.revoked_at = datetime.now(timezone.utc)
            count += 1
        await self.db.flush()
        return count
