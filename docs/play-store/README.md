# Google Play pack

Everything Play Console asks for, written once so it can be pasted in. Each answer is true of the app as it is in this repository; if the app changes (sign-in, ads, notifications, analytics), update the matching file **before** shipping the change.

| Play Console section | File |
|---|---|
| Main store listing (name, descriptions, graphics) | [store-listing.md](store-listing.md) |
| Privacy policy URL | `https://prashobhpaul.github.io/OverlytiX/privacy.html` (source: `privacy.html`) |
| Data safety form | [data-safety.md](data-safety.md) |
| Content rating, target audience, ads, news, app access | [declarations.md](declarations.md) |
| Intellectual property, trademarks, data licences | [compliance.md](compliance.md) |
| Security | [../../SECURITY.md](../../SECURITY.md) |
| How data reaches the app | [../architecture.md](../architecture.md) |

## What only the owner can do

These need the owner's identity or money, so they cannot be automated.

1. **Developer account.** Register at Play Console. Google charges a one-time US$25 registration fee, the only cost in this project, and verifies identity.
2. **Closed test.** A personal account created after 13 November 2023 must run a closed test with at least 12 testers opted in for 14 continuous days before it can apply for production. Line up 12 people with Android phones first.
3. **Contact details.** Play shows a developer email on the listing. Decide which address to use (see store-listing.md).
4. **Licence.** The listing calls the app open source. Pick the licence for the code (see compliance.md) so that claim is exact.

## Build rules Play enforces

- **Format:** an Android App Bundle (`.aab`), not an APK. `gradle -p android bundleRelease` produces it with the same signing key.
- **Target API level:** new apps and updates must target Android 16 (API level 36) since 31 August 2026. `android/app/build.gradle` targets 36.
- **Signing:** enrol in Play App Signing and upload with the existing release key as the upload key. People who installed the APK from the website must uninstall it once before installing from Play only if Play's signing key differs from ours; choosing "use my own key" at enrolment avoids that.
- **Package name:** `com.prashobhpaul.overlytix`. It can never change once published.
