#!/bin/bash

# Run Altrion services locally (without Docker)
# Requires PostgreSQL running locally

echo "Starting Altrion Backend Services..."

# Check if PostgreSQL is running
if ! pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
    echo "Error: PostgreSQL is not running on localhost:5432"
    echo "Please start PostgreSQL first"
    exit 1
fi

# Create databases if they don't exist
echo "Creating databases..."
psql -h localhost -U postgres -c "CREATE DATABASE auth_db;" 2>/dev/null || true
psql -h localhost -U postgres -c "CREATE DATABASE integration_db;" 2>/dev/null || true
psql -h localhost -U postgres -c "CREATE DATABASE portfolio_db;" 2>/dev/null || true

# Install dependencies
echo "Installing dependencies..."
pip install -r services/auth-service/requirements.txt
pip install -r services/integration-service/requirements.txt
pip install -r services/portfolio-service/requirements.txt
pip install -r services/api-gateway/requirements.txt
pip install -r services/metamask-service/requirements.txt

# Set PYTHONPATH
export PYTHONPATH="${PWD}:${PWD}/shared"

# Start services in background
echo "Starting Auth Service on port 8001..."
cd services/auth-service && uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload &
AUTH_PID=$!

echo "Starting Integration Service on port 8002..."
cd ../integration-service && uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload &
INTEGRATION_PID=$!

echo "Starting Portfolio Service on port 8003..."
cd ../portfolio-service && uvicorn app.main:app --host 0.0.0.0 --port 8003 --reload &
PORTFOLIO_PID=$!

echo "Starting MetaMask Service on port 8006..."
cd ../metamask-service && uvicorn app.main:app --host 0.0.0.0 --port 8006 --reload &
METAMASK_PID=$!

echo "Starting API Gateway on port 8000..."
cd ../api-gateway && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
GATEWAY_PID=$!

echo ""
echo "All services started!"
echo "- API Gateway: http://localhost:8000"
echo "- Auth Service: http://localhost:8001"
echo "- Integration Service: http://localhost:8002"
echo "- Portfolio Service: http://localhost:8003"
echo "- MetaMask Service: http://localhost:8006"
echo ""
echo "Press Ctrl+C to stop all services"

# Wait for any service to exit
trap "kill $AUTH_PID $INTEGRATION_PID $PORTFOLIO_PID $METAMASK_PID $GATEWAY_PID 2>/dev/null" EXIT
wait
