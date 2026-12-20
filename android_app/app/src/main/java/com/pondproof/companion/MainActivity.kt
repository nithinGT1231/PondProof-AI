package com.pondproof.companion

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.DownloadManager
import android.app.SearchManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.view.LayoutInflater
import android.view.View
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.google.android.material.bottomnavigation.BottomNavigationView
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity(), TextToSpeech.OnInitListener {

    private lateinit var appHeaderBar: LinearLayout
    private lateinit var guardStatusText: TextView
    private lateinit var roleFarmerBtn: TextView
    private lateinit var openSettingsBtn: ImageButton
    private lateinit var bottomNav: BottomNavigationView
    private lateinit var webView: WebView
    private lateinit var webLoadingOverlay: LinearLayout
    private lateinit var askAssistantFab: LinearLayout
    private var filePathCallback: ValueCallback<Array<Uri>>? = null

    private val ioExecutor = Executors.newSingleThreadExecutor()
    private var currentRole: String = ROLE_FARMER
    private var currentServerUrl: String = ""
    private var pendingView: String = "dashboard"
    private var mainFrameError: Boolean = false
    private var assistantLang: String = "en"

    private var tts: TextToSpeech? = null
    private var ttsReady: Boolean = false
    private var pendingSpeakText: String? = null
    private var pendingSpeakLang: String = "en-IN"
    private var assistantDialog: AlertDialog? = null
    private var speechRecognizer: SpeechRecognizer? = null
    private var emergencyReceiverRegistered: Boolean = false

    private val emergencyReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, inIntent: Intent?) {
            if (inIntent == null) return
            val launch = Intent(this@MainActivity, EmergencyAlertActivity::class.java).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                putExtras(inIntent)
            }
            startActivity(launch)
        }
    }

    private val micPermissionLauncher: ActivityResultLauncher<String> =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) {
                showPondAssistantDialog(initialQuestion = "", autoSubmit = false, startListening = true)
            } else {
                Toast.makeText(
                    this,
                    "Microphone permission is needed to listen to your voice.",
                    Toast.LENGTH_LONG
                ).show()
                showPondAssistantDialog(initialQuestion = "", autoSubmit = false, startListening = false)
            }
        }

    private val voiceRecognizerLauncher: ActivityResultLauncher<Intent> =
        registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            if (result.resultCode == Activity.RESULT_OK) {
                val spokenList = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
                val query = spokenList?.firstOrNull()?.trim()
                if (!query.isNullOrBlank()) {
                    showPondAssistantDialog(initialQuestion = query, autoSubmit = true, startListening = false)
                    return@registerForActivityResult
                }
            }
            if (assistantDialog == null || assistantDialog?.isShowing != true) {
                showPondAssistantDialog(initialQuestion = "", autoSubmit = false, startListening = false)
            }
        }

    private val fileChooserLauncher: ActivityResultLauncher<Intent> =
        registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            val results: Array<Uri>? = if (result.resultCode == Activity.RESULT_OK) {
                val data = result.data
                val clip = data?.clipData
                when {
                    clip != null && clip.itemCount > 0 -> Array(clip.itemCount) { i -> clip.getItemAt(i).uri }
                    data?.data != null -> arrayOf(data.data!!)
                    else -> null
                }
            } else {
                null
            }
            filePathCallback?.onReceiveValue(results)
            filePathCallback = null
        }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        appHeaderBar = findViewById(R.id.appHeaderBar)
        guardStatusText = findViewById(R.id.guardStatusText)
        roleFarmerBtn = findViewById(R.id.roleFarmerBtn)
        openSettingsBtn = findViewById(R.id.openSettingsBtn)
        bottomNav = findViewById(R.id.bottomNav)
        webView = findViewById(R.id.pondWebView)
        webLoadingOverlay = findViewById(R.id.webLoadingOverlay)
        askAssistantFab = findViewById(R.id.askAssistantFab)

        tts = TextToSpeech(this, this)

        applyEdgeToEdgeInsets()

        val prefs = getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val rawSaved = prefs.getString(KEY_SERVER_URL, getString(R.string.default_server_url))
            ?: getString(R.string.default_server_url)
        val migrated = if (rawSaved == "http://192.168.1.100:8000") {
            getString(R.string.default_server_url)
        } else {
            rawSaved
        }
        currentServerUrl = normalizeUrl(migrated)
        currentRole = ROLE_FARMER
        pendingView = intent?.getStringExtra(EXTRA_OPEN_VIEW) ?: "dashboard"

        setupWebView()
        setupRoleButtons()
        setupBottomNav()
        openSettingsBtn.setOnClickListener { showServerSettingsDialog() }
        askAssistantFab.setOnClickListener { launchGoogleVoicePrompt() }
        askAssistantFab.setOnLongClickListener {
            showPondAssistantDialog(initialQuestion = "", autoSubmit = false, startListening = false)
            true
        }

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
        } else {
            val initialAsk = extractAssistantQuestion(intent)
            if (!initialAsk.isNullOrBlank()) {
                showPondAssistantDialog(initialQuestion = initialAsk, autoSubmit = true, startListening = false)
            }
        }
    }

    override fun onInit(status: Int) {
        if (status == TextToSpeech.SUCCESS) {
            ttsReady = true
            tts?.setSpeechRate(0.98f)
            pendingSpeakText?.let { txt ->
                speakTextOutLoud(txt, pendingSpeakLang)
                pendingSpeakText = null
            }
        }
    }

    override fun onResume() {
        super.onResume()
        if (!emergencyReceiverRegistered) {
            val filter = IntentFilter(PondGuardService.ACTION_EMERGENCY_ALERT)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                registerReceiver(emergencyReceiver, filter, Context.RECEIVER_NOT_EXPORTED)
            } else {
                @Suppress("DEPRECATION")
                registerReceiver(emergencyReceiver, filter)
            }
            emergencyReceiverRegistered = true
        }
    }

    override fun onPause() {
        if (emergencyReceiverRegistered) {
            try {
                unregisterReceiver(emergencyReceiver)
            } catch (_: Exception) {}
            emergencyReceiverRegistered = false
        }
        super.onPause()
    }

    override fun onDestroy() {
        try {
            speechRecognizer?.destroy()
        } catch (_e: Exception) {}
        speechRecognizer = null
        tts?.stop()
        tts?.shutdown()
        super.onDestroy()
    }

    private fun applyEdgeToEdgeInsets() {
        val density = resources.displayMetrics.density
        val padH = (14 * density).toInt()
        val padV = (10 * density).toInt()
        ViewCompat.setOnApplyWindowInsetsListener(findViewById<View>(R.id.mainRoot)) { _, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            appHeaderBar.setPadding(padH + bars.left, padV + bars.top, padH + bars.right, padV)
            bottomNav.setPadding(bars.left, 0, bars.right, bars.bottom)
            insets
        }
    }

    override fun onNewIntent(intent: Intent?) {
        super.onNewIntent(intent)
        setIntent(intent)
        val openView = intent?.getStringExtra(EXTRA_OPEN_VIEW)
        if (!openView.isNullOrBlank()) {
            pendingView = openView
            switchWebViewTab(openView)
            syncBottomNavSelection(openView)
        }
        val voiceQuery = extractAssistantQuestion(intent)
        if (!voiceQuery.isNullOrBlank()) {
            showPondAssistantDialog(initialQuestion = voiceQuery, autoSubmit = true, startListening = false)
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun setupWebView() {
        val cookieManager = CookieManager.getInstance()
        cookieManager.setAcceptCookie(true)
        cookieManager.setAcceptThirdPartyCookies(webView, true)

        webView.settings.javaScriptEnabled = true
        webView.settings.domStorageEnabled = true
        webView.settings.allowFileAccess = true
        webView.settings.allowContentAccess = true
        webView.settings.loadWithOverviewMode = true
        webView.settings.useWideViewPort = true
        webView.settings.mediaPlaybackRequiresUserGesture = false
        webView.settings.mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
        webView.settings.cacheMode = WebSettings.LOAD_NO_CACHE
        webView.setLayerType(View.LAYER_TYPE_HARDWARE, null)
        webView.clearCache(true)
        webView.addJavascriptInterface(PondAndroidBridge(), "PondAndroidBridge")

        webView.setDownloadListener { url, userAgent, contentDisposition, mimeType, _ ->
            try {
                val request = DownloadManager.Request(Uri.parse(url))
                val fileName = URLUtil.guessFileName(url, contentDisposition, mimeType)
                request.setMimeType(mimeType)
                val cookies = CookieManager.getInstance().getCookie(url)
                if (!cookies.isNullOrBlank()) request.addRequestHeader("Cookie", cookies)
                request.addRequestHeader("User-Agent", userAgent)
                request.setTitle(fileName)
                request.setDescription("Downloading PondProof 7-Day Report...")
                request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fileName)
                val dm = getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
                dm.enqueue(request)
                Toast.makeText(this, "Downloading $fileName to Downloads...", Toast.LENGTH_LONG).show()
            } catch (_e: Exception) {
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                } catch (_err: Exception) {
                    Toast.makeText(this, "Unable to open report download.", Toast.LENGTH_SHORT).show()
                }
            }
        }

        webView.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(
                webView: WebView?,
                callback: ValueCallback<Array<Uri>>?,
                params: FileChooserParams?
            ): Boolean {
                filePathCallback?.onReceiveValue(null)
                filePathCallback = callback
                return try {
                    val intent = params?.createIntent() ?: Intent(Intent.ACTION_GET_CONTENT).apply {
                        addCategory(Intent.CATEGORY_OPENABLE)
                        type = "image/*"
                    }
                    fileChooserLauncher.launch(intent)
                    true
                } catch (_e: Exception) {
                    filePathCallback?.onReceiveValue(null)
                    filePathCallback = null
                    false
                }
            }
        }

        webView.webViewClient = object : WebViewClient() {
            override fun onPageStarted(view: WebView?, url: String?, favicon: Bitmap?) {
                if (url != null && !url.startsWith("about:")) {
                    mainFrameError = false
                    webLoadingOverlay.animate().cancel()
                    webLoadingOverlay.alpha = 1f
                    webLoadingOverlay.visibility = View.VISIBLE
                    bottomNav.visibility = View.GONE
                    askAssistantFab.visibility = View.GONE
                }
            }

            override fun onPageFinished(view: WebView?, url: String?) {
                if (mainFrameError || (url != null && url.startsWith("about:"))) return
                CookieManager.getInstance().flush()
                guardStatusText.text = "● Live Sync (Farmer Edition v1.6) • Alert Guard Active"
                guardStatusText.setTextColor(Color.parseColor("#A7F3D0"))
                if (webLoadingOverlay.visibility == View.VISIBLE) {
                    webLoadingOverlay.animate()
                        .alpha(0f)
                        .setDuration(260L)
                        .withEndAction { webLoadingOverlay.visibility = View.GONE }
                        .start()
                }
                view?.evaluateJavascript(
                    "if(window.setPondRole) window.setPondRole('farmer'); " +
                    "if(window.switchView) window.switchView('$pendingView'); " +
                    "(function(){ var g=document.getElementById('pondLoginGate'); " +
                    "var loggedIn = (!g || g.classList.contains('is-hidden')); " +
                    "if(window.PondAndroidBridge && window.PondAndroidBridge.onLoginStateChanged){ " +
                    "window.PondAndroidBridge.onLoginStateChanged(loggedIn); } })();",
                    null
                )
                syncAssistantLanguageFromWeb()
            }

            override fun onReceivedError(
                view: WebView?,
                request: WebResourceRequest?,
                error: WebResourceError?
            ) {
                if (request?.isForMainFrame == true) {
                    mainFrameError = true
                    webLoadingOverlay.animate().cancel()
                    webLoadingOverlay.visibility = View.GONE
                    guardStatusText.text = "● Offline — Check Server & Tap ⚙ Settings"
                    guardStatusText.setTextColor(Color.parseColor("#FDE68A"))
                    showOfflineStateCard(view, error?.description?.toString() ?: "Server unreachable")
                }
            }
        }
    }

    private fun showOfflineStateCard(view: WebView?, detail: String) {
        val safeUrl = currentServerUrl.replace("<", "").replace(">", "")
        val safeErr = detail.replace("<", "").replace(">", "")
        val emFlag = if (intent?.getBooleanExtra(EXTRA_FROM_EMERGENCY, false) == true) "&emergency=1" else ""
        val retryTarget = "$safeUrl/?embed=android&role=$currentRole&view=$pendingView$emFlag"
        val html = """
            <!DOCTYPE html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"/>
            <style>
              body{margin:0;padding:24px;font-family:sans-serif;background:#F4F6F0;color:#0F172A;display:flex;align-items:center;justify-content:center;min-height:85vh;}
              .card{background:#fff;border-radius:20px;padding:24px;max-width:420px;width:100%;box-shadow:0 12px 30px rgba(6,78,59,0.12);border:1px solid #d1e7dd;}
              .pill{display:inline-block;background:#fef3c7;color:#92400e;font-weight:700;font-size:12px;padding:5px 12px;border-radius:999px;}
              h2{color:#064E3B;margin:12px 0 8px;font-size:20px;}
              p,li{font-size:13.5px;color:#475569;line-height:1.5;}
              code{background:#ecfdf5;color:#065f46;padding:2px 6px;border-radius:6px;font-weight:700;}
              .btn{display:block;text-align:center;margin-top:16px;padding:13px;border-radius:999px;background:linear-gradient(135deg,#0D9488,#059669);color:#fff;font-weight:700;text-decoration:none;font-size:14px;}
            </style></head><body>
              <div class="card">
                <span class="pill">Laptop Server Offline ($safeErr)</span>
                <h2>Cannot Reach PondProof Laptop</h2>
                <p>Tried: <code>$safeUrl</code></p>
                <ol style="padding-left:18px;margin:10px 0;">
                  <li>Start <code>python backend/server.py</code> (or <code>start_project.bat</code>) on your laptop.</li>
                  <li>Ensure phone and laptop share the same Wi-Fi / hotspot.</li>
                  <li>Allow TCP port <code>8000</code> in Windows Firewall if prompted.</li>
                  <li>Tap the <b>⚙ Settings</b> icon at top-right if your laptop IP changed.</li>
                </ol>
                <a class="btn" href="$retryTarget">Retry Connection</a>
              </div>
            </body></html>
        """.trimIndent()
        view?.loadDataWithBaseURL(null, html, "text/html", "utf-8", null)
    }

    private fun setupRoleButtons() {
        roleFarmerBtn.setOnClickListener {
            pendingView = "profile"
            switchWebViewTab("profile")
        }
    }

    private fun applyRoleStyling(pushToWebView: Boolean) {
        currentRole = ROLE_FARMER
        getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_USER_ROLE, ROLE_FARMER)
            .apply()

        roleFarmerBtn.setBackgroundResource(R.drawable.bg_role_pill_active)
        roleFarmerBtn.setTextColor(Color.parseColor("#065F46"))

        if (pushToWebView) {
            webView.evaluateJavascript("if(window.setPondRole) window.setPondRole('farmer');", null)
            guardStatusText.text = "● Live Sync (Farmer Edition) • Alert Guard Active"
        }
    }

    private inner class PondAndroidBridge {
        @JavascriptInterface
        fun onViewChanged(viewName: String?) {
            val clean = (viewName ?: "dashboard").trim().lowercase()
            runOnUiThread {
                pendingView = clean
                syncBottomNavSelection(clean)
            }
        }

        @JavascriptInterface
        fun onLoginStateChanged(isLoggedIn: Boolean) {
            runOnUiThread {
                if (isLoggedIn) {
                    if (bottomNav.visibility != View.VISIBLE) {
                        bottomNav.alpha = 0f
                        bottomNav.visibility = View.VISIBLE
                        bottomNav.animate().alpha(1f).setDuration(220L).start()
                    }
                    if (askAssistantFab.visibility != View.VISIBLE) {
                        askAssistantFab.alpha = 0f
                        askAssistantFab.scaleX = 0.9f
                        askAssistantFab.scaleY = 0.9f
                        askAssistantFab.visibility = View.VISIBLE
                        askAssistantFab.animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(240L).start()
                    }
                } else {
                    bottomNav.visibility = View.GONE
                    askAssistantFab.visibility = View.GONE
                }
            }
        }
    }

    private fun setupBottomNav() {
        bottomNav.setOnItemSelectedListener { item ->
            val targetView = when (item.itemId) {
                R.id.nav_dashboard -> "dashboard"
                R.id.nav_analytics -> "analytics"
                R.id.nav_recommendations -> "recommendations"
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
        val targetId = when (viewName.lowercase()) {
            "analytics" -> R.id.nav_analytics
            "recommendations" -> R.id.nav_recommendations
            "pond-doctor" -> R.id.nav_doctor
            "alerts" -> R.id.nav_alerts
            else -> R.id.nav_dashboard
        }
        if (bottomNav.selectedItemId != targetId) {
            bottomNav.selectedItemId = targetId
        }
    }

    private fun switchWebViewTab(viewName: String) {
        webView.evaluateJavascript("if(window.switchView) window.switchView('$viewName');", null)
    }

    private fun showServerSettingsDialog() {
        val view = LayoutInflater.from(this).inflate(R.layout.dialog_server_settings, null)
        val input = view.findViewById<EditText>(R.id.dialogServerUrlInput)
        val testBtn = view.findViewById<Button>(R.id.dialogTestSirenBtn)
        val openSettingsPageBtn = view.findViewById<Button>(R.id.dialogOpenSettingsBtn)
        val signOutBtn = view.findViewById<Button>(R.id.dialogSignOutBtn)
        input.setText(currentServerUrl)

        val dialog = AlertDialog.Builder(this)
            .setTitle("PondProof Settings & Connection")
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
        openSettingsPageBtn?.setOnClickListener {
            pendingView = "settings"
            switchWebViewTab("settings")
            dialog.dismiss()
        }
        signOutBtn?.setOnClickListener {
            webView.evaluateJavascript("if(typeof showPondLoginGate==='function'){ try{localStorage.removeItem('pondproof_auth_session');}catch(e){} showPondLoginGate(); }", null)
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

    private fun extractAssistantQuestion(inIntent: Intent?): String? {
        if (inIntent == null) return null
        val uriQuery = inIntent.data?.getQueryParameter("q")?.trim()
        if (!uriQuery.isNullOrBlank()) return uriQuery
        val explicit = inIntent.getStringExtra(EXTRA_VOICE_QUERY)?.trim()
        if (!explicit.isNullOrBlank()) return explicit
        val searchQ = inIntent.getStringExtra(SearchManager.QUERY)?.trim()
        if (!searchQ.isNullOrBlank()) return searchQ
        val extraText = inIntent.getStringExtra(Intent.EXTRA_TEXT)?.trim()
        if (!extraText.isNullOrBlank()) return extraText
        return null
    }

    private fun syncAssistantLanguageFromWeb() {
        webView.evaluateJavascript("localStorage.getItem('pondproof_ui_lang') || 'en'") { raw ->
            val cleaned = raw?.replace("\"", "")?.trim()?.lowercase()
            if (!cleaned.isNullOrBlank() && cleaned != "null") {
                assistantLang = cleaned
            }
        }
    }

    private fun activeSpeechLocaleTag(): String {
        return when (assistantLang) {
            "te" -> "te-IN"
            "hi" -> "hi-IN"
            "ta" -> "ta-IN"
            "kn" -> "kn-IN"
            "ml" -> "ml-IN"
            "bn" -> "bn-IN"
            else -> "en-IN"
        }
    }

    private fun launchGoogleVoicePrompt() {
        syncAssistantLanguageFromWeb()
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
            != PackageManager.PERMISSION_GRANTED
        ) {
            micPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
            return
        }
        showPondAssistantDialog(initialQuestion = "", autoSubmit = false, startListening = true)
    }

    private fun speakTextOutLoud(text: String, bcpLang: String) {
        if (text.isBlank()) return
        if (!ttsReady) {
            pendingSpeakText = text
            pendingSpeakLang = bcpLang
            return
        }
        val locale = Locale.forLanguageTag(bcpLang.ifBlank { "en-IN" })
        val res = tts?.setLanguage(locale)
        if (res == TextToSpeech.LANG_MISSING_DATA || res == TextToSpeech.LANG_NOT_SUPPORTED) {
            tts?.setLanguage(Locale.forLanguageTag("en-IN"))
        }
        tts?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "pond_assistant_${System.currentTimeMillis()}")
    }

    private fun showPondAssistantDialog(
        initialQuestion: String,
        autoSubmit: Boolean,
        startListening: Boolean = false
    ) {
        syncAssistantLanguageFromWeb()
        val view = LayoutInflater.from(this).inflate(R.layout.dialog_pond_assistant, null)
        val sourceBadge = view.findViewById<TextView>(R.id.assistantSourceBadge)
        val riskBadge = view.findViewById<TextView>(R.id.assistantRiskBadge)
        val voiceStatus = view.findViewById<TextView>(R.id.assistantVoiceStatus)
        val sensorsLine = view.findViewById<TextView>(R.id.assistantSensorsLine)
        val questionInput = view.findViewById<EditText>(R.id.assistantQuestionInput)
        val sendBtn = view.findViewById<Button>(R.id.assistantSendBtn)
        val replyText = view.findViewById<TextView>(R.id.assistantReplyText)
        val voiceMicBtn = view.findViewById<Button>(R.id.assistantVoiceMicBtn)
        val speakReplyBtn = view.findViewById<Button>(R.id.assistantSpeakReplyBtn)

        var latestSpoken = ""
        var latestBcp = "en-IN"

        fun setVoiceBanner(text: String, bgHex: String, fgHex: String) {
            voiceStatus.text = text
            voiceStatus.setBackgroundColor(Color.parseColor(bgHex))
            voiceStatus.setTextColor(Color.parseColor(fgHex))
        }

        fun submitQuestion(qText: String) {
            val cleanQ = qText.trim()
            if (cleanQ.isEmpty()) {
                Toast.makeText(this, "Speak or type a question first", Toast.LENGTH_SHORT).show()
                return
            }
            questionInput.setText(cleanQ)
            setVoiceBanner("🤖 Thinking — Analyzing your pond sensors...", "#E0F2FE", "#075985")
            replyText.text = "Analyzing live pond sensors with Gemini AI..."
            riskBadge.text = "CHECKING"

            ioExecutor.execute {
                try {
                    val url = URL("$currentServerUrl/api/assistant/ask")
                    val conn = (url.openConnection() as HttpURLConnection).apply {
                        requestMethod = "POST"
                        connectTimeout = 5000
                        readTimeout = 15000
                        doOutput = true
                        setRequestProperty("Content-Type", "application/json")
                    }
                    val bodyJson = JSONObject()
                        .put("question", cleanQ)
                        .put("lang", assistantLang)
                        .toString()
                    conn.outputStream.use { it.write(bodyJson.toByteArray(Charsets.UTF_8)) }

                    val code = conn.responseCode
                    val stream = if (code in 200..299) conn.inputStream else conn.errorStream
                    val rawResp = stream?.bufferedReader()?.use { it.readText() } ?: "{}"
                    conn.disconnect()

                    val parsed = JSONObject(rawResp)
                    if (!parsed.optBoolean("ok", false)) {
                        val err = parsed.optString("error", "Unable to analyze pond right now.")
                        runOnUiThread {
                            setVoiceBanner("⚠ Could not analyze", "#FEF3C7", "#92400E")
                            replyText.text = err
                        }
                        return@execute
                    }

                    val answer = parsed.optString("answer", "")
                    val spoken = parsed.optString("spoken_answer", answer)
                    val usedGemini = parsed.optBoolean("used_gemini", false)
                    val risk = parsed.optString("risk_level", "NORMAL")
                    val bcp = parsed.optString("speech_lang", "en-IN")
                    val readingsObj = parsed.optJSONObject("readings")

                    val sensorSummary = if (readingsObj != null && readingsObj.has("do_mg_l")) {
                        String.format(
                            Locale.US,
                            "DO: %.1f mg/L  •  Temp: %.1f°C  •  pH: %.1f  •  Salt: %.1f ppt  •  Turb: %.0f NTU",
                            readingsObj.optDouble("do_mg_l", 0.0),
                            readingsObj.optDouble("temp_c", 0.0),
                            readingsObj.optDouble("ph", 0.0),
                            readingsObj.optDouble("tds_ppt", 0.0),
                            readingsObj.optDouble("turbidity_ntu", 0.0)
                        )
                    } else {
                        "Waiting for live ESP32 sensor readings..."
                    }

                    latestSpoken = spoken
                    latestBcp = bcp

                    runOnUiThread {
                        sourceBadge.text = if (usedGemini) "Google Gemini AI + Live Pond" else "PondProof AI + Live Sensors"
                        riskBadge.text = risk
                        when (risk) {
                            "CRITICAL" -> {
                                riskBadge.setBackgroundColor(Color.parseColor("#FEE2E2"))
                                riskBadge.setTextColor(Color.parseColor("#B91C1C"))
                            }
                            "ELEVATED" -> {
                                riskBadge.setBackgroundColor(Color.parseColor("#FEF3C7"))
                                riskBadge.setTextColor(Color.parseColor("#B45309"))
                            }
                            else -> {
                                riskBadge.setBackgroundColor(Color.parseColor("#DCFCE7"))
                                riskBadge.setTextColor(Color.parseColor("#166534"))
                            }
                        }
                        setVoiceBanner("🔊 Speaking reply — Tap Speak Again to ask more", "#DCFCE7", "#166534")
                        sensorsLine.text = sensorSummary
                        replyText.text = answer
                        speakTextOutLoud(spoken, bcp)
                    }
                } catch (e: Exception) {
                    runOnUiThread {
                        setVoiceBanner("⚠ Server unreachable", "#FEF3C7", "#92400E")
                        replyText.text = "Cannot reach laptop server ($currentServerUrl): ${e.message}"
                    }
                }
            }
        }

        fun beginInAppSpeechCapture() {
            tts?.stop()
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
                != PackageManager.PERMISSION_GRANTED
            ) {
                setVoiceBanner("🎙 Please allow Microphone access", "#FEF3C7", "#92400E")
                micPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                return
            }

            val localeTag = activeSpeechLocaleTag()
            val recogIntent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, localeTag)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, localeTag)
                putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
                putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, packageName)
            }

            if (SpeechRecognizer.isRecognitionAvailable(this)) {
                try {
                    speechRecognizer?.destroy()
                } catch (_e: Exception) {}
                val sr = SpeechRecognizer.createSpeechRecognizer(this)
                speechRecognizer = sr
                questionInput.setText("")
                replyText.text = "Listening... Ask anything about your pond."
                setVoiceBanner("🎙 Starting mic ($localeTag)...", "#FEE2E2", "#991B1B")

                sr.setRecognitionListener(object : RecognitionListener {
                    override fun onReadyForSpeech(params: Bundle?) {
                        runOnUiThread {
                            setVoiceBanner("🎙 Listening... Speak now!", "#FEE2E2", "#991B1B")
                        }
                    }

                    override fun onBeginningOfSpeech() {
                        runOnUiThread {
                            setVoiceBanner("🎙 Hearing you... keep speaking", "#DCFCE7", "#166534")
                        }
                    }

                    override fun onRmsChanged(rmsdB: Float) {}
                    override fun onBufferReceived(buffer: ByteArray?) {}

                    override fun onEndOfSpeech() {
                        runOnUiThread {
                            setVoiceBanner("⏳ Processing your voice...", "#E0F2FE", "#075985")
                        }
                    }

                    override fun onError(error: Int) {
                        val msg = when (error) {
                            SpeechRecognizer.ERROR_AUDIO -> "Microphone audio error"
                            SpeechRecognizer.ERROR_CLIENT -> "Speech cancelled"
                            SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "Microphone permission required"
                            SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT ->
                                "Speech service offline — type question or check internet"
                            SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT ->
                                "Didn't hear any speech — tap Speak Again and talk clearly"
                            SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "Mic busy — tap Speak Again"
                            else -> "Voice recognizer error ($error) — you can type or tap Speak Again"
                        }
                        runOnUiThread {
                            setVoiceBanner("🎙 $msg", "#FEF3C7", "#92400E")
                            if (questionInput.text.isNullOrBlank()) {
                                replyText.text = "$msg\n\nYou can also type your question above and tap Ask."
                            }
                        }
                    }

                    override fun onResults(results: Bundle?) {
                        val spoken = results
                            ?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                            ?.firstOrNull()
                            ?.trim()
                            .orEmpty()
                        runOnUiThread {
                            if (spoken.isNotBlank()) {
                                submitQuestion(spoken)
                            } else {
                                setVoiceBanner("🎙 Didn't catch that — tap Speak Again", "#FEF3C7", "#92400E")
                            }
                        }
                    }

                    override fun onPartialResults(partialResults: Bundle?) {
                        val partial = partialResults
                            ?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                            ?.firstOrNull()
                            ?.trim()
                            .orEmpty()
                        if (partial.isNotBlank()) {
                            runOnUiThread {
                                questionInput.setText(partial)
                                questionInput.setSelection(partial.length)
                            }
                        }
                    }

                    override fun onEvent(eventType: Int, params: Bundle?) {}
                })

                try {
                    sr.startListening(recogIntent)
                    return
                } catch (_e: Exception) {
                    // Fall through to system RecognizerIntent below if direct service failed
                }
            }

            // Secondary fallback: system Google Voice prompt (never fakes a predefined question)
            try {
                voiceRecognizerLauncher.launch(recogIntent)
            } catch (_e: Exception) {
                setVoiceBanner("⚠ No Google Speech service on this phone — type your question above", "#FEF3C7", "#92400E")
                replyText.text = "Install/enable 'Speech Recognition & Synthesis from Google' from Play Store for live mic input, or type your question above."
            }
        }

        sendBtn.setOnClickListener {
            try { speechRecognizer?.stopListening() } catch (_e: Exception) {}
            submitQuestion(questionInput.text.toString())
        }
        speakReplyBtn.setOnClickListener {
            if (latestSpoken.isNotBlank()) speakTextOutLoud(latestSpoken, latestBcp)
        }
        voiceMicBtn.setOnClickListener {
            beginInAppSpeechCapture()
        }

        try { speechRecognizer?.destroy() } catch (_e: Exception) {}
        assistantDialog?.dismiss()
        assistantDialog = AlertDialog.Builder(this)
            .setTitle("PondProof Gemini Voice Assistant")
            .setView(view)
            .setNegativeButton("Close") { _, _ ->
                try { speechRecognizer?.destroy() } catch (_e: Exception) {}
                speechRecognizer = null
                tts?.stop()
            }
            .create()
        assistantDialog?.setOnDismissListener {
            try { speechRecognizer?.destroy() } catch (_e: Exception) {}
            speechRecognizer = null
        }
        assistantDialog?.show()

        if (initialQuestion.isNotBlank()) {
            questionInput.setText(initialQuestion)
            if (autoSubmit) submitQuestion(initialQuestion)
        } else if (startListening) {
            beginInAppSpeechCapture()
        } else {
            setVoiceBanner("🎙 Tap Speak Again or type a question", "#E6F4EA", "#0C3B22")
        }
    }

    companion object {
        const val PREFS_NAME = "pondproof_prefs"
        const val KEY_SERVER_URL = "server_url"
        const val KEY_USER_ROLE = "user_role"
        const val KEY_CONFIGURED = "server_configured"
        const val EXTRA_OPEN_VIEW = "extra_open_view"
        const val EXTRA_FROM_EMERGENCY = "extra_from_emergency"
        const val EXTRA_VOICE_QUERY = "extra_voice_query"
        const val ROLE_FARMER = "farmer"
        const val ROLE_TECH = "technician"
        private const val REQ_NOTIF_CODE = 1001
    }
}
