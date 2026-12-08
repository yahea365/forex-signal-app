package app.forex.signal.analyst;

import android.Manifest;
import android.app.Activity;
import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Intent;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.util.concurrent.atomic.AtomicInteger;

public final class MainActivity extends Activity {
    private static final String CHANNEL_ID = "elia_trade_news_alerts_v2";
    private static final int REQUEST_NOTIFICATIONS = 7412;
    private static final AtomicInteger NOTIFICATION_IDS = new AtomicInteger(100);
    private WebView webView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        createNotificationChannel();
        webView = new WebView(this);
        webView.setBackgroundColor(0xFF0B1220);
        webView.getSettings().setJavaScriptEnabled(true);
        webView.getSettings().setDomStorageEnabled(true);
        webView.getSettings().setAllowFileAccess(false);
        webView.getSettings().setAllowContentAccess(false);
        webView.getSettings().setMixedContentMode(android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        webView.getSettings().setJavaScriptCanOpenWindowsAutomatically(false);
        webView.getSettings().setSupportMultipleWindows(false);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            webView.getSettings().setSafeBrowsingEnabled(true);
        }
        webView.addJavascriptInterface(new AndroidNotificationBridge(), "FXAndroidBridge");
        webView.setWebChromeClient(new WebChromeClient());
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !isAllowedAppUrl(request.getUrl());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return !isAllowedAppUrl(Uri.parse(url == null ? "" : url));
            }
        });
        setContentView(webView);
        webView.loadUrl(BuildConfig.API_BASE_URL + "/");
    }

    private static boolean isAllowedAppUrl(Uri uri) {
        if (uri == null || !"https".equalsIgnoreCase(uri.getScheme())) return false;
        if (!BuildConfig.API_HOST.equalsIgnoreCase(uri.getHost())) return false;
        int port = uri.getPort() == -1 ? 443 : uri.getPort();
        return port == BuildConfig.API_PORT && uri.getUserInfo() == null;
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID, "اعلان‌های Elia Trade", NotificationManager.IMPORTANCE_HIGH);
            channel.setDescription("هشدارهای سیگنال و اخبار مهم Elia Trade");
            channel.enableVibration(true);
            NotificationManager manager = getSystemService(NotificationManager.class);
            if (manager != null) manager.createNotificationChannel(channel);
        }
    }

    private boolean hasPermission() {
        return Build.VERSION.SDK_INT < 33 ||
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED;
    }

    private final class AndroidNotificationBridge {
        @JavascriptInterface
        public boolean hasNotificationPermission() {
            return hasPermission();
        }

        @JavascriptInterface
        public void requestNotificationPermission() {
            runOnUiThread(() -> {
                if (Build.VERSION.SDK_INT >= 33 && !hasPermission()) {
                    requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQUEST_NOTIFICATIONS);
                }
            });
        }

        @JavascriptInterface
        public boolean showNotification(String rawTitle, String rawBody) {
            if (!hasPermission()) return false;
            final String title = safeText(rawTitle, "Elia Trade", 64);
            final String body = safeText(rawBody, "هشدار برنامه", 180);
            runOnUiThread(() -> {
                Notification.Builder builder = new Notification.Builder(MainActivity.this, CHANNEL_ID)
                    .setSmallIcon(R.drawable.ic_stat_notification)
                    .setContentTitle(title)
                    .setContentText(body)
                    .setStyle(new Notification.BigTextStyle().bigText(body))
                    .setAutoCancel(true);
                NotificationManager manager = getSystemService(NotificationManager.class);
                if (manager != null) manager.notify(NOTIFICATION_IDS.incrementAndGet(), builder.build());
            });
            return true;
        }

        @JavascriptInterface
        public boolean scheduleNotification(long atMillis, String rawTitle, String rawBody, String stableKey) {
            if (!hasPermission() || atMillis <= System.currentTimeMillis() + 1000L) return false;
            String key = safeText(stableKey, "news-alert", 180);
            int requestCode = key.hashCode() & 0x7fffffff;
            Intent intent = new Intent(MainActivity.this, NewsAlertReceiver.class);
            intent.setAction("app.forex.signal.analyst.NEWS_ALERT." + key);
            intent.putExtra("title", safeText(rawTitle, "Elia Trade", 64));
            intent.putExtra("body", safeText(rawBody, "هشدار خبر مهم", 180));
            intent.putExtra("notification_id", requestCode);
            PendingIntent pending = PendingIntent.getBroadcast(MainActivity.this, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            AlarmManager alarms = (AlarmManager) getSystemService(ALARM_SERVICE);
            if (alarms == null) return false;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, atMillis, pending);
            } else {
                alarms.set(AlarmManager.RTC_WAKEUP, atMillis, pending);
            }
            return true;
        }

        @JavascriptInterface
        public boolean cancelScheduledNotification(String stableKey) {
            String key = safeText(stableKey, "news-alert", 180);
            int requestCode = key.hashCode() & 0x7fffffff;
            Intent intent = new Intent(MainActivity.this, NewsAlertReceiver.class);
            intent.setAction("app.forex.signal.analyst.NEWS_ALERT." + key);
            PendingIntent pending = PendingIntent.getBroadcast(MainActivity.this, requestCode, intent,
                PendingIntent.FLAG_NO_CREATE | PendingIntent.FLAG_IMMUTABLE);
            if (pending == null) return true;
            AlarmManager alarms = (AlarmManager) getSystemService(ALARM_SERVICE);
            if (alarms != null) alarms.cancel(pending);
            pending.cancel();
            return true;
        }

        @JavascriptInterface
        public String getBuildMode() {
            return "online";
        }
    }

    private static String safeText(String value, String fallback, int maxLength) {
        if (value == null) return fallback;
        String cleaned = value.replaceAll("[\\p{Cntrl}]", " ").trim();
        if (cleaned.isEmpty()) return fallback;
        return cleaned.length() > maxLength ? cleaned.substring(0, maxLength) : cleaned;
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) webView.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            webView.removeJavascriptInterface("FXAndroidBridge");
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }
}
