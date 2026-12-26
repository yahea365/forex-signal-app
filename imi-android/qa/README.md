# IMI Android WebView diagnostics

This QA suite is intentionally isolated from the release workflow.

- Playwright validates the complete HTML document, script closure count, actual visible terminal layout, browser runtime errors, and the native readiness-probe contract.
- AndroidX/Espresso verifies that the Activity content root is visible.
- UIAutomator launches the installed app on Android 14 and waits for the real terminal heading and in-app update control; it also checks that the native splash is not left covering the terminal.
- The diagnostic workflow does not sign, publish, tag, or upload an APK release.
- Emulator evidence is retained as a short-lived Actions artifact. A physical Samsung Galaxy A34 run is still required before claiming device-specific success.
