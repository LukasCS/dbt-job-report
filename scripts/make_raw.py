"""Lands raw postings as one JSON Lines file per day: data/raw/<YYYY-MM-DD>.jsonl.

  python scripts/make_raw.py --start 2026-09-14 --end 2026-12-06
  python scripts/make_raw.py --day 2026-12-07 --input postings.jsonl   # copy a real file in

dbt reads every file in data/raw as the source raw.postings (see models/sources.yml).
The file's date is the day it was loaded; a file is written whole or not at all.
"""
import argparse
import json
import os
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sample  # noqa: E402

RAW = Path(os.environ.get("JOBREPORT_RAW", Path(__file__).resolve().parent.parent / "data" / "raw"))


def land(day, input_path=None):
    RAW.mkdir(parents=True, exist_ok=True)
    out = RAW / f"{day.isoformat()}.jsonl"
    tmp = out.with_suffix(".part")
    if input_path:
        shutil.copyfile(input_path, tmp)
        with open(tmp, encoding="utf-8") as fh:
            for n, line in enumerate(fh, 1):
                if line.strip():
                    json.loads(line)  # refuse a broken file before dbt sees it
    else:
        with open(tmp, "w", encoding="utf-8") as fh:
            for p in sample.postings_for(day):
                fh.write(json.dumps(p, ensure_ascii=False) + "\n")
    os.replace(tmp, out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=date.fromisoformat)
    ap.add_argument("--end", type=date.fromisoformat)
    ap.add_argument("--day", type=date.fromisoformat)
    ap.add_argument("--input")
    a = ap.parse_args(argv)
    if a.day:
        days = [a.day]
    elif a.start and a.end:
        days = [a.start + timedelta(days=i) for i in range((a.end - a.start).days + 1)]
    else:
        ap.error("give --day, or --start and --end")
    if a.input and len(days) != 1:
        ap.error("--input goes with --day")
    for d in days:
        land(d, a.input)
    print(f"landed {len(days)} day(s) in {RAW}")


if __name__ == "__main__":
    main()
