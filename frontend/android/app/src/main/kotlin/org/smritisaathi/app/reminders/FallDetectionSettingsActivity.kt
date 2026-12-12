package org.smritisaathi.app.reminders

import android.content.Intent
import android.os.Bundle
import android.widget.Button
import android.widget.Switch
import androidx.appcompat.app.AppCompatActivity
import org.smritisaathi.app.BuildConfig
import org.smritisaathi.app.R

/**
 * The only native-only settings screen this app has: fall detection is off
 * by default and has no equivalent in the JS app's own Setup/Settings
 * screens (frontend/src is out of scope to add one to). Reached via the
 * "Fall detection settings" launcher shortcut (long-press the app icon).
 */
class FallDetectionSettingsActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_fall_settings)
        val switch = findViewById<Switch>(R.id.fallDetectionSwitch)
        switch.isChecked = FallDetectionService.isEnabled(this)
        switch.setOnCheckedChangeListener { _, isChecked ->
            FallDetectionService.setEnabled(this, isChecked)
        }

        if (BuildConfig.DEBUG) {
            findViewById<Button>(R.id.testTriggerButton).apply {
                visibility = android.view.View.VISIBLE
                setOnClickListener {
                    val intent = Intent(this@FallDetectionSettingsActivity, FallDetectionService::class.java)
                        .putExtra(FallDetectionService.EXTRA_TEST_TRIGGER, true)
                    androidx.core.content.ContextCompat.startForegroundService(this@FallDetectionSettingsActivity, intent)
                }
            }
        }
    }
}
