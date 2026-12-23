#!/usr/bin/env bash
# The fast Python suite in seven parts at the same time (the tests mostly wait, so this takes about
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

ai=(tests/ai/test_*.py)
ai1=() ai2=() ai3=()
for i in "${!ai[@]}"; do
  case $((i % 3)) in
    0) ai1+=("${ai[i]}") ;;
    1) ai2+=("${ai[i]}") ;;
    2) ai3+=("${ai[i]}") ;;
  esac
done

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
run api tests/api "$@" &
run cli tests/cli tests/core "$@" &
run rest "${rest[@]}" "$@" &
wait

code=0
for name in ai-1 ai-2 ai-3 pipeline api cli rest; do
  if [[ $(cat "$out/$name.code") == 0 ]]; then
    echo "$name: $(tail -1 "$out/$name")"
  else
    code=1
    echo "== $name FAILED"
    grep -v '^[.sx]* *\[' "$out/$name" | tail -80
  fi
done
exit $code
