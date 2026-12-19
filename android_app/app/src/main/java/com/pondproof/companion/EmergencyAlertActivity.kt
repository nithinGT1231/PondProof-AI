package com.pondproof.companion

import android.app.KeyguardManager
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.MediaPlayer
import android.media.RingtoneManager
import android.media.ToneGenerator
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.view.WindowManager
import android.webkit.CookieManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale
import java.util.concurrent.Executors

class EmergencyAlertActivity : AppCompatActivity() {

    private lateinit var rootLayout: LinearLayout
    private lateinit var cardLayout: LinearLayout
    private lateinit var timerText: TextView
    private lateinit var titleText: TextView
    private lateinit var pondLabelText: TextView
    private lateinit var sensorChip: TextView
    private lateinit var reasonText: TextView
    private lateinit var actionBox: TextView
    private lateinit var acknowledgeBtn: Button
    private lateinit var openR3ChecklistBtn: Button

    private val handler = Handler(Looper.getMainLooper())
    private val ioExecutor = Executors.newSingleThreadExecutor()
    private var blinkWhite = false
    private var elapsedSec = 0
    private var serverUrl: String = ""
    private var incidentId: Int = 0
    private var mediaPlayer: MediaPlayer? = null
    private var toneGenerator: ToneGenerator? = null
    private var vibrator: Vibrator? = null
    private var active = true

    private val blinkRunnable = object : Runnable {
        override fun run() {
            if (!active) return
            blinkWhite = !blinkWhite
            if (blinkWhite) {
                rootLayout.setBackgroundColor(Color.parseColor("#FFFFFF"))
                cardLayout.backgroundTintList = ColorStateList.valueOf(Color.parseColor("#FEE2E2"))
            } else {
                rootLayout.setBackgroundColor(Color.parseColor("#B91C1C"))
                cardLayout.backgroundTintList = ColorStateList.valueOf(Color.parseColor("#FFFFFF"))
            }
            handler.postDelayed(this, 380L)
        }
    }

    private val timerRunnable = object : Runnable {
        override fun run() {
            if (!active) return
            val mins = elapsedSec / 60
            val secs = elapsedSec % 60
            timerText.text = String.format(Locale.US, "%02d:%02d", mins, secs)
            elapsedSec += 1
            handler.postDelayed(this, 1000L)
        }
    }

    private val syncStatusRunnable = object : Runnable {
        override fun run() {
            if (!active || serverUrl.isBlank()) return
            ioExecutor.execute {
                try {
                    val conn = (URL("$serverUrl/api/emergency/status").openConnection() as HttpURLConnection).apply {
                        requestMethod = "GET"
                        connectTimeout = 2000
                        readTimeout = 2000
                    }
                    if (conn.responseCode == 200) {
                        val json = JSONObject(conn.inputStream.bufferedReader().use { it.readText() })
                        val stillActive = json.optBoolean("emergency_active", false)
                        runOnUiThread {
                            if (!stillActive) {
                                closeWithoutAckPost()
                            } else {
                                bindPayload(
                                    json.optString("title", titleText.text.toString()),
                                    json.optString("pond_name", "Pond 1"),
                                    json.optString("sensor", "Sensor"),
                                    json.optString("sensor_value", "--"),
                                    json.optString("reason", reasonText.text.toString()),
                                    json.optString("recommended_action", actionBox.text.toString())
                                )
                            }
                        }
                    }
                    conn.disconnect()
                } catch (_: Exception) {
                    // Keep alerting until acknowledged locally or connectivity returns
                }
            }
            if (active) handler.postDelayed(this, 2500L)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            setShowWhenLocked(true)
            setTurnScreenOn(true)
            val km = getSystemService(Context.KEYGUARD_SERVICE) as KeyguardManager
            km.requestDismissKeyguard(this, null)
        } else {
            @Suppress("DEPRECATION")
            window.addFlags(
                WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or
                    WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON
            )
        }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        setContentView(R.layout.activity_emergency_alert)

        rootLayout = findViewById(R.id.emergencyRoot)
        val density = resources.displayMetrics.density
        val pad = (20 * density).toInt()
        ViewCompat.setOnApplyWindowInsetsListener(rootLayout) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(pad + bars.left, pad + bars.top, pad + bars.right, pad + bars.bottom)
            insets
        }
        cardLayout = findViewById(R.id.emergencyCard)
        timerText = findViewById(R.id.emergencyTimerText)
        titleText = findViewById(R.id.emergencyTitle)
        pondLabelText = findViewById(R.id.emergencyPondLabel)
        sensorChip = findViewById(R.id.emergencySensorChip)
        reasonText = findViewById(R.id.emergencyReason)
        actionBox = findViewById(R.id.emergencyActionBox)
        acknowledgeBtn = findViewById(R.id.acknowledgeBtn)
        openR3ChecklistBtn = findViewById(R.id.openR3ChecklistBtn)

        readFromIntent(intent)

        acknowledgeBtn.setOnClickListener {
            acknowledgeAndOpenDashboard("dashboard")
        }
        openR3ChecklistBtn.setOnClickListener {
            acknowledgeAndOpenDashboard("analytics")
        }

