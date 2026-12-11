# App content declarations

| Play Console item | Answer | Notes |
|---|---|---|
| Ads | **No, the app does not contain ads** | No ad SDK, no sponsored content. |
| App access | **All functionality is available without special access** | No sign-in, no paywall. |
| Target audience and content | **18 and over** recommended (13 and over is also defensible) | A general-audience sports app, not designed for children. Choosing an adult age band keeps it outside the Families policy. Do not select any band under 13. |
| News apps | **No** | The category is Sports. The app links to headlines from other publishers and publishes no articles of its own. If Play asks, the news feature is an aggregator of links: it shows the publisher's name on every item and opens the publisher's site. |
| Government apps | No | |
| Financial features | None | Auction prices are sports statistics, not financial services. |
| Health | None | |
| COVID-19 contact tracing and status | No | |
| Data safety | See data-safety.md | |

## Content rating questionnaire (IARC)

Category: **Reference, News, or Educational** (if offered "Sports" under utility-style apps, either is acceptable; the answers below are the same).

| Question | Answer |
|---|---|
| Violence, blood, frightening content | No |
| Sexual content or nudity | No |
| Profanity or crude humour | No |
| Controlled substances (drugs, alcohol, tobacco) | No |
| Gambling: simulated gambling, real-money gambling, or betting information | **No** |
| Users can interact or exchange content with other users | No |
| Shares the user's location with other users | No |
| Allows purchases of digital goods | No |
| Unrestricted web access (a general browser) | No. Outside links open in the phone's own browser. |

Expected result: Everyone / PEGI 3 / IARC 3+.

**Gambling is the answer to protect.** Cricket apps are often rejected or re-rated for betting tie-ins. The app carries no odds, no betting or fantasy-contest links, and the news builder filters betting and fantasy-tips items (`JUNK` in `scripts/build_news.py`). Predictions shown in the app are statistical forecasts with no stake. Keep it that way.
