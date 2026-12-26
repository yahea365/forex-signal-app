package app.imi.terminal;

import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.assertFalse;

import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import java.io.File;
import java.util.HashSet;
import java.util.Set;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import androidx.test.uiautomator.By;
import androidx.test.uiautomator.UiDevice;
import androidx.test.uiautomator.Until;

import org.junit.Test;
import org.junit.runner.RunWith;

@RunWith(AndroidJUnit4.class)
public final class MainActivityStartupTest {
    @Test
    public void launchesAndRendersMainTerminalOnDevice() {
        UiDevice device = UiDevice.getInstance(InstrumentationRegistry.getInstrumentation());
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        assertNotNull(context.getPackageManager().getLaunchIntentForPackage("app.imi.terminal"));
        Intent launch = new Intent(context, MainActivity.class);
        launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        context.startActivity(launch);

        assertTrue("Main terminal heading did not appear within 30 seconds",
            device.wait(Until.hasObject(By.textContains("MARKET INTELLIGENCE")), 30_000));
        assertTrue("In-app update control was not rendered",
            device.wait(Until.hasObject(By.textContains("به‌روزرسانی برنامه")), 10_000));
        assertTrue("Native splash was not removed after terminal readiness",
            device.wait(Until.gone(By.textContains("در حال آماده‌سازی پایانه پژوهشی")), 3_000));

        File screenshot = new File(context.getExternalFilesDir(null), "imi-terminal-startup.png");
        assertTrue("Could not capture terminal screenshot", device.takeScreenshot(screenshot));
        assertTrue("Terminal screenshot is unexpectedly small", screenshot.length() > 5_000);
        Bitmap bitmap = BitmapFactory.decodeFile(screenshot.getAbsolutePath());
        assertNotNull("Terminal screenshot could not be decoded", bitmap);
        assertTrue("Screenshot width is too small", bitmap.getWidth() > 300);
        assertTrue("Screenshot height is too small", bitmap.getHeight() > 500);
        int sampled = 0;
        int nonBlack = 0;
        Set<Integer> colors = new HashSet<>();
        for (int y = 0; y < bitmap.getHeight(); y += 8) {
            for (int x = 0; x < bitmap.getWidth(); x += 8) {
                int pixel = bitmap.getPixel(x, y);
                colors.add(pixel);
                int brightness = (Color.red(pixel) + Color.green(pixel) + Color.blue(pixel)) / 3;
                if (brightness > 22) nonBlack++;
                sampled++;
            }
        }
        bitmap.recycle();
        assertTrue("Rendered screen is nearly black: nonBlack=" + nonBlack + "/" + sampled,
            nonBlack > sampled / 100);
        assertTrue("Rendered screen has too little visual detail: " + colors.size(),
            colors.size() > 40);
    }
}
