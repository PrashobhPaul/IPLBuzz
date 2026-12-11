#!/usr/bin/env python3
"""The live tracker's long run, for auction days.

GitHub's schedules can start hours late, so on auction day the tracker does not wait for them. Pulse (or a person,
from the Actions tab) starts live-auction.yml with mode 'standby' or 'live', and this script then keeps itself going:

  standby  waits for the next window (in stretches of at most 5 h 40 min, starting its own successor each time)
  live     polls the official feeds every minute (scripts/poll_auction.py) and pushes data/auction/live-2027.json
           at most every 5 minutes, sooner when the auction starts, pauses or ends. GitHub Pages is meant for about
           10 builds an hour, and every push is a build.
Before GitHub's 6-hour job limit it starts its successor and stops; outside every window it stops for good.
The windows are AUCTION_WINDOWS in live-auction.yml.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from pulse import LEAD, parse, windows_from_workflow  # noqa: E402

UTC = dt.timezone.utc
POLL = 60                                  # seconds between polls of the official feeds
PUSH_GAP = dt.timedelta(minutes=5)         # at most one push (one Pages build) in this time, unless the status changes
BUDGET = dt.timedelta(hours=5, minutes=40) # GitHub stops a job at 6 hours; leave room to push and hand over
LIVE_FILE = os.path.join(ROOT, "data", "auction", "live-2027.json")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "live-auction.yml")


def now():
    return dt.datetime.now(UTC)


def next_step(t, windows, deadline):
    """What to do at time t: ('poll', end of window), ('wait', until when, then what) or ('stop', why)."""
    for start, end in windows:
        if start - LEAD <= t <= end:
            return ("poll", end)
    ahead = [s - LEAD for s, _ in windows if s - LEAD > t]
    if not ahead:
        return ("stop", "no auction window ahead")
    wake = ahead[0]
    return ("wait", wake, "poll") if wake <= deadline else ("wait", deadline, "hand over")


def should_push(pending, last_push, t, status, pushed_status):
    if not pending:
        return False
    return last_push is None or t - last_push >= PUSH_GAP or status != pushed_status


def status_of():
    try:
        return json.load(open(LIVE_FILE, encoding="utf-8")).get("status")
    except (OSError, ValueError):
        return None


def run(*cmd, check=True):
    return subprocess.run(cmd, cwd=ROOT, check=check, capture_output=True, text=True)


def push():
    run("git", "add", LIVE_FILE)
    if run("git", "diff", "--cached", "--quiet", check=False).returncode == 0:
        return
    run("git", "commit", "-q", "-m", "data: live auction update")
    for _ in range(3):
        if run("git", "pull", "-q", "--rebase", check=False).returncode == 0 and run("git", "push", "-q", check=False).returncode == 0:
            print(now().isoformat(timespec="seconds"), "pushed")
            return
        time.sleep(5)
    raise SystemExit("could not push the live file")


def hand_over(mode):
    run("gh", "workflow", "run", "live-auction.yml", "--ref", "main", "-f", f"mode={mode}")
    print("started the next run:", mode)


def main():
    windows = windows_from_workflow(open(WORKFLOW, encoding="utf-8").read())
    deadline = now() + BUDGET
    pending, last_push, pushed_status = False, None, status_of()
    while True:
        t = now()
        step = next_step(t, windows, deadline)
        if step[0] == "stop":
            print(step[1])
            return 0
        if step[0] == "wait":
            if pending:
                push()
                pending = False
            print("waiting until", step[1].isoformat(timespec="minutes"), "then", step[2])
            time.sleep(max(0, (step[1] - now()).total_seconds()))
            if step[2] == "hand over":
                hand_over("standby")
                return 0
            continue
        if t >= deadline:
            if pending:
                push()
            hand_over("live")
            return 0
        poll = run(sys.executable, os.path.join(ROOT, "scripts", "poll_auction.py"), check=False)
        print(poll.stdout.strip().splitlines()[-1] if poll.stdout.strip() else poll.stderr.strip()[-300:])
        if run("git", "status", "--porcelain", LIVE_FILE).stdout.strip():
            pending = True
        status = status_of()
        if should_push(pending, last_push, t, status, pushed_status):
            push()
            pending, last_push, pushed_status = False, now(), status
        if status == "done" and "not polling" in poll.stdout:
            if pending:
                push()
            print("auction complete")
            return 0
        time.sleep(POLL)


if __name__ == "__main__":
    sys.exit(main())
