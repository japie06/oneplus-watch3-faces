package local.watch3faces.helper;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.TextView;

/** Starts the helper and shows whether it has the permission it needs. */
public class MainActivity extends Activity {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        startForegroundService(new Intent(this, HelperService.class));
        boolean allowed = checkSelfPermission("android.permission.WRITE_SECURE_SETTINGS") == PackageManager.PERMISSION_GRANTED;
        TextView text = new TextView(this);
        text.setGravity(Gravity.CENTER);
        text.setText(allowed ? "Watch 3 Faces helper\nis running" : "Permission missing.\nRun: w3f install");
        setContentView(text);
    }
}