        handler.post(blinkRunnable)
        handler.post(timerRunnable)
        startAlarmAudio()
        startHeavyVibration()
        handler.postDelayed(syncStatusRunnable, 2500L)
    }

    override fun onNewIntent(intent: Intent?) {
        super.onNewIntent(intent)
        if (intent != null) readFromIntent(intent)
    }

    private fun readFromIntent(inIntent: Intent) {
        serverUrl = (inIntent.getStringExtra(EXTRA_SERVER_URL)
            ?: getSharedPreferences(MainActivity.PREFS_NAME, Context.MODE_PRIVATE)
                .getString(MainActivity.KEY_SERVER_URL, getString(R.string.default_server_url))
            ?: "").trimEnd('/')
        incidentId = inIntent.getIntExtra(EXTRA_INCIDENT_ID, 0)

        bindPayload(
            inIntent.getStringExtra(EXTRA_TITLE) ?: "EMERGENCY: CRITICAL POND ALERT",
            inIntent.getStringExtra(EXTRA_POND) ?: "Pond 1 — ESP32 Live Pond",
            inIntent.getStringExtra(EXTRA_SENSOR) ?: "Dissolved Oxygen",
            inIntent.getStringExtra(EXTRA_SENSOR_VALUE) ?: "--",
            inIntent.getStringExtra(EXTRA_REASON) ?: "Critical water threshold breached.",
            inIntent.getStringExtra(EXTRA_ACTION) ?: "Switch ON all paddlewheel aerators immediately!"
        )
    }

    private fun bindPayload(
        title: String,
        pond: String,
        sensor: String,
        sensorValue: String,
        reason: String,
        action: String
    ) {
        titleText.text = title
        pondLabelText.text = "$pond • $sensor"
        sensorChip.text = sensorValue
        reasonText.text = reason
        actionBox.text = "Farmer Action: $action"
    }

    private fun startAlarmAudio() {
        try {
            val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
                ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
            mediaPlayer = MediaPlayer().apply {
                setDataSource(this@EmergencyAlertActivity, uri)
                setAudioAttributes(
                    AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ALARM)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                        .build()
                )
                isLooping = true
                prepare()
                start()
            }
        } catch (_: Exception) {
            try {
                toneGenerator = ToneGenerator(AudioManager.STREAM_ALARM, 100).apply {
                    startTone(ToneGenerator.TONE_CDMA_EMERGENCY_RINGBACK, 30000)
                }
            } catch (_: Exception) {
                // Ignore if device lacks audio sink
            }
        }
    }

    private fun startHeavyVibration() {
        vibrator = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val vm = getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as VibratorManager
            vm.defaultVibrator
        } else {
            @Suppress("DEPRECATION")
            getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
        }

        val pattern = longArrayOf(0, 600, 200, 600, 200, 900)
        vibrator?.vibrate(VibrationEffect.createWaveform(pattern, 0))
    }

    private fun stopAlertsLocally() {
        active = false
        handler.removeCallbacksAndMessages(null)
        try {
            mediaPlayer?.stop()
            mediaPlayer?.release()
        } catch (_: Exception) {}
        mediaPlayer = null
        try {
            toneGenerator?.stopTone()
            toneGenerator?.release()
        } catch (_: Exception) {}
        toneGenerator = null
        try {
            vibrator?.cancel()
        } catch (_: Exception) {}

        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        nm.cancel(PondGuardService.ALARM_NOTIF_ID)
    }

    private fun acknowledgeAndOpenDashboard(targetView: String) {
        stopAlertsLocally()
        sendBroadcast(Intent(PondGuardService.ACTION_EMERGENCY_DISMISSED).apply {
            setPackage(packageName)
            putExtra(EXTRA_INCIDENT_ID, incidentId)
        })
        acknowledgeBtn.isEnabled = false
        openR3ChecklistBtn.isEnabled = false
        val ackUrl = "$serverUrl/api/emergency/ack"
        val bodyJson = JSONObject().put("incident_id", incidentId).toString()
        ioExecutor.execute {
            try {
                val conn = (URL(ackUrl).openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    setRequestProperty("Content-Type", "application/json")
                    val cookie = try { CookieManager.getInstance().getCookie(serverUrl) } catch (_: Exception) { null }
                    if (!cookie.isNullOrBlank()) {
                        setRequestProperty("Cookie", cookie)
                    }
                    connectTimeout = 1500
                    readTimeout = 1500
                    doOutput = true
                }
                conn.outputStream.use { it.write(bodyJson.toByteArray(Charsets.UTF_8)) }
                conn.responseCode
                conn.disconnect()
            } catch (_: Exception) {
                // Local dismissed broadcast already muted PondGuardService for this incident
            }
            runOnUiThread {
                startActivity(
                    Intent(this, MainActivity::class.java).apply {
                        addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                        putExtra(MainActivity.EXTRA_OPEN_VIEW, targetView)
                        putExtra(MainActivity.EXTRA_FROM_EMERGENCY, true)
                    }
                )
                finish()
            }
        }
    }

    private fun closeWithoutAckPost() {
        stopAlertsLocally()
        finish()
    }

    override fun onDestroy() {
        stopAlertsLocally()
        super.onDestroy()
    }

    companion object {
        const val EXTRA_SERVER_URL = "extra_server_url"
        const val EXTRA_INCIDENT_ID = "extra_incident_id"
        const val EXTRA_TITLE = "extra_title"
        const val EXTRA_POND = "extra_pond"
        const val EXTRA_SENSOR = "extra_sensor"
        const val EXTRA_SENSOR_VALUE = "extra_sensor_value"
        const val EXTRA_REASON = "extra_reason"
        const val EXTRA_ACTION = "extra_action"
    }
}
