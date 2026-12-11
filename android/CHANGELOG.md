# Overlytix for Android: releases

Newest first. The release workflow publishes the section for the version in `android/app/build.gradle`.

## 1.1.3

- Offline from the first launch now covers every finished season, the record book since 2008 and past auctions, so History, the Analyst and past auctions open with no connection. News, expert talk and the coming auction still need one, because they change by the hour.
- The Analyst tries again when a file could not be read, for example when it was first opened offline, instead of saying it has no data until the app is restarted.

## 1.1.2

- The data stays current: news and expert talk are read every 30 minutes and the daily builds run on time, because the jobs are now started when they are due instead of waiting for GitHub's schedules, which were running hours late.
- Home shows "Updated <time> · x min ago" for the newest data the app holds, and the dot turns amber if that is more than two hours old.
- Auction day: the live tracker gets ready ahead of time and keeps itself running all day, polling every minute.
- Expert talk follows Cricbuzz, R Ashwin and Harsha Bhogle, Shorts included, beside our own prices.
- Punjab Kings' and Gujarat Titans' purses follow the official trade fees.
- Also in this release (first given to the owner as a test build, 1.1.1):
  - The analyst answers from everything the app holds: any player (this season, last season, career since 2008, against a team, in a match, powerplay and death overs, how he got out), any team, any match, leaderboards, all-time records, the auction and the news. It forgives spelling slips, searches the data when a question is unusual, and says plainly when it has nothing.
  - It runs on the phone: no chat model, nothing typed is sent anywhere, and it works offline. It loads only when opened, so the app starts as fast as before.
  - A Refresh button in the top bar checks the central copy for newer data.
  - News now comes only from the BCCI, the IPL, ESPNcricinfo, Cricbuzz and the teams' own sites.
  - The analyst's window is solid and easier to read.

## 1.1.0

- Opens at once, even on a slow connection: a copy of the app is packed inside the download for the first launch, and the app keeps its own up-to-date copy after that.
- Works offline from the first launch.
- The logo is on screen from the first frame.
- New bottom tab bar: Home, Matches, News, Auction and More.
- Videos section for Overlytix Shorts and featured analysis (appears once the first videos are published).
- Targets Android 16, as Google Play now requires.

## 1.0.0

- First Android release: the live Overlytix site in an app, with the Overlytix icon and launch screen.
- Back button walks the app's own screens.
- Links to other sites open in the phone's browser.
