# Model Atlas

Search and filter a catalog of 300 models across 39 primary tasks, compare specifications and reported benchmark results, or register a model. The app serves HTML and JSON from FastAPI with shared PostgreSQL storage. It hosts metadata only. No GPU, Hugging Face account or paid cloud resources are needed.

[Technical report](REPORT.pdf) · [17 milestone screenshots](evidence/) · [GitHub Actions](https://github.com/jakeryderv/devops-project/actions/workflows/ci.yml) · [Published images](https://github.com/users/jakeryderv/packages/container/package/model-atlas-sdi4213)

![Model Atlas on the fresh cluster](docs/catalog.png)

## Explore the catalog

Start with **Tasks** for a guide to each task, its inputs and outputs, and ways to evaluate it. **Datasets** distinguishes training, pretraining, fine-tuning, evaluation and general model card references. **Benchmarks** links reported results to model profiles and sources.

For a comparison, search for `whisper-tiny`, select **Compare with another model**, and choose `openai / whisper-base`. Switch between the clean and other LibriSpeech test sets. Lower word error rate is better. The comparison chart only groups supported measures with matching task, dataset, reported settings, source type and units. Hardware and preprocessing can still differ. Other scores remain available on the individual profiles.

![Whisper comparison on the other test split](docs/compare.png)

## Reproduce the Kubernetes deployment

The tested host is Linux x86-64. Use Bash, Git, curl, OpenSSL, jq, Docker Engine 29.10.2, Minikube 1.39.0, kubectl 1.36.0 and OpenTofu 1.13.9. Allow three CPUs, 4 GiB of memory for the cluster, and internet access for image and provider downloads. Commands below use one Bash shell. Run them from a fresh clone. Choose a new profile if the name is already in use.

```bash
git clone https://github.com/jakeryderv/devops-project.git
cd devops-project
export ATLAS_PROFILE=atlas-devops
mkdir -p .local-tools
export KUBECONFIG="$PWD/.local-tools/kubeconfig"
export MINIKUBE_HOME="$PWD/.local-tools/minikube-home"
export TF_VAR_kubeconfig="$KUBECONFIG" TF_VAR_profile="$ATLAS_PROFILE"
docker version
kubectl version --client
minikube start -p "$ATLAS_PROFILE" --driver=docker --kubernetes-version=v1.36.0 \
  --cpus=3 --memory=4096 --addons=metrics-server
kubectl wait --for=condition=Ready nodes --all --timeout=180s
kubectl get nodes
kubectl get storageclass
```

### Provision the namespace and resource quota

OpenTofu manages the `atlas` namespace and `catalog-budget` quota in [infra/opentofu](infra/opentofu). Review the two planned resources and confirm apply. The quota caps pods, requested CPU, memory and storage. Local state is ignored by Git. Keep it until cleanup.

```bash
tofu -chdir=infra/opentofu init
tofu -chdir=infra/opentofu validate
tofu -chdir=infra/opentofu plan
tofu -chdir=infra/opentofu apply
kubectl -n atlas get quota
```

### Deploy and verify

```bash
image=ghcr.io/jakeryderv/model-atlas-sdi4213:eb0011a8a11d9806ac67933dd7fa26c12c7898cb
docker pull "$image"
./scripts/deploy.sh
kubectl -n atlas get pods,svc,pvc
kubectl -n atlas rollout status deployment/catalog
kubectl -n atlas logs job/catalog-init
base="http://$(minikube -p "$ATLAS_PROFILE" ip):30080"
echo "$base"
curl -fsS "$base/healthz"
curl -fsS "$base/ready"
curl -fsS "$base/api/models" | jq length
```

Open the printed URL for the directory and append `/docs` for the API. Expect two ready web replicas, one ready database, a completed Job, a bound claim and 300 initial records. If the host cannot route to the node, run `kubectl -n atlas port-forward svc/catalog 8080:80` and open http://localhost:8080. Use the NodePort for the availability test.

The host pull verifies access. Minikube pulls the same pinned SHA from GHCR. To promote a new tested image, change the tag in [k8s/kustomization.yaml](k8s/kustomization.yaml) and rerun the deployment script. Each run waits for PostgreSQL and recreates the migration and seed Job. Existing records survive. Only use this unauthenticated demo on a trusted local network.

The script generates a random database password with OpenSSL and pipes it directly to `kubectl create secret` for the first deployment. It reuses the Secret on subsequent deployments. The [template](k8s/secret-template.yaml) documents the key and is excluded from Kustomize. Never apply the placeholder or commit a real password, encoded value, connection string or kubeconfig. Keep the original Secret while using the PVC.

### Check the refresh schedule

The [CronJob](k8s/refresh.yaml) updates 30 registry entries at 03:15 UTC each day. With the default batch size, the schedule covers the seed in ten days. Scheduled runs cannot overlap. Each update commits separately so a failed fetch leaves the previous snapshot available. The Job exits with a failure if any fetch fails. To try today's batch immediately with internet access, run

```bash
kubectl -n atlas get cronjob catalog-refresh
job="refresh-$(date +%s)"
kubectl -n atlas create job --from=cronjob/catalog-refresh "$job"
kubectl -n atlas wait --for=condition=complete "job/$job" --timeout=900s
kubectl -n atlas logs "job/$job"
```

## Verify recovery

Create a uniquely named record before deleting any pod. Use a new name on repeat runs.

```bash
curl -fsS "$base/api/models" -H 'Content-Type: application/json' \
  -d '{"name":"Atlas-v2-4213","organization":"Recovery Lab","inputs":["image"],"outputs":["text"]}' | jq
kubectl -n atlas get pvc
./scripts/availability.sh
kubectl -n atlas get deployment catalog
kubectl -n atlas get pods -l app=postgres
kubectl -n atlas delete pod -l app=postgres
kubectl -n atlas rollout status deployment/postgres --timeout=120s
kubectl -n atlas wait --for=condition=Ready pod -l app=catalog --timeout=90s
kubectl -n atlas get pods -l app=postgres
curl -fsS --retry 10 --retry-all-errors "$base/api/models?q=Atlas-v2-4213" | jq
kubectl -n atlas logs -l app=catalog --tail=30
kubectl -n atlas describe pod -l app=catalog
kubectl -n atlas top pods
```

The script sends 60 requests to the Service while deleting one web pod. Check the replacement name and two ready replicas. During the separate database restart expect temporary unavailability. Compare record IDs after recovery. In Events, a refused connection at startup means the HTTP listener was not ready. A 503 from `/ready` means the app could not query the catalog. Check the database pod, Service and Job logs before changing probes. Metrics can take a minute to appear.

## Cluster cleanup

These commands delete the namespace, its data and the project cluster. Run them only when finished. In a new shell restore the exported variables above first.

```bash
tofu -chdir=infra/opentofu destroy
minikube delete -p "$ATLAS_PROFILE"
```

## Developer setup

On Linux x86-64, install Node.js with npm, uv and [just](https://just.systems/) and run `just setup`. This installs the locked development environment, verifies the Gitleaks download and installs both Git hooks for this clone. Use `just` to list tasks. Run `just format` to apply safe Ruff fixes and `just check` to verify the lockfile, lint, formatting and types.

Commits scan staged changes for secrets and check conflicts, YAML, whitespace and Python. Review and stage any automatic fixes before committing again. Pushes run `just check`, including the offline unit tests. Run `just test-integration` or `just coverage` for isolated PostgreSQL tests. Each command creates and removes a temporary database container on a random loopback port. No .env file is needed for tests. The hooks need `uv` and `just` on your PATH.

## Local development and tests

Use uv 0.13.6 with Python 3.12 and Docker Compose 5.8.1. The development database binds only to loopback on port 55432. Create the password once per fresh volume.

```bash
uv sync --locked
(umask 077 && printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env)
docker compose up -d --wait
uv run --env-file .env alembic upgrade head
uv run --env-file .env python -m app.ingestion.huggingface
docker compose exec -T db createdb -U atlas atlas_test  # once per volume
DB_NAME=atlas_test uv run --env-file .env alembic upgrade head
uv run --env-file .env pytest -q
uv run ruff check .
uv run ruff format --check .
uv run ty check app tests migrations
uv run --env-file .env uvicorn app.main:app
```

Use http://127.0.0.1:8000/docs for the interactive API. Keep the generated password
for the life of the local volume. Stop PostgreSQL with `docker compose down`.

Use `just test-e2e` with Chrome and Docker to build and exercise the production image against a disposable database. The test upgrades a populated schema, checks health and persistence, runs Playwright and records traces and screenshots on failure. Run `npm test` to test an existing seeded server at `BASE_URL` (default `http://127.0.0.1:8000`).

## Import model metadata

After migration, run `uv run --env-file .env python -m app.ingestion.huggingface`
to seed 300 records offline. Append one or more identifiers such as
`openai/whisper-tiny` to refresh from the public Hugging Face Hub API, or
append `--refresh --limit 30` to run the scheduled batch locally.
The seed contains selected registry fields, source revisions and retrieval dates.
Newer snapshots replace older metadata by registry ID. Manual records with the
same organization and name are protected by a unique constraint.
Input and output tags describe the primary task only. Safetensors counts may
cover just one component. Missing specifications remain unknown.

### What the numbers mean

The [offline seed](data/seed/) includes reported scores for 82 models and explicit training or fine-tuning data for 12. A dataset tag alone is a **Card reference**. The app never assumes it was used for training. The 2,840 evaluation entries can include multiple metrics, splits and overlapping reports. Model Atlas imports published results and does not run model inference.

The importer reads structured model card results. A separate [supplement](data/seed/supplement.json) contains sourced training details, limitations and additional measurements from evaluation files and project results tables. These additions apply only to the recorded model revision. If a live refresh changes that revision, the importer drops the old additions until the sources are reviewed again. Live counts can therefore differ from the seed.

## Build and delivery

Run `docker build -t model-atlas:2.0.0 .` and `docker run --rm model-atlas:2.0.0 id` to check the local build and numeric runtime user. The browser uses a local copy of HTMX 2.0.8 with its license in `app/static/`.

The [workflow](.github/workflows/ci.yml) verifies PRs and main pushes with Ruff, ty, PostgreSQL migrations, pytest, Chrome and Trivy 0.77.0. A critical vulnerability fails verification. On a successful main push, a separate job publishes the scanned artifact to GHCR with its full Git SHA. The release in Kustomize stays fixed until deliberately updated.

- [Intentional failed check](https://github.com/jakeryderv/devops-project/actions/runs/50158917134) · [Corrected PR](https://github.com/jakeryderv/devops-project/actions/runs/50159084241) · [Deployed image build](https://github.com/jakeryderv/devops-project/actions/runs/50158730629)
- Screenshots 01–04 cover local validation, 05–08 cover CI and the registry, and 09–16 cover deployment and recovery. Screenshot 17 shows a readiness failure during the PostgreSQL restart.
- The database stores metadata only. User-submitted records are not validated against provider claims. The offline seed uses selected public fields from the [Hugging Face Hub](https://huggingface.co/models). Each imported detail page links back to its source.

To rebuild the report, use Graphviz, Quarto 1.10.19, XeLaTeX, Lato and Fira Mono.

```bash
dot -Tpdf docs/architecture.dot -o docs/architecture.pdf
quarto render REPORT.qmd --to pdf
```
