package com.yongdonmission.app

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.webkit.JavascriptInterface
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.view.View
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen

/**
 * 메인 화면: 용돈 미션판 웹앱을 WebView 로 띄운다.
 *
 * - 시작 화면은 core-splashscreen(Theme.Mission.Splash): 노란 배경 + 큰 돼지저금통
 * - 웹앱 주소는 BuildConfig.APP_URL (gradle.properties 의 YONGGON_WEB_URL)
 * - JavaScript 브리지(window.YongdonAndroid): 웹앱이 가족 코드·활성 아이를 알려 주면
 *   홈 화면 위젯이 그 가족의 Firestore 문서를 읽어 잔액·미션 현황을 보여 준다.
 */
class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private lateinit var loadingView: View
    private lateinit var offlineView: View
    private var mainFrameError = false

    /** 웹앱(app.js)이 호출하는 브리지 */
    inner class WebBridge {
        @JavascriptInterface
        fun setFamilyCode(code: String?) {
            val c = (code ?: "").trim().uppercase()
            if (!WidgetPrefs.isValidFamilyCode(c)) return
            if (WidgetPrefs.getFamilyCode(applicationContext) == c) return
            WidgetPrefs.setFamilyCode(applicationContext, c)
            MissionWidgetProvider.requestRefresh(applicationContext)
        }

        @JavascriptInterface
        fun setActiveChild(childId: String?, childName: String?) {
            val id = (childId ?: "").trim()
            if (id.isEmpty()) return
            val name = (childName ?: "").trim()
            val same = WidgetPrefs.getActiveChildId(applicationContext) == id &&
                WidgetPrefs.getActiveChildName(applicationContext) == name
            if (same) return
            WidgetPrefs.setActiveChild(applicationContext, id, name)
            MissionWidgetProvider.requestRefresh(applicationContext)
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        webView = findViewById(R.id.webView)
        loadingView = findViewById(R.id.loadingView)
        offlineView = findViewById(R.id.offlineView)

        setupWebView()

        findViewById<Button>(R.id.retryButton).setOnClickListener {
            mainFrameError = false
            showLoading()
            webView.loadUrl(BuildConfig.APP_URL)
        }

        // 뒤로 가기: 웹앱 안에서 이동할 페이지가 있으면 뒤로, 없으면 앱 종료
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (webView.canGoBack()) {
                    webView.goBack()
                } else {
                    isEnabled = false
                    onBackPressedDispatcher.onBackPressed()
                }
            }
        })

        if (savedInstanceState == null || webView.restoreState(savedInstanceState) == null) {
            webView.loadUrl(BuildConfig.APP_URL)
        }
    }

    override fun onResume() {
        super.onResume()
        // 앱을 열 때마다 홈 화면 위젯에도 갱신 브로드캐스트를 보낸다
        MissionWidgetProvider.requestRefresh(this)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        webView.saveState(outState)
    }

    override fun onDestroy() {
        webView.destroy()
        super.onDestroy()
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun setupWebView() {
        webView.setBackgroundColor(Color.parseColor("#FFD43B"))
        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            databaseEnabled = true
            mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
            allowFileAccess = true
            allowContentAccess = true
            mediaPlaybackRequiresUserGesture = false
            cacheMode = WebSettings.LOAD_DEFAULT
        }

        webView.addJavascriptInterface(WebBridge(), "YongdonAndroid")

        val appHost = Uri.parse(BuildConfig.APP_URL).host ?: ""

        webView.webViewClient = object : WebViewClient() {
            override fun onPageStarted(view: WebView?, url: String?, favicon: Bitmap?) {
                super.onPageStarted(view, url, favicon)
                mainFrameError = false
            }

            override fun onPageFinished(view: WebView?, url: String?) {
                super.onPageFinished(view, url)
                if (!mainFrameError) showWebView()
                // 페이지가 새로 열릴 때마다 위젯 상태 동기화(가족 코드·활성 아이)
                view?.evaluateJavascript(
                    "(function(){try{" +
                        "var c=localStorage.getItem('yd_family_code');" +
                        "if(c&&window.YongdonAndroid)window.YongdonAndroid.setFamilyCode(c);" +
                        "var a=localStorage.getItem('yd_active_child');" +
                        "var kids=JSON.parse(localStorage.getItem('yd_children')||'[]');" +
                        "var kid=kids.find(function(k){return k.id===a;})||kids[0];" +
                        "if(kid&&window.YongdonAndroid)window.YongdonAndroid.setActiveChild(kid.id,kid.name||'');" +
                        "}catch(e){}})();", null
                )
            }

            override fun onReceivedError(view: WebView?, request: WebResourceRequest?, error: WebResourceError?) {
                super.onReceivedError(view, request, error)
                if (request?.isForMainFrame == true) {
                    mainFrameError = true
                    showOffline()
                }
            }

            override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                val uri: Uri = request?.url ?: return false
                val host = uri.host ?: return false
                // 우리 웹앱은 WebView 안에서 계속 연다
                if (host == appHost || host.endsWith(".netlify.app")) return false
                // 바깥 링크는 기본 브라우저로
                if (uri.scheme == "http" || uri.scheme == "https") {
                    try {
                        startActivity(Intent(Intent.ACTION_VIEW, uri))
                    } catch (e: ActivityNotFoundException) {
                        // 열 수 있는 브라우저가 없으면 그냥 무시
                    }
                    return true
                }
                return false
            }
        }
    }

    private fun showLoading() {
        loadingView.visibility = View.VISIBLE
        webView.visibility = View.INVISIBLE
        offlineView.visibility = View.GONE
    }

    private fun showWebView() {
        loadingView.visibility = View.GONE
        webView.visibility = View.VISIBLE
        offlineView.visibility = View.GONE
    }

    private fun showOffline() {
        loadingView.visibility = View.GONE
        webView.visibility = View.INVISIBLE
        offlineView.visibility = View.VISIBLE
    }
}
