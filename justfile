default:
    @just --list

setup:
    uv sync --locked
    npm ci --ignore-scripts
    ./scripts/tools.sh
    uv run --locked pre-commit install

lint:
    uv run --locked ruff check .
    uv run --locked ruff format --check .

format:
    uv run --locked ruff check --fix .
    uv run --locked ruff format .
    npm run format
    .local-tools/quality/shfmt -i 2 -w scripts/
    .local-tools/quality/tofu -chdir=infra/opentofu fmt -recursive

typecheck:
    uv run --locked ty check app tests migrations

lock:
    uv lock --check

test:
    uv run --locked pytest -q tests/unit

test-integration:
    ./scripts/test-db.sh uv run --locked pytest -q tests/integration

coverage:
    ./scripts/test-db.sh uv run --locked pytest -q --cov=app --cov-branch --cov-fail-under=90 --cov-report=term-missing --cov-report=xml --junitxml=junit.xml

infra:
    ./scripts/infra.sh

check: lock lint typecheck test
    npm run lint
    ./scripts/infra.sh --offline

dev:
    docker compose up -d --wait
    uv run --locked --env-file .env alembic upgrade head
    uv run --locked --env-file .env python -m app.ingestion.huggingface
    uv run --locked --env-file .env uvicorn app.main:app --reload

test-e2e: build
    ./scripts/test-image.sh

test-cluster: build
    ./scripts/tools.sh staging
    PATH="$PWD/.local-tools/quality:$PATH" ./scripts/cluster-test.sh model-atlas:dev

build:
    docker build -t model-atlas:dev .

deploy:
    ./scripts/deploy.sh

verify:
    kubectl --context "${ATLAS_PROFILE:-atlas-devops}" -n atlas rollout status deployment/catalog --timeout=180s
    kubectl --context "${ATLAS_PROFILE:-atlas-devops}" -n atlas get pods,svc,pvc,cronjob

clean:
    docker compose down
