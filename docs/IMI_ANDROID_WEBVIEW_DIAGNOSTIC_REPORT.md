# IMI Android / WebView diagnostic report

Date: 2026-12-26  
Repository: `yahea365/forex-signal-app`  
Base branch: `independent-market-intelligence/bootstrap`  
Diagnostic branch: `imi-android-webview-diagnostics-20261226`

## Findings

### 1. Malformed embedded HTML/JavaScript

File: `imi-android/app/src/main/assets/index.html`

The original terminal document had one opening inline `<script>` but three closing `</script>` tags. The first premature close was at source line 680, another was at line 743, and the final close was at line 821. This caused the browser to stop treating the remaining terminal code as JavaScript. After removing the premature document closures, the isolated duplicate tail of the AI evidence-index function remained and caused:

```
SyntaxError: Unexpected token '}'
```

The orphaned duplicate tail was removed. The final document has exactly one opening/closing script tag and one opening/closing body/html tag. The entire inline JavaScript now passes Node's parser and Chromium execution.

### 2. Weak native readiness heuristic

File: `imi-android/app/src/main/java/app/imi/terminal/MainActivity.java`

The former `verifyRenderedTerminal` accepted a JavaScript result by searching the serialized return value for generic words including `true`. That did not verify which field was true and could report readiness incorrectly.

The existing `scripts/imi-android-startup-smoke.sh` also had a coverage gap: it checked the readiness log marker and that a screenshot file exceeded 1,000 bytes, but did not inspect visible UI text or image pixels. A blank/incorrect frame could therefore escape that smoke test if the native readiness marker was emitted.

The revised probe decodes the JSON using `JSONTokener` and independently validates:
- `document.readyState === complete`
- terminal title
- visible `.shell`
- visible header
- visible in-app update control
- meaningful body text length

The splash is hidden only after all checks pass.

### 3. Splash removal resilience

The previous splash removal depended only on a `ViewPropertyAnimator` end callback. A fallback removal is now scheduled so a stale native splash cannot remain over the WebView if an animation callback is interrupted. The last 80 startup events are retained in a bounded trace.

### 4. Device diagnostics

The native startup error screen now includes a copyable diagnostic report containing app version, device manufacturer/model, Android version, Android System WebView provider/version, failure reason, and recent startup trace. WebView console errors, main-frame errors, HTTP errors, page commits, renderer termination, and readiness transitions are logged.

## Automated validation

The isolated workflow is `IMI Android WebView diagnostics (no release)`. It does not publish an APK.

- Static diagnostics on the dedicated IMI self-hosted runner: passed.
- Inline JavaScript syntax validation: passed.
- HTML structure invariant: one script open/close, one body close, one html close.
- Playwright: 3/3 passed (document structure, visible mobile terminal and navigation, native readiness contract).
- Android 14 API 34 emulator: Espresso and UIAutomator 2/2 passed.
- Android Gradle instrumentation build: successful.
- UIAutomator verifies the terminal heading and update control, confirms splash removal, and captures/decodes the screen to assert non-black pixels and sufficient visual detail.
- Logcat confirms `IMI_PAGE_READY`; no fatal exception or JavaScript console error was recorded.

Emulator identity observed in Logcat: Google `sdk_gphone64_x86_64`, Android 14 / API 34, WebView provider `com.google.android.webview/113.0.5672.136`. This is emulator evidence, not the user's Samsung device.

## Release and device limitations

- No GitHub Release, tag, or public release asset was created.
- After all automated QA jobs passed, a short-lived signed test APK was built using the existing persistent keystore. Its SHA-256 signing-certificate fingerprint was compared with the current public 1.3.6 release and matched.
- Test APK package/version remain `app.imi.terminal`, versionCode `19`, versionName `1.3.6`; the release signing identity and version metadata were not changed.
- The signed APK is an artifact for physical-device validation only, not a production release.
- No changes were made to ELIA QUANT, ELIA98, or YK65.
- The physical Samsung Galaxy A34 has not been connected to the self-hosted runner. Therefore device-specific success is **not yet certified**. The A34's actual Android System WebView provider/version and device Logcat are still required before release approval.


## Signed physical-device test artifact

The gated signed-test job passed after the static, Playwright, and Android 14 emulator jobs passed.

- Artifact: `imi-android-1.3.6-signed-test-apk`
- Existing release certificate match: `IMI_RELEASE_CERTIFICATE_MATCH=YES`
- Build: `BUILD SUCCESSFUL`
- APK SHA-256: `3431f3d385ffba3505055373c2e897c217f906e39be118591d6068a4dc3839b0`
- Workflow run: https://github.com/yahea365/forex-signal-app/actions/runs/51953762067

Install this APK over the existing app; do not uninstall the current app or clear its data. This test artifact expires from Actions storage after seven days.
