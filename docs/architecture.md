# How data reaches the app

One central repository, many clients. The repository is the only thing that talks to outside sources; every phone and browser reads the files it publishes. No server, no database, no cost.

```
 outside sources                 this repository (GitHub)                    clients
 ───────────────                 ────────────────────────                    ───────
 Cricsheet (ball by ball)  ─┐
 IPL auction feeds         ─┤    scheduled jobs (GitHub Actions)             website
 news feeds (RSS)          ─┼──► write small data files, only    ──► GitHub ──► installed web app
 YouTube channel feed      ─┤    when something changed              Pages      Android app
 a keyed API, if ever      ─┘    (each with a daily call budget)    (static)   (each keeps its own copy)
```

## Why it is built this way

- **A million users cost the same as one.** Clients download static files. Nothing runs per user.
- **API keys never leave the repository.** A key lives in a GitHub Actions secret and is used by one scheduled job. It is never in the app, so it cannot be copied out of the app, and usage does not grow with the number of users.
- **One job per source, with a budget.** A job that uses a keyed API spends from a daily budget (`scripts/api_budget.py`, ledger in `data/api-budget.json`). When the budget is used up the job stops calling and the apps keep the last good file. No job uses a keyed API today.
- **Files change only when the facts change.** Each builder compares with the previous file and writes nothing if nothing changed, so clients re-download nothing.

## What refreshes when

| Data | File | Source | How often |
|---|---|---|---|
| News | `data/news.json` | trusted publishers' feeds | every 30 minutes |
| Expert talk | `data/experts.json` | video titles on the expert channels | every 30 minutes |
| Live auction | `data/auction/live-2027.json` | official auction feeds | polled every minute on auction days, published at most every 5 minutes |
| Auction lists, purses, fair prices | `data/auction/*.json` | official advisories, our model | daily |
| Seasons (scorecards, overs, impact) | `data/seasons/<year>/` | Cricsheet | daily |
| History since 2008 | `data/history/*.json` | Cricsheet | weekly |
| Videos | `data/videos.json` | the channel's public upload feed | every 3 hours |

These times hold only when something starts the jobs on time; see "The clock".

## The clock

GitHub's own schedules are not dependable. In December 2026 the daily build started 9 to 14 hours late and the 30-minute news job ran about twice a day, so the app's "Updated" time fell hours behind. Many projects report the same since late August 2026.

- **Pulse** (`.github/workflows/pulse.yml`, `scripts/pulse.py`) checks when each job last ran and starts the overdue ones with `workflow_dispatch`, which GitHub runs straight away. It writes nothing; each job commits its own data only when the data changed.
- **On auction days** pulse starts the tracker's long run (`scripts/tracker_loop.py`): a standby run up to 36 hours ahead of the first window, then one job that polls every minute, pushes at most every 5 minutes (GitHub Pages is meant for about 10 builds an hour) and hands over to a fresh job before GitHub's 6-hour limit. This does not depend on any schedule once it has started.
- **What starts pulse:** its own schedule (every 10 minutes, as late as GitHub's other schedules) and, for punctual timing, an outside clock that calls `workflow_dispatch` on `pulse.yml` every 5 minutes. A free cron service such as cron-job.org does this. It needs a fine-grained GitHub token that can only run this repository's workflows, which only the owner can create:
  1. GitHub, Settings, Developer settings, Personal access tokens, Fine-grained tokens, Generate new token. Name "Overlytix clock"; Repository access: Only select repositories, OverlytiX; Repository permissions: Actions, Read and write. Nothing else. Copy the token.
  2. cron-job.org, Create cronjob. URL `https://api.github.com/repos/PrashobhPaul/OverlytiX/actions/workflows/pulse.yml/dispatches`; every 5 minutes. Advanced: method POST; headers `Accept: application/vnd.github+json`, `Authorization: Bearer <the token>`, `X-GitHub-Api-Version: 2022-11-28`; body `{"ref":"main"}`. A good call answers 204.
  3. Put a reminder for the token's expiry date. The runs list in the Actions tab shows "Pulse (workflow_dispatch)" for the clock's runs and "Pulse (schedule)" for GitHub's own.
- The token can start, cancel and re-run workflows in this repository and do nothing else: it cannot change code or data, read secrets, or touch other repositories.

## How a client stays current without wasting data

1. On launch the app shows what it already has on the phone, at once (`sw.js`).
2. In the background it asks the server "has this file changed?". An unchanged file costs a few hundred bytes.
3. If a file changed, the new copy is stored and the screen that shows it is refreshed (news) or a "newer version is ready" notice appears (the app itself).
4. The Android app also carries a packed copy of the app for its first launch and for when the site cannot be reached.

`scripts/perf_check.py` measures this on throttled 3G and 2G connections and fails if a repeat visit is slower than its budget.

## Limits to know before this is used by lakhs of people

- **GitHub Pages is not built for very heavy traffic.** GitHub documents a soft limit of about 100 GB of bandwidth a month for a Pages site. Ordinary use is far below it. A live auction or live match followed by a hundred thousand people at once is not: a small file fetched every 30 seconds by 100,000 people for six hours is well over 100 GB in a day.
- **The fix is free:** put the site behind a free content delivery network (Cloudflare's free plan) on a domain the owner controls, with a short cache time for live files. Phones then hit the network's edge, and GitHub is asked only once per cache period however many people are watching. This needs one DNS change by the owner and no code change beyond the site address.
- **Scheduled jobs can start late.** See "The clock". For ball-by-ball live scoring the job cadence (minutes) is the floor; true second-by-second scores need a licensed live feed, which is not free.
- **Repository growth.** Every data update is a commit. Files are small and change only when the facts change, but the history grows; if it becomes heavy, generated data can move to its own branch without changing the app.
