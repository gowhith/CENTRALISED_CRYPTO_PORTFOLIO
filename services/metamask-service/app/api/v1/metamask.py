"""
MetaMask API endpoints.
Provides wallet connection, balance fetching, transaction history, and portfolio sync.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db, get_current_user_id
from app.core.chains import SUPPORTED_CHAINS
from app.schemas.metamask import (
    NonceRequest,
    NonceResponse,
    VerifyRequest,
    WalletResponse,
    WalletListResponse,
    UpdateChainsRequest,
    BalancesResponse,
    TransactionsResponse,
    SyncResultResponse,
    ChainsResponse,
    ChainInfo,
    MessageResponse,
)
from app.services.metamask_service import (
    MetaMaskService,
    ValidationError,
    NotFoundError,
    ExternalServiceError,
)

router = APIRouter(prefix="/metamask", tags=["MetaMask"])


def get_metamask_service(db: AsyncSession = Depends(get_db)) -> MetaMaskService:
    """Get MetaMask service instance."""
    return MetaMaskService(db)


# ==========================================
# Wallet Connection (SIWE)
# ==========================================


@router.post("/nonce", response_model=NonceResponse)
async def generate_nonce(
    request: NonceRequest,
    user_id: str = Depends(get_current_user_id),
    service: MetaMaskService = Depends(get_metamask_service),
):
    """
    Generate a nonce for wallet signature verification.

    The frontend should present the returned message for the user to sign in MetaMask.
    """
    try:
        result = await service.generate_nonce(request.wallet_address, user_id)
        return NonceResponse(**result)
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        )


@router.post("/verify", response_model=WalletResponse, status_code=status.HTTP_201_CREATED)
async def verify_signature(
    request: VerifyRequest,
    user_id: str = Depends(get_current_user_id),
    service: MetaMaskService = Depends(get_metamask_service),
):
    """
    Verify a signed message and connect the wallet.

    After the user signs the nonce message in MetaMask, send the signature here
    to complete the connection.
    """
    try:
        wallet = await service.verify_signature(
            wallet_address=request.wallet_address,
            signature=request.signature,
            message=request.message,
            user_id=user_id,
        )
        return WalletResponse.model_validate(wallet)
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(e)
        )


# ==========================================
# Wallet Management
# ==========================================


@router.get("/wallets", response_model=WalletListResponse)
async def list_wallets(
    user_id: str = Depends(get_current_user_id),
    service: MetaMaskService = Depends(get_metamask_service),
):
    """List all connected wallets for the current user."""
    wallets = await service.list_wallets(user_id)
    return WalletListResponse(
        wallets=[WalletResponse.model_validate(w) for w in wallets],
        total=len(wallets),
    )


@router.get("/wallets/{wallet_id}", response_model=WalletResponse)
async def get_wallet(
    wallet_id: str,
    user_id: str = Depends(get_current_user_id),
    service: MetaMaskService = Depends(get_metamask_service),
):
    """Get a specific connected wallet."""
    try:
        wallet = await service.get_wallet(wallet_id, user_id)
        return WalletResponse.model_validate(wallet)
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(e)
        )


@router.delete("/wallets/{wallet_id}", response_model=MessageResponse)
async def disconnect_wallet(
    wallet_id: str,
    user_id: str = Depends(get_current_user_id),
    service: MetaMaskService = Depends(get_metamask_service),
):
    """Disconnect a wallet."""
    try:
        await service.disconnect_wallet(wallet_id, user_id)
        return MessageResponse(message="Wallet disconnected successfully")
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(e)
        )


@router.put("/wallets/{wallet_id}/chains", response_model=WalletResponse)
async def update_chains(
    wallet_id: str,
    request: UpdateChainsRequest,
    user_id: str = Depends(get_current_user_id),
    service: MetaMaskService = Depends(get_metamask_service),
):
    """Update tracked chains for a wallet."""
    try:
        wallet = await service.update_chains(wallet_id, user_id, request.chain_ids)
        return WalletResponse.model_validate(wallet)
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(e)
        )


# ==========================================
# Data Endpoints
# ==========================================


@router.get("/balances", response_model=BalancesResponse)
async def get_balances(
    user_id: str = Depends(get_current_user_id),
    service: MetaMaskService = Depends(get_metamask_service),
):
    """
    Fetch wallet balances across all connected wallets and tracked chains.

    Returns native token and ERC-20 token balances.
    """
    try:
        result = await service.fetch_balances(user_id)
        return BalancesResponse(**result)
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(e)
        )
    except ExternalServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e)
        )


@router.get("/transactions", response_model=TransactionsResponse)
async def get_transactions(
    limit: int = Query(50, ge=1, le=100, description="Number of transactions to return"),
    user_id: str = Depends(get_current_user_id),
    service: MetaMaskService = Depends(get_metamask_service),
):
    """
    Fetch transaction history across all connected wallets and tracked chains.

    Returns both native token and ERC-20 token transfers.
    """
    try:
        result = await service.fetch_transactions(user_id, limit=limit)
        return TransactionsResponse(**result)
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(e)
        )
    except ExternalServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e)
        )


# ==========================================
# Portfolio Sync
# ==========================================


@router.post("/sync", response_model=SyncResultResponse)
async def sync_to_portfolio(
    user_id: str = Depends(get_current_user_id),
    service: MetaMaskService = Depends(get_metamask_service),
):
    """
    Sync MetaMask wallet data to portfolio service.

    Fetches balances and transactions from all connected wallets
    and pushes normalized data to the portfolio service.
    """
    try:
        result = await service.sync_to_portfolio(user_id)
        return SyncResultResponse(**result)
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(e)
        )
    except ExternalServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e)
        )


# ==========================================
# Chain Info
# ==========================================


@router.get("/chains", response_model=ChainsResponse)
async def list_chains():
    """List all supported EVM chains."""
    chains = [
        ChainInfo(
            chain_id=chain_id,
            name=info["name"],
            native_symbol=info["native_symbol"],
        )
        for chain_id, info in SUPPORTED_CHAINS.items()
    ]
    return ChainsResponse(chains=chains)
