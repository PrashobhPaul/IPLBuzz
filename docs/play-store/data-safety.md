# Data safety form

Answers for Play Console > App content > Data safety. They describe the app in this repository; check them against `privacy.html` whenever the app changes.

| Question | Answer | Why |
|---|---|---|
| Does your app collect or share any of the required user data types? | **No** | No account, no forms, no analytics, no advertising SDK. The Android app requests only the INTERNET permission. |
| Is all of the user data collected by your app encrypted in transit? | Not asked when the answer above is No. All traffic is HTTPS; cleartext is disabled in the manifest. | |
| Do you provide a way for users to request that their data is deleted? | Not asked when nothing is collected. | |

## Things that look like data collection but are not

- **Chosen season and offline copy.** Stored on the device only (localStorage and the browser cache). Never transmitted. Play's form covers data that leaves the device.
- **In-app assistant.** Answers are computed on the device from the season data. No text is sent anywhere. The analyst (`analyst.js`) is rules, statistics and a ranked search that run in the app; there is no language model and no hosted service behind it, and the code path that could have called one was removed on 9 Dec 2026.
- **Server logs.** GitHub Pages, which hosts the files, sees the IP address of each request like any web host. The project has no access to those logs.
- **YouTube.** A video is requested from YouTube only after the user taps it, through the privacy-enhanced player. Google's own disclosure covers the player.
- **Live scores.** The Firebase read path in the code is switched off (`CONFIG.live.enabled` is false).

## If any of these are added later, the form changes

| Addition | Data type to declare |
|---|---|
| Sign-in or favourites synced to a server | Personal info (email or user ID) |
| Push notifications through Firebase | Device or other IDs |
| Crash reporting or analytics | App activity, diagnostics, device IDs |
| Advertising | Device IDs, app activity; ads declaration changes to Yes |
