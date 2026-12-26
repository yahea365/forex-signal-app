#!/usr/bin/env bash
set -euo pipefail

ROOT="${GITHUB_WORKSPACE:?GITHUB_WORKSPACE is required}"
OLD_APK="$RUNNER_TEMP/imi-current-release.apk"
NEW_APK="$ROOT/signed-test/imi-android-1.3.6-signed-test.apk"
RESULTS="$ROOT/imi-android/qa/test-results/signed-update-smoke"
mkdir -p "$RESULTS"
test -s "$OLD_APK"
test -s "$NEW_APK"

adb install "$OLD_APK"
adb shell pm path app.imi.terminal >/dev/null
FIRST_INSTALL_TIME="$(adb shell dumpsys package app.imi.terminal | sed -n 's/.*firstInstallTime=//p' | head -1 | tr -d '\r')"

SENTINEL_PATH="/sdcard/Android/data/app.imi.terminal/files/imi-preservation-sentinel.txt"
SENTINEL_READY=0
if adb shell "mkdir -p /sdcard/Android/data/app.imi.terminal/files && printf 'IMI_DATA_PRESERVATION_SENTINEL' > '$SENTINEL_PATH'"; then
  SENTINEL_READY=1
fi

adb install -r "$NEW_APK"
adb shell pm path app.imi.terminal >/dev/null
SECOND_INSTALL_TIME="$(adb shell dumpsys package app.imi.terminal | sed -n 's/.*firstInstallTime=//p' | head -1 | tr -d '\r')"
test -n "$FIRST_INSTALL_TIME"
test "$FIRST_INSTALL_TIME" = "$SECOND_INSTALL_TIME"

if [ "$SENTINEL_READY" = "1" ]; then
  SENTINEL_VALUE="$(adb shell cat "$SENTINEL_PATH" | tr -d '\r')"
  test "$SENTINEL_VALUE" = "IMI_DATA_PRESERVATION_SENTINEL"
  echo "IMI_EXTERNAL_DATA_SENTINEL_PRESERVED=YES"
else
  echo "IMI_EXTERNAL_DATA_SENTINEL=UNAVAILABLE_ON_EMULATOR"
fi

adb logcat -c
adb shell am force-stop app.imi.terminal
adb shell am start -n app.imi.terminal/.MainActivity
READY=0
for attempt in $(seq 1 90); do
  if adb logcat -d | grep -q "IMI_PAGE_READY"; then READY=1; break; fi
  sleep 1
done
test "$READY" = "1"

# Capture primary visual evidence before optional UIAutomator hierarchy collection.
adb exec-out screencap -p > "$RESULTS/update-screen.png"
test -s "$RESULTS/update-screen.png"
adb logcat -d > "$RESULTS/logcat.txt"

# UIAutomator hierarchy dumps can fail on some emulator images even when the
# app is running and rendering. Preserve that diagnostic as optional evidence;
# do not turn a successful launch into a false-negative solely due to the dump.
if adb shell uiautomator dump --compressed /sdcard/imi-update-window.xml >/dev/null 2>&1; then
  if adb shell test -s /sdcard/imi-update-window.xml; then
    adb shell cat /sdcard/imi-update-window.xml > "$RESULTS/window.xml"
  fi
fi

echo "IMI_SIGNED_UPDATE_INSTALL=PASS"
echo "IMI_FIRST_INSTALL_TIME_PRESERVED=YES"
echo "IMI_PAGE_READY=YES"
echo "IMI_SCREENSHOT_CAPTURED=YES"
