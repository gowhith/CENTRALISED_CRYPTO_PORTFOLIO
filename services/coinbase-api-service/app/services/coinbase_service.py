"""
Coinbase Exchange API service.
Uses API Key + Secret authentication (Cloud API / CDP API keys).
Supports both legacy API keys and new Cloud API (CDP) keys with JWT auth.
"""
import hashlib
import hmac
import base64
import json
import time
import secrets
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from uuid import UUID
import httpx

# JWT for CDP API key authentication
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.backends import default_backend
import jwt

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import token_encryption
from app.models.api_key import APIKey

settings = get_settings()


class ValidationError(Exception):
    """Validation error."""
    pass


class NotFoundError(Exception):
    """Not found error."""
    pass


class ExternalServiceError(Exception):
    """External service error."""
    pass


class CoinbaseService:
    """Service for Coinbase API operations."""

    # Coinbase API URLs
    COINBASE_API_URL = "https://api.coinbase.com"
    COINBASE_EXCHANGE_URL = "https://api.exchange.coinbase.com"
    # CDP API URL
    CDP_API_URL = "https://api.coinbase.com"

    def __init__(self, db: AsyncSession):
        self.db = db

    def _get_default_credentials(self) -> tuple:
        """Get default API credentials from config (for testing)."""
        if settings.has_default_credentials:
            return settings.COINBASE_API_KEY, settings.COINBASE_API_SECRET
        return None, None

    def _is_cdp_key(self, api_key: str) -> bool:
        """Check if this is a CDP (Coinbase Developer Platform) API key."""
        # CDP keys have format: organizations/{org_id}/apiKeys/{key_id}
        return api_key.startswith("organizations/")

    def _create_cdp_jwt(self, api_key: str, api_secret: str, method: str, path: str) -> str:
        """
        Create a JWT token for CDP API authentication.
        CDP uses ES256 (ECDSA with P-256 and SHA-256) for signing.
        """
        # Parse the private key
        private_key_pem = api_secret.replace("\\n", "\n")
        private_key = serialization.load_pem_private_key(
            private_key_pem.encode(),
            password=None,
            backend=default_backend()
        )

        # Build the URI for the request
        uri = f"{method} api.coinbase.com{path}"

        # Create JWT payload
        now = int(time.time())
        payload = {
            "sub": api_key,
            "iss": "cdp",
            "nbf": now,
            "exp": now + 120,  # 2 minute expiry
            "uri": uri,
        }

        # Create JWT header with nonce
        headers = {
            "kid": api_key,
            "nonce": secrets.token_hex(16),
            "typ": "JWT",
        }

        # Sign the JWT with ES256
        token = jwt.encode(payload, private_key, algorithm="ES256", headers=headers)
        return token

    def _create_signature(self, api_secret: str, timestamp: str, method: str, path: str, body: str = "") -> str:
        """
        Create Coinbase API signature for authenticated requests.
        Works with both Coinbase and Coinbase Exchange APIs (legacy HMAC auth).
        """
        message = f"{timestamp}{method}{path}{body}"

        # Try to decode secret as base64 (Exchange API format)
        try:
            secret_decoded = base64.b64decode(api_secret)
            signature = hmac.new(
                secret_decoded,
                message.encode(),
                hashlib.sha256
            ).digest()
            return base64.b64encode(signature).decode()
        except Exception:
            # Fallback to raw secret (Cloud API format)
            signature = hmac.new(
                api_secret.encode(),
                message.encode(),
                hashlib.sha256
            ).hexdigest()
            return signature

    async def connect_api_key(
        self,
        user_id: str,
        api_key: str,
        api_secret: str,
        label: Optional[str] = None
    ) -> APIKey:
        """
        Connect a Coinbase account using API key.
        Validates the key by making a test API call.
        """
        # First validate the API key by making a test call
        is_valid, error_msg = await self._validate_api_key(api_key, api_secret)
        if not is_valid:
            raise ValidationError(f"Invalid API credentials: {error_msg}")

        # Check if user already has a Coinbase API key
        result = await self.db.execute(
            select(APIKey).where(
                and_(
                    APIKey.user_id == UUID(user_id),
                    APIKey.provider == "coinbase"
                )
            )
        )
        existing_key = result.scalar_one_or_none()

        if existing_key:
            # Update existing key
            existing_key.api_key_enc = token_encryption.encrypt(api_key)
            existing_key.api_secret_enc = token_encryption.encrypt(api_secret)
            existing_key.status = "active"
            existing_key.label = label or "Coinbase API Key"
            existing_key.permissions = "read-only"
            existing_key.updated_at = datetime.now(timezone.utc)
            await self.db.flush()
            return existing_key

        # Create new API key record
        api_key_record = APIKey(
            user_id=UUID(user_id),
            provider="coinbase",
            api_key_enc=token_encryption.encrypt(api_key),
            api_secret_enc=token_encryption.encrypt(api_secret),
            status="active",
            label=label or "Coinbase API Key",
            permissions="read-only"
        )
        self.db.add(api_key_record)
        await self.db.flush()

        return api_key_record

    async def _validate_api_key(self, api_key: str, api_secret: str) -> tuple:
        """Validate API key by making a test request to Coinbase."""
        try:
            # Try Coinbase Exchange API first (Pro)
            timestamp = str(int(time.time()))
            path = "/accounts"
            signature = self._create_signature(api_secret, timestamp, "GET", path)

            headers = {
                "CB-ACCESS-KEY": api_key,
                "CB-ACCESS-SIGN": signature,
                "CB-ACCESS-TIMESTAMP": timestamp,
                "Content-Type": "application/json"
            }

            async with httpx.AsyncClient(timeout=30.0) as client:
                # Try Exchange API
                response = await client.get(
                    f"{self.COINBASE_EXCHANGE_URL}{path}",
                    headers=headers
                )

                if response.status_code == 200:
                    return True, None
                
                # Try Coinbase API (retail) with different endpoint
                path = "/v2/accounts"
                timestamp = str(int(time.time()))
                signature = self._create_signature(api_secret, timestamp, "GET", path)
                
                headers = {
                    "CB-ACCESS-KEY": api_key,
                    "CB-ACCESS-SIGN": signature,
                    "CB-ACCESS-TIMESTAMP": timestamp,
                    "CB-VERSION": "2024-01-01",
                    "Content-Type": "application/json"
                }
                
                response = await client.get(
                    f"{self.COINBASE_API_URL}{path}",
                    headers=headers
                )

                if response.status_code == 200:
                    return True, None
                elif response.status_code == 401:
                    return False, "Invalid API key or secret"
                elif response.status_code == 403:
                    return False, "API key lacks required permissions"
                else:
                    error_data = response.json() if response.text else {}
                    return False, error_data.get("message", f"API error: {response.status_code}")

        except httpx.RequestError as e:
            return False, f"Connection error: {str(e)}"
        except Exception as e:
            return False, f"Validation error: {str(e)}"

    async def get_api_keys(self, user_id: str) -> List[APIKey]:
        """Get all API keys for a user."""
        result = await self.db.execute(
            select(APIKey).where(APIKey.user_id == UUID(user_id))
        )
        return list(result.scalars().all())

    async def get_api_key(self, key_id: str, user_id: str) -> APIKey:
        """Get a specific API key."""
        result = await self.db.execute(
            select(APIKey).where(
                and_(
                    APIKey.id == UUID(key_id),
                    APIKey.user_id == UUID(user_id)
                )
            )
        )
        api_key = result.scalar_one_or_none()

        if not api_key:
            raise NotFoundError("API key not found")

        return api_key

    async def get_coinbase_key(self, user_id: str) -> Optional[APIKey]:
        """Get active Coinbase API key for a user."""
        result = await self.db.execute(
            select(APIKey).where(
                and_(
                    APIKey.user_id == UUID(user_id),
                    APIKey.provider == "coinbase",
                    APIKey.status == "active"
                )
            )
        )
        return result.scalar_one_or_none()

    async def disconnect_api_key(self, key_id: str, user_id: str) -> None:
        """Disconnect/disable an API key."""
        api_key = await self.get_api_key(key_id, user_id)
        api_key.status = "disabled"
        await self.db.flush()

    def _get_decrypted_credentials(self, api_key: APIKey) -> tuple:
        """Get decrypted API key and secret."""
        return (
            token_encryption.decrypt(api_key.api_key_enc),
            token_encryption.decrypt(api_key.api_secret_enc)
        )

    async def _make_cdp_request(
        self,
        api_key_str: str,
        api_secret: str,
        method: str,
        path: str,
        body: Optional[dict] = None
    ) -> Any:
        """Make an authenticated request using CDP JWT authentication."""
        body_str = json.dumps(body) if body else ""

        # Create JWT token for CDP auth
        jwt_token = self._create_cdp_jwt(api_key_str, api_secret, method.upper(), path)

        headers = {
            "Authorization": f"Bearer {jwt_token}",
            "Content-Type": "application/json"
        }

        url = f"{self.CDP_API_URL}{path}"

        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                if method.upper() == "GET":
                    response = await client.get(url, headers=headers)
                elif method.upper() == "POST":
                    response = await client.post(url, headers=headers, content=body_str)
                else:
                    response = await client.request(method.upper(), url, headers=headers, content=body_str)

                if response.status_code == 200:
                    return response.json()
                else:
                    error_msg = response.text
                    try:
                        error_data = response.json()
                        error_msg = error_data.get("message", error_msg)
                    except:
                        pass
                    raise ExternalServiceError(f"CDP API error ({response.status_code}): {error_msg}")

            except httpx.RequestError as e:
                raise ExternalServiceError(f"Failed to connect to Coinbase CDP: {str(e)}")

    async def _make_authenticated_request(
        self,
        api_key: APIKey,
        method: str,
        path: str,
        body: Optional[dict] = None,
        use_exchange_api: bool = True
    ) -> Any:
        """Make an authenticated request to Coinbase API."""
        key, secret = self._get_decrypted_credentials(api_key)

        # Check if this is a CDP key
        if self._is_cdp_key(key):
            result = await self._make_cdp_request(key, secret, method, path, body)
            api_key.last_used_at = datetime.now(timezone.utc)
            return result

        # Legacy HMAC authentication
        timestamp = str(int(time.time()))
        body_str = json.dumps(body) if body else ""
        signature = self._create_signature(secret, timestamp, method.upper(), path, body_str)

        headers = {
            "CB-ACCESS-KEY": key,
            "CB-ACCESS-SIGN": signature,
            "CB-ACCESS-TIMESTAMP": timestamp,
            "Content-Type": "application/json"
        }

        if not use_exchange_api:
            headers["CB-VERSION"] = "2024-01-01"

        base_url = self.COINBASE_EXCHANGE_URL if use_exchange_api else self.COINBASE_API_URL

        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                if method.upper() == "GET":
                    response = await client.get(f"{base_url}{path}", headers=headers)
                elif method.upper() == "POST":
                    response = await client.post(f"{base_url}{path}", headers=headers, content=body_str)
                else:
                    response = await client.request(method.upper(), f"{base_url}{path}", headers=headers, content=body_str)

                if response.status_code == 200:
                    api_key.last_used_at = datetime.now(timezone.utc)
                    return response.json()
                else:
                    error_msg = response.text
                    try:
                        error_data = response.json()
                        error_msg = error_data.get("message", error_msg)
                    except:
                        pass

                    if response.status_code in (401, 403):
                        api_key.status = "error"
                        raise ExternalServiceError(f"API key invalid or expired: {error_msg}")

                    raise ExternalServiceError(f"Coinbase API error ({response.status_code}): {error_msg}")

            except httpx.RequestError as e:
                raise ExternalServiceError(f"Failed to connect to Coinbase: {str(e)}")

    async def _get_credentials_for_user(self, user_id: str) -> tuple:
        """Get API credentials for user."""
        api_key_record = await self.get_coinbase_key(user_id)

        if api_key_record:
            return self._get_decrypted_credentials(api_key_record), api_key_record

        # Fall back to default credentials
        default_key, default_secret = self._get_default_credentials()
        if default_key and default_secret:
            return (default_key, default_secret), None

        raise NotFoundError("No Coinbase API key found. Please connect your account first.")

    async def get_accounts(self, user_id: str) -> List[Dict[str, Any]]:
        """Get account balances from Coinbase."""
        api_key = await self.get_coinbase_key(user_id)

        # If no user API key, try default credentials from env
        if not api_key:
            default_key, default_secret = self._get_default_credentials()
            if default_key and default_secret:
                return await self._get_accounts_with_credentials(default_key, default_secret)
            raise NotFoundError("No Coinbase API key found")

        key, secret = self._get_decrypted_credentials(api_key)
        accounts = await self._get_accounts_with_credentials(key, secret)
        api_key.last_used_at = datetime.now(timezone.utc)
        return accounts

    async def _get_accounts_with_credentials(self, api_key: str, api_secret: str) -> List[Dict[str, Any]]:
        """Get account balances using provided credentials."""
        # Check if CDP key
        if self._is_cdp_key(api_key):
            return await self._get_cdp_accounts(api_key, api_secret)

        # Try Exchange API first (legacy HMAC)
        try:
            timestamp = str(int(time.time()))
            path = "/accounts"
            signature = self._create_signature(api_secret, timestamp, "GET", path)

            headers = {
                "CB-ACCESS-KEY": api_key,
                "CB-ACCESS-SIGN": signature,
                "CB-ACCESS-TIMESTAMP": timestamp,
                "Content-Type": "application/json"
            }

            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(f"{self.COINBASE_EXCHANGE_URL}{path}", headers=headers)

                if response.status_code == 200:
                    accounts = response.json()
                    return [
                        {
                            "id": a.get("id"),
                            "currency": a.get("currency"),
                            "balance": a.get("balance"),
                            "available": a.get("available"),
                            "hold": a.get("hold"),
                            "profile_id": a.get("profile_id"),
                            "trading_enabled": a.get("trading_enabled")
                        }
                        for a in accounts
                        if float(a.get("balance", 0)) > 0
                    ]
        except Exception:
            pass

        # Fallback to retail API
        timestamp = str(int(time.time()))
        path = "/v2/accounts"
        signature = self._create_signature(api_secret, timestamp, "GET", path)

        headers = {
            "CB-ACCESS-KEY": api_key,
            "CB-ACCESS-SIGN": signature,
            "CB-ACCESS-TIMESTAMP": timestamp,
            "CB-VERSION": "2024-01-01",
            "Content-Type": "application/json"
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(f"{self.COINBASE_API_URL}{path}", headers=headers)

            if response.status_code == 200:
                result = response.json()
                accounts = result.get("data", [])
                return [
                    {
                        "id": a.get("id"),
                        "name": a.get("name"),
                        "currency": a.get("currency", {}).get("code") if isinstance(a.get("currency"), dict) else a.get("currency"),
                        "balance": a.get("balance", {}).get("amount") if isinstance(a.get("balance"), dict) else a.get("balance"),
                        "native_balance": a.get("native_balance", {}).get("amount") if isinstance(a.get("native_balance"), dict) else None,
                        "type": a.get("type")
                    }
                    for a in accounts
                    if float(a.get("balance", {}).get("amount", 0) if isinstance(a.get("balance"), dict) else a.get("balance", 0)) > 0
                ]

        return []

    async def _fetch_exchange_rates(self) -> Dict[str, float]:
        """Fetch current exchange rates from Coinbase public API."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get("https://api.coinbase.com/v2/exchange-rates?currency=USD")
                if response.status_code == 200:
                    data = response.json()
                    rates = data.get("data", {}).get("rates", {})
                    # Convert to USD per coin (rates are coin per USD)
                    return {symbol: 1 / float(rate) for symbol, rate in rates.items() if float(rate) > 0}
        except Exception:
            pass
        return {}

    async def _get_cdp_accounts(self, api_key: str, api_secret: str) -> List[Dict[str, Any]]:
        """Get accounts using CDP API with JWT authentication."""
        path = "/v2/accounts"

        try:
            result = await self._make_cdp_request(api_key, api_secret, "GET", path)
            accounts = result.get("data", [])

            # Fetch exchange rates to calculate USD values
            exchange_rates = await self._fetch_exchange_rates()

            processed_accounts = []
            for a in accounts:
                balance_amount = a.get("balance", {}).get("amount") if isinstance(a.get("balance"), dict) else a.get("balance")
                if not balance_amount or float(balance_amount) <= 0:
                    continue

                currency = a.get("currency", {}).get("code") if isinstance(a.get("currency"), dict) else a.get("currency")
                native_balance = a.get("native_balance", {}).get("amount") if isinstance(a.get("native_balance"), dict) else None

                # Calculate USD value if not provided
                if not native_balance and currency:
                    usd_rate = exchange_rates.get(currency)
                    if usd_rate:
                        native_balance = str(float(balance_amount) * usd_rate)
                    elif currency == "USD":
                        native_balance = balance_amount

                processed_accounts.append({
                    "id": a.get("id"),
                    "name": a.get("name"),
                    "currency": currency,
                    "balance": balance_amount,
                    "native_balance": native_balance,
                    "type": a.get("type")
                })

            return processed_accounts
        except ExternalServiceError:
            raise
        except Exception as e:
            raise ExternalServiceError(f"Failed to get CDP accounts: {str(e)}")

    async def get_transactions(self, user_id: str, account_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """Get transaction history from Coinbase."""
        api_key = await self.get_coinbase_key(user_id)
        if not api_key:
            raise NotFoundError("No Coinbase API key found")

        all_transactions = []

        # If account_id is provided, get transactions for that account
        if account_id:
            result = await self._make_authenticated_request(
                api_key, "GET", f"/v2/accounts/{account_id}/transactions", use_exchange_api=False
            )
            return result.get("data", [])[:limit]

        # Otherwise get transactions for all accounts
        accounts = await self.get_accounts(user_id)
        for account in accounts[:5]:  # Limit to first 5 accounts
            try:
                result = await self._make_authenticated_request(
                    api_key, "GET", f"/v2/accounts/{account['id']}/transactions", use_exchange_api=False
                )
                txs = result.get("data", [])
                all_transactions.extend(txs)
            except:
                continue

        # Sort by created_at and limit
        all_transactions.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return all_transactions[:limit]

    async def get_fills(self, user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Get trade fills from Coinbase Exchange."""
        api_key = await self.get_coinbase_key(user_id)
        if not api_key:
            raise NotFoundError("No Coinbase API key found")

        try:
            fills = await self._make_authenticated_request(
                api_key, "GET", f"/fills?limit={limit}", use_exchange_api=True
            )
            return [
                {
                    "trade_id": f.get("trade_id"),
                    "product_id": f.get("product_id"),
                    "order_id": f.get("order_id"),
                    "price": f.get("price"),
                    "size": f.get("size"),
                    "fee": f.get("fee"),
                    "side": f.get("side"),
                    "settled": f.get("settled"),
                    "created_at": f.get("created_at")
                }
                for f in fills
            ]
        except ExternalServiceError:
            # Exchange API not available, return empty
            return []

    async def get_orders(self, user_id: str, status: str = "open") -> List[Dict[str, Any]]:
        """Get orders from Coinbase Exchange."""
        api_key = await self.get_coinbase_key(user_id)
        if not api_key:
            raise NotFoundError("No Coinbase API key found")

        try:
            orders = await self._make_authenticated_request(
                api_key, "GET", f"/orders?status={status}", use_exchange_api=True
            )
            return [
                {
                    "id": o.get("id"),
                    "product_id": o.get("product_id"),
                    "side": o.get("side"),
                    "type": o.get("type"),
                    "price": o.get("price"),
                    "size": o.get("size"),
                    "filled_size": o.get("filled_size"),
                    "status": o.get("status"),
                    "created_at": o.get("created_at")
                }
                for o in orders
            ]
        except ExternalServiceError:
            return []

    async def sync_to_portfolio(self, user_id: str) -> Dict[str, Any]:
        """Sync Coinbase data to portfolio service."""
        api_key_record = await self.get_coinbase_key(user_id)

        # Check if we have default credentials
        default_key, default_secret = self._get_default_credentials()
        has_credentials = api_key_record is not None or (default_key and default_secret)

        if not has_credentials:
            raise NotFoundError("No Coinbase API key found. Please connect your account first.")

        try:
            accounts = await self.get_accounts(user_id)
            # Only get fills if we have a user-specific API key (not for default CDP keys)
            fills = []
            if api_key_record:
                try:
                    fills = await self.get_fills(user_id, limit=100)
                except Exception:
                    pass  # Fills may not be available for all API key types

            # Normalize holdings
            holdings = [
                {
                    "symbol": a.get("currency", "").upper(),
                    "quantity": a.get("balance", "0"),
                    "available": a.get("available", a.get("balance", "0")),
                    "usd_value": a.get("native_balance")
                }
                for a in accounts
            ]

            # Normalize transactions
            transactions = [
                {
                    "provider_tx_id": str(f.get("trade_id", "")),
                    "symbol": f.get("product_id", ""),
                    "side": f.get("side", "").lower(),
                    "quantity": f.get("size", "0"),
                    "price": f.get("price", "0"),
                    "fee": f.get("fee", "0"),
                    "currency": "USD",
                    "tx_time": f.get("created_at"),
                    "raw_payload": f
                }
                for f in fills
            ]

            # Push to portfolio service
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{settings.PORTFOLIO_SERVICE_URL}/v1/internal/portfolio/upsert",
                    json={
                        "user_id": user_id,
                        "provider": "coinbase",
                        "holdings": holdings,
                        "transactions": transactions
                    },
                    headers={"X-Internal-Key": settings.INTERNAL_SERVICE_KEY}
                )

                if response.status_code not in (200, 201):
                    raise ExternalServiceError(f"Failed to sync to portfolio: {response.text}")

            synced_at = datetime.now(timezone.utc)

            if api_key_record:
                api_key_record.last_synced_at = synced_at
                await self.db.flush()

            return {
                "holdings_synced": len(holdings),
                "transactions_synced": len(transactions),
                "synced_at": synced_at.isoformat()
            }

        except Exception as e:
            if api_key_record:
                api_key_record.status = "error"
                await self.db.flush()
            raise
