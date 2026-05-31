"""
Full integration test for MetaMask service endpoints.
Tests the complete SIWE (Sign In With Ethereum) flow + all data endpoints.

Requires: web3, eth-account, httpx (or requests)
Usage: python3 tests/test_metamask_full.py
"""

import json
import sys
import secrets
import httpx
from eth_account import Account
from eth_account.messages import encode_defunct

# ── Config ──────────────────────────────────────────────
AUTH_URL = "http://localhost:8001"
METAMASK_URL = "http://localhost:8006"

# Generate a random test wallet (private key stays local)
PRIVATE_KEY = "0x" + secrets.token_hex(32)
account = Account.from_key(PRIVATE_KEY)
WALLET_ADDRESS = account.address

print(f"Test wallet address: {WALLET_ADDRESS}")
print(f"(Randomly generated - no real funds)\n")

results = {}


def report(name, passed, detail=""):
    status = "PASS" if passed else "FAIL"
    results[name] = passed
    print(f"  [{status}] {name}")
    if detail:
        print(f"         {detail}")


# ── Step 0: Get JWT token ──────────────────────────────
print("=== Step 0: Register & get JWT ===")
try:
    email = f"metamask-test-{secrets.token_hex(4)}@test.com"
    resp = httpx.post(f"{AUTH_URL}/v1/auth/register", json={
        "email": email,
        "password": "SecurePass123!",
        "name": "MetaMask Test"
    }, timeout=10)
    if resp.status_code == 200:
        TOKEN = resp.json()["access_token"]
        report("auth/register", True, f"Got token for {email}")
    else:
        # Try login if already exists
        resp = httpx.post(f"{AUTH_URL}/v1/auth/login", json={
            "email": email,
            "password": "SecurePass123!"
        }, timeout=10)
        TOKEN = resp.json()["access_token"]
        report("auth/register", True, "Used existing account")
except Exception as e:
    print(f"  [FAIL] Cannot get JWT: {e}")
    print("  Make sure auth-service is running on port 8001")
    sys.exit(1)

HEADERS = {"Authorization": f"Bearer {TOKEN}"}

# ── Step 1: Health ─────────────────────────────────────
print("\n=== Step 1: Health Check ===")
try:
    resp = httpx.get(f"{METAMASK_URL}/health", timeout=10)
    data = resp.json()
    report("GET /health", resp.status_code == 200 and data.get("status") == "healthy", json.dumps(data))
except Exception as e:
    report("GET /health", False, str(e))

# ── Step 2: List Chains ────────────────────────────────
print("\n=== Step 2: Supported Chains ===")
try:
    resp = httpx.get(f"{METAMASK_URL}/v1/metamask/chains", headers=HEADERS, timeout=10)
    data = resp.json()
    chains = data.get("chains", [])
    report("GET /chains", resp.status_code == 200 and len(chains) == 7,
           f"{len(chains)} chains: {', '.join(c['name'] for c in chains)}")
except Exception as e:
    report("GET /chains", False, str(e))

# ── Step 3: Generate Nonce ─────────────────────────────
print("\n=== Step 3: Generate Nonce ===")
nonce = None
message = None
try:
    resp = httpx.post(f"{METAMASK_URL}/v1/metamask/nonce",
                      headers=HEADERS,
                      json={"wallet_address": WALLET_ADDRESS},
                      timeout=10)
    data = resp.json()
    nonce = data.get("nonce")
    message = data.get("message")
    report("POST /nonce", resp.status_code == 200 and nonce and message,
           f"nonce={nonce[:16]}... message_len={len(message) if message else 0}")
except Exception as e:
    report("POST /nonce", False, str(e))

# ── Step 4: Verify Signature (SIWE) ───────────────────
print("\n=== Step 4: Verify Wallet Signature ===")
wallet_id = None
if message:
    try:
        # Sign the message with our test private key
        signable = encode_defunct(text=message)
        signed = account.sign_message(signable)
        signature = signed.signature.hex()
        if not signature.startswith("0x"):
            signature = "0x" + signature

        resp = httpx.post(f"{METAMASK_URL}/v1/metamask/verify",
                          headers=HEADERS,
                          json={
                              "wallet_address": WALLET_ADDRESS,
                              "signature": signature,
                              "message": message
                          },
                          timeout=10)
        data = resp.json()
        wallet_id = data.get("id") or data.get("wallet_id")
        status = data.get("status")
        report("POST /verify", resp.status_code == 201 and status == "active",
               f"HTTP {resp.status_code}, wallet_id={wallet_id}, status={status}")
    except Exception as e:
        report("POST /verify", False, str(e))
else:
    report("POST /verify", False, "Skipped - no nonce from previous step")

# ── Step 5: List Wallets ──────────────────────────────
print("\n=== Step 5: List Connected Wallets ===")
try:
    resp = httpx.get(f"{METAMASK_URL}/v1/metamask/wallets", headers=HEADERS, timeout=10)
    data = resp.json()
    wallets = data.get("wallets", [])
    report("GET /wallets", resp.status_code == 200 and len(wallets) >= 1,
           f"{len(wallets)} wallet(s) connected")
    if wallets:
        w = wallets[0]
        report("  wallet.address matches", w.get("wallet_address", "").lower() == WALLET_ADDRESS.lower())
        report("  wallet.status is active", w.get("status") == "active")
        if not wallet_id:
            wallet_id = w.get("id")
