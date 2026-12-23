package app.imi.terminal;

import android.app.Activity;
import android.graphics.Color;
import android.view.View;
import android.os.Bundle;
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
  private WebView web;
  private final ExecutorService io = Executors.newSingleThreadExecutor();

  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    getWindow().setStatusBarColor(Color.rgb(3, 9, 20));
    getWindow().setNavigationBarColor(Color.rgb(3, 9, 20));
    getWindow().getDecorView().setSystemUiVisibility(0);
    web = new WebView(this);
    web.setBackgroundColor(Color.rgb(3, 9, 20));
    WebSettings s = web.getSettings();
    s.setJavaScriptEnabled(true);
    s.setDomStorageEnabled(false);
    s.setAllowFileAccess(true);
    s.setAllowContentAccess(false);
    s.setAllowFileAccessFromFileURLs(false);
    s.setAllowUniversalAccessFromFileURLs(false);
    s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
    s.setSafeBrowsingEnabled(true);
    web.addJavascriptInterface(new NativeApi(), "imiNative");
    web.setWebChromeClient(new WebChromeClient());
    web.setWebViewClient(new WebViewClient() {
      @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
        String u = request.getUrl().toString();
        return !u.startsWith("file:///android_asset/");
      }
      @Override public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
        handler.cancel();
      }
    });
    setContentView(web);
    web.loadUrl("file:///android_asset/index.html");
  }

  private final class NativeApi {
    @JavascriptInterface
    public void request(String base, String path, String token, String method, String callbackId) {
      if (callbackId == null || !callbackId.matches("[0-9]{10,20}")) return;
      io.execute(() -> {
        JSONObject result = new JSONObject();
        HttpsURLConnection conn = null;
        try {
          URI baseUri = URI.create(base);
          String host = baseUri.getHost();
          if (!"https".equalsIgnoreCase(baseUri.getScheme()) || host == null ||
              baseUri.getUserInfo() != null || baseUri.getFragment() != null || baseUri.getQuery() != null ||
              (baseUri.getPath() != null && !baseUri.getPath().isEmpty() && !baseUri.getPath().equals("/")) ||
              host.toLowerCase().contains("eliaquant") || host.toLowerCase().contains("elia98"))
            throw new IllegalArgumentException("Only an independent HTTPS IMI host is allowed");
          if (!(path.equals("/health") || path.equals("/api/operations/readiness") ||
                path.equals("/api/research/candidates/latest") ||
                path.equals("/api/signals?limit=100") ||
                path.equals("/api/research/candidates/scan-now")))
            throw new IllegalArgumentException("API route is not allowlisted");
          if (!("GET".equals(method) || ("POST".equals(method) &&
                path.equals("/api/research/candidates/scan-now"))))
            throw new IllegalArgumentException("HTTP method is not allowed");
          if (token == null || token.length() < 32) throw new IllegalArgumentException("API token is missing");
          String full = base.replaceAll("/+$", "") + path;
          conn = (HttpsURLConnection) new URL(full).openConnection();
          conn.setRequestMethod(method);
          conn.setConnectTimeout(12000);
          conn.setReadTimeout(20000);
          conn.setInstanceFollowRedirects(false);
          conn.setRequestProperty("Accept", "application/json");
          conn.setRequestProperty("Authorization", "Bearer " + token);
          conn.setRequestProperty("Cache-Control", "no-store");
          int code = conn.getResponseCode();
          InputStream in = code >= 200 && code < 400 ? conn.getInputStream() : conn.getErrorStream();
          String body = in == null ? "" : readLimited(in, 1024 * 1024);
          result.put("ok", code >= 200 && code < 300);
          result.put("status", code);
          if (!body.isEmpty()) {
            try { result.put("body", new JSONObject(body)); }
            catch (Exception notObject) { result.put("raw", body); }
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