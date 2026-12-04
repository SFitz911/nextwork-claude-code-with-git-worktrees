#!/usr/bin/env bash
# Checks the finished tracker: all unit tests, an end-to-end CLI run in a temp folder, and that the recorded evidence is present.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
python3 -m unittest -q 2>&1 | tail -3
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT; cd "$T"; B="$ROOT/budget.py"
python3 "$B" add 2026-11-01 2500 salary >/dev/null
python3 "$B" add 2026-11-05 -900 rent --category rent >/dev/null
python3 "$B" add 2026-12-01 -120.5 groceries --category food >/dev/null
python3 "$B" budget food 100 >/dev/null
python3 "$B" check | grep -qi food
python3 "$B" summary | grep -q TOTAL
python3 "$B" categories | grep -q rent
python3 "$B" chart --html c.html >/dev/null; grep -q "<svg" c.html
python3 "$B" export --out e.csv; head -1 e.csv | grep -q "date,amount,note"
python3 "$B" delete 3 >/dev/null; [ "$(python3 "$B" list | wc -l)" -eq 2 ]
cd "$ROOT"
for f in docs/git-graph.txt docs/session-log.md .claude/agents/feature-builder.md; do [ -s "$f" ]; done
grep -q "isolation: worktree" .claude/agents/feature-builder.md
[ "$(grep -c "^\*.*Merge branch" docs/git-graph.txt)" -ge 5 ] || [ "$(grep -c "Merge branch" docs/git-graph.txt)" -ge 5 ]
echo WORKTREES OK
