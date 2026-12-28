#!/usr/bin/env bash
set -euo pipefail

APK="$GITHUB_WORKSPACE/imi-release-bundle/imi-release.apk"
LOG="/tmp/imi-startup-logcat.txt"
SCREEN="/tmp/imi-startup-screen.png"

test -s "$APK"
adb wait-for-device
adb install -r "$APK"
adb logcat -c
adb shell am force-stop app.imi.terminal || true
adb shell am start -W -n app.imi.terminal/.MainActivity

READY=0
for attempt in $(seq 1 50); do
  if adb logcat -d -s IMI_STARTUP:I | grep -q "IMI_PAGE_READY"; then
    READY=1
    break
  fi
  if adb logcat -d -s IMI_STARTUP:E | grep -q "IMI_STARTUP_ERROR"; then
    break
  fi
  sleep 1
done

adb logcat -d -t 8000 > "$LOG"
adb exec-out screencap -p > "$SCREEN"
adb shell pidof app.imi.terminal >/dev/null || {
  echo "IMI process did not remain alive after startup."
  cat "$LOG"
  exit 1
}

if [ "$READY" -ne 1 ]; then
  echo "IMI rendered-page verification failed; expected IMI_PAGE_READY marker."
  cat "$LOG"
  exit 1
fi

if grep -E "FATAL EXCEPTION|AndroidRuntime.*Process: app.imi.terminal" "$LOG" >/dev/null; then
  echo "Fatal IMI startup exception detected."
  cat "$LOG"
  exit 1
fi

test -s "$SCREEN"
SCREEN_BYTES="$(wc -c < "$SCREEN")"
if [ "$SCREEN_BYTES" -lt 1000 ]; then
  echo "Startup screenshot is unexpectedly small."
  exit 1
fi

if ! grep -E "IMI_UI_BUTTON_SELFTEST_PASS [0-9]+/[0-9]+" "$LOG" >/dev/null; then
  echo "IMI navigation button self-test did not pass."
  grep -E "IMI_UI_BUTTON_SELFTEST_(PASS|FAIL)" "$LOG" || true
  cat "$LOG"
  exit 1
fi

if ! grep -E "IMI_PUBLIC_MARKET_SELFTEST_PASS quotes=[0-9]+ candles=[0-9]+ news=[0-9]+" "$LOG" >/dev/null; then
  echo "IMI public BiQuote quote/OHLC/news self-test did not pass."
  grep -E "IMI_PUBLIC_MARKET_SELFTEST_(PASS|FAIL)" "$LOG" || true
  cat "$LOG"
  exit 1
fi

echo "IMI rendered-page, navigation and public market-data verification passed."
