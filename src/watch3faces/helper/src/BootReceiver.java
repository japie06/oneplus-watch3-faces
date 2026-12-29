package local.watch3faces.helper;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Starts the helper after the watch starts, and after an update of the helper. */
public class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        context.startForegroundService(new Intent(context, HelperService.class));
    }
}
