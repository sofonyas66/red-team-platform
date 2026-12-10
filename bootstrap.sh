#!/usr/bin/env bash
# =============================================================================
# ETHIO-RTAP — Bootstrap Script (Docker-only)
# One-shot setup for a fresh clone: builds and starts all services in Docker,
# applies database migrations, and seeds the test admin user.
# Safe to re-run; migrations and seeding are idempotent.
#
# No host Python/venv/pnpm is used or required. Everything — backend (Python,
# torch CPU wheel, FastAPI), frontend (Next.js standalone build), Postgres,
# Neo4j, and Qdrant — runs as Docker containers, matching how this project is
# actually run day to day.
# =============================================================================

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_ROOT"

log()  { echo -e "${BLUE}[bootstrap]${NC} $*"; }
ok()   { echo -e "${GREEN}[ok]${NC} $*"; }
warn() { echo -e "${YELLOW}[warn]${NC} $*"; }
err()  { echo -e "${RED}[err]${NC} $*"; }

# -----------------------------------------------------------------------------
# 0. Prerequisites check
# -----------------------------------------------------------------------------
log "Checking prerequisites..."

if ! command -v docker &>/dev/null; then
    err "Missing: docker — please install it first"
    exit 1
fi

if ! docker info &>/dev/null; then
    err "Docker daemon not running. Start Docker Desktop / docker service."
    exit 1
fi

ok "Prerequisites satisfied"

# -----------------------------------------------------------------------------
# 1. Environment file (.env) — interactive if missing
# -----------------------------------------------------------------------------
ENV_FILE="$REPO_ROOT/.env"
ADMIN_PW=""
if [[ ! -f "$ENV_FILE" ]]; then
    log "No .env found — creating interactively"
    cp "$REPO_ROOT/.env.example" "$ENV_FILE"

    if grep -q '^JWT_SECRET_KEY=$' "$ENV_FILE"; then
        read -rp "JWT_SECRET_KEY (press Enter to auto-generate for dev): " jwt_key
        if [[ -z "$jwt_key" ]]; then
            jwt_key=$(openssl rand -base64 48 | tr -d '\n')
            log "Generated JWT_SECRET_KEY"
        fi
        sed -i "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=$jwt_key|" "$ENV_FILE"
    fi

    read -rp "LLM provider URL (e.g. http://localhost:3001/v1 for a local gateway, or OpenAI-compatible). Press Enter to skip: " llm_url
    if [[ -n "$llm_url" ]]; then
        read -rp "LLM_API_KEY (can be a dummy value for a local gateway): " llm_key
        read -rp "LLM_MODEL_NAME (e.g. llama3.1, gpt-4o-mini, or 'auto:fast'): " llm_model
        sed -i "s|^LLM_BASE_URL=.*|LLM_BASE_URL=$llm_url|" "$ENV_FILE"
        sed -i "s|^LLM_API_KEY=.*|LLM_API_KEY=$llm_key|" "$ENV_FILE"
        sed -i "s|^LLM_MODEL_NAME=.*|LLM_MODEL_NAME=$llm_model|" "$ENV_FILE"
    fi

    ok ".env written to $ENV_FILE"
else
    ok ".env already exists — skipping interactive setup"
fi

# Admin password is always asked (not stored in .env), since it's needed below
# to seed/update the test-admin@example.com user regardless of whether .env
# already existed.
read -rsp "Password for test-admin@example.com (RTAP_ADMIN_PW): " ADMIN_PW
echo
if [[ -z "$ADMIN_PW" ]]; then
    err "RTAP_ADMIN_PW cannot be empty"
    exit 1
fi

# -----------------------------------------------------------------------------
# 2. Build and start all services
# -----------------------------------------------------------------------------
log "Building and starting all services (postgres, neo4j, qdrant, backend, frontend)..."
log "This can take a while on first run — large downloads (torch, next) are involved."
docker compose up -d --build

log "Waiting for services to report healthy/up..."
for svc in postgres neo4j qdrant backend frontend; do
    log "  Waiting for $svc..."
    up=false
    for i in {1..60}; do
        if docker compose ps "$svc" 2>/dev/null | grep -q "healthy\|Up"; then
            up=true
            break
        fi
        sleep 2
    done
    if [[ "$up" == true ]]; then
        ok "$svc is up"
    else
        warn "$svc did not report up within the wait window — check 'docker compose logs $svc'"
    fi
done

# -----------------------------------------------------------------------------
# 3. Database migrations (Alembic) — run inside the backend container
# -----------------------------------------------------------------------------
log "Running database migrations (alembic upgrade head)..."
docker compose exec -T backend alembic upgrade head
ok "Migrations applied"

# -----------------------------------------------------------------------------
# 4. Seed test user — run inside the backend container
# -----------------------------------------------------------------------------
log "Seeding test user (test-admin@example.com)..."
docker compose exec -T -e RTAP_ADMIN_PW="$ADMIN_PW" backend python seed_test_user.py
ok "Test user created/updated"

# -----------------------------------------------------------------------------
# 5. Done
# -----------------------------------------------------------------------------
echo
echo "============================================================================="
echo "Setup complete."
echo "  Frontend: http://localhost:3000  (login: test-admin@example.com)"
echo "  Backend:  http://localhost:8000"
echo "  Neo4j:    http://localhost:7474"
echo "============================================================================="
echo
log "All services are running in the background via Docker Compose."
log "Useful commands:"
echo "  docker compose ps                 # check status"
echo "  docker compose logs -f backend    # follow backend logs"
echo "  docker compose logs -f frontend   # follow frontend logs"
echo "  docker compose down               # stop everything"
echo "  docker compose up -d --build      # rebuild + restart after code changes"
