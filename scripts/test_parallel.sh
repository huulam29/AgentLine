#!/usr/bin/env bash
# The fast Python suite in nine parts at the same time (the tests mostly wait, so this takes about
# a third of the time of `uv run pytest -m "not slow"`). Same tests, same marks; extra arguments
# go to every pytest. Exit code 1 if any part fails.
set -uo pipefail
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT

named=(tests/ai tests/pipeline tests/runners tests/api tests/cli tests/core tests/ledger)
rest=()
for p in tests/*/ tests/test_*.py; do
  p=${p%/}
  [[ $p == *__pycache__ ]] && continue
  skip=
  for n in "${named[@]}"; do [[ $p == "$n" ]] && skip=1; done
  [[ $skip ]] || rest+=("$p")
done

# split PREFIX N FILES...: PREFIX1 .. PREFIXN, every Nth file each
split() {
  local prefix=$1 n=$2 i=0 f
  shift 2
  for f in "$@"; do
    eval "$prefix$((i % n + 1))+=(\"\$f\")"
    i=$((i + 1))
  done
}
ai1=() ai2=() ai3=() api1=() api2=() rest1=() rest2=()
split ai 3 tests/ai/test_*.py
split api 2 tests/api/test_*.py
split rest 2 "${rest[@]}"

run() {
  local name=$1
  shift
  uv run --no-sync pytest -m "not slow" -p no:cacheprovider "$@" >"$out/$name" 2>&1
  echo $? >"$out/$name.code"
}
run ai-1 "${ai1[@]}" "$@" &
run ai-2 "${ai2[@]}" "$@" &
run ai-3 "${ai3[@]}" "$@" &
run pipeline tests/pipeline tests/runners tests/ledger "$@" &
run api-1 "${api1[@]}" "$@" &
run api-2 "${api2[@]}" "$@" &
run cli tests/cli tests/core "$@" &
run rest-1 "${rest1[@]}" "$@" &
run rest-2 "${rest2[@]}" "$@" &
wait

code=0
for name in ai-1 ai-2 ai-3 pipeline api-1 api-2 cli rest-1 rest-2; do
  if [[ $(cat "$out/$name.code") == 0 ]]; then
    echo "$name: $(tail -1 "$out/$name")"
  else
    code=1
    echo "== $name FAILED"
    grep -v '^[.sx]* *\[' "$out/$name" | tail -80
  fi
done
exit $code
