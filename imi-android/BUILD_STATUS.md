# IMI Android release validation

This file documents the standalone Android release target.

- Application ID: `app.imi.terminal`
- Native version: `1.3.7` (`versionCode 20`)
- Primary UI: `app/src/main/assets/index.html`
- Build workflow: `.github/workflows/imi-android-apk.yml`
- Release build: signed APK using the persistent IMI release keystore on the self-hosted GitHub Actions runner.
- Startup: embedded WebView content is checked for a rendered terminal and the in-app update control before the native splash screen is dismissed.
- Web-content updates: the home-screen **به‌روزرسانی برنامه** action checks the published web manifest, downloads the HTML terminal into app-private storage, verifies SHA-256 and compatibility, then reloads it on a stable HTTPS app origin. A previously good page is retained until the new page passes the startup readiness probe.
- Native-shell updates: the same action checks the signed APK manifest and starts an in-place Android package upgrade. Android may request user confirmation and the install-source permission; users must not uninstall the existing app. Package ID and signing certificate must match.
- Release assets: `imi-release.apk`, `imi-release.json`, `imi-web-terminal.html`, and `imi-web-update.json`.
- Tests: JavaScript syntax validation, APK package/signature verification, and Android emulator startup smoke test before release publication.
- Market data: BiQuote read-only market feeds; backend API token is configured by the operator.
- Signal generation: rule-based plans from validated market snapshots and current BiQuote bid/ask; no guaranteed profitability or calibrated win-rate claim.
- Broker execution: not connected in this Android release. The existing MT4 EA is a separate, manually configured, one-shot Demo-only component and is not an automatic signal receiver.
- Do not enable automated execution until a separately reviewed MT4 bridge, Alpari Demo account attestation, broker contract metadata, and end-to-end Demo tests are complete.

Web-only changes can be delivered through the in-app update action without replacing the APK. Changes to Java/native Android code require a new signed APK version; the update action upgrades the existing installation and preserves app-private data, provided the installed package uses the same signing identity.

- UI design source: existing IMI Subframe project (`45a22b3b84e4`), Institutional Dark tokens and IBM Plex typography; shared design system applied to every Android workspace and control without removing existing workflows.
- Two-week Chief mandate: SCALP 15–20/day, SWING 1–3/day, MULTI-DAY 1/day, conditional FUTURE TURNING POINT; >70% matured out-of-sample net win-rate objective after costs. Volume is a target, never a forced-signal quota.
