#!/bin/bash
# Test all integration-service endpoints
# Usage: bash tests/test_integration_endpoints.sh

BASE="http://localhost:8002"

echo "=== Integration Service Endpoint Tests ==="
echo ""

# Get JWT token first
TOKEN=$(curl -s -X POST http://localhost:8001/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"integ-test@test.com","password":"SecurePass123!","name":"Integration Test"}' \
  2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin).get('access_token',''))" 2>/dev/null)

if [ -z "$TOKEN" ]; then
  TOKEN=$(curl -s -X POST http://localhost:8001/v1/auth/login \
    -H 'Content-Type: application/json' \
    -d '{"email":"integ-test@test.com","password":"SecurePass123!"}' \
    2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin).get('access_token',''))" 2>/dev/null)
fi

if [ -z "$TOKEN" ]; then
  echo "[FAIL] Could not get JWT token. Is auth-service running on 8001?"
  exit 1
fi
echo "[PASS] Got JWT token"
echo ""

# Helper function
test_endpoint() {
  local method=$1
  local path=$2
  local desc=$3
  local status
  local body

  if [ "$method" = "GET" ]; then
    body=$(curl -s -w "\n%{http_code}" "$BASE$path" -H "Authorization: Bearer $TOKEN" 2>/dev/null)
  elif [ "$method" = "POST" ]; then
    body=$(curl -s -w "\n%{http_code}" -X POST "$BASE$path" -H "Authorization: Bearer $TOKEN" 2>/dev/null)
  elif [ "$method" = "DELETE" ]; then
    body=$(curl -s -w "\n%{http_code}" -X DELETE "$BASE$path" -H "Authorization: Bearer $TOKEN" 2>/dev/null)
  elif [ "$method" = "GET_NOAUTH" ]; then
    body=$(curl -s -w "\n%{http_code}" "$BASE$path" 2>/dev/null)
  fi

  status=$(echo "$body" | tail -1)
  response=$(echo "$body" | sed '$d')

  if [ "$status" -ge 200 ] && [ "$status" -lt 500 ]; then
    echo "[PASS] $method $path ($status) - $desc"
    echo "       $response" | head -1 | cut -c1-120
  else
    echo "[FAIL] $method $path ($status) - $desc"
    echo "       $response" | head -1 | cut -c1-120
  fi
}

echo "--- Health ---"
test_endpoint GET_NOAUTH "/health" "Health check"

echo ""
echo "--- OAuth Config ---"
test_endpoint GET_NOAUTH "/v1/integrations/config/tunnel-url" "Tunnel/redirect URI config"

echo ""
echo "--- OAuth Flow ---"
test_endpoint GET "/v1/integrations/gemini/connect" "Generate OAuth authorization URL"
test_endpoint GET "/v1/integrations/accounts" "List connected OAuth accounts"
test_endpoint POST "/v1/integrations/sync-all" "Sync all connected accounts"

echo ""
echo "--- OAuth Account Data (expect 404 if no accounts) ---"
test_endpoint GET "/v1/integrations/accounts/00000000-0000-0000-0000-000000000000/balances" "Balances (no account)"
test_endpoint GET "/v1/integrations/accounts/00000000-0000-0000-0000-000000000000/trades" "Trades (no account)"
test_endpoint GET "/v1/integrations/accounts/00000000-0000-0000-0000-000000000000/transfers" "Transfers (no account)"
test_endpoint GET "/v1/integrations/accounts/00000000-0000-0000-0000-000000000000/orders" "Orders (no account)"
test_endpoint GET "/v1/integrations/accounts/00000000-0000-0000-0000-000000000000/payment-methods" "Payment methods (no account)"
test_endpoint GET "/v1/integrations/accounts/00000000-0000-0000-0000-000000000000/data" "All data (no account)"
test_endpoint POST "/v1/integrations/accounts/00000000-0000-0000-0000-000000000000/sync" "Sync single (no account)"
test_endpoint DELETE "/v1/integrations/accounts/00000000-0000-0000-0000-000000000000" "Delete (no account)"

echo ""
echo "--- Gemini API Key ---"
test_endpoint GET "/v1/gemini/api-key" "List API keys"
test_endpoint GET "/v1/gemini/api-key/status" "API key status"
test_endpoint GET "/v1/gemini/balances" "Balances via API key"
test_endpoint GET "/v1/gemini/trades" "Trades via API key"
test_endpoint GET "/v1/gemini/transfers" "Transfers via API key"
test_endpoint GET "/v1/gemini/orders" "Orders via API key"
test_endpoint GET "/v1/gemini/volume" "Trade volume via API key"
test_endpoint POST "/v1/gemini/sync" "Sync API key data"

echo ""
echo "=== Tests Complete ==="
