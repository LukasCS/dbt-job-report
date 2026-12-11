"""Runs the dbt project the way the README says, measures it, and opens the docs site in Chrome.

    python tools/see_it_run.py

In Docker (python:3.13-slim, limited to 4 CPUs) on a copy of the project:
1. pip install -r requirements.txt, then 3 runs on a fresh warehouse each: scripts/make_raw.py for 84 days,
   `dbt build` (dbt's own time and the wall time) and `dbt docs generate --static`. Row counts after the first run.
2. tools/check.sh, timed.
3. When the LatAm Tech Job Report project sits next to this one (../17-latam-job-report), its pipeline runs on the
   same 84 days and every table is compared with EXCEPT ALL in both directions. Then the same for real postings:
   both build from the Get on Board snapshot in snapshots/ (88 days, 2026-09-14 to 2026-12-10).
In Chrome: the generated docs site opens and lists the models.

Needs Docker, Playwright and Chrome. Exit code 1 when a check fails.
"""
import functools
import http.server
import pathlib
import re
import subprocess
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLAIN = ROOT.parent / "17-latam-job-report"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
results = []

COUNTS = """
import duckdb
c = duckdb.connect('/tmp/w.duckdb', read_only=True)
for t in ('raw.raw_postings', 'core.postings', 'core.rejected_postings', 'core.reposts', 'core.posting_skills'):
    print('count', t, '=', c.execute(f'select count(*) from {t}').fetchone()[0])
"""

COMPARE = """
import duckdb
c = duckdb.connect()
import os
tag = os.environ.get('TAG', '')
c.execute(f"attach '{os.environ.get('DBT_DB', '/tmp/w.duckdb')}' as dbt (read_only)")
c.execute(f"attach '{os.environ.get('PLAIN_DB', '/tmp/plain/warehouse.duckdb')}' as plain (read_only)")
pairs = [('core.postings', 'core.postings'), ('core.rejected_postings', 'core.rejected'), ('core.reposts', 'core.reposts'),
         ('core.posting_skills', 'core.posting_skills'), ('mart.weekly_overview', 'mart.weekly_overview'),
         ('mart.weekly_country', 'mart.weekly_country'), ('mart.weekly_skill', 'mart.weekly_skill'),
         ('mart.weekly_salary', 'mart.weekly_salary')]
def cols(db, t):
    s, n = t.split('.')
    return [r[0] for r in c.execute("select column_name from duckdb_columns() where database_name = ? and schema_name = ? and table_name = ?"
                                    " order by column_index", [db, s, n]).fetchall()]
for a, b in pairs:
    ca, cb = cols('dbt', a), cols('plain', b)
    common = [x for x in ca if x in cb]
    sel = ', '.join(f'"{x}"' for x in common)
    one = c.execute(f'select count(*) from (select {sel} from dbt.{a} except all select {sel} from plain.{b})').fetchone()[0]
    two = c.execute(f'select count(*) from (select {sel} from plain.{b} except all select {sel} from dbt.{a})').fetchone()[0]
    only = sorted(set(ca) ^ set(cb))
    rows = c.execute(f'select count(*) from dbt.{a}').fetchone()[0]
    print('compare' + tag, a, '=', one + two, 'differing rows over', len(common), 'columns,', rows, 'rows' + (f'; columns in one only: {only}' if only else ''))
"""
SNAPSHOT = "snapshots/getonbrd-2026-12-11.jsonl"


