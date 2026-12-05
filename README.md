# AI Chatbot API — FastAPI, PostgreSQL & JWT

[![Chatbot API Tests](https://github.com/surajkasrung19/ai-chatbot-api/actions/workflows/tests.yml/badge.svg)](https://github.com/surajkasrung19/ai-chatbot-api/actions/workflows/tests.yml)

A backend-focused AI chatbot built with **Python 3.13, FastAPI, async SQLAlchemy, PostgreSQL, Alembic, and JWT authentication**. It supports conversation persistence, REST and authenticated WebSocket chat, plus either rule-based responses or Groq's OpenAI-compatible API.

> **Status:** Local development and demonstration project. It is not approved for public production deployment. See [Security and limitations](#security-and-limitations).

## Features

- Register and log in with hashed passwords (Argon2) and 30-minute JWT access tokens.
- Authorize access to conversation history based on the authenticated user's ID.
- Create, continue, retrieve, and delete persistent conversations.
- Store ordered user and assistant messages in PostgreSQL, with Alembic migrations.
- Chat via REST or WebSocket; WebSocket clients authenticate before sending messages.
- Switch between a rule-based responder and Groq (`openai/gpt-oss-20b`) via configuration.
- Validate requests with Pydantic, handle provider failures, and reject invalid configuration at startup.
- Run pytest with isolated SQLite test databases and mocked AI responses; verify CI on GitHub Actions.
- Run locally through Docker Compose with PostgreSQL persistence and a non-root API container.

## Technology

| Area | Technology |
| --- | --- |
| Backend | Python 3.13, FastAPI, Uvicorn, Pydantic |
| Database | PostgreSQL 17, SQLAlchemy async ORM, asyncpg, Alembic |
| Authentication | JWT (PyJWT), Argon2 (pwdlib) |
| AI providers | Rule-based responder or Groq through OpenAI-compatible SDK |
| Realtime | WebSocket |
| Testing | pytest, HTTPX / TestClient, SQLite / aiosqlite |
| Operations | Docker Compose, Docker Scout, GitHub Actions |

## High-level architecture

```text
REST / WebSocket client
        |
        v
FastAPI routes --> JWT authentication / conversation owner checks
        |
        v
Async chat service --> rule-based or Groq responder
        |
        v
SQLAlchemy repository --> PostgreSQL conversations + messages
```

The repository uses row-level locking for competing writes to the same conversation. Simultaneous AI responses can still be generated against the same earlier context; database write serialization does not guarantee response-context serialization.

## Project structure

```text
app/
  auth_routes.py        # Registration and login
  core/config.py        # Startup configuration validation
  db/                   # SQLAlchemy models, sessions, repositories
  routes.py             # REST and WebSocket endpoints
  services/             # Chat and provider implementations, JWT helpers
  main.py               # FastAPI application and lifespan
migrations/             # Alembic database migrations
scripts/                # WebSocket and concurrency demonstration clients
tests/                  # Isolated unit / API / security tests
Dockerfile
docker-compose.yml
alembic.ini
requirements.txt
.env.example
```

## Configuration

Copy `.env.example` to `.env` and configure the following private values (do not commit `.env`):

```dotenv
APP_ENV=development
CHATBOT_PROVIDER=rule-based
JWT_SECRET_KEY=GENERATE_A_RANDOM_64_CHARACTER_SECRET

POSTGRES_USER=chatbot_user
POSTGRES_PASSWORD=USE_A_PRIVATE_DATABASE_PASSWORD
POSTGRES_DB=chatbot_db

# For Alembic / Python executed in Windows PowerShell:
DATABASE_URL=postgresql+asyncpg://chatbot_user:USE_A_PRIVATE_DATABASE_PASSWORD@127.0.0.1:5433/chatbot_db

# Only needed if CHATBOT_PROVIDER=groq:
GROQ_MODEL=openai/gpt-oss-20b
GROQ_API_KEY=
```

Generate a strong JWT secret locally:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

`POSTGRES_PASSWORD` in Compose and `DATABASE_URL` must match the initialized database role password. If the password contains reserved URL characters, URL-encode them in `DATABASE_URL`. The Docker API container uses the internal hostname `db:5432` through the Compose configuration, while Windows uses `127.0.0.1:5433`.

Changing `POSTGRES_PASSWORD` in `.env` does not automatically change an existing PostgreSQL role password in a persistent Docker volume.

## Run with Docker Compose

**Prerequisite:** Docker Desktop running with Linux containers.

From the repository root, after creating `.env`:

```powershell
docker compose up -d db
docker compose build --pull chatbot-api
# Apply Alembic migrations inside the container using its database URL:
docker compose run --rm chatbot-api python -m alembic upgrade head
docker compose up -d chatbot-api
docker compose ps
```

The application runs at **http://127.0.0.1:8000**, with Swagger UI at **http://127.0.0.1:8000/docs**. PostgreSQL is published only on `127.0.0.1:5433`. Database data resides in a named Docker volume.

Inspect logs and stop without deleting data:

```powershell
docker compose logs --tail=50 chatbot-api
docker compose down
```

**Never run `docker compose down -v` unless you deliberately want to delete the database volume.**

## Run with local Python

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
# Start Docker PostgreSQL, then apply the host-side migration:
docker compose up -d db
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
```

Use your `.env` host-side database URL pointing to port `5433`.

## API reference

| Method | Path | Authentication | Purpose |
| --- | --- | --- | --- |
| POST | `/auth/register` | Public | Register an account |
| POST | `/auth/login` | Public | Receive a JWT bearer token |
| POST | `/chat` | Bearer token | Create or continue a conversation |
| GET | `/conversations/{conversation_id}` | Bearer token | Read your conversation history |
| DELETE | `/conversations/{conversation_id}` | Bearer token | Delete your conversation |
| WS | `/ws/{client_id}` | First-message JWT | Real-time chat |
| GET | `/healthcheck` | Public | Process health status (not DB readiness) |
| GET | `/info` | Public | API metadata |

Unknown or non-owned conversations return `404`. Invalid or missing access tokens return `401` for protected REST endpoints. `POST /chat` accepts a trimmed message between 1 and 1,000 characters.

### PowerShell authentication and chat example

```powershell
$base = 'http://127.0.0.1:8000'
$creds = @{ username = 'demo_user'; password = 'ExampleLocalPassword123!' } | ConvertTo-Json

Invoke-RestMethod -Uri "$base/auth/register" -Method Post -ContentType 'application/json' -Body $creds
$login = Invoke-RestMethod -Uri "$base/auth/login" -Method Post -ContentType 'application/json' -Body $creds
$headers = @{ Authorization = "Bearer $($login.access_token)" }

$payload = @{ message = 'Explain Python decorators.' } | ConvertTo-Json
$chat = Invoke-RestMethod -Uri "$base/chat" -Method Post -Headers $headers -ContentType 'application/json' -Body $payload
$chat.message.content

# Continue the conversation:
$next = @{ message = 'Show an example.'; conversation_id = $chat.conversation_id } | ConvertTo-Json
Invoke-RestMethod -Uri "$base/chat" -Method Post -Headers $headers -ContentType 'application/json' -Body $next
```

If the account already exists, use a different test username or log in. Do not print or share actual JWT tokens in screenshots.

### WebSocket demo

A WebSocket connection must first send `{"type":"auth","token":"<access-token>"}`; the server responds with `{"type":"auth_ok"}`. After authentication, send messages in the same format used by `POST /chat`.

```powershell
$env:CHATBOT_ACCESS_TOKEN = $login.access_token
python scripts/websocket_client.py
Remove-Item Env:CHATBOT_ACCESS_TOKEN
```

This token environment variable is for the demo client; do not commit tokens to source control.

## Automated testing and CI

```powershell
python -m pytest -v
python -m pytest -v --cov=app --cov-report=term-missing
```

The tests run against isolated SQLite databases and use a rule-based test responder, without requiring Groq calls or a running production database. The GitHub Actions workflow executes the pytest suite on pull requests into `main` and pushes to `main`.

Optional live concurrency demonstration (requires the running Docker API and a valid access token):

```powershell
$env:CHATBOT_ACCESS_TOKEN = $login.access_token
python scripts/test_concurrency.py
Remove-Item Env:CHATBOT_ACCESS_TOKEN
```

## Security and limitations

- JWT authentication, Argon2 password hashing, user-owned conversations, and startup configuration validation are implemented.
- Docker runs the API as a non-root user and publishes development ports only to localhost; Docker Compose `.env` is for local development, not production secret management.
- **Outstanding image vulnerabilities:** Docker Scout reported **nine fixable high-severity findings** in `msgpack`, `urllib3`, `setuptools`, and Debian OpenSSL as of **December 5, 2026**. Remediation, rescanning, and verification are required before public deployment.
- No login or registration rate limiting; no production reverse proxy / TLS configuration, account verification, refresh-token or token-revocation flow, or multi-instance WebSocket coordination.
- `GET /healthcheck` confirms application responsiveness, not database health or readiness.
- Existing conversations created before ownership migration remain unassigned and are not accessible to new user accounts.
- Supply-chain attestations and license review need completion before distributing a production image.
- This is a learning and demonstration project and is **not presently production-ready**.

## Development workflow

Create a feature branch, implement and test changes, open a PR, confirm GitHub Actions passes, then merge into `main`. Deploying this project to the public internet is intentionally out of scope until the security limitations are resolved.