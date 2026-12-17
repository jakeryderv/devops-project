#!/usr/bin/env bash
# Install verified developer binaries outside the worktree tracked by Git.
set -euo pipefail
dest="$PWD/.local-tools/quality"
mkdir -p "$dest"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

install_tool() {
  local name=$1 digest=$2 asset=$3 member=${4:-$1}
  if [[ -x "$dest/$name" && -f "$dest/$name.sha256" ]] && grep -qx "$digest" "$dest/$name.sha256"; then
    return
  fi
  if [[ $asset != https://* ]]; then asset="https://github.com/$asset"; fi
  curl -fsSL --retry 3 "$asset" -o "$tmp/asset"
  echo "$digest  $tmp/asset" | sha256sum --check --status
  if [[ $asset == *.zip ]]; then
    unzip -p "$tmp/asset" "$member" >"$tmp/binary"
  elif [[ $asset == *.tar.gz ]]; then
    tar -xOzf "$tmp/asset" "$member" >"$tmp/binary"
  else
    mv "$tmp/asset" "$tmp/binary"
  fi
  install -m755 "$tmp/binary" "$dest/$name"
  echo "$digest" >"$dest/$name.sha256"
}

[[ $(uname -sm) == 'Linux x86_64' ]] || {
  echo 'Tool bootstrap requires Linux x86_64' >&2; exit 1
}
cluster_tools() {
  install_tool tofu bc44eb6b06446ba83bd4072114891987f590f66cca712737a7f1147c50c539ce \
    opentofu/opentofu/releases/download/v1.13.9/tofu_1.13.9_linux_amd64.zip
  install_tool kubectl 123d8c8844f46b1244c547fffb3c17180c0c26dac9890589fe7e67763298748e \
    https://dl.k8s.io/release/v1.36.0/bin/linux/amd64/kubectl
}
if [[ ${1:-} == staging ]]; then
  install_tool kind aee6151561422756b764a4ae28e7f44cda5af5a9eead3cc9985112b1de8d8e0d \
    kubernetes-sigs/kind/releases/download/v0.33.0/kind-linux-amd64
  cluster_tools
  exit 0
fi
install_tool gitleaks 551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb \
  gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz
if [[ ${1:-} == secrets ]]; then exit 0; fi
install_tool trivy c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6 \
  aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz
if [[ ${1:-} == security ]]; then exit 0; fi
install_tool hadolint a61d39d96e6567f80066a978f37374116392ebae7024f1e09130eb1c96402244 \
  hadolint/hadolint/releases/download/v2.16.1/hadolint-linux-x86_64
install_tool kubeconform 9bc2bffbf71f261128533edaf912153948b7ff238f9a531ae6d34466ec287883 \
  yannh/kubeconform/releases/download/v0.8.0/kubeconform-linux-amd64.tar.gz
install_tool actionlint 8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8 \
  rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz
install_tool shfmt f2492d84c0608cccadabf7b1f94f0b669352f17c5d19ecac5f1418b6835f5e41 \
  mvdan/sh/releases/download/v3.15.0/shfmt_v3.15.0_linux_amd64
install_tool shellcheck 11b3672390576d2dc9d7172d52d51a90f917100b07e0f840a1a96bcc6bc9294e \
  koalaman/shellcheck/releases/download/v0.12.0/shellcheck-v0.12.0.linux.x86_64.tar.gz shellcheck-v0.12.0/shellcheck
cluster_tools
