# Compliance notes

What the app relies on legally, and the rules that keep it there. `CLAUDE.md` carries the same rules for day-to-day work.

## Names, marks and likeness

| Item | Position | Rule |
|---|---|---|
| App name and icon | "Overlytix" and the owner's own logo. Renamed from IPLBuzz on 7 Dec 2026 because "IPL" is a registered mark of the BCCI. | Never put "IPL", a league mark or a franchise mark in the app name, icon, package name or feature graphic. |
| Team names | Official full names, as plain text, to identify the teams (nominative use). | Text only. No stylised wordmarks. |
| Team emblems | Ten original emblems from the owner's artwork, each chosen to avoid the motif of that team's official logo. | Never add official franchise or league logos. Check any new emblem against the current official marks. |
| Player names and statistics | Facts. | No endorsement implied: never suggest a player or team is associated with the app. |
| Player photographs | None. Avatars are generated initials. | Do not add photographs without a licence that covers apps and video. |
| Disclaimer | Shown in the app footer, on the privacy page and in the store listing. | Keep it wherever team names appear prominently. |

## Data and content licences

| Source | Licence | Obligation |
|---|---|---|
| Cricsheet ball-by-ball data | Open Data Commons Open Database License (ODbL) | Attribution (in the app footer). A database derived from it and shared publicly must stay under ODbL; our derived data files are public in this repository. |
| Official league releases (auction lists, purses) | Facts taken from public advisories | Cite the advisory in the data file. No copying of the documents themselves. |
| News headlines | Headline, publisher name and link only | Never store or show article text or pictures; never fetch the articles. The free public feeds used are intended for reading, so revisit their terms before the app earns money. |
| Typefaces (Teko, DM Sans, Barlow Condensed) | SIL Open Font License 1.1 | Licence text ships in `fonts/OFL.txt`. |
| YouTube videos | The owner's own uploads | Embedded with YouTube's standard player, as YouTube's terms require. Music in a video must be licensed for it (YouTube's audio library, or none). |

## Policies most relevant to a cricket app

- **Impersonation and intellectual property (Play):** covered by the table above. This is the main rejection risk.
- **Real-money gambling, games and contests (Play):** the app has none and links to none.
- **Deceptive behaviour (Play):** forecasts are labelled as forecasts; unconfirmed news is labelled Unconfirmed.
- **User data (Play):** nothing is collected; see data-safety.md.

## Open decision: the code licence

The repository is public, but it has no licence file, so in law nobody else may reuse the code yet. To make "open source" exact, the owner should pick one:

- **MIT**: anyone may reuse the code, including commercially, with credit. Simple and common.
- **AGPL-3.0**: anyone may reuse it, but a public service built on it must publish its changes. Discourages closed copies.

Either way, state that the logo, the team emblems and the Overlytix name are **not** covered by the code licence and stay the owner's property.
