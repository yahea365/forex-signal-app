# IMI Android release validation

This file documents the standalone Android release target.

- Application ID: `app.imi.terminal`
- Native version: `1.4.4` (`versionCode 27`)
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

- UI design source: existing IMI Subframe project (`45a22b3b84e4`), with Institutional Dark tokens and IBM Plex typography. The design system is the approved reference; it is not yet fully implemented across the Android workspaces and controls.
- Two-week Chief mandate: SCALP 15–20/day, SWING 1–3/day, MULTI-DAY 1/day, conditional FUTURE TURNING POINT; >70% matured out-of-sample net win-rate objective after costs. Volume is a target, never a forced-signal quota.


## Subframe-to-APK implementation and device QA status — 2026-12-28

- The connected Subframe project `45a22b3b84e4` contains 18 IMI design pages, including Command Dashboard, Chief Review Room, Signal Families, AI Advisory Hub, Paper Trading Desk, Premium Signal Card System, and the newer Signal Home/Feed/Chart/News/Chief/Registry/History pages.
- The latest Subframe visual changes are design-source material only. They have **not** been fully ported into `app/src/main/assets/index.html`; no pixel-parity claim is permitted.
- The latest Subframe screens have not been installed and verified on the owner's physical Samsung Galaxy A34. Android emulator and Playwright QA are separate evidence and do not replace physical-device acceptance.
- The current native release source is 1.4.4 / versionCode 27. The signed WebView diagnostic workflow must validate against this exact release, not the superseded 1.3.6 artifact.
- Acceptance requires a page-by-page design-to-APK comparison at 390px, Playwright interaction checks, Android 14 startup and no-black-screen evidence, then a physical-device check before declaring the UI complete.
- The pinned Subframe design guideline is the visual source of truth: institutional dark palette, IBM Plex typography, restrained semantic colors, no unsupported performance values, and no trade action before server-verified family-manager and Chief approvals.
