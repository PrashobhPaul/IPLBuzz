<div align="center">

<img src="logo-full.webp" alt="Overlytix" width="260" />

# Overlytix: Cricket Analytics

*Beyond the Game. Into Intelligence.*

**A complete, offline-first IPL analytics dashboard.** Scores, full scorecards, ball-by-ball charts, stats leaderboards, team profiles and an in-app analyst — in a single static web app with zero dependencies.

[**🌐 Open the live app**](https://prashobhpaul.github.io/OverlytiX/) · [**⬇️ Download**](#-download--install)

</div>

---

## 🏆 IPL 2026 at a glance

| | |
|---|---|
| **Champions** | Royal Challengers Bengaluru (beat Gujarat Titans in the Final) |
| **Runners-up** | Gujarat Titans |
| **Orange Cap** | Vaibhav Sooryavanshi — 776 runs |
| **Purple Cap** | Kagiso Rabada — 29 wickets |

---

## ⬇️ Download & Install

**Install as an app (recommended — works fully offline):**
- **Mobile (Android/iOS):** open the [live app](https://prashobhpaul.github.io/OverlytiX/), then **Add to Home Screen**.
- **Desktop (Chrome/Edge):** open the [live app](https://prashobhpaul.github.io/OverlytiX/) and click the **Install** icon in the address bar.

It's a full **PWA** — once installed it launches like a native app and keeps working with no network.

**Download the source / self-host:**
- **[⬇️ Download ZIP](https://github.com/PrashobhPaul/OverlytiX/archive/refs/heads/main.zip)**
- or clone: `git clone https://github.com/PrashobhPaul/OverlytiX.git`

Then serve the folder over any static server (the app fetches CSV data, so it needs `http://`, not `file://`):

```bash
cd OverlytiX
python3 -m http.server 8000
# open http://localhost:8000
```

---

## Features

- **Auction 2027** — countdown to the 16 Dec mini auction in Goa, the purse race for all ten teams, retained and released squads with each player's IPL career, the released-player pool, the 1,220-player register and the rules. Figures come from the official IPL media advisories (18 and 25 Nov 2026).
- **Live auction tracker** — on auction day (16 Dec 2026, 11:00 IST) the Auction view's Live tracker tab shows each sale with a Bargain / Fair / Overpaid verdict against our fair range, the purse race (purse, slots and overseas slots left), the unsold list, and refreshes every 60 s. Before the auction it shows a countdown and what to watch for each team.
- **History** — every IPL season from 2008: champions, Orange and Purple Caps, title count, all-time records, head to head and all-time team records, built from Cricsheet and checked against the official winners.
- **Home** — champions banner, final standings (with playoff cut-off) and season awards
- **Matches** — every match with detailed scorecards and analytics
- **Match Analytics** — Scorecard · animated **Worm Chart** · **Over Analysis** · Partnerships · Player Analysis · Key Moments, all derived from ball-by-ball data
- **Tournament Stats** — 16 full-season leaderboards (Orange Cap, Purple Cap, and more)
- **Teams** — for each side: crest, intro, key performers, where they finished, and the full 2026 squad (coach & captain first)
- **🏏 Overlytix Bot** — an in-app analyst that answers from the season data (works offline; upgrades to a hosted LLM when configured)

Premium, animated UI that adapts to mobile, tablet and desktop.

## Data model

Each season (2025 onward) lives in `data/seasons/<season>/` and is picked with the season selector at the top of the app. All data is loaded at startup (no backend required):

| File | What |
|---|---|
| `data/seasons/<season>/Schedule.csv` | All matches — teams, venue, result, scores, POM, toss, playoff stage |
| `Points.csv` | Final league points table (P/W/L/NR/Pts/NRR) |
| `Batting.csv` · `Bowling.csv` | Per-innings batting & bowling scorecards |
| `FOW.csv` · `Partnerships.csv` | Fall of wickets and partnerships per innings |
| `Overs.csv` | Over-by-over runs/wickets (worm chart & over analysis) |
| `Teams.csv` · `Squads.csv` | Team metadata (captain/coach) and full squads |

All-time history lives in `data/history/*.json`. The **Build history data** GitHub Action (`.github/workflows/build-data.yml`) rebuilds it from Cricsheet every Monday, or on demand, and fails loudly in `meta.json` if a champion or cap winner disagrees with the official record. Auction data lives in `data/auction/2027.json`.

**Live auction data.** The **Live auction tracker** Action (`.github/workflows/live-auction.yml`, `scripts/poll_auction.py`) reads the official sold, unsold and teams feeds behind iplt20.com/auction/2027 every 5 minutes on 16–17 Dec and commits `data/auction/live-2027.json` when something changes; GitHub can start scheduled runs late, so updates may lag. If the official feed is down or wrong, it keeps the last good data and records the error. As a fallback you can open `data/auction/live-2027-manual.json` in the GitHub web UI, add one row per sale to `sold` (`{"player": "Name as on the official list", "team": "CSK", "price": 2.5}`, price in crore) and unsold names to `unsold`, then commit: the Action merges it within a couple of minutes. Official rows always win over hand-entered ones, and names not on the official list are skipped.

Match data is sourced from **[Cricsheet](https://cricsheet.org)** ball-by-ball records (ODbL). All leaderboards, the points table and analytics are computed in-browser, so every number reconciles with the scorecards.

## 🔁 Built to be reused every season

The app is a **platform**, not a one-off. Everything season-specific is in one `CONFIG` block at the top of `index.html`:

- Point `CONFIG.data.*` at next season's CSVs and bump `CONFIG.season` — the whole app adapts with **zero code changes**.
- `CONFIG.live` re-enables live scores: `worker.js` (a Cloudflare Worker) polls CricAPI into Firebase and the app reads `iplbuzz/live`. `admin.html` ingests fresh CSVs.
- `CONFIG.chat.apiKey` switches the analyst from the built-in offline engine to a hosted LLM.

So next year: drop in new data (or flip on live mode), and Overlytix is ready for the new IPL season.

## Tech

Single-file app (`index.html`) + CSV data + a Service Worker (`sw.js`) for instant, offline-first loads. Static-host friendly (GitHub Pages / Cloudflare Pages / Netlify). No build step.

---

<div align="center"><sub>Match data © <a href="https://cricsheet.org">Cricsheet</a> (ODbL) and official IPL releases. Independent fan analytics, not affiliated with the BCCI, the IPL or any franchise. Team emblems (logos/) and player avatars are original artwork, not the official logos of any team.</sub></div>
