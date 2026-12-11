#!/usr/bin/env python3
"""Daily call budget for any keyed API a data job uses.

Rule for this project: only the scheduled jobs in this repository call outside services, the apps
never do, and a job that uses an API key spends from a daily budget recorded in a ledger file. When
the day's budget is gone the job stops calling and the apps keep showing the last good file.

    from api_budget import Budget
    b = Budget("cricapi", per_day=90)          # keep a margin under the provider's real limit
    if b.spend():                              # False once today's calls are used up
        data = call_the_api()
    b.save()                                   # commit data/api-budget.json with the data file

Days are counted in UTC, which is when most providers reset. No job uses a keyed API today:
news, auction, season and video data all come from open feeds and files.
"""
import datetime as dt, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, "data", "api-budget.json")


class Budget:
    def __init__(self, name, per_day, path=LEDGER, today=None):
        self.name, self.per_day, self.path = name, int(per_day), path
        self.today = today or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        try:
            self.ledger = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            self.ledger = {}
        row = self.ledger.get(name) or {}
        if row.get("day") != self.today:
            row = {"day": self.today, "used": 0}
        row["perDay"] = self.per_day
        self.ledger[name] = row

    @property
    def left(self):
        return max(0, self.per_day - self.ledger[self.name]["used"])

    def spend(self, calls=1):
        """Reserve `calls` from today's budget. Returns False, and reserves nothing, if they do not fit."""
        if calls > self.left:
            return False
        self.ledger[self.name]["used"] += calls
        return True

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        json.dump(self.ledger, open(self.path, "w", encoding="utf-8"), indent=1, sort_keys=True)
