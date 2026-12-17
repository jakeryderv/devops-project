#!/usr/bin/env bash
# Delete one catalog replica while probing the NodePort on Linux.
set -euo pipefail
profile=${ATLAS_PROFILE:-atlas-devops}
k=(kubectl --context "$profile" -n atlas)
url="http://$(minikube -p "$profile" ip):30080/api/models?q=whisper"
[[ $("${k[@]}" get deploy catalog -o jsonpath='{.status.readyReplicas}') == 2 ]]
"${k[@]}" get pods -l app=catalog
victim=$("${k[@]}" get pods -l app=catalog -o jsonpath='{.items[0].metadata.name}')
echo "GET $url"
(
  sleep 1
  "${k[@]}" delete pod "$victim" --wait=false
  sleep 1
  "${k[@]}" get pods -l app=catalog
) &
deletion=$!
failed=0
for i in {1..60}; do
  status=$(curl --max-time 2 -s -o /dev/null -w '%{http_code}' "$url" || true)
  printf '%s ' "$status"
  if [[ "$status" != 200 ]]; then ((failed += 1)); fi
  if ((i % 10 == 0)); then echo; fi
  sleep 0.2
done
wait "$deletion"
echo "60 requests, $failed failures"
"${k[@]}" rollout status deployment/catalog --timeout=120s
"${k[@]}" get pods -l app=catalog
[[ $failed == 0 ]]
