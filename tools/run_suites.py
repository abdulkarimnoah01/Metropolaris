"""Run the Houdini suites, six at a time: python tools/run_suites.py [--jobs N] [name ...]

Runs every tests/validate_*.py (or the names given, e.g. road_fit zoning) with H22 hython, one process each, writes a log
per suite to cache/suites/, prints a pass/fail table and exits 1 if any failed. validate_release.py needs a built package
and runs with plain Python, so it is left to tools/release.py. Set HYTHON to use another hython.
"""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

SLOW = ("aerial", "midtown", "incremental", "crowds", "osm_adapt", "lighting")  # started first, so the last one ends sooner
ROOT = Path(__file__).resolve().parents[1]
HYTHON = os.environ.get("HYTHON", r"C:\Program Files\Side Effects Software\Houdini 22.0.368\bin\hython.exe")
LOGS = ROOT / "cache" / "suites"


def suites(names):
    every = sorted((p for p in (ROOT / "tests").glob("validate_*.py") if p.name != "validate_release.py"),
                   key=lambda p: (p.stem.removeprefix("validate_") not in SLOW, p.name))
    if not names:
        return every
    picked = [p for p in every if p.stem.removeprefix("validate_") in names or p.stem in names]
    missing = set(names) - {p.stem for p in picked} - {p.stem.removeprefix("validate_") for p in picked}
    if missing:
        sys.exit("no such suite: " + ", ".join(sorted(missing)))
    return picked


def run(p):
    log, t = LOGS / (p.stem + ".log"), time.time()
    with open(log, "w", encoding="utf-8", errors="replace") as fh:
        code = subprocess.run([HYTHON, str(p)], cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT).returncode
    return p, code, time.time() - t, log


def main(names):
    jobs = 6
    if "--jobs" in names:
        i = names.index("--jobs")
        jobs, names = int(names[i + 1]), names[:i] + names[i + 2:]
    LOGS.mkdir(parents=True, exist_ok=True)
    failed = []
    with ThreadPoolExecutor(jobs) as pool:
        for done in as_completed([pool.submit(run, p) for p in suites(names)]):
            p, code, sec, log = done.result()
            print(f"{'ok  ' if code == 0 else 'FAIL'}  {p.stem:28s} {sec:6.0f} s", flush=True)
            if code:
                failed.append(p.stem)
                tail = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-3:]
                print("      " + "\n      ".join(tail))
    print(f"{len(failed)} failed: {', '.join(failed)}" if failed else "all passed", f"(logs: {LOGS})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
