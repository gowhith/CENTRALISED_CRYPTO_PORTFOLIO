.PHONY: help install dev docker-up docker-down test clean

help:
	@echo "Altrion Backend - Available commands:"
	@echo "  make install      - Install all dependencies"
	@echo "  make dev          - Run all services locally"
	@echo "  make docker-up    - Start all services with Docker Compose"
	@echo "  make docker-down  - Stop all Docker services"
	@echo "  make docker-build - Build Docker images"
	@echo "  make logs         - View Docker logs"
	@echo "  make clean        - Clean up Docker volumes"

install:
	pip install -r services/auth-service/requirements.txt
	pip install -r services/integration-service/requirements.txt
	pip install -r services/portfolio-service/requirements.txt
	pip install -r services/api-gateway/requirements.txt

dev:
	./scripts/run-local.sh

docker-up:
	docker-compose up -d

docker-down:
	docker-compose down

docker-build:
	docker-compose build

logs:
	docker-compose logs -f

clean:
	docker-compose down -v
	docker system prune -f

# Individual service commands
auth-service:
	cd services/auth-service && uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload

integration-service:
	cd services/integration-service && uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload

portfolio-service:
	cd services/portfolio-service && uvicorn app.main:app --host 0.0.0.0 --port 8003 --reload

api-gateway:
	cd services/api-gateway && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
