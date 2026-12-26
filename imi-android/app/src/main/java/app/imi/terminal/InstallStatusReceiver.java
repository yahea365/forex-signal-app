package app.imi.terminal;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.os.Build;
import android.widget.Toast;

public final class InstallStatusReceiver extends BroadcastReceiver {
  public static final String ACTION_STATUS = "app.imi.terminal.UPDATE_INSTALL_STATUS";

  @Override public void onReceive(Context context, Intent intent) {
    int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
    if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
      Intent confirmation;
      if (Build.VERSION.SDK_INT >= 33) {
        confirmation = intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class);
      } else {
        confirmation = (Intent) intent.getParcelableExtra(Intent.EXTRA_INTENT);
      }
      if (confirmation != null) {
        confirmation.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        context.startActivity(confirmation);
      }
      return;
    }
    String message;
    if (status == PackageInstaller.STATUS_SUCCESS) {
      message = "به‌روزرسانی IMI نصب شد. برنامه را دوباره باز کنید.";
    } else {
      String detail = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
      message = "نصب به‌روزرسانی کامل نشد" +
          (detail == null || detail.isEmpty() ? "." : ": " + detail);
    }
    Toast.makeText(context, message, Toast.LENGTH_LONG).show();
  }
}
