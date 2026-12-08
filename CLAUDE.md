# Overlytix — working agreement

Display brand: **Overlytix** ("Overlytix: Cricket Analytics", tagline "Beyond the Game. Into Intelligence."), renamed from IPLBuzz on 7 Dec 2026 because "IPL" is BCCI's registered mark. The repo was renamed from `IPLBuzz` to `OverlytiX` on 8 Dec 2026, so the live app is at https://prashobhpaul.github.io/OverlytiX/ (the old `/IPLBuzz/` address no longer works). Firebase paths, localStorage keys and bot names keep their `iplbuzz` names on purpose. The main logo is the owner's own artwork (`logo-full.webp`, adopted 8 Dec 2026: blue ring, orange arrow, cricket ball and rising bars above the OVERLYTIX wordmark). App icons are the mark alone, cut from it by `scripts/brand/make_icon_from_art.py`; rerun that script if the artwork changes. The page background is drawn in code by `scripts/brand/make_bg.py`. No franchise or league marks anywhere. (`scripts/brand/make_icon.py` is the earlier code-drawn icon, kept for reference only.)

Team identity in the app (8 Dec 2026):
- **Emblems.** The ten current teams use original emblems in `logos/<code>.webp` (256px circular WebP, cut from the owner's own artwork): MI shark, CSK bull, RCB horse, KKR anchor, DC paw, SRH sun, RR camel, PBKS dragon, GT blackbuck, LSG peacock. Each motif was chosen to avoid the central motif of that team's official logo (and of the other teams' logos). Never add official franchise or league logos, and check a new or changed emblem against the current official marks first. `badges.js` serves the emblem, and falls back to the code-drawn roundel for defunct teams or a failed load. The source art is only about 290px per emblem: fine up to roughly 128px on screen; larger uses need higher-resolution masters from the owner.
- **Names.** Teams are shown by their official full names, in the app (`TEAMS[code].name`) and in the data files. Plain-text names identify the teams and are fine to use; short forms without the place name were tried on 8 Dec 2026 and dropped because they add nothing legally.
- **Deccan Chargers and Sunrisers Hyderabad are separate franchises** (Deccan Chargers was terminated in 2012; Sunrisers joined in 2013). Titles stay separate, as in the official record: Deccan Chargers 2009, Sunrisers Hyderabad 2016. The History title count carries a one-line note on the Deccan Chargers tile.

Project: single-file IPL analytics dashboard (`index.html`) driven by CSV datasets, deployed on GitHub Pages. No backend; the app reads the CSVs directly and computes stats in-browser.

## Standing rules (apply to all of this owner's work)

- **Official records are the source of truth.** Always use official/authoritative records for match data, and correct any value — including Player of the Match — to match the official record when they differ. Match data here is sourced from Cricsheet ball-by-ball records.
- **PRs: raise and merge freely.** You are pre-authorized to open pull requests and merge them without asking for permission each time. Use judgement (merge when the work is complete and checks, if any, are green); no need to pause for approval.

## Data model

Seasons live in `data/seasons/<season>/` (2025 onward), all in the same CSV layout; `data/seasons/index.json` lists them and the app's season picker reads it. `scripts/build_seasons.py` (Build season data Action, daily) generates every season from Cricsheet. Seasons listed in `data/seasons/curated.json` (2026) keep their hand-checked CSVs; the builder writes a `check-report.json` comparing them with the Cricsheet rebuild (must stay at zero differences). Each season also has `impact.json` (Runs Added model), optional `abandoned.json` (fixtures with no ball bowled, with source), `excluded.json` (voided Cricsheet matches, with source) and `points-check.json` (reference table, with source). Display names are unified across seasons through `data/names.json`.

Per-season files:
- `Schedule.csv` — one row per match (74: 70 league + 4 playoffs). Playoff rows carry a `stage` column (Qualifier 1/2, Eliminator, Final). `inn1_team`/`inn2_team` give batting order.
- `Batting.csv` / `Bowling.csv` / `FOW.csv` / `Partnerships.csv` — per-innings scorecards, keyed on `match_no` + `innings`. Player names are full display names.
- `Overs.csv` — over-by-over runs/wickets (powers worm chart + over analysis).
- `Points.csv` — final league standings; must reconcile exactly with `Schedule.csv` results.
- `Teams.csv` / `Squads.csv` — team metadata and squads.

When regenerating data, keep names, team abbreviations, and match numbering consistent across all files, and verify Orange/Purple Cap and the points table reconcile with the scorecards.
- `data/auction/2025.json`, `2026.json` — completed auctions with prices, built by `scripts/build_auctions.py` from pinned Wikipedia revisions and accepted only if they reconcile with the official iplt20.com totals, counts, top buys and (2025) team purses.
- `data/auction/2027.json` — IPL 2027 auction: purses, slots, retained/released (official IPL advisories). `cricsheetNames` maps official spellings to Cricsheet names; add an entry only after checking team and season.
- `data/auction/2027.json` `finalList` — the official final auction list (3 Dec 2026 PDF), added by `scripts/build_final_list.py` only if it reconciles with the advisory's counts; kept as-is when iplt20.com is unreachable.
- `data/auction/fair-2027.json` — fair price, range and value per pool player plus best-value targets per team, built daily by `scripts/build_fair_prices.py` (method in its docstring). Released-list vs final-list spellings of the same player go in its `SAME` map, checked by team.
- `data/auction/live-2027.json` — live auction state, written only by `scripts/poll_auction.py` (Live auction tracker Action) from the official iplt20.com feeds `api/bff/auction/2027/{sold,unsold,teams}`; `live-2027-manual.json` is the owner's hand-edited fallback, merged under official rows. Tests: `scripts/test_poll_auction.py` (real 2026 feeds in `tests/fixtures/auction-2026/`, simulated 2027 feed from `scripts/sim_auction_feed.py`).
- `data/history/*.json` — all seasons from 2008, generated by `scripts/build_history.py` via the Build history data Action. Do not hand-edit; fix the builder.
- `.github/workflows/verify-ui.yml` renders working branches headlessly and commits screenshots to `_verify/`; delete `_verify/` before merging. If a merge brings `_verify/` into `main` anyway, `.github/workflows/clean-verify.yml` removes it on the next push to `main`.
