# Centralised Crypto (CC)

> A unified, read-only crypto portfolio tracker that pulls balances, transactions, and on-chain holdings from multiple providers into one clean dashboard.

![Landing page](docs/images/landing.png)

**CC** consolidates your crypto activity across **Gemini**, **Coinbase**, and **MetaMask** behind a single login. Connect once via OAuth, API keys, or a wallet address, then review holdings, transaction history, and per-provider balances side-by-side without juggling tabs.

---

## What CC Does

- **One dashboard, every provider.** Aggregates holdings and transactions from Gemini (OAuth + API key), Coinbase (API key / CDP), and MetaMask (read-only wallet) into a single normalized view.
- **Read-only by design.** Trading and withdrawal scopes are off whenever possible — visibility stays high, blast radius stays small.
- **Encrypted at rest.** Provider tokens and API keys are stored with AES-GCM. JWT refresh tokens are stored as SHA-256 hashes and are revocable.
- **Live + historical.** Holdings are snapshotted with timestamps; transactions are deduped per provider.
- **AI assistant.** Built-in chatbot for live prices, portfolio analysis, top movers, and rebalancing prompts.

### Screens

| Login | Portfolio |
|---|---|
| ![Login](docs/images/login.png) | ![Portfolio dashboard](docs/images/portfolio.png) |

| Integrations |
|---|
| ![Wallet integrations](docs/images/integrations.png) |

---

## Architecture

CC is structured as **FastAPI microservices** behind a lightweight **API Gateway**. All external clients should talk to the gateway, which proxies requests to internal services.

```
┌───────────────────────────────────────────────────────────────────┐
│                         API Gateway (8000)                        │
│   Request ID · structured logging · CORS · rate limit · proxy     │
└───────────────────────────────────────────────────────────────────┘
                                    │
   ┌────────────┬─────────────┬─────┴───────┬─────────────┬───────────┐
   ▼            ▼             ▼             ▼             ▼           ▼
┌──────┐  ┌───────────┐  ┌──────────┐  ┌─────────┐  ┌──────────┐  ┌────────┐
│ Auth │  │Integration│  │Portfolio │  │ Gemini  │  │ Coinbase │  │MetaMask│
│ 8001 │  │   8002    │  │  8003    │  │  API    │  │   API    │  │  8006  │
│      │  │ (Gemini   │  │          │  │  8004   │  │  8005    │  │        │
│      │  │  OAuth)   │  │          │  │         │  │          │  │        │
└──────┘  └───────────┘  └──────────┘  └─────────┘  └──────────┘  └────────┘
```

### Services & default ports

| Service | URL | Role |
|---|---|---|
| Frontend | `http://localhost:5500` | Static HTML/JS (Python http.server) |
| API Gateway | `http://localhost:8000` | Reverse proxy + middleware |
| Auth | `http://localhost:8001` | Register / login / JWT issue + refresh |
| Integration (Gemini OAuth) | `http://localhost:8002` | OAuth flow + token storage + sync |
| Portfolio | `http://localhost:8003` | Holdings + transactions + summary |
| Gemini API key | `http://localhost:8004` | Read-only Gemini data fetch |
| Coinbase API key | `http://localhost:8005` | Read-only Coinbase data fetch (HMAC + CDP) |
| MetaMask | `http://localhost:8006` | Read-only EVM wallet snapshots |

---

## Tech Stack

- **Python** 3.11
- **FastAPI** + **uvicorn**
- **SQLAlchemy 2.x** (async) + **asyncpg** on **PostgreSQL** (Neon-hosted by default)
- **JWT** (PyJWT) for auth, **bcrypt** for password hashing
- **AES-GCM** (`cryptography`) for token/API-key encryption at rest
- **httpx** for outbound HTTP, **structlog** for logging
- **Docker + Docker Compose** for orchestration
- Plain HTML / vanilla JS frontend

---

## Installation

### Prerequisites

- **Python 3.11**
- **PostgreSQL** running locally **or** a hosted instance (Neon, Supabase, RDS, etc.) — the default `.env` points at Neon
- **Docker + Docker Compose** (only for Option A)
- A Gemini OAuth app and/or Coinbase API key if you want live data (read-only scopes recommended)

### 1. Clone

```bash
git clone https://github.com/gowhith/CENTRALISED_CRYPTO_PORTFOLIO.git
cd CENTRALISED_CRYPTO_PORTFOLIO
```

### 2. Configure environment

```bash
cp .env.example .env
# edit .env — fill in DATABASE_URL_*, JWT_SECRET, TOKEN_ENCRYPTION_KEY,
# INTERNAL_SERVICE_KEY, GEMINI_*, COINBASE_*, FRONTEND_URL, CORS_ORIGINS
```

Key fields:

- **All services share** `JWT_SECRET`, `JWT_ALGORITHM`, `JWT_ISSUER`.
- `TOKEN_ENCRYPTION_KEY` must be a **base64-encoded 32-byte key** (AES-GCM).
- `INTERNAL_SERVICE_KEY` protects service-to-service writes against the portfolio service.

### 3. Option A — Docker Compose (recommended)

```bash
docker compose up -d
docker compose logs -f
```

Useful URLs once it's up:

- Frontend: `http://localhost:5500`
- Gateway Swagger UI: `http://localhost:8000/docs`
- Gateway health: `http://localhost:8000/health`
- Aggregated service health: `http://localhost:8000/health/services`

### 3. Option B — Local development (no Docker)

```bash
python3.11 -m venv venv
source venv/bin/activate

# install all service deps
make install

# start every backend service + frontend
./scripts/run-local.sh
```

