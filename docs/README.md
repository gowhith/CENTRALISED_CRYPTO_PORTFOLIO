# Altrion Backend

Production-level backend for Altrion - a fintech portfolio tracker with Gemini Exchange OAuth integration.

## Architecture

The backend follows a microservices architecture with 4 services:

```
┌─────────────────────────────────────────────────────────────────┐
│                         API Gateway (8000)                       │
│                    JWT validation, CORS, Rate limiting           │
└─────────────────────────────────────────────────────────────────┘
                                    │
          ┌─────────────────────────┼─────────────────────────┐
          ▼                         ▼                         ▼
┌─────────────────┐     ┌─────────────────────┐     ┌─────────────────┐
│  Auth Service   │     │ Integration Service │     │Portfolio Service│
│     (8001)      │     │       (8002)        │     │     (8003)      │
│                 │     │                     │     │                 │
│ • Registration  │     │ • Gemini OAuth      │     │ • Holdings      │
│ • Login         │     │ • Token storage     │     │ • Transactions  │
│ • JWT tokens    │     │ • Data sync         │     │ • Summary       │
│ • Refresh       │     │                     │     │                 │
└────────┬────────┘     └──────────┬──────────┘     └────────┬────────┘
         │                         │                         │
         ▼                         ▼                         ▼
┌─────────────────┐     ┌─────────────────────┐     ┌─────────────────┐
│   PostgreSQL    │     │     PostgreSQL      │     │   PostgreSQL    │
│    auth_db      │     │   integration_db    │     │  portfolio_db   │
│    (5432)       │     │      (5433)         │     │     (5434)      │
└─────────────────┘     └─────────────────────┘     └─────────────────┘
```

## Tech Stack

- **Framework**: FastAPI (Python 3.11)
- **Database**: PostgreSQL with asyncpg
- **ORM**: SQLAlchemy 2.0 (async)
- **Authentication**: JWT (PyJWT)
- **Encryption**: AES-GCM for OAuth tokens
- **Container**: Docker + Docker Compose

## Quick Start

### Option 1: Docker Compose (Recommended)

```bash
# Clone and navigate to the project
cd Altrion_backend

# Copy environment file and configure
cp .env.example .env

# Start all services
docker-compose up -d

# View logs
docker-compose logs -f
```

### Option 2: Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Start PostgreSQL (if not using Docker)
# Create databases: auth_db, integration_db, portfolio_db

# Set environment variables
export PYTHONPATH="${PWD}:${PWD}/shared"

# Start services (in separate terminals)
cd services/auth-service && uvicorn app.main:app --port 8001 --reload
cd services/integration-service && uvicorn app.main:app --port 8002 --reload
cd services/portfolio-service && uvicorn app.main:app --port 8003 --reload
cd services/api-gateway && uvicorn app.main:app --port 8000 --reload
```

## API Endpoints

### Auth Service (8001)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/v1/auth/register` | Register new user |
| POST | `/v1/auth/login` | Login user |
| POST | `/v1/auth/refresh` | Refresh access token |
| POST | `/v1/auth/logout` | Logout (revoke refresh token) |
| GET | `/v1/auth/me` | Get current user profile |

### Integration Service (8002)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/v1/integrations/gemini/connect` | Start Gemini OAuth flow |
| GET | `/v1/integrations/gemini/callback` | OAuth callback |
| GET | `/v1/integrations/accounts` | List connected accounts |
| DELETE | `/v1/integrations/accounts/{id}` | Disconnect account |
| POST | `/v1/integrations/accounts/{id}/sync` | Manual sync |

### Portfolio Service (8003)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/v1/portfolio/holdings` | Get user holdings |
| GET | `/v1/portfolio/transactions` | Get transaction history |
| GET | `/v1/portfolio/summary` | Get portfolio summary |

## Environment Variables

See `.env.example` for all required environment variables.

### Required for Gemini OAuth:
```env
GEMINI_CLIENT_ID=your-client-id
GEMINI_CLIENT_SECRET=your-client-secret
GEMINI_REDIRECT_URI=http://localhost:8002/v1/integrations/gemini/callback
```

To get Gemini OAuth credentials:
1. Go to https://exchange.gemini.com/settings/api
2. Create a new OAuth application
3. Set the redirect URI to match your configuration

## Frontend

A simple HTML/CSS/JS frontend is included in the `frontend/` directory.

To run:
```bash
cd frontend
python -m http.server 8080
# Open http://localhost:8080
```

## Security Features

- **Password Hashing**: bcrypt with configurable rounds
- **JWT Tokens**: Short-lived access tokens (15 min default)
- **Refresh Tokens**: Long-lived, stored as hashes, revocable
- **OAuth Token Encryption**: AES-GCM encryption for stored OAuth tokens
- **CSRF Protection**: State parameter for OAuth flows
- **Rate Limiting**: Configurable per-minute limits

## Project Structure

```
Altrion_backend/
├── services/
│   ├── api-gateway/          # API Gateway service
│   ├── auth-service/         # Authentication service
│   ├── integration-service/  # Exchange integrations
│   └── portfolio-service/    # Portfolio management
├── shared/
│   └── common/               # Shared utilities
├── frontend/                 # Simple HTML/JS frontend
├── docker-compose.yml        # Docker Compose config
├── .env.example              # Environment template
├── Makefile                  # Build/run commands
└── README.md                 # This file
```

## Make Commands

```bash
make help           # Show all commands
make install        # Install dependencies
make docker-up      # Start with Docker
make docker-down    # Stop Docker services
make docker-build   # Build Docker images
make logs           # View Docker logs
make clean          # Clean up volumes
```

## License

MIT
