package app.imi.terminal;

import android.app.Activity;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ImageView;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.app.AlertDialog;
import android.widget.Button;
import android.widget.Toast;
import android.view.ViewGroup;
import android.content.pm.PackageInfo;
import android.util.Log;
import android.webkit.ConsoleMessage;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.net.Uri;
import android.graphics.Color;
import android.view.View;
import android.view.Gravity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.TextView;
import android.widget.ScrollView;
import android.webkit.JavascriptInterface;
import android.webkit.SslErrorHandler;
import android.net.http.SslError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebChromeClient;
import org.json.JSONObject;
import org.json.JSONTokener;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.net.URI;
import java.net.InetAddress;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.net.ssl.HttpsURLConnection;

public final class MainActivity extends Activity {
  private static final String TAG = "IMI_STARTUP";
  private WebView web;
  private FrameLayout appHost;
  private View splashView;
  private InAppUpdateManager updateManager;
  private WebContentUpdateManager webUpdateManager;
  private static final String WEB_BASE_URL = "https://appassets.androidplatform.net/imi/";
  private final Handler startupHandler = new Handler(Looper.getMainLooper());
  private int readinessAttempts = 0;
  private volatile boolean pageReady = false;
  private boolean loadingOta = false;
  private boolean otaFallbackAttempted = false;
  private final ArrayDeque<String> startupTrace = new ArrayDeque<>();
  // Market scans fan out across 12 symbol/family jobs. A bounded pool prevents
  // the old single-thread queue from serializing every HTTPS request.
  private final ExecutorService io = Executors.newFixedThreadPool(6);

  private synchronized void recordStartupTrace(String event) {
    String line = System.currentTimeMillis() + " " + event;
    if (startupTrace.size() >= 80) startupTrace.removeFirst();
    startupTrace.addLast(line);
    Log.i(TAG, "TRACE " + event);
  }

