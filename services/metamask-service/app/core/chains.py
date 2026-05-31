"""
EVM Chain Configuration Registry.
Defines all supported chains with RPC URLs, block explorer APIs, and native token info.
"""

SUPPORTED_CHAINS = {
    1: {
        "name": "Ethereum",
        "infura_slug": "mainnet",
        "explorer_api": "https://api.etherscan.io/api",
        "native_symbol": "ETH",
        "native_decimals": 18,
    },
    137: {
        "name": "Polygon",
        "infura_slug": "polygon-mainnet",
        "explorer_api": "https://api.polygonscan.com/api",
        "native_symbol": "POL",
        "native_decimals": 18,
    },
    42161: {
        "name": "Arbitrum",
        "infura_slug": "arbitrum-mainnet",
        "explorer_api": "https://api.arbiscan.io/api",
        "native_symbol": "ETH",
        "native_decimals": 18,
    },
    10: {
        "name": "Optimism",
        "infura_slug": "optimism-mainnet",
        "explorer_api": "https://api-optimistic.etherscan.io/api",
        "native_symbol": "ETH",
        "native_decimals": 18,
    },
    56: {
        "name": "BSC",
        "infura_slug": "bsc-mainnet",
        "explorer_api": "https://api.bscscan.com/api",
        "native_symbol": "BNB",
        "native_decimals": 18,
    },
    43114: {
        "name": "Avalanche",
        "infura_slug": "avalanche-mainnet",
        "explorer_api": "https://api.snowtrace.io/api",
        "native_symbol": "AVAX",
        "native_decimals": 18,
    },
    8453: {
        "name": "Base",
        "infura_slug": "base-mainnet",
        "explorer_api": "https://api.basescan.org/api",
        "native_symbol": "ETH",
        "native_decimals": 18,
    },
}


def get_rpc_url(chain_id: int, infura_key: str) -> str:
    """Get the Infura RPC URL for a given chain."""
    chain = SUPPORTED_CHAINS.get(chain_id)
    if not chain:
        raise ValueError(f"Unsupported chain ID: {chain_id}")
    return f"https://{chain['infura_slug']}.infura.io/v3/{infura_key}"


def get_explorer_api_url(chain_id: int) -> str:
    """Get the block explorer API base URL for a given chain."""
    chain = SUPPORTED_CHAINS.get(chain_id)
    if not chain:
        raise ValueError(f"Unsupported chain ID: {chain_id}")
    return chain["explorer_api"]


def get_chain_name(chain_id: int) -> str:
    """Get the human-readable chain name."""
    chain = SUPPORTED_CHAINS.get(chain_id)
    return chain["name"] if chain else f"Chain {chain_id}"


def get_native_symbol(chain_id: int) -> str:
    """Get the native token symbol for a chain."""
    chain = SUPPORTED_CHAINS.get(chain_id)
    return chain["native_symbol"] if chain else "ETH"


def get_supported_chain_ids() -> list[int]:
    """Get all supported chain IDs."""
    return list(SUPPORTED_CHAINS.keys())
