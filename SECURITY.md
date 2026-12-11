# Security

## Reporting a problem

Please open a private report through **Security > Report a vulnerability** on this repository's GitHub page, or an issue if the problem is not sensitive. Include what you saw and how to reproduce it. You should get a reply within a week.

## How Overlytix is built to be low-risk

- **No server and no accounts.** The app is static files. There is no login, no user database and no personal data to leak.
- **No secrets in the app.** The website and the Android app contain no API keys or credentials. Keys, if a data job ever needs one, live in GitHub Actions secrets and are used only by scheduled jobs in this repository.
- **HTTPS only.** The Android app refuses cleartext traffic and mixed content.
- **The Android app shows one site.** It loads only `https://prashobhpaul.github.io/OverlytiX/`. Any other link opens in the phone's own browser, outside the app. The app requests one permission, internet access. File access from web content is switched off.
- **Outside text is treated as text.** Headlines and video titles from outside feeds are escaped before they are shown, links are limited to `http` and `https`, and video IDs are checked against a strict pattern.
- **Signed releases.** Every Android release is signed with a release key that is kept outside this public repository. The certificate's SHA-256 fingerprint is
  `4E:09:BD:0E:5F:79:E3:CD:BE:66:DB:33:B2:64:F5:4A:84:52:B8:A9:BA:C3:5E:3F:C1:42:74:46:C1:42:ED:76`.
  An APK from anywhere else, or with a different fingerprint, is not ours.
- **Data jobs write only data.** Scheduled jobs commit generated data files; each has tests that run before it writes.

## Known limits

- The app is installed from a download until it is on Google Play, so Android shows an "unknown source" prompt.
- Third-party content (news publishers' pages, the YouTube player) is governed by those services once the reader opens it.