  private synchronized String getStartupTrace() {
    StringBuilder result = new StringBuilder();
    for (String line : startupTrace) result.append(line).append('\n');
    return result.toString();
  }

  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    String webViewProvider = "unavailable";
    try {
      PackageInfo providerInfo = WebView.getCurrentWebViewPackage();
      if (providerInfo != null) webViewProvider = providerInfo.packageName + "/" + providerInfo.versionName;
    } catch (Exception providerError) {
      Log.w(TAG, "WEBVIEW_PROVIDER_QUERY_FAILED " + providerError.getClass().getSimpleName());
    }
    recordStartupTrace("ENV manufacturer=" + android.os.Build.MANUFACTURER +
        " model=" + android.os.Build.MODEL +
        " android=" + android.os.Build.VERSION.RELEASE +
        " sdk=" + android.os.Build.VERSION.SDK_INT +
        " webview=" + webViewProvider);
    getWindow().setStatusBarColor(Color.rgb(7, 10, 16));
    getWindow().setNavigationBarColor(Color.rgb(7, 10, 16));
    getWindow().getDecorView().setSystemUiVisibility(0);
    appHost = new FrameLayout(this);
    appHost.setBackgroundColor(Color.rgb(7, 10, 16));
    setContentView(appHost);
    updateManager = new InAppUpdateManager(this, new InAppUpdateManager.Listener() {
      @Override public void onUpdateAvailable(org.json.JSONObject release) {
        runOnUiThread(() -> showUpdateDialog(release));
      }
      @Override public void onMessage(String message) {
        runOnUiThread(() -> Toast.makeText(MainActivity.this, message, Toast.LENGTH_LONG).show());
      }
      @Override public void onError(String message) {
        runOnUiThread(() -> new AlertDialog.Builder(MainActivity.this)
            .setTitle("به‌روزرسانی IMI").setMessage(message)
            .setPositiveButton("متوجه شدم", null).show());
      }
    });
    webUpdateManager = new WebContentUpdateManager(this, new WebContentUpdateManager.Listener() {
      @Override public void onUpdateAvailable(JSONObject manifest) {
        showWebUpdateDialog(manifest);
      }
      @Override public void onNoUpdate() {
        if (updateManager != null) updateManager.checkForUpdates(true);
        else Toast.makeText(MainActivity.this, "برنامه به‌روز است.", Toast.LENGTH_LONG).show();
      }
      @Override public void onError(String message) {
        new AlertDialog.Builder(MainActivity.this).setTitle("به‌روزرسانی IMI")
            .setMessage(message).setPositiveButton("متوجه شدم", null).show();
        if (updateManager != null) updateManager.checkForUpdates(true);
      }
      @Override public void onApplied(long versionCode, String versionName) {
        Toast.makeText(MainActivity.this, "بخش نرم‌افزاری IMI به نسخه " + versionName + " به‌روزرسانی شد.", Toast.LENGTH_LONG).show();
        loadingOta = true;
        otaFallbackAttempted = false;
        initializeTerminal();
        if (updateManager != null) updateManager.checkForUpdates(true);
      }
    });
    initializeTerminal();
  }

  private void initializeTerminal() {
    pageReady = false;
    readinessAttempts = 0;
    recordStartupTrace("INITIALIZE_WEBVIEW");
    if (web != null) {
      try { web.stopLoading(); web.removeJavascriptInterface("imiNative"); web.destroy(); }
      catch (Exception ignored) {}
      web = null;
    }
    loadingOta = webUpdateManager != null && webUpdateManager.isOverrideEnabled();
    try {
      WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG);
      web = new WebView(this);
      web.setBackgroundColor(Color.rgb(3, 9, 20));
      // Keep WebView on the normal hardware-accelerated rendering path. Forcing a
      // software layer can produce blank/black frames on some Samsung WebView builds.
      WebSettings s = web.getSettings();
      s.setJavaScriptEnabled(true);
      s.setDomStorageEnabled(true);
      s.setAllowFileAccess(true);
      s.setAllowContentAccess(false);
      s.setAllowFileAccessFromFileURLs(false);
      s.setAllowUniversalAccessFromFileURLs(false);
      s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
      if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O) {
        s.setSafeBrowsingEnabled(true);
      }
      web.addJavascriptInterface(new NativeApi(), "imiNative");
      web.setWebChromeClient(new WebChromeClient() {
        @Override public void onProgressChanged(WebView view, int progress) {
          Log.i(TAG, "WEBVIEW_PROGRESS " + progress + "%");
        }
        @Override public boolean onConsoleMessage(ConsoleMessage message) {
          String line = message.message() + " (" + message.sourceId() + ":" + message.lineNumber() + ")";
          if (message.messageLevel() == ConsoleMessage.MessageLevel.ERROR) { recordStartupTrace("JS_CONSOLE_ERROR " + line); Log.e(TAG, "JS_CONSOLE " + line); }
          else Log.i(TAG, "JS_CONSOLE " + line);
          return true;
        }
      });
      web.setWebViewClient(new WebViewClient() {
        @Override public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
          recordStartupTrace("PAGE_STARTED " + url);
        }
        @Override public void onPageCommitVisible(WebView view, String url) {
          recordStartupTrace("PAGE_COMMIT_VISIBLE " + url);
        }
        @Override public void onPageFinished(WebView view, String url) {
          recordStartupTrace("PAGE_FINISHED " + url);
          readinessAttempts = 0;
          verifyRenderedTerminal(view);
        }
        @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
          Uri uri = request.getUrl();
          if ("https".equalsIgnoreCase(uri.getScheme()) &&
              "appassets.androidplatform.net".equalsIgnoreCase(uri.getHost()) &&
              uri.getPath() != null && uri.getPath().startsWith("/imi/")) return false;
          if ("https".equalsIgnoreCase(uri.getScheme()) && uri.getHost() != null) {
            try { startActivity(new Intent(Intent.ACTION_VIEW, uri)); } catch (Exception ignored) {}
          }
          return true;
        }
        @Override public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
          Log.e(TAG, "SSL_ERROR " + error.toString());
          handler.cancel();
        }
        @Override public void onReceivedError(WebView view, WebResourceRequest request,
            android.webkit.WebResourceError error) {
          if (request.isForMainFrame()) {
            recordStartupTrace("MAIN_FRAME_ERROR code=" + error.getErrorCode() +
                " description=" + error.getDescription() + " url=" + request.getUrl());
            handleStartupFailure("بارگذاری صفحه اصلی ناموفق بود: " + error.getDescription());
          } else {
            Log.w(TAG, "SUBRESOURCE_ERROR code=" + error.getErrorCode() +
                " description=" + error.getDescription() + " url=" + request.getUrl());
          }
        }
        @Override public void onReceivedHttpError(WebView view, WebResourceRequest request,
            android.webkit.WebResourceResponse response) {
          if (request.isForMainFrame()) {
            recordStartupTrace("MAIN_FRAME_HTTP_ERROR status=" + response.getStatusCode() +
                " reason=" + response.getReasonPhrase() + " url=" + request.getUrl());
          }
        }
        @Override public boolean onRenderProcessGone(WebView view,
            android.webkit.RenderProcessGoneDetail detail) {
          if (web == view) {
            web.removeJavascriptInterface("imiNative");
            web.destroy();
            web = null;
          }
          recordStartupTrace("WEBVIEW_RENDER_PROCESS_GONE didCrash=" + detail.didCrash() +
              " rendererPriorityAtExit=" + detail.rendererPriorityAtExit());
          handleStartupFailure("پردازش WebView متوقف شد. برای راه‌اندازی دوباره لمس کنید.");
          return true;
        }
      });
      if (appHost == null) {
        appHost = new FrameLayout(this);
        appHost.setBackgroundColor(Color.rgb(7, 10, 16));
        setContentView(appHost);
      }
      appHost.removeAllViews();
      FrameLayout.LayoutParams webParams = new FrameLayout.LayoutParams(
          ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
      appHost.addView(web, webParams);
      splashView = buildSplashScreen();
      FrameLayout.LayoutParams splashParams = new FrameLayout.LayoutParams(
          ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
      appHost.addView(splashView, splashParams);
      recordStartupTrace("SPLASH_ATTACHED");
      String terminalHtml = readTerminalHtml();
      web.loadDataWithBaseURL(WEB_BASE_URL, terminalHtml, "text/html", "UTF-8", null);
      startupHandler.postDelayed(() -> {
        if (!pageReady && web != null) {
          handleStartupFailure("پایانه در زمان تعیین‌شده آماده نشد. لطفاً اتصال و WebView اندروید را بررسی کنید.");
        }
      }, 18000);
    } catch (Throwable failure) {
      if (web != null) {
        try { web.removeJavascriptInterface("imiNative"); web.destroy(); } catch (Exception ignored) {}
        web = null;
      }
      handleStartupFailure("راه‌اندازی IMI با خطا روبه‌رو شد: " +
          failure.getClass().getSimpleName() + " · " + String.valueOf(failure.getMessage()));
    }
  }


  private void verifyRenderedTerminal(WebView view) {
    if (view == null || view != web || pageReady) return;
    final String probe =
        "(function(){" +
        "var r=document.querySelector('.shell');" +
        "var h=document.querySelector('.head');" +
        "var b=document.querySelector('#appUpdateButton');" +
        "function visible(e){" +
        "if(!e)return false;" +
        "var s=window.getComputedStyle(e),x=e.getBoundingClientRect();" +
        "return s.display!=='none'&&s.visibility!=='hidden'&&Number(s.opacity)>0&&x.width>0&&x.height>0;" +
        "}" +
        "return JSON.stringify({" +
        "state:document.readyState,title:document.title," +
        "rootVisible:visible(r),headerVisible:visible(h),updateVisible:visible(b)," +
        "textLength:(document.body&&document.body.innerText||'').trim().length" +
        "});})()";
    view.evaluateJavascript(probe, value -> {
      if (view != web || pageReady) return;
      JSONObject result = new JSONObject();
      try {
        Object decoded = new JSONTokener(value == null ? "null" : value).nextValue();
        String json = decoded instanceof String ? (String) decoded : String.valueOf(decoded);
        result = new JSONObject(json);
      } catch (Exception parseError) {
        recordStartupTrace("READINESS_PROBE_PARSE_ERROR raw=" + value);
        Log.e(TAG, "IMI_READINESS_PROBE_PARSE_ERROR raw=" + value, parseError);
      }
      String state = result.optString("state", "");
      String title = result.optString("title", "");
      boolean rootVisible = result.optBoolean("rootVisible", false);
      boolean headerVisible = result.optBoolean("headerVisible", false);
      boolean updateVisible = result.optBoolean("updateVisible", false);
      int textLength = result.optInt("textLength", 0);
      boolean ready = "complete".equals(state) &&
          title.toLowerCase(java.util.Locale.ROOT).contains("market intelligence") &&
          rootVisible && headerVisible && updateVisible && textLength > 100;
      if (ready) {
        pageReady = true;
        recordStartupTrace("IMI_PAGE_READY state=" + state + " title=" + title +
            " rootVisible=" + rootVisible + " headerVisible=" + headerVisible +
            " updateVisible=" + updateVisible + " textLength=" + textLength);
        loadingOta = false;
        if (webUpdateManager != null) webUpdateManager.markHealthy();
        hideSplash();
      } else if (++readinessAttempts < 18) {
        recordStartupTrace("PAGE_NOT_READY_RETRY attempt=" + readinessAttempts +
            " state=" + state + " title=" + title +
            " rootVisible=" + rootVisible + " headerVisible=" + headerVisible +
            " updateVisible=" + updateVisible + " textLength=" + textLength +
            " raw=" + value);
        startupHandler.postDelayed(() -> verifyRenderedTerminal(view), 600);
      } else {
        recordStartupTrace("IMI_PAGE_NOT_READY state=" + state + " title=" + title +
            " rootVisible=" + rootVisible + " headerVisible=" + headerVisible +
            " updateVisible=" + updateVisible + " textLength=" + textLength +
            " raw=" + value);
        if (webUpdateManager != null && loadingOta && !otaFallbackAttempted &&
            webUpdateManager.rollbackLastUpdate()) {
          otaFallbackAttempted = true;
          loadingOta = false;
          Log.w(TAG, "IMI_WEB_UPDATE_FALLBACK_TO_PREVIOUS");
          initializeTerminal();
        } else {
          handleStartupFailure("صفحه اصلی IMI بارگذاری شد اما محتوای پایانه تأیید نشد. نتیجه بررسی: " + result);
        }
      }
    });
  }

  private int dp(int value) {
    return Math.round(value * getResources().getDisplayMetrics().density);
  }

  private View buildSplashScreen() {
    LinearLayout root = new LinearLayout(this);
    root.setOrientation(LinearLayout.VERTICAL);
    root.setGravity(Gravity.CENTER);
    root.setPadding(dp(28), dp(28), dp(28), dp(28));
    root.setBackgroundColor(Color.rgb(7, 10, 16));

    ImageView mark = new ImageView(this);
    mark.setImageResource(R.drawable.imi_splash_mark);
    mark.setScaleType(ImageView.ScaleType.FIT_CENTER);
    LinearLayout.LayoutParams markParams = new LinearLayout.LayoutParams(dp(112), dp(112));
    markParams.bottomMargin = dp(24);
    root.addView(mark, markParams);

    TextView title = new TextView(this);
    title.setText("IMI");
    title.setTextColor(Color.rgb(240, 244, 250));
    title.setTextSize(28);
    title.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
    title.setGravity(Gravity.CENTER);
    root.addView(title);

    TextView subtitle = new TextView(this);
    subtitle.setText("Independent Market Intelligence");
    subtitle.setTextColor(Color.rgb(160, 174, 192));
    subtitle.setTextSize(13);
    subtitle.setGravity(Gravity.CENTER);
    LinearLayout.LayoutParams subtitleParams = new LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    subtitleParams.topMargin = dp(8);
    subtitleParams.bottomMargin = dp(32);
    root.addView(subtitle, subtitleParams);

    ProgressBar progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
    progress.setIndeterminate(true);
    progress.setIndeterminateTintList(ColorStateList.valueOf(Color.rgb(75, 213, 242)));
    LinearLayout.LayoutParams progressParams = new LinearLayout.LayoutParams(dp(190), dp(4));
    progressParams.bottomMargin = dp(16);
    root.addView(progress, progressParams);

    TextView status = new TextView(this);
    status.setText("در حال آماده‌سازی پایانه پژوهشی…");
    status.setTextColor(Color.rgb(160, 174, 192));
    status.setTextSize(12);
    status.setGravity(Gravity.CENTER);
    root.addView(status);
    return root;
  }

  private void hideSplash() {
    if (splashView == null || appHost == null) {
      recordStartupTrace("SPLASH_REMOVE_SKIPPED view=" + (splashView != null) +
          " host=" + (appHost != null));
      return;
    }
    final View old = splashView;
    splashView = null;
    old.animate().cancel();
    old.animate().alpha(0f).setDuration(180).withEndAction(() -> {
      if (appHost != null && old.getParent() == appHost) {
        appHost.removeView(old);
        appHost.invalidate();
      }
      recordStartupTrace("SPLASH_REMOVED_BY_ANIMATION");
    }).start();
    // A renderer or window transition can interrupt ViewPropertyAnimator callbacks
    // on some device builds. Never let a stale native splash permanently cover WebView.
    startupHandler.postDelayed(() -> {
      if (appHost != null && old.getParent() == appHost) {
        old.animate().cancel();
        appHost.removeView(old);
        appHost.invalidate();
        recordStartupTrace("SPLASH_REMOVED_BY_FALLBACK");
      }
    }, 350);
  }

  private void handleStartupFailure(String detail) {
    recordStartupTrace("STARTUP_FAILURE " + detail);
    Log.e(TAG, "IMI_STARTUP_FAILURE " + detail);
    if (webUpdateManager != null && loadingOta && !otaFallbackAttempted &&
        webUpdateManager.rollbackLastUpdate()) {
      otaFallbackAttempted = true;
      loadingOta = false;
      Log.w(TAG, "IMI_WEB_UPDATE_FALLBACK_TO_PREVIOUS");
      initializeTerminal();
      return;
    }
    showStartupError(detail);
  }

  private String readTerminalHtml() throws Exception {
    if (webUpdateManager != null && webUpdateManager.isOverrideEnabled()) {
      File updated = webUpdateManager.getInstalledHtml();
      if (updated.isFile()) {
        try (InputStream input = new FileInputStream(updated)) {
          Log.i(TAG, "LOADING_WEB_UPDATE_FILE " + updated.length());
          return readLimited(input, 6 * 1024 * 1024);
        }
      }
    }
    try (InputStream input = getAssets().open("index.html")) {
      Log.i(TAG, "LOADING_BUNDLED_WEB_ASSET");
      return readLimited(input, 6 * 1024 * 1024);
    }
  }

  private void showWebUpdateDialog(JSONObject manifest) {
    String version = manifest.optString("webVersionName", "نسخه جدید");
    String notes = manifest.optString("releaseNotes", "بهبود پایانه و صفحات پژوهشی.");
    new AlertDialog.Builder(this)
        .setTitle("به‌روزرسانی پایانه IMI")
        .setMessage("نسخه " + version + " آماده است.\n\n" + notes +
            "\n\nاین به‌روزرسانی فقط محتوای پایانه را دریافت می‌کند؛ نیازی به حذف برنامه یا نصب APK جدید نیست و تنظیمات برنامه حفظ می‌شود.")
        .setPositiveButton("دریافت و اعمال", (dialog, which) -> webUpdateManager.downloadAndApply(manifest))
        .setNegativeButton("بعداً", null)
        .show();
  }

  private void checkAllUpdates() {
    if (webUpdateManager != null) {
      Toast.makeText(this, "در حال بررسی به‌روزرسانی‌های IMI…", Toast.LENGTH_SHORT).show();
      webUpdateManager.checkForUpdates(true);
    } else if (updateManager != null) {
      updateManager.checkForUpdates(true);
    }
  }

  private void showUpdateDialog(org.json.JSONObject release) {
    long code = release.optLong("versionCode", -1);
    String version = release.optString("versionName", "نسخه جدید");
    String notes = release.optString("releaseNotes", "بهبود پایداری و عملکرد.");
    new AlertDialog.Builder(this)
        .setTitle("نسخه جدید IMI آماده است")
        .setMessage("نسخه " + version + " آماده دریافت است.\n\n" + notes
            + "\n\nاطلاعات و تنظیمات برنامه حفظ می‌شود و نصب‌کننده اندروید نسخه را روی برنامه فعلی ارتقا می‌دهد.")
        .setPositiveButton("به‌روزرسانی", (dialog, which) -> updateManager.downloadAndInstall(release))
        .setNegativeButton("بعداً", (dialog, which) ->
            getSharedPreferences("imi_update_state", MODE_PRIVATE).edit().putLong("imi_dismissed_version", code).apply())
        .show();
  }

  private Button makeNativeButton(String text) {
    Button button = new Button(this);
    button.setText(text);
    button.setAllCaps(false);
    button.setTextColor(Color.rgb(7, 17, 27));
    button.setBackgroundTintList(ColorStateList.valueOf(Color.rgb(75, 213, 242)));
    return button;
  }

  private void showStartupError(String detail) {
    Log.e(TAG, "IMI_STARTUP_ERROR " + detail);
    WebView old = web;
    web = null;
    if (old != null) {
      try { old.stopLoading(); old.removeJavascriptInterface("imiNative"); old.destroy(); }
      catch (Exception ignored) {}
    }
    String provider = "unknown";
    try {
      PackageInfo info = WebView.getCurrentWebViewPackage();
      if (info != null) provider = info.packageName + " " + info.versionName;
    } catch (Exception ignored) {}
    String appVersion = BuildConfig.VERSION_NAME;
    String report = "IMI startup diagnostic" +
        "\nApp: " + getPackageName() + " " + appVersion +
        "\nAndroid: " + android.os.Build.VERSION.RELEASE +
        " (API " + android.os.Build.VERSION.SDK_INT + ")" +
        "\nDevice: " + android.os.Build.MANUFACTURER + " " + android.os.Build.MODEL +
        "\nWebView: " + provider +
        "\nFailure: " + detail +
        "\n\nRecent startup trace:\n" + getStartupTrace() +
        "\nFull Logcat: filter by tag IMI_STARTUP.";
    TextView diagnostic = new TextView(this);
    diagnostic.setText(report);
    diagnostic.setTextColor(Color.rgb(225, 238, 250));
    diagnostic.setBackgroundColor(Color.rgb(7, 10, 16));
    diagnostic.setTextSize(15);
    diagnostic.setGravity(Gravity.CENTER_VERTICAL);
    diagnostic.setTextIsSelectable(true);
    diagnostic.setPadding(dp(20), dp(20), dp(20), dp(20));

    LinearLayout recovery = new LinearLayout(this);
    recovery.setOrientation(LinearLayout.VERTICAL);
    recovery.setPadding(dp(16), dp(16), dp(16), dp(16));
    recovery.setBackgroundColor(Color.rgb(7, 10, 16));
    ScrollView scroll = new ScrollView(this);
    scroll.addView(diagnostic, new ScrollView.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
    recovery.addView(scroll, new LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

    Button copy = makeNativeButton("کپی گزارش تشخیصی");
    copy.setOnClickListener(v -> {
      ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
      if (clipboard != null) {
        clipboard.setPrimaryClip(ClipData.newPlainText("IMI startup diagnostic", report));
        Toast.makeText(this, "گزارش تشخیصی کپی شد.", Toast.LENGTH_SHORT).show();
      }
    });
    recovery.addView(copy, new LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
    Button retry = makeNativeButton("تلاش مجدد");
    retry.setOnClickListener(v -> initializeTerminal());
    LinearLayout.LayoutParams retryParams = new LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    retryParams.topMargin = dp(8);
    recovery.addView(retry, retryParams);

    setContentView(recovery);
    appHost = null;
    splashView = null;
  }

  private void requirePublicDnsTarget(String host) throws Exception {
    InetAddress[] addresses = InetAddress.getAllByName(host);
    if (addresses.length == 0) throw new SecurityException("API host has no DNS addresses");
    for (InetAddress address : addresses) {
      byte[] raw = address.getAddress();
      boolean blocked = address.isAnyLocalAddress() || address.isLoopbackAddress() ||
          address.isLinkLocalAddress() || address.isSiteLocalAddress() || address.isMulticastAddress();
      if (raw.length == 4) {
        int a = raw[0] & 0xff, b = raw[1] & 0xff;
        blocked |= a == 0 || a == 10 || a == 127 || a >= 224 ||
            (a == 169 && b == 254) || (a == 172 && b >= 16 && b <= 31) ||
            (a == 192 && b == 168) || (a == 100 && b >= 64 && b <= 127) ||
            (a == 198 && (b == 18 || b == 19 || b == 51)) ||
            (a == 203 && b == 0);
      } else if (raw.length == 16) {
        int first = raw[0] & 0xff, second = raw[1] & 0xff;
        blocked |= (first & 0xfe) == 0xfc ||
            (first == 0xfe && (second & 0xc0) == 0x80) || first == 0xff;
        boolean mappedV4 = true;
        for (int i = 0; i < 10; i++) mappedV4 &= raw[i] == 0;
        mappedV4 &= (raw[10] & 0xff) == 0xff && (raw[11] & 0xff) == 0xff;
        if (mappedV4) {
          int a = raw[12] & 0xff, b = raw[13] & 0xff;
          blocked |= a == 0 || a == 10 || a == 127 || a >= 224 ||
              (a == 169 && b == 254) || (a == 172 && b >= 16 && b <= 31) ||
              (a == 192 && b == 168) || (a == 100 && b >= 64 && b <= 127);
        }
      }
      if (blocked) throw new SecurityException("API host resolves to a non-public or reserved IP address");
    }
  }

  private void deliverNativeCallback(String callbackId, JSONObject payload) {
    final String encoded = payload.toString();
    runOnUiThread(() -> {
      if (web != null) web.evaluateJavascript(
          "window.imiNativeResult(" + JSONObject.quote(callbackId) + ",JSON.parse(" + JSONObject.quote(encoded) + "))", null);
    });
  }

  private final class NativeApi {
    @JavascriptInterface
    public void approveApiHost(String base, String callbackId) {
      if (callbackId == null || !callbackId.matches("[0-9]{10,20}")) return;
      final String host;
      final int port;
      try {
        URI uri = URI.create(base);
        host = uri.getHost();
        port = uri.getPort() == -1 ? 443 : uri.getPort();
        if (!"https".equalsIgnoreCase(uri.getScheme()) || host == null ||
            uri.getUserInfo() != null || uri.getFragment() != null || uri.getQuery() != null ||
            (uri.getPath() != null && !uri.getPath().isEmpty() && !uri.getPath().equals("/")) ||
            port != 443 || "biquote.io".equalsIgnoreCase(host) ||
            host.equalsIgnoreCase("localhost") || host.equals("127.0.0.1") || host.equals("::1") ||
            host.toLowerCase(java.util.Locale.ROOT).contains("eliaquant") ||
            host.toLowerCase(java.util.Locale.ROOT).contains("elia98")) {
          throw new IllegalArgumentException("Only a public independent IMI HTTPS host on port 443 can be approved");
        }
      } catch (Exception invalid) {
        JSONObject denied = new JSONObject();
        try { denied.put("ok", false); denied.put("approved", false); denied.put("error", "Invalid HTTPS host"); }
        catch (Exception ignored) {}
        deliverNativeCallback(callbackId, denied);
        return;
      }

      try { requirePublicDnsTarget(host); }
      catch (Exception unsafeTarget) {
        JSONObject denied = new JSONObject();
        try { denied.put("ok", false); denied.put("approved", false); denied.put("error", "Host does not resolve exclusively to public IP addresses"); }
        catch (Exception ignored) {}
        deliverNativeCallback(callbackId, denied);
        return;
      }
      SharedPreferences prefs = getSharedPreferences("imi_native_security", MODE_PRIVATE);
      if (host.equalsIgnoreCase(prefs.getString("approved_api_host", "")) &&
          port == prefs.getInt("approved_api_port", 443)) {
        JSONObject approved = new JSONObject();
        try { approved.put("ok", true); approved.put("approved", true); approved.put("host", host); }
        catch (Exception ignored) {}
        deliverNativeCallback(callbackId, approved);
        return;
      }

      runOnUiThread(() -> new AlertDialog.Builder(MainActivity.this)
          .setTitle("تأیید میزبان امن IMI")
          .setMessage("توکن API فقط به میزبان HTTPS زیر ارسال خواهد شد.\n\n" + host +
              "\n\nفقط در صورتی اجازه بده که این دامنه متعلق به سرور مستقل IMI باشد.")
          .setPositiveButton("تأیید میزبان", (dialog, which) -> {
            prefs.edit().putString("approved_api_host", host).putInt("approved_api_port", port).apply();
            JSONObject approved = new JSONObject();
            try { approved.put("ok", true); approved.put("approved", true); approved.put("host", host); }
            catch (Exception ignored) {}
            deliverNativeCallback(callbackId, approved);
          })
          .setNegativeButton("لغو", (dialog, which) -> {
            JSONObject denied = new JSONObject();
            try { denied.put("ok", false); denied.put("approved", false); denied.put("error", "Host approval cancelled"); }
            catch (Exception ignored) {}
            deliverNativeCallback(callbackId, denied);
          })
          .setOnCancelListener(dialog -> {
            JSONObject denied = new JSONObject();
            try { denied.put("ok", false); denied.put("approved", false); denied.put("error", "Host approval dismissed"); }
            catch (Exception ignored) {}
            deliverNativeCallback(callbackId, denied);
          })
          .show());
    }

    @JavascriptInterface
    public void checkForUpdates() {
      runOnUiThread(() -> checkAllUpdates());
    }

    @JavascriptInterface
    public String getAppVersion() {
      try {
        PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
        return info.versionName == null ? "unknown" : info.versionName;
      } catch (Exception ignored) {
        return "unknown";
      }
    }

    @JavascriptInterface
    public void request(String base, String path, String token, String method, String body, String callbackId) {
      if (callbackId == null || !callbackId.matches("[0-9]{10,20}")) return;
      io.execute(() -> {
        JSONObject result = new JSONObject();
        HttpsURLConnection conn = null;
        try {
          URI baseUri = URI.create(base);
          String host = baseUri.getHost();
          if (!"https".equalsIgnoreCase(baseUri.getScheme()) || host == null ||
              baseUri.getUserInfo() != null || baseUri.getFragment() != null || baseUri.getQuery() != null ||
              (baseUri.getPort() != -1 && baseUri.getPort() != 443) ||
              (baseUri.getPath() != null && !baseUri.getPath().isEmpty() && !baseUri.getPath().equals("/")) ||
              host.toLowerCase().contains("eliaquant") || host.toLowerCase().contains("elia98") ||
              host.equalsIgnoreCase("localhost") || host.equals("127.0.0.1") || host.equals("::1"))
            throw new IllegalArgumentException("Only an independent public HTTPS IMI host is allowed");
          URI route = URI.create(path);
          String routePath = route.getPath();
          if (!path.startsWith("/") || route.getScheme() != null || route.getAuthority() != null ||
              route.getFragment() != null || routePath == null || routePath.contains("..") ||
              routePath.contains("//"))
            throw new IllegalArgumentException("Invalid API path");
          if (body != null && body.length() > 65536) throw new IllegalArgumentException("Request body exceeds size limit");
          boolean publicMarketHost = "biquote.io".equalsIgnoreCase(host);
          if (publicMarketHost) {
            if (!"GET".equals(method) || !isAllowedMarketRoute(routePath))
              throw new IllegalArgumentException("Only documented read-only BiQuote market endpoints are allowed");
          } else {
            if (token == null || token.length() < 32) throw new IllegalArgumentException("API token is missing");
            SharedPreferences prefs = getSharedPreferences("imi_native_security", MODE_PRIVATE);
            String approvedHost = prefs.getString("approved_api_host", "");
            int approvedPort = prefs.getInt("approved_api_port", 443);
            int requestPort = baseUri.getPort() == -1 ? 443 : baseUri.getPort();
            if (approvedHost.isEmpty() || !host.equalsIgnoreCase(approvedHost) || requestPort != approvedPort)
              throw new SecurityException("API token destination is not the user-approved IMI host");
            requirePublicDnsTarget(host);
            if (!isAllowedRoute(method, routePath))
              throw new IllegalArgumentException("API route or method is not allowlisted");
          }
          String full = base.replaceAll("/+$", "") + path;
          conn = (HttpsURLConnection) new URL(full).openConnection();
          conn.setRequestMethod(method);
          conn.setConnectTimeout(10000);
          conn.setReadTimeout(18000);
          conn.setInstanceFollowRedirects(false);
          conn.setRequestProperty("Accept", "application/json");
          if (token != null && !token.isEmpty()) conn.setRequestProperty("Authorization", "Bearer " + token);
          conn.setRequestProperty("Cache-Control", "no-store");
          if ("POST".equals(method)) {
            conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            byte[] bytes = (body == null ? "" : body).getBytes(StandardCharsets.UTF_8);
            try (java.io.OutputStream output = conn.getOutputStream()) { output.write(bytes); }
          }
          int code = conn.getResponseCode();
          InputStream in = code >= 200 && code < 400 ? conn.getInputStream() : conn.getErrorStream();
          String responseBody = in == null ? "" : readLimited(in, 1024 * 1024);
          result.put("ok", code >= 200 && code < 300);
          result.put("status", code);
          if (!responseBody.isEmpty()) {
            try { result.put("body", new JSONObject(responseBody)); }
            catch (Exception notObject) { result.put("raw", responseBody); }
          }
          if (code < 200 || code >= 300) result.put("error", "HTTP " + code);
        } catch (Exception e) {
          try { result.put("ok", false); result.put("error", e.getClass().getSimpleName() + ": " + e.getMessage()); }
          catch (Exception ignored) {}
        } finally {
          if (conn != null) conn.disconnect();
          final String payload = result.toString();
          runOnUiThread(() -> {
            if (web != null) web.evaluateJavascript(
              "window.imiNativeResult(" + JSONObject.quote(callbackId) + ",JSON.parse(" + JSONObject.quote(payload) + "))", null);
          });
        }
      });
    }
  }


  private boolean isAllowedMarketRoute(String path) {
    return path.equals("/api/latest") ||
        path.equals("/api/news/market") ||
        path.matches("/api/(EURUSD|GBPUSD|USDJPY|DXY)") ||
        path.matches("/api/(EURUSD|GBPUSD|USDJPY|DXY)/ohlc");
  }

  private boolean isAllowedRoute(String method, String path) {
    if ("GET".equals(method)) {
      return path.equals("/health") ||
          path.equals("/api/operations/readiness") ||
          path.equals("/api/economic-calendar") ||
          path.equals("/api/economic-calendar/alerts") ||
          path.equals("/api/economic-calendar/countries") ||
          path.matches("/api/economic-calendar/[A-Za-z0-9_-]+/history") ||
          path.equals("/api/paper-trading/account") ||
          path.equals("/api/paper-trading/market-snapshot") ||
          path.equals("/api/paper-trading/positions") ||
          path.matches("/api/paper-trading/replays/[A-Za-z0-9_-]+") ||
          path.equals("/api/signals/family-engines") ||
          path.equals("/api/research/organization/families") ||
          path.equals("/api/research/organization/status") ||
          path.equals("/api/research/organization/self-audits") ||
          path.matches("/api/research/organization/families/(SCALP|SWING|MULTI_DAY|FUTURE_TURNING_POINT)/(team|exit-policy|exit-plans)") ||
          path.matches("/api/research/organization/reports/[A-Za-z0-9_-]+") ||
          path.equals("/api/research/organization/chief/decisions") ||
          path.equals("/api/research/organization/chief/approved-output") ||
          path.equals("/api/research/organization/nightly-reports") ||
          path.equals("/api/research/organization/quality-office/weekly") ||
          path.equals("/api/signals/active") ||
          path.equals("/api/chief/signal-decisions") ||
          path.equals("/api/signals") ||
          path.equals("/api/data/free/biquote-live") ||
          path.equals("/api/data/free/biquote-ohlc") ||
          path.equals("/api/data/free/yahoo-history") ||
          path.equals("/api/data/free/news") ||
          path.equals("/api/data/free/biquote-calendar") ||
          path.equals("/api/data/free/biquote-news") ||
          path.equals("/api/audit/latest") ||
          path.equals("/api/audit/history") ||
          path.equals("/api/paper-trading/replays") ||
          path.equals("/api/research/candidates/latest") ||
          path.equals("/api/research/snapshots") ||
          path.equals("/api/research/independent-ai/generator/status") ||
          path.equals("/api/research/independent-ai/candidates") ||
          path.equals("/api/research/independent-ai/manifest") ||
          path.equals("/api/research/independent-ai/chief/inbox") ||
          path.matches("/api/research/independent-ai/candidates/[A-Za-z0-9_-]+/chief-reviews") ||
          path.equals("/api/research/inventions") ||
          path.equals("/api/research/organization/manifest") ||
          path.equals("/api/research/organization/chief/inbox") ||
          path.matches("/api/research/organization/families/(SCALP|SWING|MULTI_DAY|FUTURE_TURNING_POINT)/candidates") ||
          path.equals("/api/research/organization/nightly-reports") ||
          path.equals("/api/research/organization/quality-office/weekly") ||
          path.equals("/api/research/organization/reports") ||
          path.matches("/api/research/candidates/scan-status/[A-Za-z0-9_-]+") ||
          path.matches("/api/research/inventions/[A-Za-z0-9_-]+/evaluations");
    }
    if ("POST".equals(method)) {
      return path.equals("/api/paper-trading/positions/open") ||
          path.matches("/api/paper-trading/positions/[A-Za-z0-9_-]+/(mark|close)") ||
          path.equals("/api/paper-trading/portfolio/replay-signals") ||
          path.equals("/api/research/organization/self-audits/run") ||
          path.equals("/api/research/organization/quality-office/weekly/run") ||
          path.equals("/api/research/independent-ai/candidates") ||
          path.equals("/api/signals/generate") ||
          path.equals("/api/chief/signal-decisions") ||
          path.equals("/api/research/candidates/scan-now") ||
          path.equals("/api/research/independent-ai/generate") ||
          path.matches("/api/research/independent-ai/candidates/[A-Za-z0-9_-]+/chief-review") ||
          path.equals("/api/research/organization/chief/decisions") ||
          path.matches("/api/research/organization/families/(SCALP|SWING|MULTI_DAY|FUTURE_TURNING_POINT)/decisions") ||
          path.matches("/api/research/specialists/panel/[A-Za-z0-9_-]+");
    }
    return false;
  }

  private static String readLimited(InputStream in, int max) throws Exception {
    try (InputStream input = in; ByteArrayOutputStream out = new ByteArrayOutputStream()) {
      byte[] buf = new byte[8192]; int n; int total = 0;
      while ((n = input.read(buf)) != -1) {
        total += n; if (total > max) throw new IllegalStateException("Response exceeds size limit");
        out.write(buf, 0, n);
      }
      return out.toString(StandardCharsets.UTF_8.name());
    }
  }

  @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
    super.onActivityResult(requestCode, resultCode, data);
    if (updateManager != null) updateManager.onActivityResult(requestCode);
  }

  @Override protected void onDestroy() {
    if (web != null) { web.removeJavascriptInterface("imiNative"); web.destroy(); web = null; }
    io.shutdownNow();
    startupHandler.removeCallbacksAndMessages(null);
    if (updateManager != null) updateManager.close();
    if (webUpdateManager != null) webUpdateManager.close();
    super.onDestroy();
  }

  @Override public void onBackPressed() {
    if (web != null && web.canGoBack()) web.goBack(); else super.onBackPressed();
  }
}