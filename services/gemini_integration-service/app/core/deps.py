"""
Dependency injection for Integration Service.
"""
from typing import AsyncGenerator
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
import jwt

from app.core.config import get_settings
from app.db.session import get_db_session

import sys
import os
# Add parent directory for local development (Docker has PYTHONPATH set)
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
if _root not in sys.path:
    sys.path.insert(0, _root)
from shared.common.security import JWTHandler, TokenEncryption

settings = get_settings()
security = HTTPBearer()

jwt_handler = JWTHandler(
    secret=settings.JWT_SECRET,
    algorithm=settings.JWT_ALGORITHM,
    issuer=settings.JWT_ISSUER
)

# Token encryption for OAuth tokens
try:
    token_encryption = TokenEncryption(settings.TOKEN_ENCRYPTION_KEY)
except ValueError:
    # Generate a proper key if the default is invalid
    import base64
    import secrets
    default_key = base64.b64encode(secrets.token_bytes(32)).decode()
    token_encryption = TokenEncryption(default_key)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Get database session."""
    async for session in get_db_session():
        yield session


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> str:
    """Get current user ID from JWT."""
    try:
        payload = jwt_handler.verify_token(credentials.credentials, token_type="access")
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload"
            )
        return user_id

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired"
        )
    except jwt.InvalidTokenError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )
