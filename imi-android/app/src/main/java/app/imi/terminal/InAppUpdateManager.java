package app.imi.terminal;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

import javax.net.ssl.HttpsURLConnection;

public final class InAppUpdateManager {
  public interface Listener {
    void onUpdateAvailable(JSONObject release);
    void onMessage(String message);
    void onError(String message);
  }

  public static final int REQUEST_INSTALL_PERMISSION = 9412;
  private static final String TAG = "IMI_UPDATE";
  private static final String MANIFEST_URL =
      "https://github.com/yahea365/forex-signal-app/releases/latest/download/imi-release.json";
  private static final String PACKAGE_ID = "app.imi.terminal";
  private static final long MAX_MANIFEST_BYTES = 64 * 1024;
  private static final long MAX_APK_BYTES = 100L * 1024L * 1024L;

  private final Activity activity;
  private final Listener listener;
  private final ExecutorService worker = Executors.newSingleThreadExecutor();
  private final AtomicBoolean checking = new AtomicBoolean(false);
  private final AtomicBoolean downloading = new AtomicBoolean(false);
  private final SharedPreferences preferences;

  public InAppUpdateManager(Activity activity, Listener listener) {
    this.activity = activity;
    this.listener = listener;
    this.preferences = activity.getSharedPreferences("imi_update_state", Activity.MODE_PRIVATE);
  }

  public void checkForUpdates(boolean manual) {
    if (!checking.compareAndSet(false, true)) {
      if (manual) postMessage("بررسی نسخه در حال انجام است.");
      return;
    }
    worker.execute(() -> {
      try {
        HttpsURLConnection connection = openTrustedConnection(MANIFEST_URL);
        int status = connection.getResponseCode();
        if (status == HttpURLConnection.HTTP_NOT_FOUND) {
          connection.disconnect();
          if (manual) postMessage("هنوز نسخه انتشار‌یافته‌ای برای به‌روزرسانی وجود ندارد.");
          return;
        }
        if (status != HttpURLConnection.HTTP_OK) {
          connection.disconnect();
          throw new java.io.IOException("Manifest HTTP " + status);
        }

        String payload = new String(readLimited(connection.getInputStream(), MAX_MANIFEST_BYTES), "UTF-8");
        connection.disconnect();
        JSONObject release = new JSONObject(payload);
        validateManifest(release);

        long available = release.getLong("versionCode");
        long installed = installedVersionCode();
        long dismissed = preferences.getLong("imi_dismissed_version", -1);
        if (available > installed && (manual || dismissed != available)) {
          Log.i(TAG, "UPDATE_AVAILABLE versionCode=" + available + " current=" + installed);
          postUpdate(release);
        } else if (manual) {
          postMessage(available > installed
              ? "نسخه جدید در دسترس است."
              : "برنامه شما به‌روز است.");
        }
      } catch (Exception error) {
        Log.w(TAG, "UPDATE_CHECK_FAILED " + error.getClass().getSimpleName() + ": " + error.getMessage());
        if (manual) postError("بررسی به‌روزرسانی انجام نشد. اتصال اینترنت را بررسی کنید.\n" + error.getMessage());
      } finally {
        checking.set(false);
      }
    });
  }

  public void downloadAndInstall(JSONObject release) {
    if (!downloading.compareAndSet(false, true)) {
      postMessage("دریافت نسخه جدید از قبل در حال انجام است.");
      return;
    }
    worker.execute(() -> {
      File partial = null;
      try {
        validateManifest(release);
        String apkUrl = release.getString("apkUrl");
        String expectedHash = release.getString("sha256").toLowerCase();
        File directory = new File(activity.getCacheDir(), "imi-updates");
        if (!directory.exists() && !directory.mkdirs()) {
          throw new java.io.IOException("Cannot create update cache directory");
        }

        partial = new File(directory, "imi-release.apk.part");
        File apk = new File(directory, "imi-release.apk");
        if (partial.exists()) partial.delete();

        HttpsURLConnection connection = openTrustedConnection(apkUrl);
        int status = connection.getResponseCode();
        if (status != HttpURLConnection.HTTP_OK) {
          connection.disconnect();
          throw new java.io.IOException("APK HTTP " + status);
        }
        long contentLength = connection.getContentLengthLong();
        if (contentLength > MAX_APK_BYTES) {
          connection.disconnect();
          throw new java.io.IOException("APK exceeds the 100 MB safety limit");
        }

        try (InputStream input = connection.getInputStream();
             FileOutputStream output = new FileOutputStream(partial)) {
          byte[] buffer = new byte[16 * 1024];
          int read;
          long total = 0;
          while ((read = input.read(buffer)) != -1) {
            total += read;
            if (total > MAX_APK_BYTES) throw new java.io.IOException("APK exceeds the 100 MB safety limit");
            output.write(buffer, 0, read);
          }
          output.getFD().sync();
        } finally {
          connection.disconnect();
        }

        String actualHash = sha256(partial);
        if (!MessageDigest.isEqual(expectedHash.getBytes("US-ASCII"), actualHash.getBytes("US-ASCII"))) {
          throw new SecurityException("Downloaded APK SHA-256 does not match the release manifest");
        }
        validateApk(partial, release);

        if (apk.exists() && !apk.delete()) throw new java.io.IOException("Cannot replace cached update file");
        if (!partial.renameTo(apk)) throw new java.io.IOException("Cannot finalize downloaded APK");
        post(() -> beginInstall(apk));
      } catch (Exception error) {
        if (partial != null && partial.exists()) partial.delete();
        Log.e(TAG, "UPDATE_DOWNLOAD_FAILED", error);
        postError("دریافت یا بررسی فایل به‌روزرسانی ناموفق بود.\n" + error.getMessage());
        downloading.set(false);
      }
    });
  }

  private void validateManifest(JSONObject release) throws Exception {
    if (release.optInt("schemaVersion", -1) != 1) {
      throw new SecurityException("Unsupported update manifest schema");
    }
    if (!PACKAGE_ID.equals(release.optString("packageName"))) {
      throw new SecurityException("Package identity mismatch");
    }
    if (release.optLong("versionCode", -1) <= 0 ||
        release.optString("versionName").trim().isEmpty()) {
      throw new SecurityException("Invalid update version");
    }
    if (!release.optString("sha256").matches("(?i)[0-9a-f]{64}")) {
      throw new SecurityException("Invalid SHA-256 in manifest");
    }
    String cert = release.optString("signingCertificateSha256", "");
    if (!cert.matches("(?i)[0-9a-f]{64}")) {
      throw new SecurityException("Invalid signing certificate fingerprint");
    }
    URL apk = new URL(release.getString("apkUrl"));
    if (!"https".equalsIgnoreCase(apk.getProtocol()) || !isTrustedHost(apk.getHost())) {
      throw new SecurityException("APK download host is not trusted");
    }
  }

  private void validateApk(File apk, JSONObject release) throws Exception {
    int flags = Build.VERSION.SDK_INT >= 28
        ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
    PackageInfo archive = activity.getPackageManager().getPackageArchiveInfo(apk.getAbsolutePath(), flags);
    if (archive == null) throw new SecurityException("Android could not inspect the downloaded APK");
    if (!PACKAGE_ID.equals(archive.packageName)) throw new SecurityException("APK application ID mismatch");
    long version = Build.VERSION.SDK_INT >= 28 ? archive.getLongVersionCode() : archive.versionCode;
    if (version != release.getLong("versionCode")) throw new SecurityException("APK version does not match manifest");
    if (version <= installedVersionCode()) throw new SecurityException("Downloaded version is not newer");
    if (archive.versionName != null && !archive.versionName.equals(release.getString("versionName"))) {
      throw new SecurityException("APK version name does not match manifest");
    }

    String certificate = archiveSignerSha256(archive);
    String expected = release.getString("signingCertificateSha256").toLowerCase();
    if (!expected.equals(certificate)) {
      throw new SecurityException("APK signer does not match the release manifest");
    }
  }

  private String archiveSignerSha256(PackageInfo info) throws Exception {
    android.content.pm.Signature[] signatures;
    if (Build.VERSION.SDK_INT >= 28 && info.signingInfo != null) {
      signatures = info.signingInfo.getApkContentsSigners();
    } else {
      signatures = info.signatures;
    }
    if (signatures == null || signatures.length != 1) {
      throw new SecurityException("Expected one APK signing certificate");
    }
    byte[] digest = MessageDigest.getInstance("SHA-256").digest(signatures[0].toByteArray());
    return toHex(digest);
  }

