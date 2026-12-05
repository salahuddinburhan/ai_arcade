#!/bin/bash
# Developer build, step 2: start the three games, the gateway and the arcade pages in the background.
# Logs go to logs/<service>.out. Stop everything with scripts/stop.sh. Run scripts/setup.sh first.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "No .env. Run scripts/setup.sh first." >&2; exit 1; }
mkdir -p logs data
for name in ai-arcade-dev-postgres ai-arcade-dev-redis ai-arcade-dev-mailpit; do
  docker start "$name" >/dev/null 2>&1 || true
done

port_busy() { lsof -ti tcp:$1 -sTCP:LISTEN >/dev/null 2>&1; }
for port in 8301 8302 8303 8300 3100; do
  if port_busy $port; then
    echo "Port $port is in use. Run scripts/stop.sh (or 'docker compose down' if the Docker arcade is running)." >&2
    exit 1
  fi
done

start() {   # name, port, command...
  local name=$1 port=$2; shift 2
  nohup "$@" > logs/$name.out 2>&1 &
  echo $! > data/$name.pid
}
for game in mystery:8301 kitchen:8302 quiz:8303 gateway:8300; do
  n=${game%%:*}; p=${game##*:}
  start $n $p uv run --project $n python -m uvicorn $n.main:app --host 127.0.0.1 --port $p --no-access-log
done
HOST=127.0.0.1 PORT=3100 nohup node web/.output/server/index.mjs > logs/web.out 2>&1 &
echo $! > data/web.pid

# Wait for every part: the games load their AI frameworks (CrewAI is the slowest) after the page is up.
HEALTH="http://127.0.0.1:8301/health http://127.0.0.1:8302/health http://127.0.0.1:8303/health
http://127.0.0.1:8300/health http://127.0.0.1:3100/api/health"
printf "Starting"
for i in $(seq 180); do
  ready=yes
  for url in $HEALTH; do curl -sf "$url" >/dev/null || { ready=no; break; }; done
  if [ $ready = yes ]; then
    echo; echo "AI Arcade is running at http://127.0.0.1:3100  (stop: scripts/stop.sh)"; exit 0
  fi
  printf "."; sleep 1
done
echo; echo "The arcade did not start in 3 minutes. See logs/*.out" >&2
exit 1
