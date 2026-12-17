#!/usr/bin/env bash
# A private, temporary database for one test command. Never reuse the dev volume.
set -euo pipefail
POSTGRES_PASSWORD=$(openssl rand -hex 24)
export POSTGRES_PASSWORD DB_NAME=atlas_test DB_HOST=127.0.0.1
cid=$(docker run --rm -d --tmpfs /var/lib/postgresql -p 127.0.0.1::5432 \
  -e POSTGRES_PASSWORD -e POSTGRES_USER=atlas -e POSTGRES_DB=atlas_test postgres:18.6-alpine)
trap 'docker stop "$cid" >/dev/null' EXIT
DB_PORT=$(docker port "$cid" 5432/tcp | cut -d: -f2)
export DB_PORT
for ((i = 0; i < 30; i++)); do
  if docker exec "$cid" pg_isready -h 127.0.0.1 -U atlas -d atlas_test >/dev/null; then
    uv run --locked alembic upgrade head
    uv run --locked alembic check
    "$@"
    exit 0
  fi
  sleep 1
done
echo "Test database did not become ready" >&2
exit 1
