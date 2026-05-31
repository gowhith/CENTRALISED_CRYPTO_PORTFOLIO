"""
MetaMask Web3 Wallet Service.
Handles wallet connection via SIWE, on-chain balance fetching,
transaction history via block explorer APIs, and portfolio sync.
"""
import secrets
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from uuid import UUID

import httpx
import structlog
from eth_account.messages import encode_defunct
from web3 import Web3
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.chains import (
    SUPPORTED_CHAINS,
    get_rpc_url,
    get_explorer_api_url,
    get_chain_name,
    get_native_symbol,
)
from app.models.wallet import WalletConnection

settings = get_settings()
logger = structlog.get_logger(__name__)


class ValidationError(Exception):
    pass


class NotFoundError(Exception):
    pass


class ExternalServiceError(Exception):
    pass


class MetaMaskService:
    """Service for MetaMask wallet operations."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------ #
    #  Wallet Connection (SIWE)
    # ------------------------------------------------------------------ #

    async def generate_nonce(self, wallet_address: str, user_id: str) -> Dict[str, str]:
        """Generate a nonce and message for the user to sign."""
        if not Web3.is_address(wallet_address):
            raise ValidationError(f"Invalid Ethereum address: {wallet_address}")

        checksummed = Web3.to_checksum_address(wallet_address)
        nonce = secrets.token_hex(32)

        # Upsert: update nonce if wallet+user combo exists, otherwise create
        result = await self.db.execute(
            select(WalletConnection).where(
                and_(
                    WalletConnection.user_id == UUID(user_id),
                    WalletConnection.wallet_address == checksummed,
                    WalletConnection.status == "active",
                )
            )
        )
        existing = result.scalar_one_or_none()

        if existing:
            existing.nonce = nonce
        else:
            # Store nonce in a pending record
            result_pending = await self.db.execute(
                select(WalletConnection).where(
                    and_(
                        WalletConnection.user_id == UUID(user_id),
                        WalletConnection.wallet_address == checksummed,
                    )
                )
            )
            pending = result_pending.scalar_one_or_none()
            if pending:
                pending.nonce = nonce
                pending.status = "pending"
            else:
                wallet = WalletConnection(
                    user_id=UUID(user_id),
                    wallet_address=checksummed,
                    nonce=nonce,
                    status="pending",
                    chain_ids=[1, 137, 42161, 10, 56, 43114, 8453],
                )
                self.db.add(wallet)

        await self.db.flush()

        message = (
            f"Sign this message to connect your wallet to Altrion.\n\n"
            f"Wallet: {checksummed}\n"
            f"Nonce: {nonce}"
        )

        return {"nonce": nonce, "message": message}

    async def verify_signature(
        self, wallet_address: str, signature: str, message: str, user_id: str
    ) -> WalletConnection:
        """Verify the signed message and activate the wallet connection."""
        if not Web3.is_address(wallet_address):
            raise ValidationError(f"Invalid Ethereum address: {wallet_address}")

        checksummed = Web3.to_checksum_address(wallet_address)

        # Recover signer from signature
        try:
            w3 = Web3()
            encoded = encode_defunct(text=message)
            recovered = w3.eth.account.recover_message(encoded, signature=signature)
        except Exception as e:
            logger.error("Signature recovery failed", error=str(e))
            raise ValidationError(f"Invalid signature: {str(e)}")

        if recovered.lower() != checksummed.lower():
            raise ValidationError(
                f"Signature mismatch: expected {checksummed}, recovered {recovered}"
            )

        # Find the wallet record with matching nonce
        result = await self.db.execute(
            select(WalletConnection).where(
                and_(
                    WalletConnection.user_id == UUID(user_id),
                    WalletConnection.wallet_address == checksummed,
                )
            )
        )
        wallet = result.scalar_one_or_none()

        if not wallet:
            raise NotFoundError("No pending wallet connection found. Request a nonce first.")

        if not wallet.nonce:
            raise ValidationError("No nonce pending. Request a new nonce first.")

        # Verify nonce is in the message
        if wallet.nonce not in message:
            raise ValidationError("Nonce mismatch. Request a new nonce and sign again.")

        # Activate the connection
        wallet.status = "active"
        wallet.nonce = None  # Clear nonce (one-time use)
        await self.db.flush()

        logger.info(
            "Wallet connected",
            user_id=user_id,
            wallet_address=checksummed,
        )

        return wallet

    # ------------------------------------------------------------------ #
    #  Wallet CRUD
    # ------------------------------------------------------------------ #

    async def list_wallets(self, user_id: str) -> List[WalletConnection]:
        """List all active wallet connections for a user."""
        result = await self.db.execute(
            select(WalletConnection).where(
                and_(
                    WalletConnection.user_id == UUID(user_id),
                    WalletConnection.status == "active",
                )
            )
        )
        return list(result.scalars().all())

    async def get_wallet(self, wallet_id: str, user_id: str) -> WalletConnection:
        """Get a specific wallet connection."""
        result = await self.db.execute(
            select(WalletConnection).where(
                and_(
                    WalletConnection.id == UUID(wallet_id),
                    WalletConnection.user_id == UUID(user_id),
                    WalletConnection.status == "active",
                )
            )
        )
        wallet = result.scalar_one_or_none()
        if not wallet:
            raise NotFoundError(f"Wallet connection {wallet_id} not found")
        return wallet

    async def disconnect_wallet(self, wallet_id: str, user_id: str) -> None:
        """Disconnect a wallet."""
        wallet = await self.get_wallet(wallet_id, user_id)
        wallet.status = "disconnected"
        await self.db.flush()
        logger.info("Wallet disconnected", wallet_id=wallet_id, user_id=user_id)

    async def update_chains(
        self, wallet_id: str, user_id: str, chain_ids: List[int]
    ) -> WalletConnection:
        """Update tracked chains for a wallet."""
        # Validate chain IDs
        invalid = [c for c in chain_ids if c not in SUPPORTED_CHAINS]
        if invalid:
            raise ValidationError(f"Unsupported chain IDs: {invalid}")

        wallet = await self.get_wallet(wallet_id, user_id)
        wallet.chain_ids = chain_ids
        await self.db.flush()
        return wallet

    # ------------------------------------------------------------------ #
    #  Balance Fetching
    # ------------------------------------------------------------------ #

    async def fetch_balances(self, user_id: str) -> Dict[str, Any]:
        """Fetch balances across all connected wallets and chains."""
        wallets = await self.list_wallets(user_id)
        if not wallets:
            raise NotFoundError("No connected wallets found")

        all_balances = []
        for wallet in wallets:
            wallet_balances = await self._fetch_wallet_balances(wallet)
            all_balances.extend(wallet_balances)

        return {
            "wallet_address": wallets[0].wallet_address if len(wallets) == 1 else "multiple",
            "balances": all_balances,
            "total_chains": len(
                set(b["chain_id"] for b in all_balances)
            ),
        }

    async def _fetch_wallet_balances(
        self, wallet: WalletConnection
    ) -> List[Dict[str, Any]]:
        """Fetch balances for a single wallet across its tracked chains."""
        balances = []

        for chain_id in wallet.chain_ids:
            try:
                # Fetch native balance via RPC
                native_balance = await self._get_native_balance(
                    wallet.wallet_address, chain_id
                )
                if native_balance:
                    balances.append(native_balance)

                # Fetch ERC-20 token balances via explorer API
                token_balances = await self._get_token_balances(
                    wallet.wallet_address, chain_id
                )
                balances.extend(token_balances)

            except Exception as e:
                logger.warning(
                    "Failed to fetch balances for chain",
                    chain_id=chain_id,
                    chain=get_chain_name(chain_id),
                    error=str(e),
                )

        return balances

    async def _get_native_balance(
        self, address: str, chain_id: int
    ) -> Optional[Dict[str, Any]]:
        """Get native token balance via Infura RPC."""
        if not settings.INFURA_API_KEY:
            logger.warning("INFURA_API_KEY not set, skipping native balance")
            return None

        rpc_url = get_rpc_url(chain_id, settings.INFURA_API_KEY)

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                rpc_url,
                json={
                    "jsonrpc": "2.0",
                    "method": "eth_getBalance",
                    "params": [address, "latest"],
                    "id": 1,
                },
            )
            data = response.json()

        if "error" in data:
            logger.error("RPC error", chain_id=chain_id, error=data["error"])
            return None

        # Convert hex wei to decimal ether
        balance_wei = int(data["result"], 16)
        native_decimals = SUPPORTED_CHAINS[chain_id]["native_decimals"]
        balance = balance_wei / (10**native_decimals)

        if balance == 0:
            return None

        return {
            "symbol": get_native_symbol(chain_id),
            "name": get_native_symbol(chain_id),
            "quantity": f"{balance:.18f}".rstrip("0").rstrip("."),
            "chain": get_chain_name(chain_id),
            "chain_id": chain_id,
            "contract_address": None,
            "decimals": native_decimals,
        }

    async def _get_token_balances(
        self, address: str, chain_id: int
    ) -> List[Dict[str, Any]]:
        """Get ERC-20 token balances via block explorer API."""
        explorer_url = get_explorer_api_url(chain_id)

        params = {
            "module": "account",
            "action": "tokentx",
            "address": address,
            "page": 1,
            "offset": 100,
            "sort": "desc",
        }
        if settings.ETHERSCAN_API_KEY and chain_id == 1:
            params["apikey"] = settings.ETHERSCAN_API_KEY

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(explorer_url, params=params)
                data = response.json()
        except Exception as e:
            logger.warning("Explorer API failed", chain_id=chain_id, error=str(e))
            return []

        if data.get("status") != "1" or not data.get("result"):
            return []

        # Extract unique token contracts from transfer history
        token_contracts = {}
        for tx in data["result"]:
            contract = tx.get("contractAddress", "")
            if contract and contract not in token_contracts:
                token_contracts[contract] = {
                    "symbol": tx.get("tokenSymbol", "???"),
                    "name": tx.get("tokenName", "Unknown"),
                    "decimals": int(tx.get("tokenDecimal", 18)),
                }

        # Fetch current balance for each token via explorer API
        balances = []
        for contract, info in list(token_contracts.items())[:20]:  # Limit to top 20 tokens
            try:
                balance = await self._get_erc20_balance(
                    address, contract, chain_id
                )
                if balance and float(balance) > 0:
                    balances.append(
                        {
                            "symbol": info["symbol"],
                            "name": info["name"],
                            "quantity": balance,
                            "chain": get_chain_name(chain_id),
                            "chain_id": chain_id,
                            "contract_address": contract,
                            "decimals": info["decimals"],
                        }
                    )
            except Exception as e:
                logger.debug(
                    "Failed to fetch token balance",
                    token=info["symbol"],
                    error=str(e),
                )

        return balances

    async def _get_erc20_balance(
        self, address: str, contract: str, chain_id: int
    ) -> Optional[str]:
        """Get ERC-20 token balance via block explorer API."""
        explorer_url = get_explorer_api_url(chain_id)

        params = {
            "module": "account",
            "action": "tokenbalance",
            "contractaddress": contract,
            "address": address,
            "tag": "latest",
        }
        if settings.ETHERSCAN_API_KEY and chain_id == 1:
            params["apikey"] = settings.ETHERSCAN_API_KEY

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(explorer_url, params=params)
            data = response.json()

        if data.get("status") != "1":
            return None

        raw_balance = int(data.get("result", "0"))
        if raw_balance == 0:
            return None

        # We don't know decimals here, so return raw and let caller handle
        return str(raw_balance)

    # ------------------------------------------------------------------ #
    #  Transaction History
    # ------------------------------------------------------------------ #

    async def fetch_transactions(
        self, user_id: str, limit: int = 50
    ) -> Dict[str, Any]:
        """Fetch transaction history across all connected wallets."""
        wallets = await self.list_wallets(user_id)
        if not wallets:
            raise NotFoundError("No connected wallets found")

        all_txs = []
        for wallet in wallets:
            wallet_txs = await self._fetch_wallet_transactions(wallet, limit)
            all_txs.extend(wallet_txs)

        # Sort by timestamp descending
        all_txs.sort(key=lambda t: t.get("timestamp", ""), reverse=True)
        all_txs = all_txs[:limit]

        return {
            "wallet_address": wallets[0].wallet_address if len(wallets) == 1 else "multiple",
            "transactions": all_txs,
            "total": len(all_txs),
        }

    async def _fetch_wallet_transactions(
        self, wallet: WalletConnection, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Fetch transactions for a single wallet across its tracked chains."""
        all_txs = []

        for chain_id in wallet.chain_ids:
            try:
                # Fetch normal (ETH) transactions
                native_txs = await self._get_native_transactions(
                    wallet.wallet_address, chain_id, limit
                )
                all_txs.extend(native_txs)

                # Fetch ERC-20 token transfers
                token_txs = await self._get_token_transfers(
                    wallet.wallet_address, chain_id, limit
                )
                all_txs.extend(token_txs)

            except Exception as e:
                logger.warning(
                    "Failed to fetch transactions for chain",
                    chain_id=chain_id,
                    error=str(e),
                )

        return all_txs

    async def _get_native_transactions(
        self, address: str, chain_id: int, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Fetch native token transactions via block explorer API."""
        explorer_url = get_explorer_api_url(chain_id)

        params = {
            "module": "account",
            "action": "txlist",
            "address": address,
            "startblock": 0,
            "endblock": 99999999,
            "page": 1,
            "offset": limit,
            "sort": "desc",
        }
        if settings.ETHERSCAN_API_KEY and chain_id == 1:
            params["apikey"] = settings.ETHERSCAN_API_KEY

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(explorer_url, params=params)
            data = response.json()

        if data.get("status") != "1" or not data.get("result"):
            return []

        address_lower = address.lower()
        native_symbol = get_native_symbol(chain_id)
        chain_name = get_chain_name(chain_id)
        decimals = SUPPORTED_CHAINS[chain_id]["native_decimals"]
        txs = []

        for tx in data["result"]:
            value_wei = int(tx.get("value", "0"))
            value = value_wei / (10**decimals)

            if value == 0 and tx.get("input", "0x") != "0x":
                continue  # Contract interaction without value transfer

            side = "receive" if tx.get("to", "").lower() == address_lower else "send"

            txs.append(
                {
                    "tx_hash": tx.get("hash", ""),
                    "chain": chain_name,
                    "chain_id": chain_id,
                    "from_address": tx.get("from", ""),
                    "to_address": tx.get("to", ""),
                    "value": f"{value:.18f}".rstrip("0").rstrip("."),
                    "symbol": native_symbol,
                    "side": side,
                    "timestamp": datetime.fromtimestamp(
                        int(tx.get("timeStamp", 0)), tz=timezone.utc
                    ).isoformat(),
                    "gas_used": tx.get("gasUsed"),
                    "status": "success" if tx.get("txreceipt_status") == "1" else "failed",
                }
            )

        return txs

    async def _get_token_transfers(
        self, address: str, chain_id: int, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Fetch ERC-20 token transfers via block explorer API."""
        explorer_url = get_explorer_api_url(chain_id)

        params = {
            "module": "account",
            "action": "tokentx",
            "address": address,
            "page": 1,
            "offset": limit,
            "sort": "desc",
        }
        if settings.ETHERSCAN_API_KEY and chain_id == 1:
            params["apikey"] = settings.ETHERSCAN_API_KEY

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(explorer_url, params=params)
            data = response.json()

        if data.get("status") != "1" or not data.get("result"):
            return []

        address_lower = address.lower()
        chain_name = get_chain_name(chain_id)
        txs = []

        for tx in data["result"]:
            raw_value = int(tx.get("value", "0"))
            decimals = int(tx.get("tokenDecimal", 18))
            value = raw_value / (10**decimals)

            if value == 0:
                continue

            side = "receive" if tx.get("to", "").lower() == address_lower else "send"

            txs.append(
                {
                    "tx_hash": tx.get("hash", ""),
                    "chain": chain_name,
                    "chain_id": chain_id,
                    "from_address": tx.get("from", ""),
                    "to_address": tx.get("to", ""),
                    "value": f"{value:.18f}".rstrip("0").rstrip("."),
                    "symbol": tx.get("tokenSymbol", "???"),
                    "side": side,
                    "timestamp": datetime.fromtimestamp(
                        int(tx.get("timeStamp", 0)), tz=timezone.utc
                    ).isoformat(),
                    "gas_used": None,
                    "status": "success",
                }
            )

        return txs

    # ------------------------------------------------------------------ #
    #  Portfolio Sync
    # ------------------------------------------------------------------ #

    async def sync_to_portfolio(self, user_id: str) -> Dict[str, Any]:
        """Sync MetaMask wallet data to portfolio service."""
        wallets = await self.list_wallets(user_id)
        if not wallets:
            raise NotFoundError("No connected wallets found")

        # Fetch all data
        balances_data = await self.fetch_balances(user_id)
        tx_data = await self.fetch_transactions(user_id, limit=100)

        # Normalize holdings to portfolio service format
        holdings = []
        for b in balances_data.get("balances", []):
            quantity = b.get("quantity", "0")
            # For ERC-20 tokens with raw balance, convert using decimals
            if b.get("contract_address") and b.get("decimals"):
                try:
                    raw = int(quantity)
                    quantity = str(raw / (10 ** b["decimals"]))
                except (ValueError, TypeError):
                    pass

            holdings.append(
                {
                    "symbol": b["symbol"],
                    "quantity": quantity,
                    "available": quantity,
                    "usd_value": None,  # Would need price API for USD conversion
                }
            )

        # Normalize transactions to portfolio service format
        transactions = []
        for tx in tx_data.get("transactions", []):
            transactions.append(
                {
                    "provider_tx_id": tx["tx_hash"],
                    "symbol": tx["symbol"],
                    "side": tx["side"],
                    "quantity": tx["value"],
                    "price": "0",
                    "fee": "0",
                    "currency": tx["symbol"],
                    "tx_time": tx["timestamp"],
                    "raw_payload": tx,
                }
            )

        # Push to portfolio service
        synced_at = datetime.now(timezone.utc).isoformat()
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{settings.PORTFOLIO_SERVICE_URL}/v1/internal/portfolio/upsert",
                    json={
                        "user_id": user_id,
                        "provider": "metamask",
                        "holdings": holdings,
                        "transactions": transactions,
                    },
                    headers={"X-Internal-Key": settings.INTERNAL_SERVICE_KEY},
                )
                if response.status_code >= 400:
                    logger.error(
                        "Portfolio sync failed",
                        status=response.status_code,
                        body=response.text,
                    )
        except Exception as e:
            logger.error("Portfolio service unreachable", error=str(e))

        # Update last_synced_at on all wallets
        for wallet in wallets:
            wallet.last_synced_at = datetime.now(timezone.utc)
        await self.db.flush()

        return {
            "holdings_synced": len(holdings),
            "transactions_synced": len(transactions),
            "synced_at": synced_at,
        }
