<div align="center">

<img src="logo-full.webp" alt="Overlytix" width="280" />

# Overlytix: Cricket Analytics

**Beyond the Game. Into Intelligence.**

The scorecard tells you what happened. Overlytix shows you why:<br>
ball-by-ball analytics for the 2025 and 2026 Indian Premier League (IPL) seasons, auction value grades,<br>
and the record book of every season since 2008, in one free app that keeps working offline.

### [Open the app](https://prashobhpaul.github.io/OverlytiX/) &nbsp;·&nbsp; [Install it](#install) &nbsp;·&nbsp; [See what's inside](#whats-inside)

<sub>Independent fan analytics. Not affiliated with the BCCI, the IPL or any franchise.</sub>

</div>

<p align="center">
  <img src="docs/screens/home.webp" width="19%" alt="Home: auction countdown, champions and the final" />
  <img src="docs/screens/auction.webp" width="19%" alt="Auction hub: purse race for all ten teams" />
  <img src="docs/screens/report-cards.webp" width="19%" alt="Auction report cards: every buy graded" />
  <img src="docs/screens/match.webp" width="19%" alt="Match view: result, player of the match and worm chart" />
  <img src="docs/screens/history.webp" width="19%" alt="History: every season and title count" />
</p>

---

## Why Overlytix

- **It judges the auction, it doesn't only report it.** Every buy from the 2025 and 2026 auctions is graded on what the player went on to deliver that season: steal, fair or overpaid, team by team. The 2027 auction is the first we cover live.
- **Every match, down to the ball.** Worm charts, over-by-over analysis, partnerships, player analysis and key moments for every match of IPL 2025 and IPL 2026.
- **Nineteen seasons of records in your pocket.** Champions, Orange and Purple Caps, all-time records and head-to-heads from 2008 to 2026, drawn from 1,243 matches.
- **Numbers that add up.** Everything is computed from ball-by-ball records and cross-checked against official results, so each leaderboard reconciles with the scorecards.
- **No network, no problem.** Install it once and it opens like a native app on phone, tablet or desktop. Free, with no sign-up.

## What's inside

| Section | What you get |
|---|---|
| **Home** | The season at a glance: champions, the final, final standings with the playoff cut-off, and season awards. |
| **News** | IPL headlines from across the press, grouped by story and refreshed every 30 minutes. Each story carries a label (Official, Widely reported, Reported, Unconfirmed or Analysis) so a rumour never reads like an announcement, and every headline opens on the publisher's own site. Filter by team. |
| **Auction hub** | The IPL 2027 auction in one place: purse race for all ten teams, retained and released squads with each player's IPL career, the player pool with a fair price for each name, and the best-value targets for every team. |
| **Live auction tracker** | On auction day, each sale appears with a Bargain / Fair / Overpaid verdict against our fair range, next to the money and slots every team has left. |
| **Auction report cards** | The 2025 mega auction and the 2026 mini auction, graded a season later. See which teams bought well, their best and worst buys, and the biggest steals and busts. |
| **Matches** | Every match with a full scorecard and six analytics views: Scorecard, Worm Chart, Over Analysis, Partnerships, Player Analysis and Key Moments. |
| **Stats** | Season leaderboards for runs, strike rate, average, wickets, economy, dot balls, Player of the Match awards and more. |
| **Teams** | Each side's story of the season, key performers, where they finished, and the full squad with captain and coach. |
| **History** | Every season since 2008: champions, cap winners, title count, all-time records, and head-to-head and all-time team records. |
| **Overlytix Analyst** | Answers questions from everything the app holds (players, teams, matches, records since 2008, the auction, the news). It computes and searches on the device: no language model, no server, nothing typed is sent anywhere. |

A season picker at the top switches the whole app between IPL 2025 and IPL 2026.

<p align="center">
  <img src="docs/screens/teams-desktop.webp" width="88%" alt="Teams view on desktop" />
</p>

## Auction day: 16 December 2026

The IPL 2027 player auction starts in Goa at 11:00 Indian Standard Time (IST). Until then, the Auction hub shows a countdown and what to watch for each team. Once bidding starts, the Live tracker refreshes every minute with:

- each sale and its verdict against our fair range,
- the purse, slots and overseas slots each team has left,
- the running list of unsold players.

## IPL 2026 at a glance

| | |
|---|---|
| **Champions** | Royal Challengers Bengaluru |
| **Runners-up** | Gujarat Titans |
| **Orange Cap** | Vaibhav Sooryavanshi, 776 runs |
| **Purple Cap** | Kagiso Rabada, 29 wickets |

## Install

Overlytix is a progressive web app (PWA): it installs from the browser, launches like a native app and keeps working with no network.

