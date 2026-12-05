#!/bin/bash
# Developer build, step 1: check the tools, make each service's venv, install the pages, write .env with
# fresh secrets (if there is none), and start PostgreSQL, Redis and Mailpit in Docker.
# Run from the project folder: scripts/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."

fail() { echo "SETUP FAILED: $*" >&2; exit 1; }
command -v uv >/dev/null || fail "uv is missing. Install it: curl -LsSf https://astral.sh/uv/install.sh | sh"
uv python find 3.13 >/dev/null 2>&1 || uv python install 3.13
command -v node >/dev/null || fail "Node.js is missing. Install Node 22 LTS from nodejs.org"
major=$(node -p 'process.versions.node.split(".")[0]')
[ "$major" -ge 20 ] || fail "Node.js $major is too old. Install Node 22 LTS"
command -v docker >/dev/null || fail "Docker is missing. Install Docker Desktop"
docker info >/dev/null 2>&1 || fail "Docker is not running. Start Docker Desktop and wait until it is ready"
command -v openssl >/dev/null || fail "openssl is missing"

echo "== Python environments (one per service)"
for service in gateway mystery kitchen quiz; do uv sync --project $service; done

echo "== Arcade pages"
(cd web && npm ci && npm run build)

if [ ! -f .env ]; then
  echo "== .env (fresh secrets)"
  PG=$(openssl rand -hex 24)
  cat > .env <<ENV
LLM_PROVIDER=fake
DATABASE_URL=postgresql+psycopg://arcade:$PG@127.0.0.1:5432/arcade
POSTGRES_PASSWORD=$PG
REDIS_URL=redis://127.0.0.1:6379/0
JWT_SECRET=$(openssl rand -hex 32)
INTERNAL_SECRET=$(openssl rand -hex 32)
SITE_URL=http://127.0.0.1:3100
SMTP_HOST=127.0.0.1
SMTP_PORT=1025
MYSTERY_URL=http://127.0.0.1:8301
MYSTERY_DB_PATH=mystery.sqlite
KITCHEN_URL=http://127.0.0.1:8302
KITCHEN_DB_PATH=kitchen.sqlite
QUIZ_URL=http://127.0.0.1:8303
QUIZ_DB_PATH=quiz.sqlite
ENV
  chmod 600 .env
else
  echo "== .env already exists: left as it is"
fi

value() { grep -E "^$1=" .env | tail -1 | cut -d= -f2-; }
PG=$(value POSTGRES_PASSWORD)
[ -n "$PG" ] || fail ".env has no POSTGRES_PASSWORD. Add one: POSTGRES_PASSWORD=\$(openssl rand -hex 24)"

echo "== PostgreSQL, Redis and Mailpit in Docker"
start_container() {   # name, then docker run arguments
  local name=$1; shift
  if docker ps -a --format '{{.Names}}' | grep -qx "$name"; then
    docker start "$name" >/dev/null
  else
    docker run -d --name "$name" "$@" >/dev/null
  fi
  echo "   $name running"
}
start_container ai-arcade-dev-postgres -p 127.0.0.1:5432:5432 -e POSTGRES_USER=arcade -e POSTGRES_DB=arcade \
  -e POSTGRES_PASSWORD="$PG" -v ai-arcade-dev-pg:/var/lib/postgresql/data postgres:16-alpine
start_container ai-arcade-dev-redis -p 127.0.0.1:6379:6379 redis:7-alpine
start_container ai-arcade-dev-mailpit -p 127.0.0.1:1025:1025 -p 127.0.0.1:8025:8025 axllent/mailpit
for i in $(seq 60); do
  docker exec ai-arcade-dev-postgres pg_isready -U arcade -d arcade >/dev/null 2>&1 && break
  [ "$i" = 60 ] && fail "PostgreSQL did not become ready. See: docker logs ai-arcade-dev-postgres"
  sleep 1
done

echo
echo "Set up. Start the arcade with: scripts/start.sh   (mail you send shows at http://127.0.0.1:8025)"
