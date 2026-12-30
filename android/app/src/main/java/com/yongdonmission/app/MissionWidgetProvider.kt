package com.yongdonmission.app

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.widget.RemoteViews
import androidx.core.content.ContextCompat
import java.util.concurrent.Executors

/**
 * 홈 화면 위젯 (4x2 · 리사이즈 가능 · 가족 코드 연동)
 *
 * · 표시: 제목(아이 이름) / 돼지저금통 잔액 / 오늘 확인 대기·완료 개수 / 새로고침 버튼
 * · 데이터: 가족 코드(yd_family_boards/{가족코드})의 Firestore 문서를 REST 로 GET
 *   - 가족 코드는 위젯 설정 화면(WidgetConfigActivity)에서 입력하거나,
 *     앱(웹앱)을 열면 JavaScript 브리지가 자동으로 알려 준다.
 * · 갱신: 30분마다(updatePeriodMillis=1800000) + 새로고침 클릭 + 앱을 열 때(브로드캐스트)
 * · 위젯 본문을 누르면 앱이 바로 열린다.
 */
class MissionWidgetProvider : AppWidgetProvider() {

    override fun onUpdate(context: Context, appWidgetManager: AppWidgetManager, appWidgetIds: IntArray) {
        if (appWidgetIds.isEmpty()) return
        val pending = goAsync()
        val appContext = context.applicationContext
        // 캐시를 먼저 보여 주고(빠른 반응) → 네트워크 갱신
        render(appContext, BoardRepository.cached(appContext), refreshing = true)
        refreshAsync(appContext) { pending?.finish() }
    }

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == ACTION_REFRESH) {
            // 새로고침 버튼 클릭: 즉시 REST API 호출 후 위젯 갱신
            val pending = goAsync()
            val appContext = context.applicationContext
            render(appContext, BoardRepository.cached(appContext), refreshing = true)
            refreshAsync(appContext) { pending?.finish() }
            return
        }
        super.onReceive(context, intent)
    }

    override fun onEnabled(context: Context) {
        // 첫 위젯이 추가되면 바로 최신 값으로
        requestRefresh(context)
    }

    override fun onAppWidgetOptionsChanged(
        context: Context,
        appWidgetManager: AppWidgetManager,
        appWidgetId: Int,
        newOptions: Bundle
    ) {
        // 리사이즈하면 현재 캐시 값으로 다시 그려 비율을 맞춘다
        render(context.applicationContext, BoardRepository.cached(context))
    }

    private fun refreshAsync(appContext: Context, onFinished: () -> Unit) {
        val ids = widgetIds(appContext)
        if (ids.isEmpty()) {
            onFinished()
            return
        }
        executor.execute {
            val snapshot = try {
                BoardRepository.load(appContext)
            } catch (t: Throwable) {
                BoardRepository.cached(appContext).copy(error = t.message ?: "error")
            }
            mainHandler.post {
                render(appContext, snapshot)
                onFinished()
            }
        }
    }

    private fun render(context: Context, snapshot: BoardSnapshot, refreshing: Boolean = false) {
        val ids = widgetIds(context)
        if (ids.isEmpty()) return
        val manager = AppWidgetManager.getInstance(context)
        val views = buildViews(context, snapshot, refreshing)
        for (id in ids) {
            manager.updateAppWidget(id, views)
        }
    }

    private fun buildViews(context: Context, snapshot: BoardSnapshot, refreshing: Boolean): RemoteViews {
        val views = RemoteViews(context.packageName, R.layout.widget_mission)

        views.setTextViewText(R.id.widget_title, BoardRepository.titleLine(snapshot))
        views.setTextViewText(
            R.id.widget_balance,
            if (snapshot.needsSetup) context.getString(R.string.widget_balance_setup) else BoardRepository.formatWon(snapshot.totalWon)
        )
        views.setTextViewText(R.id.widget_status, BoardRepository.statusLine(snapshot))

        // 확인 대기 중인 미션이 있으면 주황색으로 눈에 띄게
        val statusColorRes = if (snapshot.pendingCount > 0) R.color.pending_orange else R.color.brand_brown
        views.setTextColor(R.id.widget_status, ContextCompat.getColor(context, statusColorRes))

        val updatedText = if (refreshing) context.getString(R.string.widget_refreshing) else BoardRepository.updatedLine(snapshot)
        views.setTextViewText(R.id.widget_updated, updatedText)

        // 위젯 본문 탭 → 앱 바로 실행
        val launchIntent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP
        }
        val launchPending = PendingIntent.getActivity(
            context,
            REQUEST_LAUNCH,
            launchIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        views.setOnClickPendingIntent(R.id.widget_root, launchPending)
        views.setOnClickPendingIntent(R.id.widget_body, launchPending)
        views.setOnClickPendingIntent(R.id.widget_header, launchPending)

        // 새로고침 버튼 → 이 브로드캐스트 리시버로 ACTION_REFRESH
        val refreshIntent = Intent(context, MissionWidgetProvider::class.java).apply {
            action = ACTION_REFRESH
            data = REFRESH_URI
        }
        val refreshPending = PendingIntent.getBroadcast(
            context,
            REQUEST_REFRESH,
            refreshIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        views.setOnClickPendingIntent(R.id.widget_refresh, refreshPending)

        return views
    }

    private fun widgetIds(context: Context): IntArray =
        AppWidgetManager.getInstance(context)
            .getAppWidgetIds(ComponentName(context, MissionWidgetProvider::class.java))

    companion object {
        const val ACTION_REFRESH = "com.yongdonmission.app.action.WIDGET_REFRESH"
        private const val REQUEST_LAUNCH = 1001
        private const val REQUEST_REFRESH = 1002
        private val REFRESH_URI: Uri = Uri.parse("yongdonmission://widget/refresh?action=refresh")

        private val executor = Executors.newSingleThreadExecutor()
        private val mainHandler = Handler(Looper.getMainLooper())

        /** 앱을 열 때 등에서 위젯에 새로고침 브로드캐스트를 보낸다. */
        fun requestRefresh(context: Context) {
            val intent = Intent(context, MissionWidgetProvider::class.java).apply {
                action = ACTION_REFRESH
                data = REFRESH_URI
            }
            context.sendBroadcast(intent)
        }
    }
}
