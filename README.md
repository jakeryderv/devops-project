# Model Atlas

A searchable model registry built with FastAPI and PostgreSQL. For local development,
install uv, Docker and Docker Compose. Run these commands from a fresh clone in Bash.

```bash
uv sync --locked
(umask 077 && printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env)
docker compose up -d --wait
uv run --env-file .env alembic upgrade head
docker compose exec -T db createdb -U atlas atlas_test  # once per volume
DB_NAME=atlas_test uv run --env-file .env alembic upgrade head
uv run --env-file .env pytest -q
uv run ruff check .
uv run ruff format --check .
uv run ty check app
uv run --env-file .env uvicorn app.main:app
```

Use http://127.0.0.1:8000/docs for the interactive API. Keep the generated password
for the life of the local volume. Stop PostgreSQL with `docker compose down`.

## Import model metadata

After migration, run `uv run --env-file .env python -m app.ingestion.huggingface`
to seed 35 records offline. Append one or more identifiers such as
`openai/whisper-tiny` to refresh from the public Hugging Face Hub API.
The seed contains selected registry fields, source revisions and retrieval dates.
Newer snapshots replace older metadata by registry ID. Manual records with the
same organization and name are protected by a unique constraint.
Input and output tags describe the primary task only. Safetensors counts may
cover just one component. Missing specifications remain unknown.