  private void beginInstall(File apk) {
    if (Build.VERSION.SDK_INT >= 26 && !activity.getPackageManager().canRequestPackageInstalls()) {
      preferences.edit().putString("pending_apk", apk.getAbsolutePath()).apply();
      try {
        Intent settings = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
            Uri.parse("package:" + activity.getPackageName()));
        activity.startActivityForResult(settings, REQUEST_INSTALL_PERMISSION);
        postMessage("برای نصب به‌روزرسانی، اجازه نصب برنامه از منبع IMI را در تنظیمات اندروید فعال کنید.");
      } catch (Exception error) {
        postError("باز کردن تنظیمات اجازه نصب ممکن نشد: " + error.getMessage());
        downloading.set(false);
      }
      return;
    }
    installWithPackageInstaller(apk);
  }

  public void onActivityResult(int requestCode) {
    if (requestCode != REQUEST_INSTALL_PERMISSION) return;
    String path = preferences.getString("pending_apk", "");
    preferences.edit().remove("pending_apk").apply();
    if (Build.VERSION.SDK_INT >= 26 && !activity.getPackageManager().canRequestPackageInstalls()) {
      postError("اجازه نصب فعال نشد. بدون این اجازه، اندروید ارتقای برنامه را متوقف می‌کند.");
      downloading.set(false);
      return;
    }
    if (path.isEmpty() || !new File(path).isFile()) {
      postError("فایل به‌روزرسانی پیدا نشد. دوباره دریافت را انجام دهید.");
      downloading.set(false);
      return;
    }
    installWithPackageInstaller(new File(path));
  }

  private void installWithPackageInstaller(File apk) {
    int sessionId = -1;
    PackageInstaller installer = activity.getPackageManager().getPackageInstaller();
    try {
      PackageInstaller.SessionParams params =
          new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
      params.setAppPackageName(PACKAGE_ID);
      if (Build.VERSION.SDK_INT >= 26) params.setInstallReason(PackageManager.INSTALL_REASON_USER);
      sessionId = installer.createSession(params);

      PackageInstaller.Session session = installer.openSession(sessionId);
      try (InputStream input = new FileInputStream(apk);
           OutputStream output = session.openWrite("imi-update.apk", 0, apk.length())) {
        byte[] buffer = new byte[16 * 1024];
        int read;
        while ((read = input.read(buffer)) != -1) output.write(buffer, 0, read);
        session.fsync(output);
      }

      Intent statusIntent = new Intent(activity, InstallStatusReceiver.class);
      statusIntent.setAction(InstallStatusReceiver.ACTION_STATUS);
      statusIntent.setData(Uri.parse("imi-installer://session/" + sessionId));
      int pendingFlags = PendingIntent.FLAG_UPDATE_CURRENT;
      if (Build.VERSION.SDK_INT >= 31) pendingFlags |= PendingIntent.FLAG_MUTABLE;
      PendingIntent pending = PendingIntent.getBroadcast(activity, sessionId, statusIntent, pendingFlags);
      session.commit(pending.getIntentSender());
      session.close();
      postMessage("فایل نسخه جدید بررسی شد. تأیید نهایی را در پنجره رسمی اندروید انجام دهید.");
    } catch (Exception error) {
      if (sessionId >= 0) {
        try { installer.abandonSession(sessionId); } catch (Exception ignored) {}
      }
      Log.e(TAG, "PACKAGE_INSTALL_SESSION_FAILED", error);
      postError("اندروید نتوانست نسخه جدید را نصب کند. ممکن است امضای نسخه با نصب فعلی یکسان نباشد.\n" + error.getMessage());
      downloading.set(false);
    }
  }

  private long installedVersionCode() throws Exception {
    PackageInfo info;
    if (Build.VERSION.SDK_INT >= 33) {
      info = activity.getPackageManager().getPackageInfo(activity.getPackageName(),
          PackageManager.PackageInfoFlags.of(0));
    } else {
      info = activity.getPackageManager().getPackageInfo(activity.getPackageName(), 0);
    }
    return Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode;
  }

  private HttpsURLConnection openTrustedConnection(String address) throws Exception {
    URL current = new URL(address);
    for (int attempt = 0; attempt < 6; attempt++) {
      if (!"https".equalsIgnoreCase(current.getProtocol()) || !isTrustedHost(current.getHost())) {
        throw new SecurityException("Update URL redirected to an untrusted host");
      }
      HttpsURLConnection connection = (HttpsURLConnection) current.openConnection();
      connection.setConnectTimeout(12000);
      connection.setReadTimeout(25000);
      connection.setInstanceFollowRedirects(false);
      connection.setRequestProperty("User-Agent", "IMI-Android-Updater/1");
      connection.setRequestProperty("Accept", "application/json, application/octet-stream");
      int status = connection.getResponseCode();
      if (status >= 300 && status < 400) {
        String location = connection.getHeaderField("Location");
        connection.disconnect();
        if (location == null || location.trim().isEmpty()) {
          throw new java.io.IOException("Redirect did not include a destination");
        }
        current = new URL(current, location);
        continue;
      }
      return connection;
    }
    throw new java.io.IOException("Too many redirects while resolving update URL");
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
      int read;
      long total = 0;
      while ((read = in.read(buffer)) != -1) {
        total += read;
        if (total > limit) throw new java.io.IOException("Response exceeds size limit");
        output.write(buffer, 0, read);
      }
      return output.toByteArray();
    }
  }

  private String sha256(File file) throws Exception {
    MessageDigest digest = MessageDigest.getInstance("SHA-256");
    try (InputStream input = new FileInputStream(file)) {
      byte[] buffer = new byte[16 * 1024];
      int read;
      while ((read = input.read(buffer)) != -1) digest.update(buffer, 0, read);
    }
    return toHex(digest.digest());
  }

  private String toHex(byte[] bytes) {
    StringBuilder result = new StringBuilder();
    for (byte value : bytes) result.append(String.format("%02x", value & 0xff));
    return result.toString();
  }

  private void postUpdate(JSONObject release) {
    activity.runOnUiThread(() -> {
      if (!activity.isFinishing() && !activity.isDestroyed()) listener.onUpdateAvailable(release);
    });
  }

  private void postMessage(String message) {
    activity.runOnUiThread(() -> {
      if (!activity.isFinishing() && !activity.isDestroyed()) listener.onMessage(message);
    });
  }

  private void postError(String message) {
    activity.runOnUiThread(() -> {
      if (!activity.isFinishing() && !activity.isDestroyed()) listener.onError(message);
    });
  }

  private void post(Runnable action) {
    activity.runOnUiThread(() -> {
      if (!activity.isFinishing() && !activity.isDestroyed()) action.run();
    });
  }

  public void close() {
    worker.shutdownNow();
  }
}
