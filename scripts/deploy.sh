#!/usr/bin/env bash
# Run from the checkout root after applying the OpenTofu configuration.
set -euo pipefail
profile=${ATLAS_PROFILE:-atlas-devops}
k=(kubectl --context "$profile" -n atlas)
"${k[@]}" get quota catalog-budget
if [[ -z $("${k[@]}" get secret atlas-db --ignore-not-found -o name) ]]; then
  if [[ -n $("${k[@]}" get pvc catalog-data --ignore-not-found -o name) ]]; then
    echo "Restore the original atlas-db Secret for the existing volume." >&2
    exit 1
  fi
  openssl rand -hex 24 | tr -d '\n' | "${k[@]}" create secret generic atlas-db --from-file=POSTGRES_PASSWORD=/dev/stdin
fi
"${k[@]}" apply -f k8s/pvc.yaml -f k8s/postgres-service.yaml -f k8s/postgres.yaml -f k8s/configmap.yaml
"${k[@]}" rollout status deployment/postgres --timeout=180s
"${k[@]}" delete job catalog-init --ignore-not-found --wait
"${k[@]}" apply -k k8s/
"${k[@]}" wait --for=condition=complete job/catalog-init --timeout=180s
"${k[@]}" rollout status deployment/catalog --timeout=180s
"${k[@]}" get pods,svc,pvc
