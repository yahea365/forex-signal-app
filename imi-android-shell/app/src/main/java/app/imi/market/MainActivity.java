package app.imi.market;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.view.Menu;
import android.view.MenuItem;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewParent;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceError;
import android.webkit.WebResourceResponse;
import android.webkit.SslErrorHandler;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private static final String PREFS = "imi_settings";
    private static final String API_ORIGIN = "api_origin";
    private WebView webView;
    private String apiOrigin;
    private boolean showingConnectionError = false;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        apiOrigin = getPreferences(MODE_PRIVATE).getString(API_ORIGIN, BuildConfig.IMI_SERVER_URL);
        if (apiOrigin == null || apiOrigin.isEmpty()) {
            showServerDialog();
        } else {
            openTerminal();
        }
    }

    private void showServerDialog() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        int pad = (int)(20 * getResources().getDisplayMetrics().density);
        layout.setPadding(pad, pad, pad, pad);
        TextView note = new TextView(this);
        note.setText("آدرس HTTPS سرور مستقل IMI را وارد کنید. فقط دامنه و پورت؛ بدون مسیر یا توکن.\nنمونه: https://imi.example.com");
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setHint("https://your-imi-server.example");
        input.setText(apiOrigin);
        layout.addView(note);
        layout.addView(input);
        new AlertDialog.Builder(this)
            .setTitle("اتصال سرور IMI")
            .setView(layout)
            .setCancelable(false)
            .setPositiveButton("اتصال", (dialog, which) -> {
                String candidate = normalizeOrigin(input.getText().toString());
                if (candidate == null) {
                    new AlertDialog.Builder(this).setMessage("آدرس معتبر نیست. فقط HTTPS و دامنهٔ عمومی مجاز است.")
                        .setPositiveButton("تلاش دوباره", (d, w) -> showServerDialog()).show();
                    return;
                }
                apiOrigin = candidate;
                getPreferences(MODE_PRIVATE).edit().putString(API_ORIGIN, apiOrigin).apply();
                openTerminal();
            })
            .setNegativeButton("خروج", (dialog, which) -> finish())
            .show();
    }

    private String normalizeOrigin(String value) {
        try {
            Uri u = Uri.parse(value == null ? "" : value.trim());
            if (!"https".equalsIgnoreCase(u.getScheme()) || u.getHost() == null ||
                u.getUserInfo() != null || (u.getPath() != null && !u.getPath().isEmpty() && !"/".equals(u.getPath())) ||
                u.getQuery() != null || u.getFragment() != null) return null;
            int port = u.getPort();
            if (port != -1 && (port < 1 || port > 65535)) return null;
            String host = u.getHost().toLowerCase();
            if ("localhost".equals(host) || host.endsWith(".local") || host.endsWith(".internal")) return null;
            return "https://" + host + (port == -1 ? "" : ":" + port);
        } catch (Exception e) { return null; }
    }

    private void openTerminal() {
        if (webView != null) {
            webView.stopLoading();
            ViewParent parent = webView.getParent();
            if (parent instanceof ViewGroup) ((ViewGroup) parent).removeView(webView);
            webView.destroy();
        }
        showingConnectionError = false;
        webView = new WebView(this);
        webView.setBackgroundColor(0xFF09121F);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setSupportMultipleWindows(false);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) settings.setSafeBrowsingEnabled(true);
        webView.setWebChromeClient(new WebChromeClient());
        webView.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                if (allowed(Uri.parse(url)) && BuildConfig.IMI_API_TOKEN.length() >= 32) {
                    String tokenJson = JSONObject.quote(BuildConfig.IMI_API_TOKEN);
                    String script = "sessionStorage.setItem('imi_token'," + tokenJson + ");" +
                        "if(typeof refreshAll==='function'){refreshAll();}";
                    view.evaluateJavascript(script, null);
                }
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !allowed(request.getUrl());
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return !allowed(Uri.parse(url == null ? "" : url));
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    showConnectionError("اتصال به سرور IMI برقرار نشد. اینترنت، آدرس سرور و وضعیت VPS را بررسی کنید.");
                }
            }
            @Override public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse response) {
                if (request.isForMainFrame() && response.getStatusCode() >= 500) {
                    showConnectionError("سرور IMI موقتاً خطا برگرداند (HTTP " + response.getStatusCode() + ").");
                }
            }
            @Override public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                handler.cancel();
                showConnectionError("گواهی امنیتی HTTPS معتبر نیست؛ اتصال برای محافظت از اطلاعات مسدود شد.");
            }
        });
        setContentView(webView);
        webView.loadUrl(apiOrigin + "/");
    }

    private void showConnectionError(String message) {
        if (showingConnectionError || isFinishing()) return;
        showingConnectionError = true;
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setGravity(android.view.Gravity.CENTER);
        int pad = (int)(28 * getResources().getDisplayMetrics().density);
        layout.setPadding(pad, pad, pad, pad);
        layout.setBackgroundColor(0xFF09121F);
        TextView title = new TextView(this);
        title.setText("IMI — اتصال برقرار نیست");
        title.setTextColor(0xFFE7F0FB);
        title.setTextSize(20);
        title.setGravity(android.view.Gravity.CENTER);
        TextView detail = new TextView(this);
        detail.setText(message);
        detail.setTextColor(0xFF91A7BF);
        detail.setTextSize(14);
        detail.setGravity(android.view.Gravity.CENTER);
        detail.setPadding(0, pad / 2, 0, pad);
        android.widget.Button retry = new android.widget.Button(this);
        retry.setText("تلاش دوباره");
        retry.setOnClickListener(v -> {
            showingConnectionError = false;
            setContentView(webView);
            webView.reload();
        });
        android.widget.Button change = new android.widget.Button(this);
        change.setText("تغییر آدرس سرور");
        change.setOnClickListener(v -> showServerDialog());
        layout.addView(title);
        layout.addView(detail);
        layout.addView(retry);
        layout.addView(change);
        setContentView(layout);
    }

    private boolean allowed(Uri uri) {
        if (uri == null || !"https".equalsIgnoreCase(uri.getScheme()) ||
            !apiOrigin.equalsIgnoreCase(uri.getScheme() + "://" + uri.getAuthority())) return false;
        return uri.getUserInfo() == null;
    }

    @Override public boolean onCreateOptionsMenu(Menu menu) {
        menu.add(0, 1, 0, "تغییر آدرس سرور");
        menu.add(0, 2, 1, "بارگذاری مجدد");
        return true;
    }

    @Override public boolean onOptionsItemSelected(MenuItem item) {
        if (item.getItemId() == 1) { showServerDialog(); return true; }
        if (item.getItemId() == 2 && webView != null) { webView.reload(); return true; }
        return super.onOptionsItemSelected(item);
    }

    @Override public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
            return;
        }
        new AlertDialog.Builder(this)
            .setTitle("IMI")
            .setItems(new String[]{"تغییر آدرس سرور", "خروج"}, (dialog, which) -> {
                if (which == 0) showServerDialog();
                else finish();
            }).show();
    }

    @Override protected void onDestroy() {
        if (webView != null) { webView.stopLoading(); webView.destroy(); webView = null; }
        super.onDestroy();
    }
}
