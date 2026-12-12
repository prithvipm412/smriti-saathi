package org.smritisaathi.app;

import android.os.Bundle;
import android.util.Log;
import android.webkit.WebSettings;
import com.getcapacitor.BridgeActivity;
import java.lang.ref.WeakReference;
import java.util.concurrent.Executors;
import org.smritisaathi.app.reminders.ReminderAlarmScheduler;

public class MainActivity extends BridgeActivity {
    private static WeakReference<MainActivity> live = new WeakReference<>(null);

    /**
     * Called on the main thread when the native full-screen reminder takes
     * over. If the JS app is still alive (e.g. backgrounded with Home), its
     * own SSE-driven conversation would start for the same reminder and
     * fight the native one for the speaker and microphone. Finishing this
     * activity destroys the WebView, so exactly one pipeline owns the
     * conversation; the app opens fresh the next time it's launched.
     */
    public static boolean finishIfRunning() {
        MainActivity activity = live.get();
        if (activity == null || activity.isFinishing() || activity.isDestroyed()) return false;
        Log.i("MainActivity", "Native reminder took over; closing the JS app");
        activity.finish();
        return true;
    }

    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        live = new WeakReference<>(this);
        // The WebView is served at https://localhost (capacitor.config.ts
        // androidScheme), so a debug-only plain-HTTP backend (adb reverse
        // tcp:3000, see network_security_config.xml) is blocked as mixed
        // content unless allowed here too. Debug-build only; BuildConfig.DEBUG
        // is false in a release APK so this never runs there.
        if (BuildConfig.DEBUG && getBridge() != null && getBridge().getWebView() != null) {
            getBridge().getWebView().getSettings().setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        }
    }

    @Override
    public void onResume() {
        super.onResume();
        // Picks up any schedule change the JS layer just made (new/cancelled
        // dose or check-in times) into the native alarm pipeline right away,
        // instead of waiting for the next process start.
        Executors.newSingleThreadExecutor().execute(() -> {
            try {
                ReminderAlarmScheduler.INSTANCE.rescheduleAll(getApplicationContext());
            } catch (Exception e) {
                Log.w("MainActivity", "Reminder resync on resume failed, will retry next launch", e);
            }
        });
    }

    @Override
    public void onDestroy() {
        if (live.get() == this) live = new WeakReference<>(null);
        super.onDestroy();
    }
}
