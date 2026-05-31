#!/bin/bash
TOKEN="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIzNTZlNjBjYi04YjlkLTRjZWMtOWU4ZC1kZWU2OWYyYjE2ZmUiLCJlbWFpbCI6Im1ldGFtYXNrLXRlc3RAdGVzdC5jb20iLCJyb2xlcyI6W10sImlhdCI6MTc3MTQ0MDI3NiwiZXhwIjoxNzcxNDQxMTc2LCJpc3MiOiJhdXRoLXNlcnZpY2UiLCJ0eXBlIjoiYWNjZXNzIn0.guLpDBKt3f6bdIYEL-wdGGCGyDUDWyfRpfkM9yTuF-E"

echo "=== 1. GET /v1/metamask/chains ==="
curl -s http://localhost:8006/v1/metamask/chains \
  -H "Authorization: Bearer $TOKEN"
echo ""

echo "=== 2. POST /v1/metamask/nonce ==="
curl -s -X POST http://localhost:8006/v1/metamask/nonce \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"wallet_address":"0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045"}'
echo ""

echo "=== 3. GET /v1/metamask/wallets ==="
curl -s http://localhost:8006/v1/metamask/wallets \
  -H "Authorization: Bearer $TOKEN"
echo ""

echo "=== 4. GET /v1/metamask/balances ==="
curl -s http://localhost:8006/v1/metamask/balances \
  -H "Authorization: Bearer $TOKEN"
echo ""

echo "=== 5. GET /v1/metamask/transactions ==="
curl -s "http://localhost:8006/v1/metamask/transactions?limit=5" \
  -H "Authorization: Bearer $TOKEN"
echo ""

echo "=== 6. POST /v1/metamask/sync ==="
curl -s -X POST http://localhost:8006/v1/metamask/sync \
  -H "Authorization: Bearer $TOKEN"
echo ""
