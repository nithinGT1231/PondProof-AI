package com.pondproof.companion

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.LayoutInflater
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.ImageButton
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import com.google.android.material.bottomnavigation.BottomNavigationView
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {

    private lateinit var guardStatusText: TextView
    private lateinit var roleFarmerBtn: TextView
    private lateinit var roleTechBtn: TextView
    private lateinit var openSettingsBtn: ImageButton
    private lateinit var bottomNav: BottomNavigationView
    private lateinit var webView: WebView

    private val ioExecutor = Executors.newSingleThreadExecutor()
    private var currentRole: String = ROLE_FARMER
    private var currentServerUrl: String = ""
    private var pendingView: String = "dashboard"

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        guardStatusText = findViewById(R.id.guardStatusText)
        roleFarmerBtn = findViewById(R.id.roleFarmerBtn)
        roleTechBtn = findViewById(R.id.roleTechBtn)
        openSettingsBtn = findViewById(R.id.openSettingsBtn)
        bottomNav = findViewById(R.id.bottomNav)
        webView = findViewById(R.id.pondWebView)

        val prefs = getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        currentServerUrl = normalizeUrl(
            prefs.getString(KEY_SERVER_URL, getString(R.string.default_server_url))
                ?: getString(R.string.default_server_url)
        )
        currentRole = prefs.getString(KEY_USER_ROLE, ROLE_FARMER) ?: ROLE_FARMER
        pendingView = intent?.getStringExtra(EXTRA_OPEN_VIEW) ?: "dashboard"

        setupWebView()
        setupRoleButtons()
        setupBottomNav()
        openSettingsBtn.setOnClickListener { showServerSettingsDialog() }

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (webView.canGoBack()) {
                    webView.goBack()
                } else {
                    finish()
                }
            }
        })

        requestNotificationPermissionIfNeeded()
        applyRoleStyling(pushToWebView = false)
        saveAndConnect(currentServerUrl)

        if (!prefs.getBoolean(KEY_CONFIGURED, false)) {
            showServerSettingsDialog()
        }
    }

    override fun onNewIntent(intent: Intent?) {
        super.onNewIntent(intent)
        val openView = intent?.getStringExtra(EXTRA_OPEN_VIEW)
        if (!openView.isNullOrBlank()) {
            pendingView = openView
            switchWebViewTab(openView)
            syncBottomNavSelection(openView)
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun setupWebView() {
        webView.settings.javaScriptEnabled = true
        webView.settings.domStorageEnabled = true
        webView.settings.loadWithOverviewMode = true
        webView.settings.useWideViewPort = true
        webView.webViewClient = object : WebViewClient() {
            override fun onPageFinished(view: WebView?, url: String?) {
                val label = if (currentRole == ROLE_TECH) "Technician Console" else "Farmer Monitor"
                guardStatusText.text = "● Live Sync ($label) • Alert Guard Active"
                guardStatusText.setTextColor(Color.parseColor("#A7F3D0"))
                view?.evaluateJavascript(
                    "if(window.setPondRole) window.setPondRole('$currentRole'); if(window.switchView) window.switchView('$pendingView');",
                    null
                )
            }

            override fun onReceivedError(
                view: WebView?,
                request: WebResourceRequest?,
                error: WebResourceError?
            ) {
                if (request?.isForMainFrame == true) {
                    guardStatusText.text = "● Offline — Tap Settings (⚙) to enter Laptop IP"
                    guardStatusText.setTextColor(Color.parseColor("#FDE68A"))
                }
            }
        }
    }

    private fun setupRoleButtons() {
        roleFarmerBtn.setOnClickListener {
            currentRole = ROLE_FARMER
            applyRoleStyling(pushToWebView = true)
        }
        roleTechBtn.setOnClickListener {
            currentRole = ROLE_TECH
            applyRoleStyling(pushToWebView = true)
        }
    }

    private fun applyRoleStyling(pushToWebView: Boolean) {
        getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_USER_ROLE, currentRole)
            .apply()

        if (currentRole == ROLE_TECH) {
            roleTechBtn.setBackgroundResource(R.drawable.bg_role_pill_active)
            roleTechBtn.setTextColor(Color.parseColor("#065F46"))
            roleFarmerBtn.background = null
            roleFarmerBtn.setTextColor(Color.parseColor("#E2E8F0"))
        } else {
            roleFarmerBtn.setBackgroundResource(R.drawable.bg_role_pill_active)
            roleFarmerBtn.setTextColor(Color.parseColor("#065F46"))
            roleTechBtn.background = null
            roleTechBtn.setTextColor(Color.parseColor("#E2E8F0"))
        }

        if (pushToWebView) {
            webView.evaluateJavascript("if(window.setPondRole) window.setPondRole('$currentRole');", null)
            val label = if (currentRole == ROLE_TECH) "Technician Console" else "Farmer Monitor"
            guardStatusText.text = "● Live Sync ($label) • Alert Guard Active"
        }
    }

    private fun setupBottomNav() {
        bottomNav.setOnItemSelectedListener { item ->
            val targetView = when (item.itemId) {
                R.id.nav_dashboard -> "dashboard"
                R.id.nav_analytics -> "analytics"
                R.id.nav_doctor -> "pond-doctor"
                R.id.nav_alerts -> "alerts"
                else -> "dashboard"
            }
            pendingView = targetView
            switchWebViewTab(targetView)
            true
        }
        syncBottomNavSelection(pendingView)
    }

    private fun syncBottomNavSelection(viewName: String) {
        bottomNav.selectedItemId = when (viewName.lowercase()) {
            "analytics" -> R.id.nav_analytics
            "pond-doctor" -> R.id.nav_doctor
            "alerts" -> R.id.nav_alerts
            else -> R.id.nav_dashboard
        }
    }

    private fun switchWebViewTab(viewName: String) {
        webView.evaluateJavascript("if(window.switchView) window.switchView('$viewName');", null)
    }

    private fun showServerSettingsDialog() {
        val view = LayoutInflater.from(this).inflate(R.layout.dialog_server_settings, null)
        val input = view.findViewById<EditText>(R.id.dialogServerUrlInput)
        val testBtn = view.findViewById<Button>(R.id.dialogTestSirenBtn)
        input.setText(currentServerUrl)

        val dialog = AlertDialog.Builder(this)
            .setTitle("Laptop Server & Alert Settings")
            .setView(view)
            .setPositiveButton("Connect & Save") { _, _ ->
                val cleaned = normalizeUrl(input.text.toString())
                getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                    .edit()
                    .putBoolean(KEY_CONFIGURED, true)
                    .apply()
                saveAndConnect(cleaned)
            }
            .setNegativeButton("Cancel", null)
            .create()

        testBtn.setOnClickListener {
            val cleaned = normalizeUrl(input.text.toString())
            triggerServerTestAlarm(cleaned)
            dialog.dismiss()
        }

        dialog.show()
    }

    private fun triggerServerTestAlarm(baseUrl: String) {
        ioExecutor.execute {
            try {
                val conn = (URL("$baseUrl/api/emergency/test").openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    connectTimeout = 3500
                    readTimeout = 3500
                    doOutput = true
                }
                conn.outputStream.use { it.write(ByteArray(0)) }
                val code = conn.responseCode
                conn.disconnect()
                runOnUiThread {
                    Toast.makeText(
                        this,
                        if (code in 200..299) "Emergency test triggered — standby!" else "Server returned HTTP $code",
                        Toast.LENGTH_SHORT
                    ).show()
                }
            } catch (e: Exception) {
                runOnUiThread {
                    Toast.makeText(this, "Cannot reach $baseUrl: ${e.message}", Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    private fun saveAndConnect(baseUrl: String) {
        currentServerUrl = baseUrl
        getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_SERVER_URL, baseUrl)
            .apply()

        guardStatusText.text = "● Connecting to $baseUrl ..."
        val emFlag = if (intent?.getBooleanExtra(EXTRA_FROM_EMERGENCY, false) == true) "&emergency=1" else ""
        webView.loadUrl("$baseUrl/?embed=android&role=$currentRole&view=$pendingView$emFlag")

        val svcIntent = Intent(this, PondGuardService::class.java).apply {
            putExtra(PondGuardService.EXTRA_SERVER_URL, baseUrl)
        }
        ContextCompat.startForegroundService(this, svcIntent)
    }

    private fun normalizeUrl(raw: String): String {
        var url = raw.trim().trimEnd('/')
        if (!url.startsWith("http://") && !url.startsWith("https://")) {
            url = "http://$url"
        }
        return url
    }

    private fun requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED
            ) {
                ActivityCompat.requestPermissions(
                    this,
                    arrayOf(Manifest.permission.POST_NOTIFICATIONS),
                    REQ_NOTIF_CODE
                )
            }
        }
    }

    companion object {
        const val PREFS_NAME = "pondproof_prefs"
        const val KEY_SERVER_URL = "server_url"
        const val KEY_USER_ROLE = "user_role"
        const val KEY_CONFIGURED = "server_configured"
        const val EXTRA_OPEN_VIEW = "extra_open_view"
        const val EXTRA_FROM_EMERGENCY = "extra_from_emergency"
        const val ROLE_FARMER = "farmer"
        const val ROLE_TECH = "technician"
        private const val REQ_NOTIF_CODE = 1001
    }
}
