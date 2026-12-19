package com.pondproof.companion

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.atomic.AtomicBoolean

class PondGuardService : Service() {

    private val running = AtomicBoolean(false)
    private var workerThread: Thread? = null
    private var serverUrl: String = ""
    private var lastTriggeredIncidentId: Int = -1

    override fun onCreate() {
        super.onCreate()
        createNotificationChannels()
        serverUrl = getSharedPreferences(MainActivity.PREFS_NAME, Context.MODE_PRIVATE)
            .getString(MainActivity.KEY_SERVER_URL, getString(R.string.default_server_url))
            ?: getString(R.string.default_server_url)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val passed = intent?.getStringExtra(EXTRA_SERVER_URL)
        if (!passed.isNullOrBlank()) {
            serverUrl = passed.trim().trimEnd('/')
            lastTriggeredIncidentId = -1
        }
        startForeground(BG_NOTIF_ID, buildBgNotification("Monitoring $serverUrl"))
        startPollingLoop()
        return START_STICKY
    }

    private fun startPollingLoop() {
        if (running.getAndSet(true)) return
        workerThread = Thread {
            while (running.get()) {
                try {
                    pollLaptopEmergency()
                } catch (_: Exception) {
                    // Laptop unreachable or sleeping; retry on next tick
                }
                try {
                    Thread.sleep(2500)
                } catch (_: InterruptedException) {
                    break
                }
            }
        }.apply {
            isDaemon = true
            start()
        }
    }

    private fun pollLaptopEmergency() {
        val base = serverUrl.trimEnd('/')
        if (base.isEmpty()) return
        val conn = (URL("$base/api/emergency/status").openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 2500
            readTimeout = 2500
        }
        try {
            if (conn.responseCode != 200) return
            val body = conn.inputStream.bufferedReader().use { it.readText() }
            val json = JSONObject(body)
            val active = json.optBoolean("emergency_active", false)
            val incidentId = json.optInt("incident_id", 0)
            if (active) {
                if (incidentId != lastTriggeredIncidentId) {
                    lastTriggeredIncidentId = incidentId
                    triggerFullScreenEmergency(base, json)
                }
            } else {
                lastTriggeredIncidentId = -1
            }
        } finally {
            conn.disconnect()
        }
    }

    private fun triggerFullScreenEmergency(baseUrl: String, json: JSONObject) {
        val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
        @Suppress("DEPRECATION")
        val wakeLock = pm.newWakeLock(
            PowerManager.FULL_WAKE_LOCK or PowerManager.ACQUIRE_CAUSES_WAKEUP or PowerManager.ON_AFTER_RELEASE,
            "PondProof:EmergencyWake"
        )
        wakeLock.acquire(8000L)

        val alertIntent = Intent(this, EmergencyAlertActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            putExtra(EmergencyAlertActivity.EXTRA_SERVER_URL, baseUrl)
            putExtra(EmergencyAlertActivity.EXTRA_INCIDENT_ID, json.optInt("incident_id", 0))
            putExtra(EmergencyAlertActivity.EXTRA_TITLE, json.optString("title", "CRITICAL POND EMERGENCY"))
            putExtra(EmergencyAlertActivity.EXTRA_POND, json.optString("pond_name", "Pond 1"))
            putExtra(EmergencyAlertActivity.EXTRA_SENSOR, json.optString("sensor", "DO"))
            putExtra(EmergencyAlertActivity.EXTRA_SENSOR_VALUE, json.optString("sensor_value", "--"))
            putExtra(EmergencyAlertActivity.EXTRA_REASON, json.optString("reason", "Water quality critical."))
            putExtra(EmergencyAlertActivity.EXTRA_ACTION, json.optString("recommended_action", "Turn on aerators now!"))
        }

        val fullScreenPendingIntent = PendingIntent.getActivity(
            this,
            901,
            alertIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val alarmNotif = NotificationCompat.Builder(this, CHANNEL_ALARM_ID)
            .setSmallIcon(R.drawable.ic_pond_alert)
            .setContentTitle(json.optString("title", "PONDPROOF EMERGENCY"))
            .setContentText("${json.optString("sensor_value", "")} — ${json.optString("reason", "")}")
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setAutoCancel(true)
            .setOngoing(true)
            .setFullScreenIntent(fullScreenPendingIntent, true)
            .build()

        nm.notify(ALARM_NOTIF_ID, alarmNotif)
        try {
            startActivity(alertIntent)
        } catch (_: Exception) {
            // FullScreenIntent notification handles lock screen & background restriction
        }
    }

    private fun buildBgNotification(text: String): Notification {
        val openMain = PendingIntent.getActivity(
            this,
            100,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        return NotificationCompat.Builder(this, CHANNEL_BG_ID)
            .setSmallIcon(R.drawable.ic_pond_alert)
            .setContentTitle("PondProof Emergency Guard Active")
            .setContentText(text)
            .setOngoing(true)
            .setContentIntent(openMain)
            .build()
    }

    private fun createNotificationChannels() {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val bgChannel = NotificationChannel(
                CHANNEL_BG_ID,
                "PondProof Background Connection",
                NotificationManager.IMPORTANCE_LOW
            )
            nm.createNotificationChannel(bgChannel)

            val alarmChannel = NotificationChannel(
                CHANNEL_ALARM_ID,
                "Critical Pond Emergency Siren",
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "Full-screen emergency alerts for critical Dissolved Oxygen or pond crises."
                enableVibration(true)
                vibrationPattern = longArrayOf(0, 600, 200, 600, 200, 900)
                setBypassDnd(true)
                val alarmUri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
                setSound(
                    alarmUri,
                    AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ALARM)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                        .build()
                )
            }
            nm.createNotificationChannel(alarmChannel)
        }
    }

    override fun onDestroy() {
        running.set(false)
        workerThread?.interrupt()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    companion object {
        const val EXTRA_SERVER_URL = "extra_server_url"
        private const val CHANNEL_BG_ID = "pondproof_guard_bg"
        private const val CHANNEL_ALARM_ID = "pondproof_emergency_alarm"
        private const val BG_NOTIF_ID = 2001
        const val ALARM_NOTIF_ID = 2002
    }
}
