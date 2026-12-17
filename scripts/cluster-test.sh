#!/usr/bin/env bash
# Always use an isolated cluster, kubeconfig, Terraform state and manifest copy.
set -euo pipefail
image=${1:?Pass a local image tag}
tmp=$(mktemp -d)
cluster="atlas-test-${tmp##*.}"
cluster=${cluster,,}
export KUBECONFIG="$tmp/config" ATLAS_PROFILE="kind-$cluster"
node=kindest/node:v1.36.4@sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed
cleanup() {
  if [[ $? != 0 && -s $KUBECONFIG ]]; then
    kubectl -n atlas get pods,events || true
    kubectl -n atlas logs job/catalog-init --tail=15 || true
  fi
  kind delete cluster --name "$cluster"
  rm -rf "$tmp"
}
trap cleanup EXIT
kind create cluster --name "$cluster" --image "$node" --wait 150s
[[ $(kubectl config current-context) == "$ATLAS_PROFILE" ]]
kind load docker-image "$image" --name "$cluster"
export TF_VAR_kubeconfig="$KUBECONFIG" TF_VAR_profile="$ATLAS_PROFILE"
export TF_DATA_DIR="$tmp/provider"
mkdir "$tmp/infra"
cp infra/opentofu/{*.tf,.terraform.lock.hcl} "$tmp/infra/"
tofu -chdir="$tmp/infra" init -input=false -lockfile=readonly
tofu -chdir="$tmp/infra" apply -auto-approve -input=false
cp -R k8s "$tmp/"
cp scripts/deploy.sh "$tmp/"
cd "$tmp"
sed -i "s|newName: .*|newName: ${image%:*}|; s|newTag: .*|newTag: \"${image##*:}\"|" k8s/kustomization.yaml
sed -i '/^spec:$/a\  suspend: true' k8s/refresh.yaml
./deploy.sh
k=(kubectl -n atlas)
"${k[@]}" wait --for=condition=Ready pod -l app=catalog --timeout=90s
proxy=/api/v1/namespaces/atlas/services/catalog/proxy
kubectl get --raw "$proxy/ready" | jq -e '.status == "ready"'
kubectl get --raw "$proxy/api/models" | jq -e 'length == 300'
# Exercise an unavailable replacement without pulling an external image.
"${k[@]}" patch deployment catalog --type=strategic -p '{"spec":{"template":{"spec":{"containers":[{"name":"web","image":"atlas-missing:invalid","imagePullPolicy":"Never"}]}}}}'
for ((i = 0; i < 40; i++)); do
  if "${k[@]}" get pods -l app=catalog -o json | jq -e 'any(.items[]; .status.containerStatuses[0].state.waiting.reason=="ErrImageNeverPull")' >/dev/null; then break; fi
  sleep 1
done
((i < 40))
kubectl get --raw "$proxy/ready" | jq -e '.status == "ready"'
"${k[@]}" rollout undo deployment/catalog
"${k[@]}" rollout status deployment/catalog --timeout=120s
"${k[@]}" get deployment catalog -o json | jq -e --arg image "$image" '.status.readyReplicas == 2 and .spec.template.spec.containers[0].image == $image'
"${k[@]}" delete pod -l app=postgres
"${k[@]}" rollout status deployment/postgres --timeout=120s
"${k[@]}" wait --for=condition=Ready pod -l app=catalog --timeout=90s
kubectl get --raw "$proxy/api/models" | jq -e 'length == 300'
