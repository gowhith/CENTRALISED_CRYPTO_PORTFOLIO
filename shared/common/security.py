"""
Security utilities for encryption and hashing.
"""
import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from passlib.context import CryptContext
import jwt

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    return pwd_context.verify(plain_password, hashed_password)


def hash_token(token: str) -> str:
    """Hash a token using SHA-256."""
    return hashlib.sha256(token.encode()).hexdigest()


def generate_token() -> str:
    """Generate a secure random token."""
    return secrets.token_urlsafe(32)


def generate_state() -> str:
    """Generate a secure state parameter for OAuth."""
    return secrets.token_urlsafe(24)


class TokenEncryption:
    """AES-GCM encryption for OAuth tokens."""

    def __init__(self, key_base64: str):
        """Initialize with a base64-encoded 32-byte key."""
        self.key = base64.b64decode(key_base64)
        if len(self.key) != 32:
            raise ValueError("Encryption key must be 32 bytes")
        self.aesgcm = AESGCM(self.key)

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a string and return base64-encoded ciphertext."""
        nonce = secrets.token_bytes(12)  # 96-bit nonce for AES-GCM
        ciphertext = self.aesgcm.encrypt(nonce, plaintext.encode(), None)
        # Combine nonce + ciphertext and encode as base64
        return base64.b64encode(nonce + ciphertext).decode()

    def decrypt(self, encrypted: str) -> str:
        """Decrypt a base64-encoded ciphertext."""
        data = base64.b64decode(encrypted)
        nonce = data[:12]
        ciphertext = data[12:]
        plaintext = self.aesgcm.decrypt(nonce, ciphertext, None)
        return plaintext.decode()


class JWTHandler:
    """JWT token creation and verification."""

    def __init__(
        self,
        secret: str,
        algorithm: str = "HS256",
        access_ttl_minutes: int = 15,
        refresh_ttl_days: int = 30,
        issuer: str = "auth-service"
    ):
        self.secret = secret
        self.algorithm = algorithm
        self.access_ttl_minutes = access_ttl_minutes
        self.refresh_ttl_days = refresh_ttl_days
        self.issuer = issuer

    def create_access_token(
        self,
        user_id: str,
        email: str,
        roles: Optional[list] = None
    ) -> Tuple[str, datetime]:
        """Create an access token."""
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=self.access_ttl_minutes)
        payload = {
            "sub": user_id,
            "email": email,
            "roles": roles or [],
            "iat": datetime.now(timezone.utc),
            "exp": expires_at,
            "iss": self.issuer,
            "type": "access"
        }
        token = jwt.encode(payload, self.secret, algorithm=self.algorithm)
        return token, expires_at

    def create_refresh_token(self, user_id: str) -> Tuple[str, datetime]:
        """Create a refresh token."""
        expires_at = datetime.now(timezone.utc) + timedelta(days=self.refresh_ttl_days)
        payload = {
            "sub": user_id,
            "iat": datetime.now(timezone.utc),
            "exp": expires_at,
            "iss": self.issuer,
            "type": "refresh",
            "jti": secrets.token_urlsafe(16)  # Unique token ID
        }
        token = jwt.encode(payload, self.secret, algorithm=self.algorithm)
        return token, expires_at

    def verify_token(self, token: str, token_type: str = "access") -> dict:
        """Verify and decode a token."""
        try:
            payload = jwt.decode(
                token,
                self.secret,
                algorithms=[self.algorithm],
                issuer=self.issuer
            )
            if payload.get("type") != token_type:
                raise jwt.InvalidTokenError(f"Invalid token type: expected {token_type}")
            return payload
        except jwt.ExpiredSignatureError:
            raise jwt.ExpiredSignatureError("Token has expired")
        except jwt.InvalidTokenError as e:
            raise jwt.InvalidTokenError(f"Invalid token: {str(e)}")


def generate_encryption_key() -> str:
    """Generate a new 32-byte encryption key (base64 encoded)."""
    return base64.b64encode(secrets.token_bytes(32)).decode()
