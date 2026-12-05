#!/bin/bash
# Developer build: stop what scripts/start.sh started. Add --all to stop PostgreSQL, Redis and Mailpit too.
# Data stays: the Docker volume, the SQLite files and logs/ are kept.
cd "$(dirname "$0")/.."
for name in mystery kitchen quiz gateway web; do
  if [ -f data/$name.pid ]; then
    kill "$(cat data/$name.pid)" 2>/dev/null
    rm -f data/$name.pid
  fi
done
# `uv run` leaves its uvicorn child behind when killed, so also stop whatever listens on our ports.
for port in 8301 8302 8303 8300 3100; do
  pids=$(lsof -ti tcp:$port -sTCP:LISTEN 2>/dev/null) || true
  for pid in $pids; do
    # never touch Docker's port forwarder (the Docker arcade): only our own uvicorn / node processes
    case "$(ps -o comm= -p "$pid")" in *python*|*node*|*uvicorn*) kill "$pid" 2>/dev/null;; esac
  done
done
if [ "${1:-}" = "--all" ]; then
  docker stop ai-arcade-dev-postgres ai-arcade-dev-redis ai-arcade-dev-mailpit >/dev/null 2>&1
  echo "Stopped the arcade, PostgreSQL, Redis and Mailpit."
else
  echo "Stopped the arcade. (PostgreSQL, Redis and Mailpit keep running; scripts/stop.sh --all stops them.)"
fi
