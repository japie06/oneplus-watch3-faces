package local.watch3faces.helper;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.IBinder;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.Log;

/**
 * Lets the low-power chip draw the face after the screen turns off.
 *
 * The watch keeps its main processor in charge while one of two system settings is 1. This service sets them back to 0
 * just after the screen turns off; doing it while the screen is on does not last. It has no internet access and keeps no data.
 */
public class HelperService extends Service {
    private static final String TAG = "Watch3FacesHelper";
    private static final String THIRD_PARTY_FACE = "bs_third_wf";
    /** Set for ongoing things such as music, but also while the watch copies a face. */
    private static final String ONGOING = "bs_launcher_transfering";
    private static final String WORKOUT = "indicator_package_workout";
    private static final String RANK = "current_watchface_power_consume_rank";
    /** The watch gives this rank to every face OnePlus did not sign. */
    private static final int NOT_ONEPLUS = 10000;
    /** Leave ONGOING alone this long after a face change or a start of the watch. */
    private static final long COPY_TIME = 120_000, START_TIME = 300_000;

    private long quietUntil;
    private boolean registered;

    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            if (Intent.ACTION_WALLPAPER_CHANGED.equals(intent.getAction())) quietUntil = SystemClock.elapsedRealtime() + COPY_TIME;
            else if (Intent.ACTION_SCREEN_OFF.equals(intent.getAction())) Log.i(TAG, "screen off: " + letChipTakeOver());
        }
    };

    private String letChipTakeOver() {
        ContentResolver settings = getContentResolver();
        try {
            if (Settings.Global.getInt(settings, RANK, 0) != NOT_ONEPLUS) return "OnePlus face, nothing to do";
            String workout = Settings.Global.getString(settings, WORKOUT);
            if (workout != null && !workout.isEmpty()) return "workout or navigation, left alone";
            boolean copying = SystemClock.elapsedRealtime() < quietUntil;
            if (!copying && Settings.Global.getInt(settings, ONGOING, 0) == 1) Settings.Global.putInt(settings, ONGOING, 0);
            if (Settings.Global.getInt(settings, THIRD_PARTY_FACE, 0) == 1) Settings.Global.putInt(settings, THIRD_PARTY_FACE, 0);
            return copying ? "done, except during copying" : "done";
        } catch (SecurityException missing) {
            return "permission missing";
        }
    }

    @Override public int onStartCommand(Intent intent, int flags, int id) {
        getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel("helper", "Helper", NotificationManager.IMPORTANCE_MIN));
        startForeground(1, new Notification.Builder(this, "helper").setSmallIcon(R.drawable.icon).setContentTitle(getString(R.string.app_name)).setLocalOnly(true).build());
        if (!registered) {
            registered = true;
            long now = SystemClock.elapsedRealtime();
            quietUntil = now < START_TIME ? now + COPY_TIME : 0;
            IntentFilter filter = new IntentFilter(Intent.ACTION_SCREEN_OFF);
            filter.addAction(Intent.ACTION_WALLPAPER_CHANGED);
            registerReceiver(receiver, filter);
        }
        return START_STICKY;
    }

    @Override public void onDestroy() {
        if (registered) unregisterReceiver(receiver);
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
