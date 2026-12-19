package com.pondproof.companion

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale
import java.util.concurrent.atomic.AtomicBoolean

class PondGuardService : Service() {

    private val running = AtomicBoolean(false)
    private var workerThread: Thread? = null
    private var serverUrl: String = ""
    private var lastTriggeredIncidentId: Int = -1
    private var ackedIncidentId: Int = -1
    private var lastBgSignature: String = ""
    private var lastWarningKey: String = ""
    private var lastWarningSentMs: Long = 0L
    private var previousHasLive: Boolean? = null
    private var previousDoMgL: Double? = null
    private var dismissReceiverRegistered: Boolean = false

    private val dismissReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent == null) return
            val incId = intent.getIntExtra(EmergencyAlertActivity.EXTRA_INCIDENT_ID, lastTriggeredIncidentId)
            if (incId >= 0) {
                ackedIncidentId = incId
                lastTriggeredIncidentId = incId
            }
            val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            nm.cancel(ALARM_NOTIF_ID)
        }
    }

    override fun onCreate() {
        super.onCreate()
        createNotificationChannels()
        if (!dismissReceiverRegistered) {
            val filter = IntentFilter(ACTION_EMERGENCY_DISMISSED)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                registerReceiver(dismissReceiver, filter, Context.RECEIVER_NOT_EXPORTED)
            } else {
                @Suppress("DEPRECATION")
                registerReceiver(dismissReceiver, filter)
            }
            dismissReceiverRegistered = true
        }
        serverUrl = getSharedPreferences(MainActivity.PREFS_NAME, Context.MODE_PRIVATE)
            .getString(MainActivity.KEY_SERVER_URL, getString(R.string.default_server_url))
            ?: getString(R.string.default_server_url)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val passed = intent?.getStringExtra(EXTRA_SERVER_URL)
        if (!passed.isNullOrBlank()) {
            serverUrl = passed.trim().trimEnd('/')
            lastTriggeredIncidentId = -1
            lastBgSignature = ""
        }
        startForeground(
            BG_NOTIF_ID,
            buildLiveStatusNotification(
                title = "PondProof AI • Connecting",
                summary = "Syncing with pond server $serverUrl...",
                detail = "Maintaining live telemetry & emergency alert protection."
            )
        )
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
                    updatePermanentStatus(
                        title = "PondProof Offline — Reconnecting",
                        summary = "Waiting for server at $serverUrl",
                        detail = "Keep your laptop server running on the same Wi-Fi/hotspot to resume live pond monitoring."
                    )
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
            if (conn.responseCode != 200) {
                updatePermanentStatus(
                    title = "PondProof Server HTTP ${conn.responseCode}",
                    summary = "Retrying live sync at $base",
                    detail = "Server returned status ${conn.responseCode}."
                )
                return
            }
            val body = conn.inputStream.bufferedReader().use { it.readText() }
            val json = JSONObject(body)

            val active = json.optBoolean("emergency_active", false)
            val incidentId = json.optInt("incident_id", 0)
            val severity = json.optString("severity", json.optString("risk_level", "NORMAL"))
            val statusLabel = json.optString("pond_status_label", severity)
            val statusSummary = json.optString("status_summary", json.optString("title", "Connected"))
            val hasLive = json.optBoolean("has_live_data", false)
            val title = json.optString("title", "Pond Status")
            val reason = json.optString("reason", "Monitoring pond probes.")
            val recommendation = json.optString("recommended_action", "Continue regular monitoring.")
            val readings = json.optJSONObject("readings")
            val currDo = if (hasLive && readings != null && readings.has("do_mg_l")) {
                readings.optDouble("do_mg_l", Double.NaN)
            } else {
                Double.NaN
            }

            // 1. Update permanent foreground notification with live pond status
            val permTitle = "PondProof Live • $statusLabel"
            val permDetail = buildString {
                append(statusSummary)
                if (hasLive && readings != null) {
                    append("\nTurbidity: ")
                    append(String.format(Locale.US, "%.1f NTU", readings.optDouble("turbidity_ntu", 0.0)))
                }
                if (severity != "NORMAL") {
                    append("\nRecommendation: ")
                    append(recommendation)
                }
            }
            updatePermanentStatus(permTitle, statusSummary, permDetail)

            // 2. High/Critical Emergency Siren & Full-Screen Blinking Alert
            if (active) {
                if (incidentId != lastTriggeredIncidentId && incidentId != ackedIncidentId) {
                    lastTriggeredIncidentId = incidentId
                    triggerFullScreenEmergency(base, json)
                }
            } else {
                lastTriggeredIncidentId = -1
                ackedIncidentId = -1

                // 3. Proactive Notification on Dropping Values / Sensor Drop-Out / Warnings
                val prevLive = previousHasLive
                val prevDo = previousDoMgL
                val rapidDoDrop = hasLive && !currDo.isNaN() && prevDo != null && (prevDo - currDo) >= 0.35
                val streamDroppedOut = (prevLive == true && !hasLive)

                when {
                    streamDroppedOut -> {
                        maybeSendAdvisoryNotification(
                            alertKey = "DROP_OUT:STREAM",
                            notifTitle = "Sensor Connection Dropped Out",
                            issue = "Live ESP32 water probe stream stopped sending data.",
                            recommendation = "Check ESP32 power, sensor probes, and Wi-Fi / USB COM7 bridge."
                        )
                    }
                    rapidDoDrop -> {
                        val dropDiff = String.format(Locale.US, "%.2f", (prevDo!! - currDo))
                        maybeSendAdvisoryNotification(
                            alertKey = "DO_DROP:${String.format(Locale.US, "%.1f", currDo)}",
                            notifTitle = "Dissolved Oxygen Dropping ($currDo mg/L)",
                            issue = "DO dropped by $dropDiff mg/L (now ${String.format(Locale.US, "%.2f", currDo)} mg/L): $reason",
                            recommendation = recommendation
                        )
                    }
                    severity in listOf("WATCH", "WARNING", "SENSOR_FAULT") -> {
                        val key = json.optString("alert_key", "$severity:$title")
                        maybeSendAdvisoryNotification(
                            alertKey = key,
                            notifTitle = "$severity: $title",
                            issue = reason,
                            recommendation = recommendation
                        )
                    }
                    severity == "NORMAL" -> {
                        lastWarningKey = ""
                    }
                }
            }

            previousHasLive = hasLive
            if (!currDo.isNaN()) previousDoMgL = currDo
        } finally {
            conn.disconnect()
        }
    }

    private fun updatePermanentStatus(title: String, summary: String, detail: String) {
        val signature = "$title|$summary|$detail"
        if (signature == lastBgSignature) return
        lastBgSignature = signature
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        nm.notify(BG_NOTIF_ID, buildLiveStatusNotification(title, summary, detail))
    }

    private fun maybeSendAdvisoryNotification(
        alertKey: String,
        notifTitle: String,
        issue: String,
        recommendation: String
    ) {
        val now = System.currentTimeMillis()
        if (alertKey == lastWarningKey && (now - lastWarningSentMs) < 45_000L) {
            return
        }
        lastWarningKey = alertKey
        lastWarningSentMs = now

        val openAlertsIntent = PendingIntent.getActivity(
            this,
            902,
            Intent(this, MainActivity::class.java).apply {
                addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                putExtra(MainActivity.EXTRA_OPEN_VIEW, "alerts")
            },
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val bigBody = "Issue: $issue\nRecommendation: $recommendation"
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val warnNotif = NotificationCompat.Builder(this, CHANNEL_WARNING_ID)
            .setSmallIcon(R.drawable.ic_pond_alert)
            .setContentTitle(notifTitle)
            .setContentText("$issue — $recommendation")
            .setStyle(NotificationCompat.BigTextStyle().bigText(bigBody))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_STATUS)
            .setAutoCancel(true)
            .setContentIntent(openAlertsIntent)
            .build()

        nm.notify(WARN_NOTIF_ID, warnNotif)
    }

    private fun triggerFullScreenEmergency(baseUrl: String, json: JSONObject) {
        val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
        @Suppress("DEPRECATION")
        val wakeLock = pm.newWakeLock(
            PowerManager.FULL_WAKE_LOCK or PowerManager.ACQUIRE_CAUSES_WAKEUP or PowerManager.ON_AFTER_RELEASE,
            "PondProof:EmergencyWake"
        )
        wakeLock.acquire(8000L)

        val title = json.optString("title", "CRITICAL POND EMERGENCY")
        val pondName = json.optString("pond_name", "Pond 1")
        val sensor = json.optString("sensor", "DO")
        val sensorVal = json.optString("sensor_value", "--")
        val reason = json.optString("reason", "Water quality critical.")
        val recAction = json.optString("recommended_action", "Turn on aerators now!")
        val incId = json.optInt("incident_id", 0)

        val alertIntent = Intent(this, EmergencyAlertActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            putExtra(EmergencyAlertActivity.EXTRA_SERVER_URL, baseUrl)
            putExtra(EmergencyAlertActivity.EXTRA_INCIDENT_ID, incId)
            putExtra(EmergencyAlertActivity.EXTRA_TITLE, title)
            putExtra(EmergencyAlertActivity.EXTRA_POND, pondName)
            putExtra(EmergencyAlertActivity.EXTRA_SENSOR, sensor)
            putExtra(EmergencyAlertActivity.EXTRA_SENSOR_VALUE, sensorVal)
            putExtra(EmergencyAlertActivity.EXTRA_REASON, reason)
            putExtra(EmergencyAlertActivity.EXTRA_ACTION, recAction)
        }

        // Notify open MainActivity in foreground so alarm plays even when Android blocks background starts
        sendBroadcast(Intent(ACTION_EMERGENCY_ALERT).apply {
            setPackage(packageName)
            putExtra(EmergencyAlertActivity.EXTRA_SERVER_URL, baseUrl)
            putExtra(EmergencyAlertActivity.EXTRA_INCIDENT_ID, incId)
            putExtra(EmergencyAlertActivity.EXTRA_TITLE, title)
            putExtra(EmergencyAlertActivity.EXTRA_POND, pondName)
            putExtra(EmergencyAlertActivity.EXTRA_SENSOR, sensor)
            putExtra(EmergencyAlertActivity.EXTRA_SENSOR_VALUE, sensorVal)
            putExtra(EmergencyAlertActivity.EXTRA_REASON, reason)
            putExtra(EmergencyAlertActivity.EXTRA_ACTION, recAction)
        })

        val fullScreenPendingIntent = PendingIntent.getActivity(
            this,
            901,
            alertIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val alarmNotif = NotificationCompat.Builder(this, CHANNEL_ALARM_ID)
            .setSmallIcon(R.drawable.ic_pond_alert)
            .setContentTitle(title)
            .setContentText("$sensorVal — $reason")
            .setStyle(NotificationCompat.BigTextStyle().bigText("$sensorVal — $reason\nAction: $recAction"))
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
            // FullScreenIntent + foreground receiver handles lock screen & in-app trigger
        }
    }

    private fun buildLiveStatusNotification(title: String, summary: String, detail: String): Notification {
        val openMain = PendingIntent.getActivity(
            this,
            100,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        return NotificationCompat.Builder(this, CHANNEL_BG_ID)
            .setSmallIcon(R.drawable.ic_pond_alert)
            .setContentTitle(title)
            .setContentText(summary)
            .setStyle(NotificationCompat.BigTextStyle().bigText(detail))
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(openMain)
            .build()
    }

    private fun createNotificationChannels() {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val bgChannel = NotificationChannel(
                CHANNEL_BG_ID,
                "PondProof Live Pond Status",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "Persistent live pond health and telemetry status while connected."
                setShowBadge(false)
            }
            nm.createNotificationChannel(bgChannel)

            val warnChannel = NotificationChannel(
                CHANNEL_WARNING_ID,
                "Pond Sensor Drop & Advisory Alerts",
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "Alerts with recommended action when pond readings drop out or degrade."
                enableVibration(true)
                vibrationPattern = longArrayOf(0, 300, 150, 300)
            }
            nm.createNotificationChannel(warnChannel)

            val alarmChannel = NotificationChannel(
                CHANNEL_ALARM_ID,
                "Critical Pond Emergency Siren",
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "Full-screen emergency alerts for critical Dissolved Oxygen or high pond crises."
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
        if (dismissReceiverRegistered) {
            try {
                unregisterReceiver(dismissReceiver)
            } catch (_: Exception) {}
            dismissReceiverRegistered = false
        }
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    companion object {
        const val EXTRA_SERVER_URL = "extra_server_url"
        const val ACTION_EMERGENCY_ALERT = "com.pondproof.companion.ACTION_EMERGENCY_ALERT"
        const val ACTION_EMERGENCY_DISMISSED = "com.pondproof.companion.ACTION_EMERGENCY_DISMISSED"
        private const val CHANNEL_BG_ID = "pondproof_guard_bg"
        private const val CHANNEL_WARNING_ID = "pondproof_advisory_alerts"
        private const val CHANNEL_ALARM_ID = "pondproof_emergency_alarm"
        private const val BG_NOTIF_ID = 2001
        const val ALARM_NOTIF_ID = 2002
        private const val WARN_NOTIF_ID = 2003
    }
}
