# IMI Android release validation

This file documents the standalone Android build target.

- Application ID: `app.imi.terminal`
- Current version: `1.3.1`
- Primary UI: `app/src/main/assets/index.html` (14 research pages, evidence-based specialist review index, independent Groq candidate workspace, and authenticated server connection settings)
- Build workflow: `.github/workflows/imi-android-apk.yml`
- Build type: debug APK, signed with the Android build's debug key.
- Startup checks: WebView must render the IMI terminal root and header; process-alive-only checks are not accepted. Startup diagnostics include Android and WebView provider details.
- Market data: BiQuote read-only market feeds; backend API token is configured by the operator.
- Signal generation: rule-based plans from validated market snapshots and current BiQuote bid/ask; no guaranteed profitability or calibrated win-rate claim.
- Broker execution: not connected in this Android release. The existing MT4 EA is a separate, manually configured, one-shot Demo-only component and is not an automatic signal receiver.
- Do not enable automated execution until a separately reviewed MT4 bridge, Alpari Demo account attestation, broker contract metadata, and end-to-end Demo tests are complete.

The workflow validates embedded JavaScript, public BiQuote feed contracts, package identity, APK signature, and uploads the installable artifact.