- **Android app:** download [Overlytix.apk](https://prashobhpaul.github.io/OverlytiX/downloads/Overlytix.apk) (every version is also under [Releases](https://github.com/PrashobhPaul/OverlytiX/releases)) and open it. Android will ask you to allow installs from your browser, because the app is not on the Play Store yet. Needs Android 8 or later. The app shows the live site, so it stays current without reinstalling.
- **Android or iPhone, without the download:** open the [live app](https://prashobhpaul.github.io/OverlytiX/), then choose **Add to Home Screen**.
- **Desktop (Chrome or Edge):** open the [live app](https://prashobhpaul.github.io/OverlytiX/) and click the **Install** icon in the address bar.

## How the numbers are made

- **Match data** comes from [Cricsheet](https://cricsheet.org) ball-by-ball records, under the Open Database License (ODbL). Leaderboards, the points table and every chart are computed from those records in your browser.
- **Auction data** comes from the official IPL advisories and auction lists, and is accepted only when totals, counts and top buys reconcile with the official figures.
- **Player value** uses our Runs Added model. Every ball moves a side's expected total; a batter is credited for the runs and the balls used, a bowler for the runs and wickets that follow. Zero is an average IPL player that season. Fair prices and auction grades are built on it.
- **Checks run automatically.** The history build fails loudly if a champion or cap winner disagrees with the official record.

## Honest limits

- **Full match analytics cover 2025 and 2026 only.** Seasons from 2008 to 2024 appear in History as champions, cap winners and records, without match-by-match scorecards.
- **Live ball-by-ball scores are off between seasons.** The app covers completed seasons in full; live scoring is planned to return with IPL 2027.
- **Live auction updates can lag by a few minutes.** They depend on the official feed and on scheduled jobs that can start late.
- **News labels are set by rule, not by a reporter.** A story is marked Unconfirmed from the wording of its headlines, and Widely reported from the number of publishers carrying it. Neither means it is true. We show headlines and links only, and take a story down when it proves wrong.
- **Fair prices are estimates.** They show what a player's recent impact is worth, not what a team will bid, and one season's impact only weakly predicts the next.
- **Runs Added covers batting and bowling only.** Fielding, wicketkeeping and captaincy are not counted.
- **The Android app is a shell around the live site** with a copy of the app packed inside, so it opens at once and works offline from the first launch for every finished season, the record book and past auctions; news, expert talk and the coming auction need a connection. It is installed from a download, not from the Play Store yet.
- **No official logos or player photos.** Team emblems and player avatars are our own artwork, used only to tell teams and players apart.

## What's next

- IPL 2027: the new season, with live scores switched back on.
- The Android app on the Play Store.
- Video breakdowns of the analytics, on YouTube and inside the app.

---

<details>
<summary><b>For developers</b>: run it, data model, and how it stays current</summary>

### Run it yourself

It is a static site with no build step: `index.html`, comma-separated values (CSV) and JSON data, and a service worker (`sw.js`) for offline loads. Any static host works (GitHub Pages, Cloudflare Pages, Netlify).

- [Download ZIP](https://github.com/PrashobhPaul/OverlytiX/archive/refs/heads/main.zip), or clone `https://github.com/PrashobhPaul/OverlytiX.git`
- Serve the folder over `http://` (the app fetches its data, so `file://` will not work):

```bash
cd OverlytiX
python3 -m http.server 8000
# open http://localhost:8000
```

### Data model

Each season (2025 onward) lives in `data/seasons/<season>/` and is chosen with the season picker. All data loads at startup; there is no backend.

| File | What |
|---|---|
| `Schedule.csv` | All matches: teams, venue, result, scores, Player of the Match, toss, playoff stage |
| `Points.csv` | Final league table |
| `Batting.csv` · `Bowling.csv` | Per-innings batting and bowling scorecards |
| `FOW.csv` · `Partnerships.csv` | Fall of wickets and partnerships per innings |
| `Overs.csv` | Over-by-over runs and wickets (worm chart and over analysis) |
| `Teams.csv` · `Squads.csv` | Team metadata and full squads |

News lives in `data/news.json`. The **News feed** GitHub Action rebuilds it every 30 minutes from public news feeds (headline, publisher and link only). To take a story down, add a few words of its headline to `data/news-removed.json`.

All-time history lives in `data/history/*.json`. The **Build history data** GitHub Action rebuilds it from Cricsheet every Monday, or on demand. Auction data lives in `data/auction/`.

### Live auction data

The **Live auction tracker** Action (`.github/workflows/live-auction.yml`, `scripts/poll_auction.py`) reads the official sold, unsold and teams feeds every 5 minutes on 16 and 17 December and commits `data/auction/live-2027.json` when something changes. If the official feed is down or wrong, it keeps the last good data and records the error.

As a fallback, open `data/auction/live-2027-manual.json` in the GitHub web editor, add one row per sale to `sold` (`{"player": "Name as on the official list", "team": "CSK", "price": 2.5}`, price in crore) and unsold names to `unsold`, then commit. The Action merges it within a couple of minutes. Official rows always win over hand-entered ones, and names not on the official list are skipped.

### Built to be reused every season

Everything season-specific sits in one `CONFIG` block at the top of `index.html`:

- Point `CONFIG.data.*` at the next season's files and change `CONFIG.season`; the app adapts with no other code changes.
- `CONFIG.live` switches live scores back on: `worker.js` (a Cloudflare Worker) polls CricAPI into Firebase and the app reads from there. `admin.html` ingests fresh CSV files.
- The in-app analyst (`analyst.js`) works on the device from the app's own data. By the owner's rule it never calls a language model and needs no key.

</details>

---

<div align="center"><sub>Match data © <a href="https://cricsheet.org">Cricsheet</a> (ODbL) and official IPL releases. Overlytix is independent fan analytics, not affiliated with, endorsed by or sponsored by the BCCI, the IPL or any franchise. Team names are used only to identify the teams. Team emblems and player avatars are original artwork, not the official logos of any team.</sub></div>