def check(name, good, detail=""):
    results.append(bool(good))
    print(("ok   " if good else "FAIL ") + name, detail, flush=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    out = pathlib.Path(tempfile.mkdtemp(prefix="dbt-docs-"))
    env = "export JOBREPORT_RAW=/tmp/raw JOBREPORT_DB=/tmp/w.duckdb; D='--profiles-dir . --target-path /tmp/t --log-path /tmp/l';"
    runs = " ".join(
        f"rm -rf /tmp/raw /tmp/w.duckdb /tmp/t; echo '== run {i}'; python scripts/make_raw.py --start 2026-09-14 --end 2026-12-06 | tail -1;"
        " s=$(date +%s%N); dbt build $D > /tmp/b.log 2>&1; e=$?; echo \"build exit $e wall $(( ($(date +%s%N) - s) / 1000000 )) ms\";"
        " grep -o 'Finished running.*' /tmp/b.log; grep -o 'PASS=[0-9]* WARN=[0-9]* ERROR=[0-9]* SKIP=[0-9]*.*' /tmp/b.log;"
        " grep -oE 'Done\\. .*|[0-9]+ (seeds|models|data tests|unit tests)[^,]*' /tmp/b.log | head -1;"
        + (" python -c \"$COUNTS\";" if i == 1 else "") +
        " s=$(date +%s%N); dbt docs generate --static $D > /tmp/d.log 2>&1; echo \"docs exit $? wall $(( ($(date +%s%N) - s) / 1000000 )) ms"
        " size $(stat -c %s /tmp/t/static_index.html)\";"
        for i in (1, 2, 3))
    compare = ""
    mounts = []
    if (PLAIN / "jobreport").is_dir():
        mounts = ["-v", f"{PLAIN}:/plain:ro"]
        compare = (" echo '== compare'; cd /plain && JOBREPORT_DATA=/tmp/plain python -m jobreport backfill --start 2026-09-14 --end 2026-12-06"
                   " 2>&1 | head -1; cd /w; python -c \"$COMPARE\";"
                   " echo '== real'; cd /plain && JOBREPORT_DATA=/tmp/plainreal python -m jobreport backfill --start 2026-09-14 --end 2026-12-10"
                   f" --source getonbrd --input {SNAPSHOT} 2>&1 | head -1; cd /w;"
                   f" JOBREPORT_RAW=/tmp/rawreal python scripts/make_raw.py --start 2026-09-14 --end 2026-12-10 --snapshot {SNAPSHOT} | tail -1;"
                   " JOBREPORT_RAW=/tmp/rawreal JOBREPORT_DB=/tmp/real.duckdb dbt build $D > /tmp/br.log 2>&1; echo \"real build exit $?\";"
                   " grep -o 'PASS=[0-9]* WARN=[0-9]* ERROR=[0-9]* SKIP=[0-9]*' /tmp/br.log | sed 's/^/real /';"
                   " TAG=-real DBT_DB=/tmp/real.duckdb PLAIN_DB=/tmp/plainreal/warehouse.duckdb python -c \"$COMPARE\";")
    script = ("mkdir /w && cd /src && tar --exclude=./data --exclude=./target --exclude=./logs -cf - . | tar --no-same-owner -xf - -C /w && cd /w"
              " && pip install -q -r requirements.txt 2>&1 | tail -1; python --version; dbt --version | grep -E 'installed|duckdb' | head -3; "
              + env + runs + " cp /tmp/t/static_index.html /out/index.html;"
              " echo '== check'; s=$(date +%s%N); bash tools/check.sh 2>&1; echo \"check exit $? wall $(( ($(date +%s%N) - s) / 1000000 )) ms\";"
              + compare + " echo '== end'")
    ran = subprocess.run(["docker", "run", "--rm", "--cpus=4", "-e", "COUNTS=" + COUNTS, "-e", "COMPARE=" + COMPARE, "-v", f"{ROOT}:/src:ro",
                          "-v", f"{out}:/out", "-v", "dbt-job-report-pip:/root/.cache/pip", *mounts, "python:3.13-slim", "bash", "-c", script],
                         capture_output=True, timeout=2400)
    said = re.sub(r"\x1b\[[0-9;]*m", "", ran.stdout.decode("utf-8", "replace") + ran.stderr.decode("utf-8", "replace"))
    print("     " + (re.search(r"Python \S+", said) or re.search(r"$", said)).group(0) + "; "
          + "; ".join(" ".join(l.split()) for l in re.findall(r"^.*(?:installed|duckdb).*$", said, re.M)[:3]) + "; 4 CPUs")

    builds = re.findall(r"build exit (\d+) wall (\d+) ms", said)
    dbt_times = re.findall(r"Finished running .*? in [^(]*\(([\d.]+)s\)", said)
    summaries = re.findall(r"PASS=\d+ WARN=\d+ ERROR=\d+ SKIP=\d+", said)
    check("3 runs: dbt build passes with no warning, error or skip", len(builds) == 3 and all(b[0] == "0" for b in builds)
          and all("WARN=0 ERROR=0 SKIP=0" in s for s in summaries[:3]), "; ".join(summaries[:3]) or said[-2000:])
    print("     " + (re.search(r"Finished running .*", said) or re.search(r"$", said)).group(0))
    print("     dbt build as dbt reports it: " + ", ".join(f"{t} s" for t in dbt_times))
    print("     dbt build wall time: " + ", ".join(f"{int(b[1]) / 1000:.2f} s" for b in builds))
    docs = re.findall(r"docs exit (\d+) wall (\d+) ms size (\d+)", said)
    check("dbt docs generate --static writes one HTML file", len(docs) == 3 and all(d[0] == "0" for d in docs),
          ", ".join(f"{int(d[1]) / 1000:.2f} s, {int(d[2]) / 1e6:.1f} MB" for d in docs))
    for t, n in re.findall(r"^count (\S+) = (\d+)", said, re.M):
        print(f"     {t}: {int(n):,}")
    check("tools/check.sh passes", re.search(r"check exit 0", said) is not None,
          (re.search(r"all \d+ checks passed", said) or re.search(r"$", said)).group(0) + ", "
          + (lambda m: f"{int(m.group(1)) / 1000:.1f} s" if m else "")(re.search(r"check exit \d+ wall (\d+) ms", said)))
    compared = re.findall(r"^compare (\S+) = (\d+) differing rows over (\d+) columns(.*)$", said, re.M)
    if compare:
        for t, n, c, extra in compared:
            print(f"     {t}: {n} differing rows over {c} columns{extra}")
        check("every table matches the plain Python and SQL pipeline (EXCEPT ALL both ways)",
              len(compared) == 8 and all(n == "0" for _, n, _, _ in compared), "" if compared else said[-1500:])
        real = re.findall(r"^compare-real (\S+) = (\d+) differing rows over (\d+) columns(.*)$", said, re.M)
        real_build = re.search(r"real build exit (\d+)", said)
        real_sum = re.search(r"^real (PASS=\d+ WARN=\d+ ERROR=\d+ SKIP=\d+)", said, re.M)
        check("real postings (the Get on Board snapshot, 88 days): dbt build passes", real_build is not None
              and real_build.group(1) == "0" and real_sum is not None and "WARN=0 ERROR=0 SKIP=0" in real_sum.group(1),
              real_sum.group(1) if real_sum else said[said.find("== real"):][:1500])
        for t, n, c, extra in real:
            print(f"     real {t}: {n} differing rows over {c} columns{extra}")
        check("real postings: every table matches the plain pipeline on the same snapshot (EXCEPT ALL both ways)",
              len(real) == 8 and all(n == "0" for _, n, _, _ in real), "" if real else said[said.find("== real"):][:1500])

    if not (out / "index.html").exists():
        check("the docs site opens in Chrome", False, "no docs site was generated")
    else:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(out)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        problems = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome", headless=True)
                page = browser.new_page(viewport={"width": 1300, "height": 900})
                page.on("pageerror", lambda e: problems.append(str(e)))
                page.goto(f"http://127.0.0.1:{server.server_address[1]}/index.html#!/model/model.job_report.postings")
                page.wait_for_function("document.body.innerText.includes('posting_id')", timeout=60000)
                html = page.content()
                listed = [m for m in ("stg_postings", "postings", "posting_skills", "reposts", "rejected_postings", "weekly_overview",
                                      "weekly_skill", "weekly_country", "weekly_salary") if f"model.job_report.{m}" in html]
                check("the docs site opens in Chrome on the postings model, shows its columns and holds all 9 models",
                      len(listed) == 9 and "posting_id" in page.inner_text("body"), f"{len(listed)} of 9 models")
                page.screenshot(path=ROOT / "docs" / "docs-site.png")
                check("no script errors", not problems, "; ".join(problems)[:400])
                browser.close()
        finally:
            server.shutdown()
    print(sum(results), "of", len(results))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
