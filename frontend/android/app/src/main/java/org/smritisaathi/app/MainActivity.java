package org.smritisaathi.app;

import android.os.Bundle;
import android.webkit.WebSettings;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // The WebView is served at https://localhost (capacitor.config.ts
        // androidScheme), so a debug-only plain-HTTP backend (adb reverse
        // tcp:3000, see network_security_config.xml) is blocked as mixed
        // content unless allowed here too. Debug-build only; BuildConfig.DEBUG
        // is false in a release APK so this never runs there.
        if (BuildConfig.DEBUG && getBridge() != null && getBridge().getWebView() != null) {
            getBridge().getWebView().getSettings().setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        }
    }
}
