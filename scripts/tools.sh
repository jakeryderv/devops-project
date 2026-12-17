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
  curl -fsSL --retry 3 "https://github.com/$asset" -o "$tmp/asset"
  echo "$digest  $tmp/asset" | sha256sum --check --status
  if [[ $asset == *.tar.gz ]]; then
    tar -xOzf "$tmp/asset" "$member" >"$tmp/binary"
  else
    mv "$tmp/asset" "$tmp/binary"
  fi
  install -m755 "$tmp/binary" "$dest/$name"
  echo "$digest" >"$dest/$name.sha256"
}

[[ $(uname -sm) == 'Linux x86_64' ]] || { echo 'Tool bootstrap requires Linux x86_64' >&2; exit 1; }
install_tool gitleaks 551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb \
  gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz
