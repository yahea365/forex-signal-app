package app.imi.terminal;

import android.app.Activity;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.os.Build;
import android.util.AtomicFile;
import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.URL;
import java.security.MessageDigest;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

import javax.net.ssl.HttpsURLConnection;

/**
 * Integrity-checked HTML updates for the embedded IMI terminal.
 * The Android shell remains installed; only the private app-owned HTML file is replaced.
 */
public final class WebContentUpdateManager {
  public interface Listener {
    void onUpdateAvailable(JSONObject manifest);
    void onNoUpdate();
    void onError(String message);
    void onApplied(long versionCode, String versionName);
  }

  private static final String TAG = "IMI_WEB_UPDATE";
  private static final String MANIFEST_URL =
      "https://github.com/yahea365/forex-signal-app/releases/latest/download/imi-web-update.json";
  private static final String PACKAGE_ID = "app.imi.terminal";
  private static final long MAX_MANIFEST_BYTES = 64L * 1024L;
  private static final long MAX_HTML_BYTES = 6L * 1024L * 1024L;

  private final Activity activity;
  private final Listener listener;
  private final SharedPreferences preferences;
  private final ExecutorService worker = Executors.newSingleThreadExecutor();
  private final AtomicBoolean checking = new AtomicBoolean(false);
  private final AtomicBoolean downloading = new AtomicBoolean(false);

  public WebContentUpdateManager(Activity activity, Listener listener) {
    this.activity = activity;
    this.listener = listener;
    this.preferences = activity.getSharedPreferences("imi_web_update_state", Activity.MODE_PRIVATE);
    try {
      long nativeVersion = installedVersionCode();
      long recordedNative = preferences.getLong("native_version_code", -1L);
      if (recordedNative != nativeVersion) {
        long bundledWebVersion = BuildConfig.WEB_BUNDLE_VERSION_CODE;
        long storedWebVersion = preferences.getLong("web_version_code", 0L);
        preferences.edit()
            .putLong("native_version_code", nativeVersion)
            .putLong("web_version_code", Math.max(storedWebVersion, bundledWebVersion))
            .putBoolean("web_override_enabled", false)
            .apply();
      }
    } catch (Exception error) {
      Log.w(TAG, "NATIVE_VERSION_INIT_FAILED", error);
    }
  }

  public void checkForUpdates(boolean manual) {
    if (!checking.compareAndSet(false, true)) {
      if (manual) postError("بررسی به‌روزرسانی از قبل در حال انجام است.");
      return;
    }
    worker.execute(() -> {
      try {
        HttpsURLConnection connection = openTrustedConnection(MANIFEST_URL);
        int status = connection.getResponseCode();
        if (status == HttpsURLConnection.HTTP_NOT_FOUND) {
          connection.disconnect();
          if (manual) post(listener::onNoUpdate);
          return;
        }
        if (status != HttpsURLConnection.HTTP_OK) {
          connection.disconnect();
          throw new java.io.IOException("Web update manifest HTTP " + status);
        }
        String payload = new String(readLimited(connection.getInputStream(), MAX_MANIFEST_BYTES), "UTF-8");
        connection.disconnect();
        JSONObject manifest = new JSONObject(payload);
        validateManifest(manifest);

        long available = manifest.getLong("webVersionCode");
        long installed = preferences.getLong("web_version_code", 0L);
        if (available > installed) {
          Log.i(TAG, "WEB_UPDATE_AVAILABLE available=" + available + " installed=" + installed);
          post(() -> listener.onUpdateAvailable(manifest));
        } else if (manual) {
          post(listener::onNoUpdate);
        }
      } catch (Exception error) {
        Log.w(TAG, "WEB_UPDATE_CHECK_FAILED " + error.getClass().getSimpleName() + ": " + error.getMessage());
        if (manual) postError("بررسی به‌روزرسانی بخش نرم‌افزاری انجام نشد. اتصال اینترنت را بررسی کنید.\n" + error.getMessage());
      } finally {
        checking.set(false);
      }
    });
  }

  public void downloadAndApply(JSONObject manifest) {
    if (!downloading.compareAndSet(false, true)) {
      postError("دریافت به‌روزرسانی از قبل در حال انجام است.");
      return;
    }
    worker.execute(() -> {
      File temporary = null;
      HttpsURLConnection connection = null;
      try {
        validateManifest(manifest);
        File directory = new File(activity.getFilesDir(), "imi-web");
        if (!directory.exists() && !directory.mkdirs()) {
          throw new java.io.IOException("Cannot create private web update directory");
        }
        temporary = new File(directory, "index.html.part");
        if (temporary.exists() && !temporary.delete()) {
          throw new java.io.IOException("Cannot remove incomplete update file");
        }

        connection = openTrustedConnection(manifest.getString("htmlUrl"));
        int status = connection.getResponseCode();
        if (status != HttpsURLConnection.HTTP_OK) {
          throw new java.io.IOException("HTML asset HTTP " + status);
        }
        long contentLength = connection.getContentLengthLong();
        if (contentLength > MAX_HTML_BYTES) {
          throw new java.io.IOException("HTML update exceeds the 6 MB safety limit");
        }
        try (InputStream input = connection.getInputStream();
             FileOutputStream output = new FileOutputStream(temporary)) {
          byte[] buffer = new byte[16 * 1024];
          long total = 0;
          int count;
          while ((count = input.read(buffer)) != -1) {
            total += count;
            if (total > MAX_HTML_BYTES) {
              throw new java.io.IOException("HTML update exceeds the 6 MB safety limit");
            }
            output.write(buffer, 0, count);
          }
          output.getFD().sync();
        } finally {
          connection.disconnect();
          connection = null;
        }

        String actualHash = sha256(temporary);
        String expectedHash = manifest.getString("sha256").toLowerCase();
        if (!MessageDigest.isEqual(expectedHash.getBytes("US-ASCII"), actualHash.getBytes("US-ASCII"))) {
          throw new SecurityException("HTML SHA-256 does not match the release manifest");
        }
        validateHtml(temporary);

        File current = getInstalledHtml();
        File previous = getPreviousHtml();
        long previousVersion = preferences.getLong("web_version_code", 0L);
        if (preferences.getBoolean("web_override_enabled", false) && current.isFile()) {
          copyFile(current, previous);
        } else {
          try (InputStream bundled = activity.getAssets().open("index.html");
               FileOutputStream backup = new FileOutputStream(previous)) {
            copyStream(bundled, backup);
            backup.getFD().sync();
          }
        }
        preferences.edit().putLong("previous_web_version_code", previousVersion).commit();

        writeAtomically(current, temporary);
        long version = manifest.getLong("webVersionCode");
        String versionName = manifest.getString("webVersionName");
        preferences.edit()
            .putLong("web_version_code", version)
            .putBoolean("web_override_enabled", true)
            .commit();

        Log.i(TAG, "WEB_UPDATE_APPLIED versionCode=" + version + " versionName=" + versionName);
        post(() -> listener.onApplied(version, versionName));
      } catch (Exception error) {
        Log.e(TAG, "WEB_UPDATE_DOWNLOAD_FAILED", error);
        if (temporary != null && temporary.exists()) temporary.delete();
        postError("دریافت یا بررسی به‌روزرسانی ناموفق بود. نسخه فعلی دست‌نخورده باقی ماند.\n" + error.getMessage());
      } finally {
        if (connection != null) connection.disconnect();
        downloading.set(false);
      }
    });
  }

  public boolean isOverrideEnabled() {
    return preferences.getBoolean("web_override_enabled", false) && getInstalledHtml().isFile();
  }

  public File getInstalledHtml() {
    return new File(new File(activity.getFilesDir(), "imi-web"), "index.html");
  }

  /** Restores the last known-good web page after the new page fails its native readiness probe. */
  public synchronized boolean rollbackLastUpdate() {
    File previous = getPreviousHtml();
    if (!previous.isFile()) return false;
    try {
      writeAtomically(getInstalledHtml(), previous);
      long oldVersion = preferences.getLong("previous_web_version_code", 0L);
      preferences.edit()
          .putLong("web_version_code", oldVersion)
          .putBoolean("web_override_enabled", oldVersion > 0L)
          .remove("previous_web_version_code")
          .commit();
      previous.delete();
      Log.w(TAG, "WEB_UPDATE_ROLLED_BACK versionCode=" + oldVersion);
      return true;
    } catch (Exception error) {
      Log.e(TAG, "WEB_UPDATE_ROLLBACK_FAILED", error);
      return false;
    }
  }

  private File getPreviousHtml() {
    return new File(new File(activity.getFilesDir(), "imi-web"), "index.previous.html");
  }

  private void validateManifest(JSONObject manifest) throws Exception {
    if (manifest.optInt("schemaVersion", -1) != 1) {
      throw new SecurityException("Unsupported web update manifest schema");
    }
    if (!PACKAGE_ID.equals(manifest.optString("packageName"))) {
      throw new SecurityException("Web update package identity mismatch");
    }
    if (manifest.optLong("webVersionCode", -1L) <= 0L ||
        manifest.optString("webVersionName").trim().isEmpty()) {
      throw new SecurityException("Invalid web update version");
    }
    if (!manifest.optString("sha256").matches("(?i)[0-9a-f]{64}")) {
      throw new SecurityException("Invalid SHA-256 in web update manifest");
    }
    long minNative = manifest.optLong("minAppVersionCode", 1L);
    if (installedVersionCode() < minNative) {
      throw new SecurityException("این به‌روزرسانی به نسخه جدیدتری از هسته اندروید نیاز دارد.");
    }
    URL html = new URL(manifest.getString("htmlUrl"));
    if (!"https".equalsIgnoreCase(html.getProtocol()) || !isTrustedHost(html.getHost())) {
      throw new SecurityException("HTML update host is not trusted");
    }
  }

  private void validateHtml(File file) throws Exception {
    String html = new String(readFileLimited(file, MAX_HTML_BYTES), "UTF-8");
    if (html.length() < 20000 || !html.toLowerCase().contains("<html") ||
        !html.contains("class=\"shell\"") || !html.contains("class=\"head\"") ||
        !html.contains("id=\"appUpdateButton\"") || !html.contains("Market Intelligence")) {
      throw new SecurityException("Downloaded HTML is not a complete compatible IMI terminal");
    }
  }

  private long installedVersionCode() throws Exception {
    PackageInfo info;
    if (Build.VERSION.SDK_INT >= 33) {
      info = activity.getPackageManager().getPackageInfo(PACKAGE_ID,
          android.content.pm.PackageManager.PackageInfoFlags.of(0));
    } else {
      info = activity.getPackageManager().getPackageInfo(PACKAGE_ID, 0);
    }
    return Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode;
  }

  private HttpsURLConnection openTrustedConnection(String address) throws Exception {
    URL current = new URL(address);
    for (int attempt = 0; attempt < 7; attempt++) {
      if (!"https".equalsIgnoreCase(current.getProtocol()) || !isTrustedHost(current.getHost())) {
        throw new SecurityException("Update URL redirected to an untrusted host");
      }
      HttpsURLConnection connection = (HttpsURLConnection) current.openConnection();
      connection.setConnectTimeout(12000);
      connection.setReadTimeout(30000);
      connection.setInstanceFollowRedirects(false);
      connection.setRequestProperty("User-Agent", "IMI-Web-Updater/1");
      connection.setRequestProperty("Accept", "application/json, text/html, application/octet-stream");
      int status = connection.getResponseCode();
      if (status >= 300 && status < 400) {
        String location = connection.getHeaderField("Location");
        connection.disconnect();
        if (location == null || location.trim().isEmpty()) {
          throw new java.io.IOException("Update redirect has no destination");
        }
        current = new URL(current, location);
        continue;
      }
      return connection;
    }
    throw new java.io.IOException("Too many redirects while resolving web update URL");
  }

  private boolean isTrustedHost(String host) {
    if (host == null) return false;
    String value = host.toLowerCase();
    return value.equals("github.com") || value.equals("githubusercontent.com") ||
        value.endsWith(".githubusercontent.com") ||
        value.equals("release-assets.githubusercontent.com") ||
        value.equals("objects.githubusercontent.com");
  }

  private byte[] readLimited(InputStream input, long limit) throws Exception {
    try (InputStream in = input; ByteArrayOutputStream output = new ByteArrayOutputStream()) {
      byte[] buffer = new byte[8192];
      long total = 0;
      int count;
      while ((count = in.read(buffer)) != -1) {
        total += count;
        if (total > limit) throw new java.io.IOException("Response exceeds size limit");
        output.write(buffer, 0, count);
      }
      return output.toByteArray();
    }
  }

  private byte[] readFileLimited(File file, long limit) throws Exception {
    try (InputStream input = new FileInputStream(file)) {
      return readLimited(input, limit);
    }
  }

  private String sha256(File file) throws Exception {
    MessageDigest digest = MessageDigest.getInstance("SHA-256");
    try (InputStream input = new FileInputStream(file)) {
      byte[] buffer = new byte[16 * 1024];
      int count;
      while ((count = input.read(buffer)) != -1) digest.update(buffer, 0, count);
    }
    StringBuilder result = new StringBuilder();
    for (byte value : digest.digest()) result.append(String.format("%02x", value & 0xff));
    return result.toString();
  }

  private void writeAtomically(File target, File source) throws Exception {
    AtomicFile atomic = new AtomicFile(target);
    FileOutputStream output = null;
    try {
      output = atomic.startWrite();
      try (InputStream input = new FileInputStream(source)) {
        copyStream(input, output);
      }
      output.getFD().sync();
      atomic.finishWrite(output);
      output = null;
    } catch (Exception error) {
      if (output != null) atomic.failWrite(output);
      throw error;
    }
  }

  private void copyFile(File source, File destination) throws Exception {
    try (InputStream input = new FileInputStream(source);
         FileOutputStream output = new FileOutputStream(destination)) {
      copyStream(input, output);
      output.getFD().sync();
    }
  }

  private void copyStream(InputStream input, FileOutputStream output) throws Exception {
    byte[] buffer = new byte[16 * 1024];
    int count;
    while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
  }

  private void post(Runnable action) {
    activity.runOnUiThread(() -> {
      if (!activity.isFinishing() && !activity.isDestroyed()) action.run();
    });
  }

  private void postError(String message) {
    post(() -> listener.onError(message));
  }

  /** The new page passed the native readiness probe; discard the rollback copy. */
  public synchronized void markHealthy() {
    File previous = getPreviousHtml();
    if (previous.exists()) previous.delete();
    preferences.edit().remove("previous_web_version_code").apply();
  }

  public void close() {
    worker.shutdownNow();
  }
}
