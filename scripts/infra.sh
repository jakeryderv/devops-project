#!/usr/bin/env bash
set -euo pipefail
export PATH="$PWD/.local-tools/quality:$PATH"
actionlint
shellcheck scripts/*.sh
shfmt -i 2 -d scripts/
hadolint Dockerfile
tofu -chdir=infra/opentofu fmt -check -recursive
kubectl kustomize k8s >/dev/null
if [[ ${1:-} == --offline ]]; then exit 0; fi

# Keep provider installation and validation separate from local cluster state.
export TF_DATA_DIR="$PWD/.local-tools/validation"
tofu -chdir=infra/opentofu init -backend=false -input=false -lockfile=readonly
tofu -chdir=infra/opentofu validate
schemas=https://raw.githubusercontent.com/yannh/kubernetes-json-schema/d1c4696e4196b30341bd6831f1eaead0585ce936
kubectl kustomize k8s | kubeconform -strict -summary -kubernetes-version 1.36.0 \
  -schema-location "$schemas/"'{{.NormalizedKubernetesVersion}}-standalone{{.StrictSuffix}}/{{.ResourceKind}}{{.KindSuffix}}.json'
