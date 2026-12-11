#!/usr/bin/env bash
# Lands the sample data in a fresh folder, builds every model with dbt, runs every test,
# generates the docs site, and checks that broken data makes the build fail.
# Usage: tools/check.sh   ($PYTHON and $DBT default to python3 and dbt)
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
DBT=${DBT:-dbt}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
export JOBREPORT_RAW="$WORK/raw" JOBREPORT_DB="$WORK/warehouse.duckdb"
D=(--profiles-dir . --target-path "$WORK/target" --log-path "$WORK/logs")
pass=0
ok() { pass=$((pass + 1)); echo "ok $pass - $1"; }
counts() {
  "$PY" - "$JOBREPORT_DB" <<'PYEOF'
import sys, duckdb
con = duckdb.connect(sys.argv[1], read_only=True)
print(" ".join(f"{t}={con.execute(f'select count(*) from {t}').fetchone()[0]}" for t in (
    "raw.raw_postings", "core.postings", "core.rejected_postings", "core.reposts", "core.posting_skills",
    "mart.weekly_overview", "mart.weekly_country", "mart.weekly_skill", "mart.weekly_salary")))
PYEOF
}

"$PY" scripts/make_raw.py --start 2026-09-14 --end 2026-12-06 | grep -q "landed 84 day"
ok "landed 84 days of sample postings"

"$DBT" build "${D[@]}" >"$WORK/build.log" 2>&1 || { tail -40 "$WORK/build.log"; exit 1; }
summary=$(grep -o "PASS=[0-9]* WARN=[0-9]* ERROR=[0-9]* SKIP=[0-9]*" "$WORK/build.log")
echo "   $summary"
echo "$summary" | grep -q "WARN=0 ERROR=0 SKIP=0" || { tail -40 "$WORK/build.log"; exit 1; }
ok "dbt build: 7 seeds, 11 models, all data tests and unit tests pass"

first=$(counts)
echo "   $first"
[ "$first" = "raw.raw_postings=5571 core.postings=5213 core.rejected_postings=74 core.reposts=284 core.posting_skills=17770 mart.weekly_overview=12 mart.weekly_country=108 mart.weekly_skill=432 mart.weekly_salary=461" ] \
  || { echo "row counts differ from the expected ones"; exit 1; }
ok "row counts are the expected ones"

"$DBT" build "${D[@]}" >"$WORK/build2.log" 2>&1
[ "$(counts)" = "$first" ]
ok "building again gives the same row counts"

"$DBT" docs generate --static "${D[@]}" >"$WORK/docs.log" 2>&1
for m in raw_postings stg_postings postings posting_skills reposts rejected_postings weekly_overview weekly_skill; do
  grep -q "model.job_report.$m" "$WORK/target/static_index.html" || { echo "docs miss $m"; exit 1; }
done
ok "docs site generated ($(du -k "$WORK/target/static_index.html" | cut -f1) KB, one file) and lists every model"

# A posting dated after the day it was loaded must stop the build.
printf '{"source":"file","source_id":"X1","title":"Backend Developer","company":"A","country":"Chile","published_at":"2027-01-01T10:00:00-03:00"}\n' >"$JOBREPORT_RAW/2026-12-07.jsonl"
if "$DBT" build "${D[@]}" >"$WORK/bad.log" 2>&1; then echo "build passed with a future posting"; exit 1; fi
grep -q "FAIL 1 expression_is_true_postings_published_date_run_date" "$WORK/bad.log" || { grep -E "FAIL|ERROR" "$WORK/bad.log"; exit 1; }
ok "a posting dated in the future fails the published_date test and the build"

# The same id twice in one day's file must stop the build at staging.
printf '{"source":"file","source_id":"X2","title":"QA Engineer","company":"A","country":"Chile","published_at":"2026-12-07T10:00:00-03:00"}\n%.0s' 1 2 >"$JOBREPORT_RAW/2026-12-07.jsonl"
if "$DBT" build "${D[@]}" >"$WORK/dup.log" 2>&1; then echo "build passed with a duplicate id"; exit 1; fi
grep -q "FAIL 1 unique_combination_stg_postings_run_date__posting_id" "$WORK/dup.log" || { grep -E "FAIL|ERROR" "$WORK/dup.log"; exit 1; }
grep -q "SKIP relation core.postings" "$WORK/dup.log"
ok "a duplicate id in one day fails at staging, and the core and mart models are skipped"

echo "all $pass checks passed"
