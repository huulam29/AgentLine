#!/usr/bin/env bash
# Print the release version for the Mac app, read from pyproject.toml (the one place it is set):
# PEP 440 `1.0.0rc1` is printed as `1.0.0-rc.1` (a1 -> -alpha.1, b1 -> -beta.1).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
v="$(sed -n 's/^version *= *"\(.*\)"$/\1/p' "$ROOT/pyproject.toml" | head -1)"
if [[ -z "$v" ]]; then
  echo "no version in $ROOT/pyproject.toml" >&2
  exit 1
fi
if [[ "$v" =~ ^([0-9]+\.[0-9]+\.[0-9]+)(a|b|rc)([0-9]+)$ ]]; then
  case "${BASH_REMATCH[2]}" in a) pre=alpha ;; b) pre=beta ;; *) pre=rc ;; esac
  v="${BASH_REMATCH[1]}-$pre.${BASH_REMATCH[3]}"
fi
echo "$v"
