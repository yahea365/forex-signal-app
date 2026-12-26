package app.imi.terminal;

import android.app.Activity;
import android.content.pm.PackageInfo;
import android.util.Log;
import android.webkit.ConsoleMessage;
import android.content.Intent;
import android.net.Uri;
import android.graphics.Color;
import android.view.View;
import android.view.Gravity;
import android.os.Bundle;
import android.widget.TextView;
import android.webkit.JavascriptInterface;
import android.webkit.SslErrorHandler;
import android.net.http.SslError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebChromeClient;
import android.webkit.WebView;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.net.ssl.HttpsURLConnection;

public final class MainActivity extends Activity {
  private static final String TAG = "IMI_STARTUP";
  private WebView web;
  private volatile boolean pageReady = false;
  // Market scans fan out across 12 symbol/family jobs. A bounded pool prevents
  // the old single-thread queue from serializing every HTTPS request.
  private final ExecutorService io = Executors.newFixedThreadPool(6);

  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    Log.i(TAG, "CREATE device=" + android.os.Build.MANUFACTURER + "/" + android.os.Build.MODEL + " sdk=" + android.os.Build.VERSION.SDK_INT);
    getWindow().setStatusBarColor(Color.rgb(3, 9, 20));
    getWindow().setNavigationBarColor(Color.rgb(3, 9, 20));
    getWindow().getDecorView().setSystemUiVisibility(0);
    initializeTerminal();
  }

  private void initializeTerminal() {
    pageReady = false;
    Log.i(TAG, "INITIALIZE_WEBVIEW");
    try {
      WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG);
      web = new WebView(this);
      web.setBackgroundColor(Color.rgb(3, 9, 20));
      web.setLayerType(View.LAYER_TYPE_HARDWARE, null);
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
        @Override public boolean onConsoleMessage(ConsoleMessage message) {
          String line = message.message() + " (" + message.sourceId() + ":" + message.lineNumber() + ")";
          if (message.messageLevel() == ConsoleMessage.MessageLevel.ERROR) Log.e(TAG, "JS_CONSOLE " + line);
          else Log.i(TAG, "JS_CONSOLE " + line);
          return true;
        }
      });
      web.setWebViewClient(new WebViewClient() {
        @Override public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
          Log.i(TAG, "PAGE_STARTED " + url);
        }
        @Override public void onPageFinished(WebView view, String url) {
          Log.i(TAG, "PAGE_FINISHED " + url);
          String probe = "(function(){var r=document.querySelector('.shell');var h=document.querySelector('.head');return JSON.stringify({state:document.readyState,title:document.title,root:!!r,header:!!h,text:(document.body&&document.body.innerText||'').trim().length});})()";
          view.evaluateJavascript(probe, value -> {
            boolean ready = value != null && value.contains("complete") &&
                value.contains("Market Intelligence") && value.contains("root") &&
                value.contains("header") && value.contains("true") && value.contains("text");
            if (ready) {
              pageReady = true;
              Log.i(TAG, "IMI_PAGE_READY " + value);
            } else {
              Log.e(TAG, "IMI_PAGE_NOT_READY " + value);
              showStartupError("صفحه اصلی IMI بارگذاری شد اما محتوای پایانه تأیید نشد. نتیجه بررسی: " + value);
            }
          });
        }
        @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
          Uri uri = request.getUrl();
          if ("file".equalsIgnoreCase(uri.getScheme()) &&
              uri.getPath() != null && uri.getPath().startsWith("/android_asset/")) return false;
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
            Log.e(TAG, "MAIN_FRAME_ERROR " + error.getDescription());
            showStartupError("بارگذاری صفحه اصلی ناموفق بود: " + error.getDescription());
          }
        }
        @Override public boolean onRenderProcessGone(WebView view,
            android.webkit.RenderProcessGoneDetail detail) {
          if (web == view) {
            web.removeJavascriptInterface("imiNative");
            web.destroy();
            web = null;
          }
          Log.e(TAG, "WEBVIEW_RENDER_PROCESS_GONE");
          showStartupError("پردازش WebView متوقف شد. برای راه‌اندازی دوباره لمس کنید.");
          return true;
        }
      });
      setContentView(web);
      web.loadUrl("file:///android_asset/index.html");
    } catch (Throwable failure) {
      if (web != null) {
        try { web.removeJavascriptInterface("imiNative"); web.destroy(); } catch (Exception ignored) {}
        web = null;
      }
      showStartupError("راه‌اندازی IMI با خطا روبه‌رو شد: " +
          failure.getClass().getSimpleName() + " · " + String.valueOf(failure.getMessage()));
    }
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
    TextView diagnostic = new TextView(this);
    diagnostic.setText("IMI · Market Intelligence\\n\\nصفحه اصلی برنامه بارگذاری نشد.\\n" +
        detail + "\\n\\nAndroid: " + android.os.Build.VERSION.RELEASE +
        " (API " + android.os.Build.VERSION.SDK_INT + ")\\nDevice: " +
        android.os.Build.MANUFACTURER + " " + android.os.Build.MODEL +
        "\\nWebView: " + provider +
        "\\n\\nبرای تلاش مجدد، این صفحه را لمس کن.");
    diagnostic.setTextColor(Color.rgb(225, 238, 250));
    diagnostic.setBackgroundColor(Color.rgb(3, 9, 20));
    diagnostic.setTextSize(15);
    diagnostic.setGravity(Gravity.CENTER);
    diagnostic.setTextIsSelectable(true);
    diagnostic.setPadding(30, 30, 30, 30);
    diagnostic.setOnClickListener(v -> initializeTerminal());
    setContentView(diagnostic);
  }

  private final class NativeApi {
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
          path.equals("/api/signals/active") ||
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
      return path.equals("/api/signals/generate") ||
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

  @Override protected void onDestroy() {
    if (web != null) { web.removeJavascriptInterface("imiNative"); web.destroy(); web = null; }
    io.shutdownNow();
    super.onDestroy();
  }

  @Override public void onBackPressed() {
    if (web != null && web.canGoBack()) web.goBack(); else super.onBackPressed();
  }
}