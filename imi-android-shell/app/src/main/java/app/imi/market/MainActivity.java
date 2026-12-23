package app.imi.market;

import android.app.Activity;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private WebView webView;
    private final ExecutorService network = Executors.newFixedThreadPool(4);

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        webView = new WebView(this);
        webView.setBackgroundColor(0xFF07111F);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(true);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setSupportMultipleWindows(false);
        webView.setWebChromeClient(new WebChromeClient());
        webView.addJavascriptInterface(new NativeMarketBridge(), "IMI");
        webView.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                String url = request.getUrl().toString();
                return !url.startsWith("file:///android_asset/www/");
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return url == null || !url.startsWith("file:///android_asset/www/");
            }
        });
        setContentView(webView);
        webView.loadUrl("file:///android_asset/www/index.html");
    }

    private boolean allowed(URL url) {
        if (!"https".equalsIgnoreCase(url.getProtocol()) || url.getUserInfo() != null ||
            (url.getPort() != -1 && url.getPort() != 443)) return false;
        String host = url.getHost().toLowerCase();
        String path = url.getPath();
        if ("biquote.io".equals(host)) {
            return path.matches("/api/(EURUSD|GBPUSD|USDJPY|DXY)");
        }
        if (("query1.finance.yahoo.com".equals(host) || "query2.finance.yahoo.com".equals(host))) {
            return path.matches("/v8/finance/chart/(EURUSD=X|GBPUSD=X|USDJPY=X|DX-Y\\.NYB)");
        }
        if ("api.gdeltproject.org".equals(host)) {
            return "/api/v2/doc/doc".equals(path);
        }
        return false;
    }

    private final class NativeMarketBridge {
        @JavascriptInterface public void get(String requestId, String address) {
            network.execute(() -> {
                JSONObject result = new JSONObject();
                HttpURLConnection connection = null;
                try {
                    URL url = new URL(address);
                    if (!allowed(url)) throw new IOException("این منبع در فهرست مجاز IMI نیست.");
                    connection = (HttpURLConnection) url.openConnection();
                    connection.setRequestMethod("GET");
                    connection.setConnectTimeout(10000);
                    connection.setReadTimeout(15000);
                    connection.setInstanceFollowRedirects(false);
                    connection.setRequestProperty("Accept", "application/json, text/plain, */*");
                    connection.setRequestProperty("Accept-Language", "en-US,en;q=0.9");
                    connection.setRequestProperty("Cache-Control", "no-cache");
                    connection.setRequestProperty("Referer", "https://finance.yahoo.com/");
                    connection.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 14; SM-A346E) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36");
                    int status = connection.getResponseCode();
                    InputStream stream = status >= 200 && status < 300
                        ? connection.getInputStream() : connection.getErrorStream();
                    String body = stream == null ? "" : readLimited(stream, 2 * 1024 * 1024);
                    result.put("status", status);
                    result.put("body", body);
                    if (status < 200 || status >= 300) result.put("error", "HTTP " + status);
                } catch (Exception error) {
                    try {
                        result.put("status", 0);
                        result.put("body", "");
                        result.put("error", error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage());
                    } catch (Exception ignored) { }
                } finally {
                    if (connection != null) connection.disconnect();
                }
                final String safeId = JSONObject.quote(requestId == null ? "" : requestId);
                final String safeResult = JSONObject.quote(result.toString());
                if (webView != null) {
                    webView.post(() -> webView.evaluateJavascript(
                        "window.__imiReceive(" + safeId + "," + safeResult + ")", null));
                }
            });
        }
    }

    private String readLimited(InputStream input, int maxBytes) throws IOException {
        try (InputStream in = input; ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int total = 0, count;
            while ((count = in.read(buffer)) != -1) {
                total += count;
                if (total > maxBytes) throw new IOException("پاسخ منبع بیش از حد مجاز است.");
                out.write(buffer, 0, count);
            }
            return out.toString(StandardCharsets.UTF_8.name());
        }
    }

    @Override public void onBackPressed() {
        if (webView != null && webView.canGoBack()) webView.goBack();
        else super.onBackPressed();
    }

    @Override protected void onDestroy() {
        if (webView != null) {
            webView.stopLoading();
            webView.removeJavascriptInterface("IMI");
            webView.destroy();
            webView = null;
        }
        network.shutdownNow();
        super.onDestroy();
    }
}