except Exception as e:
    report("GET /wallets", False, str(e))

# ── Step 6: Get Single Wallet ─────────────────────────
print("\n=== Step 6: Get Single Wallet ===")
if wallet_id:
    try:
        resp = httpx.get(f"{METAMASK_URL}/v1/metamask/wallets/{wallet_id}", headers=HEADERS, timeout=10)
        data = resp.json()
        report("GET /wallets/{id}", resp.status_code == 200 and data.get("wallet_address"),
               f"address={data.get('wallet_address', 'N/A')}")
    except Exception as e:
        report("GET /wallets/{id}", False, str(e))
else:
    report("GET /wallets/{id}", False, "Skipped - no wallet_id")

# ── Step 7: Update Chains ────────────────────────────
print("\n=== Step 7: Update Tracked Chains ===")
if wallet_id:
    try:
        resp = httpx.put(f"{METAMASK_URL}/v1/metamask/wallets/{wallet_id}/chains",
                         headers=HEADERS,
                         json={"chain_ids": [1, 137]},
                         timeout=10)
        data = resp.json()
        chains = data.get("chain_ids", [])
        report("PUT /wallets/{id}/chains", resp.status_code == 200 and chains == [1, 137],
               f"chain_ids={chains}")
    except Exception as e:
        report("PUT /wallets/{id}/chains", False, str(e))
else:
    report("PUT /wallets/{id}/chains", False, "Skipped - no wallet_id")

# ── Step 8: Fetch Balances ────────────────────────────
print("\n=== Step 8: Fetch Balances ===")
try:
    resp = httpx.get(f"{METAMASK_URL}/v1/metamask/balances", headers=HEADERS, timeout=30)
    data = resp.json()
    # Our random test wallet has no real funds, so we expect empty or zero balances
    report("GET /balances", resp.status_code == 200,
           f"status={resp.status_code}, keys={list(data.keys()) if isinstance(data, dict) else 'N/A'}")
    if isinstance(data, dict) and "balances" in data:
        report("  balances structure valid", True, f"{len(data['balances'])} balance entries")
except Exception as e:
    report("GET /balances", False, str(e))

# ── Step 9: Fetch Transactions ────────────────────────
print("\n=== Step 9: Fetch Transactions ===")
try:
    resp = httpx.get(f"{METAMASK_URL}/v1/metamask/transactions",
                     headers=HEADERS, params={"limit": 5}, timeout=30)
    data = resp.json()
    report("GET /transactions", resp.status_code == 200,
           f"status={resp.status_code}, keys={list(data.keys()) if isinstance(data, dict) else 'N/A'}")
    if isinstance(data, dict) and "transactions" in data:
        report("  transactions structure valid", True, f"{len(data['transactions'])} txs")
except Exception as e:
    report("GET /transactions", False, str(e))

# ── Step 10: Portfolio Sync ───────────────────────────
print("\n=== Step 10: Portfolio Sync ===")
try:
    resp = httpx.post(f"{METAMASK_URL}/v1/metamask/sync", headers=HEADERS, timeout=30)
    data = resp.json()
    # Portfolio service may or may not be running
    if resp.status_code == 200:
        report("POST /sync", True, f"response={json.dumps(data)[:200]}")
    elif resp.status_code == 502 or resp.status_code == 503:
        report("POST /sync", False, "Portfolio service not reachable (expected if not running)")
    else:
        report("POST /sync", False, f"status={resp.status_code}, detail={data.get('detail', 'N/A')}")
except Exception as e:
    report("POST /sync", False, str(e))

# ── Step 11: Disconnect Wallet ────────────────────────
print("\n=== Step 11: Disconnect Wallet ===")
if wallet_id:
    try:
        resp = httpx.delete(f"{METAMASK_URL}/v1/metamask/wallets/{wallet_id}", headers=HEADERS, timeout=10)
        report("DELETE /wallets/{id}", resp.status_code == 200 or resp.status_code == 204,
               f"status={resp.status_code}")

        # Verify it's disconnected
        resp2 = httpx.get(f"{METAMASK_URL}/v1/metamask/wallets", headers=HEADERS, timeout=10)
        data2 = resp2.json()
        active = [w for w in data2.get("wallets", []) if w.get("status") == "active"]
        report("  wallet removed from active list", len(active) == 0,
               f"{len(active)} active wallets remaining")
    except Exception as e:
        report("DELETE /wallets/{id}", False, str(e))
else:
    report("DELETE /wallets/{id}", False, "Skipped - no wallet_id")

# ── Summary ───────────────────────────────────────────
print("\n" + "=" * 50)
passed = sum(1 for v in results.values() if v)
failed = sum(1 for v in results.values() if not v)
total = len(results)
print(f"RESULTS: {passed}/{total} passed, {failed} failed")
print("=" * 50)

if failed > 0:
    print("\nFailed tests:")
    for name, v in results.items():
        if not v:
            print(f"  - {name}")

sys.exit(0 if failed == 0 else 1)
