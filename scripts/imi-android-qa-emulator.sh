#!/usr/bin/env bash
set +e
set -u
set -o pipefail

ROOT="${GITHUB_WORKSPACE:?GITHUB_WORKSPACE is required}"
RESULTS="$ROOT/imi-android/qa/test-results"
mkdir -p "$RESULTS"

cd "$ROOT/imi-android"
gradle --no-daemon connectedDebugAndroidTest
TEST_RC=$?

cd "$ROOT"
mkdir -p "$RESULTS"
cp -a "$ROOT/imi-android/app/build/reports/androidTests/connected/debug" "$RESULTS/android-test-report" 2>/dev/null || true
cp -a "$ROOT/imi-android/app/build/outputs/androidTest-results/connected/debug" "$RESULTS/android-test-results" 2>/dev/null || true
adb logcat -d > "$RESULTS/logcat.txt"
adb pull /sdcard/Android/data/app.imi.terminal/files/imi-terminal-startup.png "$RESULTS/imi-terminal-startup.png" || true
adb exec-out screencap -p > "$RESULTS/emulator-screen.png"

if grep -E "E/IMI_STARTUP: (JS_CONSOLE|IMI_STARTUP_ERROR|MAIN_FRAME_ERROR|WEBVIEW_RENDER_PROCESS_GONE|IMI_PAGE_NOT_READY)" "$RESULTS/logcat.txt" >/dev/null; then
  echo "Critical WebView or startup error found in emulator Logcat."
  TEST_RC=1
fi

if ! grep -q "IMI_PAGE_READY" "$RESULTS/logcat.txt"; then
  echo "Native WebView readiness marker IMI_PAGE_READY was not recorded."
  TEST_RC=1
fi

exit "$TEST_RC"
