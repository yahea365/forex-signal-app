# IMI Android update system

## User experience
- The Android home-screen icon uses an adaptive launcher asset with a monochrome variant for supported launchers.
- Android 12+ receives a native splash frame. A native branded loading surface stays visible while the local WebView page initializes.
- When the verified page is ready, the loading surface fades away. If startup fails, the app displays a readable recovery screen rather than a black window.
- At launch, IMI checks the latest signed release manifest. When a higher version exists, the app offers an in-place update.
- The APK is checked against SHA-256, package ID, version and the release signing-certificate fingerprint before Android PackageInstaller receives it.
- Android may require the user to confirm installation. Ordinary sideloaded Android applications cannot silently install updates without device-owner/managed-device privileges.

## Release process
1. Keep application ID app.imi.terminal.
2. Increase versionCode and versionName in imi-android/app/build.gradle for each release.
3. Commit app source to independent-market-intelligence/bootstrap.
4. The Android workflow builds on the persistent VPS runner, signs using the private release keystore, then runs an emulator startup test.
5. On successful smoke test, the workflow publishes imi-release.apk and imi-release.json as the latest GitHub Release.
6. The installed app checks the stable manifest URL at launch and opens the official Android install confirmation for the downloaded update.

## Release signing continuity
The workflow stores its release key outside Git in:
$HOME/.config/imi/android-signing/imi-release.p12

Its password is in a separate mode-600 file beside the keystore. Never commit, upload, or copy either file into a repository artifact. Losing the release keystore means future APKs cannot update installations signed with it.

## One-time migration from old debug APKs
Older hosted-runner debug packages were signed with ephemeral debug keystores. Successful builds from December 25, 2026 have different signer certificate fingerprints. Android will reject a newly persistent release-signed APK over a previous install whose signing certificate differs. Therefore a one-time migration may be required for the currently installed debug build. Once the persistent release-signed baseline is installed, later releases can update in place with the same application ID and key.
