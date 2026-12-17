#!/usr/bin/env bash
# Exercise the actual scanned image with a private, disposable PostgreSQL instance.
set -euo pipefail
image=${1:-model-atlas:dev}
network=$(docker network create "atlas-test-$BASHPID")
cleanup() {
  if [[ -n ${web:-} ]]; then
    docker logs --tail 30 "$web" || true
    docker stop "$web" >/dev/null || true
  fi
  if [[ -n ${db:-} ]]; then docker stop "$db" >/dev/null || true; fi
  docker network rm "$network" >/dev/null
}
trap cleanup EXIT
POSTGRES_PASSWORD=$(openssl rand -hex 24)
export POSTGRES_PASSWORD
db=$(docker run -d --rm --network "$network" --network-alias db --tmpfs /var/lib/postgresql \
  -e POSTGRES_PASSWORD -e POSTGRES_USER=atlas -e POSTGRES_DB=atlas postgres:18.6-alpine)
for ((i = 0; i < 30; i++)); do
  if docker exec "$db" pg_isready -h 127.0.0.1 -U atlas >/dev/null; then break; fi
  sleep 1
done
opts=(--network "$network" --read-only --cap-drop ALL --security-opt no-new-privileges
  -e POSTGRES_PASSWORD -e DB_HOST=db -e DB_PORT=5432)
run_image() {
  docker run --rm "${opts[@]}" "$image" "$@"
}
[[ $(run_image id -u) == 10001 ]]
run_image alembic upgrade 01577ca2367c
docker exec -i "$db" psql -v ON_ERROR_STOP=1 -U atlas <<'SQL'
INSERT INTO organizations (name) VALUES ('Migration test');
INSERT INTO models (organization,name,description,access,specs)
VALUES ('Migration test','Pre-upgrade record','','unknown','{}');
SQL
run_image alembic upgrade head
run_image alembic check
run_image python -m app.ingestion.huggingface
web=$(docker run --rm -d "${opts[@]}" -p 127.0.0.1::8000 "$image")
unset POSTGRES_PASSWORD
BASE_URL="http://$(docker port "$web" 8000/tcp)"
export BASE_URL
curl -fsS --retry 15 --retry-all-errors --retry-delay 1 "$BASE_URL/ready"
curl -fsS "$BASE_URL/healthz"
curl -fsS "$BASE_URL/api/models" | jq -e 'length == 301 and any(.[]; .name == "Pre-upgrade record")'
npm test
