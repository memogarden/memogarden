#!/usr/bin/env bash
# doc_staleness.sh — report docs whose verification stamp lags their last content change.
#
# Stamp doctrine (docs/agents.md intro): git owns last-touched (never maintain a
# "Last Updated" field); docs carry only a "Last verified" stamp, bumped solely on
# real verification. The gap between the two is the staleness signal.
#
# Usage: scripts/doc_staleness.sh [dir]     (default: docs/ of the repo root)
# Output: NO-STAMP / STALE lines + a summary. Exit 0 always — it is a report, not a gate.

export LC_ALL=C
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."   # repo root, independent of caller cwd
dir="${1:-docs}"

today=$(date +%F)
echo "== doc staleness report ($today) — $dir/ =="
stale=0; nostamp=0
while IFS= read -r f; do
  last=$(git log -1 --format=%as -- "$f")
  stamp=$(grep -m1 -oE 'Last [Vv]erified[^0-9]*[0-9]{4}-[0-9]{2}-[0-9]{2}' "$f" \
            | grep -oE '[0-9]{4}-[0-9]{2}-[0-9]{2}' || true)
  upd=$(grep -m1 -oE 'Last [Uu]pdated:[^0-9]*[0-9]{4}-[0-9]{2}-[0-9]{2}' "$f" \
          | grep -oE '[0-9]{4}-[0-9]{2}-[0-9]{2}' || true)
  if [[ -z "$stamp" ]]; then
    printf 'NO-STAMP   %-48s last change %s (Last Updated: %s)\n' "$f" "$last" "${upd:-none}"
    nostamp=$((nostamp+1))
  elif [[ "$stamp" < "$last" ]]; then
    printf 'STALE      %-48s verified %s < last change %s\n' "$f" "$stamp" "$last"
    stale=$((stale+1))
  fi
done < <(git ls-files "$dir/*.md")
echo "== $stale stale, $nostamp without a verification stamp; silence = current =="