The script launches **auth**, **integration**, **portfolio**, **metamask**, and the **api-gateway**. Start the Gemini and Coinbase API services in extra terminals if you need them:

```bash
# from services/gemini-api-service
uvicorn app.main:app --host 0.0.0.0 --port 8004 --reload

# from services/coinbase-api-service
uvicorn app.main:app --host 0.0.0.0 --port 8005 --reload
```

Then serve the frontend:

```bash
cd frontend && python3 -m http.server 5500
```

Open `http://localhost:5500/login.html` and sign up.

---

## API Overview

All client traffic should go through the gateway:

| Base path | Routed to |
|---|---|
| `/v1/auth/*` | auth-service |
| `/v1/integrations/*` | integration-service |
| `/v1/portfolio/*` | portfolio-service |
| `/v1/gemini/*` | gemini-api-service |
| `/v1/coinbase/*` | coinbase-api-service |
| `/v1/metamask/*` | metamask-service |

### Key endpoints

**Auth**

- `POST /v1/auth/register`
- `POST /v1/auth/login`
- `POST /v1/auth/refresh`
- `POST /v1/auth/logout`
- `GET  /v1/auth/me`

**Portfolio**

- `GET /v1/portfolio/holdings`
- `GET /v1/portfolio/transactions`
- `GET /v1/portfolio/summary`

**Gemini OAuth**

- `GET  /v1/integrations/gemini/connect`
- `GET  /v1/integrations/gemini/callback`
- `GET  /v1/integrations/accounts`
- `POST /v1/integrations/accounts/{account_id}/sync`

**Gemini API key**

- `POST /v1/gemini/api-key/connect`
- `GET  /v1/gemini/balances`
- `GET  /v1/gemini/trades`
- `POST /v1/gemini/sync`

**Coinbase API key**

- `POST /v1/coinbase/api-key/connect`
- `GET  /v1/coinbase/accounts`
- `GET  /v1/coinbase/transactions`
- `POST /v1/coinbase/sync`

---

## Gemini OAuth Setup

Register your redirect URI in Gemini's OAuth app settings (`https://exchange.gemini.com/settings/api`).

Typical local callback:

```
http://localhost:8002/v1/integrations/gemini/callback
```

Scopes the app requests: `history:read, account:read, orders:read, payments:read, balances:read`. The scope set in the code must match the scopes registered in the Gemini dashboard exactly.

### Cloudflare tunnel (optional)

For a public callback URL during development, point a tunnel at the integration service:

```bash
./scripts/setup-cloudflare-tunnel.sh
cloudflared tunnel --config ~/.cloudflared/config-cc.yml run
```

The integration service builds its effective callback from `TUNNEL_URL` when set.

---

## Data Flow

1. **Client → API Gateway** with a bearer JWT.
2. **Auth** issues access + refresh tokens; refresh tokens are stored as SHA-256 hashes and are revocable.
3. **Integration services** complete OAuth or store API keys (encrypted with AES-GCM).
4. **Sync** normalizes balances and trades into a common schema and pushes them to the portfolio service over the internal upsert endpoint (authenticated via `INTERNAL_SERVICE_KEY`).
5. **Portfolio** stores holdings as timestamped snapshots (`as_of`) and transactions with provider-based dedupe.

---

## Security

- Password hashing: **bcrypt**
- JWT access tokens: short-lived
- JWT refresh tokens: long-lived, stored hashed (SHA-256), revocable
- Provider tokens & API keys: encrypted at rest with **AES-GCM**
- OAuth CSRF protection via `state` parameter with TTL
- Service-to-service writes gated by `INTERNAL_SERVICE_KEY`
- Operational middleware: request IDs (`X-Request-ID`), structured request logging, in-memory rate limiting

---

## Project Structure

```
CENTRALISED_CRYPTO_PORTFOLIO/
├── frontend/                       # Static HTML/JS frontend (served on :5500)
├── services/
│   ├── api-gateway/                # Reverse proxy + middleware (:8000)
│   ├── auth-service/               # Register/login/JWT (:8001)
│   ├── gemini_integration-service/ # Gemini OAuth flow (:8002)
│   ├── portfolio-service/          # Holdings & transactions (:8003)
│   ├── gemini-api-service/         # Gemini API-key read-only (:8004)
│   ├── coinbase-api-service/       # Coinbase API-key read-only (:8005)
│   ├── metamask-service/           # MetaMask read-only (:8006)
│   └── chatbot-service/            # AI assistant
├── shared/common/                  # middleware, security, exceptions, db helpers
├── scripts/
│   ├── run-local.sh
│   └── setup-cloudflare-tunnel.sh
├── docs/
│   └── images/                     # screenshots used in this README
├── docker-compose.yml
├── docker-compose.cloud.yml
├── .env.example
└── Makefile
```

---

## Make Commands

```bash
make help          # show all targets
make install       # install service deps
make dev           # run all services locally
make docker-up     # start docker compose stack
make docker-down   # stop docker compose stack
make docker-build  # rebuild images
make logs          # tail docker logs
make clean         # docker compose down -v + prune
```

---

## Known Limitations

- The gateway's `RateLimitMiddleware` is **in-memory** and not shared across replicas — replace with Redis-backed limiting before scaling out.
- There is some overlap between `gemini_integration-service` and `gemini-api-service`. If you want a single source of truth, consolidate them.
- Internal write endpoints rely on `INTERNAL_SERVICE_KEY`; in production, terminate that traffic on a private network and consider mTLS.

---

## License

MIT.
