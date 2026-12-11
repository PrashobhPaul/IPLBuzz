#!/usr/bin/env python3
"""Pulse: start the data jobs that are due.

GitHub's own schedules cannot be relied on. In December 2026 the daily build started 9 to 14 hours late and the
30-minute news job ran about twice a day, so the app's "Updated" time fell hours behind. Pulse looks at when each job
last ran and starts the overdue ones with workflow_dispatch, which GitHub runs straight away.

Pulse itself is started by:
  - an outside clock calling workflow_dispatch on pulse.yml every few minutes (punctual; docs/architecture.md, "The clock"),
  - its own schedule, as a backstop when no clock is set up (that one is as late as GitHub's other schedules).
Around the auction it also starts the live tracker's long run (scripts/tracker_loop.py): a standby run up to a day and a
half before the first window, so the tracker is polling when the auction opens even if every schedule is hours late.

It reads the GitHub API (recent runs of each workflow) and two files from the repo, and writes nothing.
Run with --dry to print what it would start.
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.environ.get("GITHUB_REPOSITORY", "PrashobhPaul/OverlytiX")
UTC = dt.timezone.utc
ACTIVE = {"queued", "in_progress", "waiting", "pending", "requested"}

# workflow file -> rule. "every": minutes between runs; "daily": (hour, minute) UTC; "weekly": (weekday, hour, minute) UTC.
JOBS = [
    ("news.yml", {"every": 30}),
    ("expert-talk.yml", {"every": 30}),
    ("videos.yml", {"every": 180}),
    ("build-seasons.yml", {"daily": (2, 0)}),
    ("build-data.yml", {"weekly": (0, 1, 30)}),
]
SLACK = dt.timedelta(minutes=3)        # start a job a little early rather than a whole clock tick late
RETRY = dt.timedelta(minutes=60)       # a daily or weekly job that failed is tried again after this
LEAD = dt.timedelta(minutes=15)        # the tracker starts polling this long before a window opens
STANDBY = dt.timedelta(hours=36)       # a standby run starts this far ahead of the first window
LIVE = "live-auction.yml"


def parse(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def windows_from_workflow(text):
    """The auction windows, read from live-auction.yml so there is one place to change them."""
    m = re.search(r'AUCTION_WINDOWS:\s*"([^"]+)"', text)
    out = []
    for part in (m.group(1).split(",") if m else []):
        a, b = part.split("/")
        out.append((parse(a.strip()), parse(b.strip())))
    return sorted(out)


def due(rule, runs, now):
    """Whether a job with this rule should start now. runs: newest first, dicts with status, conclusion, created."""
    if any(r["status"] in ACTIVE for r in runs):
        return False
    last = runs[0]["created"] if runs else None
    if "every" in rule:
        return last is None or now - last >= dt.timedelta(minutes=rule["every"]) - SLACK
    if "daily" in rule:
        h, m = rule["daily"]
        mark = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if mark > now:
            mark -= dt.timedelta(days=1)
    else:
        wd, h, m = rule["weekly"]
        mark = now.replace(hour=h, minute=m, second=0, microsecond=0) - dt.timedelta(days=(now.weekday() - wd) % 7)
        if mark > now:
            mark -= dt.timedelta(days=7)
    if any(r["conclusion"] == "success" and r["created"] >= mark for r in runs):
        return False
    return last is None or now - last >= RETRY or last < mark


def auction(now, windows, runs, live):
    """'live', 'standby' or None: what the tracker's long run should be doing that is not already running."""
    if any(r["status"] in ACTIVE and re.search(r"\((live|standby)\)", r.get("title", "")) for r in runs):
        return None
    if (live or {}).get("status") == "done":
        return None
    for start, end in windows:
        if start - LEAD <= now <= end:
            return "live"
    ahead = [s for s, _ in windows if s - LEAD > now]
    if ahead and ahead[0] - STANDBY <= now:
        return "standby"
    return None


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def recent_runs(workflow):
    d = json.loads(gh("api", f"repos/{REPO}/actions/workflows/{workflow}/runs?per_page=12&branch=main"))
    return [{"status": r["status"], "conclusion": r.get("conclusion"), "created": parse(r["created_at"]),
             "title": r.get("display_title", ""), "event": r["event"]} for r in d.get("workflow_runs", [])]


def dispatch(workflow, inputs=None, dry=False):
    args = ["api", "-X", "POST", f"repos/{REPO}/actions/workflows/{workflow}/dispatches", "-f", "ref=main"]
    for k, v in (inputs or {}).items():
        args += ["-f", f"inputs[{k}]={v}"]
    if dry:
        print("would start", workflow, inputs or "")
        return
    gh(*args)
    print("started", workflow, inputs or "")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    now = dt.datetime.now(UTC)
    started, problems = 0, 0
    for workflow, rule in JOBS:
        try:
            runs = recent_runs(workflow)
            if due(rule, runs, now):
                dispatch(workflow, dry=a.dry)
                started += 1
            else:
                print("not due:", workflow, "last", runs[0]["created"].isoformat() if runs else "never")
        except (subprocess.CalledProcessError, KeyError, ValueError) as e:      # one job's trouble must not stop the rest
            problems += 1
            print("could not check", workflow, getattr(e, "stderr", "") or e)
    try:
        windows = windows_from_workflow(open(os.path.join(ROOT, ".github", "workflows", LIVE), encoding="utf-8").read())
        try:
            live = json.load(open(os.path.join(ROOT, "data", "auction", "live-2027.json"), encoding="utf-8"))
        except (OSError, ValueError):
            live = None
        mode = auction(now, windows, recent_runs(LIVE), live)
        if mode:
            dispatch(LIVE, {"mode": mode}, dry=a.dry)
            started += 1
    except (OSError, subprocess.CalledProcessError, ValueError) as e:
        problems += 1
        print("could not check the auction tracker", getattr(e, "stderr", "") or e)
    print(f"pulse: started {started}, problems {problems}")
    return 1 if problems and not started else 0


if __name__ == "__main__":
    sys.exit(main())
