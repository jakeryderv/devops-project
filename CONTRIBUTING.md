# Working on Model Atlas

Start with [developer setup](README.md#developer-setup). Run `just setup` after cloning or changing locked dependencies or tooling. The Linux x86-64 bootstrap checks SHA-256 digests before installing tools in the ignored `.local-tools/quality` directory. Keep `uv`, `just`, Node.js and npm on your PATH.

## Choose a check

| Command | What it verifies | Requirements after setup |
| --- | --- | --- |
| `just format` | Applies safe Ruff fixes, then formats Python, owned CSS and JS, shell and OpenTofu | Local tools |
| `just test` | Offline metadata, HTTP retry and benchmark tests | No credentials |
| `just check` | Lockfile, Ruff, ty, unit tests, Prettier and offline infrastructure checks | No Docker or database |
| `just test-integration` | API, web, SQL transactions, concurrent writes and search query counts | Docker |
| `just coverage` | Both Python suites with a 90% minimum including branches | Docker |
| `just infra` | Offline checks plus provider initialization, OpenTofu validation and strict Kubernetes schemas | Network for providers and schemas |
| `just test-e2e` | Production image, non-root execution, populated migration, health, search, accessibility and mobile layout | Docker and Google Chrome |
| `just test-cluster` | Fresh Kind cluster, OpenTofu, failed rollout, rollback and database recovery | Docker and network |
| `just verify` | Replica status, Services, storage and schedule on the selected Minikube profile | Configured kubectl and KUBECONFIG |

The test runners use throwaway resources. The database tests publish a random loopback port and discard the database on exit. The browser tests start a separate network with an isolated database and run the app with a read-only filesystem. The cluster test creates its own kubeconfig and state, suspends the scheduled refresh, and deletes the cluster when it exits. These commands leave the development volume and Minikube deployment alone.

## Before pushing

1. Work on a topic branch. Stage only the intended files. The commit hook checks for secrets, conflict markers, invalid YAML and whitespace, then runs Ruff on staged Python files. If it edits a file, review and stage the changes again.
2. Push to run `just check`. Run the relevant integration or browser checks locally for changes to the database, ingestion or UI. Reproduce a failure with `just coverage` or `just test-e2e`.
3. Open a PR against `main`. The branch requires an up-to-date PR, resolved conversations and a passing `verify` check. It allows a solo contributor to merge without a second reviewer.

A new push cancels the older run for the same PR. Four jobs run concurrently. The required check fails if any dependency fails or is skipped.

| Job | What to inspect on failure |
| --- | --- |
| quality | Python formatting, lint, types, offline tests, YAML and frontend formatting |
| postgres | Schema drift and test output. Download `test-reports` for JUnit and coverage XML, retained for 14 days |
| infrastructure | Shell, workflow, Dockerfile, OpenTofu, strict manifest checks, Gitleaks history scan and Trivy source scan |
| runtime | Image scan, container, migrations and Chrome. Download `browser-diagnostics` for available failure traces and screenshots, retained for seven days |

The workflow scans for high and critical findings and runs weekly on Monday at 06:41 UTC. Dependabot checks uv, npm, Docker and GitHub Actions weekly. Review updates and their CI results before merging. For a secret alert, rotate any exposed credential and remove the affected material before retrying. Keep real credentials out of test fixtures, logs and screenshots.

## Release and recovery

Changes to image inputs on `main` trigger publication after verification. The publish job loads the saved image, pushes its full commit SHA to GHCR and signs attestations for the remote digest. The `scanned` artifact includes the image archive and CycloneDX inventory for 30 days. Documentation commits keep the existing release.

To check the image pinned in Kustomize with an authenticated GitHub CLI, run

```bash
image=$(kubectl kustomize k8s | awk '/image: ghcr.io/ {print $2; exit}')
gh attestation verify "oci://$image" --repo jakeryderv/devops-project
gh attestation verify "oci://$image" --repo jakeryderv/devops-project --predicate-type https://cyclonedx.org/bom
```

Promote a verified image by changing the full SHA in `k8s/kustomization.yaml` and updating the README pull command. The Kind rehearsal runs for deployment changes, runtime releases, scheduled checks and manual dispatches. It injects a nonexistent image with pulls disabled, checks service readiness, rolls the Deployment back and confirms the original two replicas and image. It then replaces PostgreSQL and checks that the seed is still present.

Run `just deploy` only against the intended Minikube profile. Check `just verify` and both HTTP health endpoints afterward. For an application rollout failure, inspect Events and logs first. If the previous image supports the current schema, undo the catalog rollout and restore the previous SHA in Git. Deployment rollback cannot reverse migrations or restore a deleted volume. Back up important data before schema changes.
