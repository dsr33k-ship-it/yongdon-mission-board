package com.yongdonmission.app

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * 용돈 미션판 — 위젯 데이터 저장소
 *
 * Firestore 문서(/yd_family_boards/{가족 코드})를 REST API 로 직접 읽어
 * 홈 화면 위젯에 필요한 값(활성 아이 이름 · 잔액 · 오늘 확인 대기/완료 개수)을 뽑아 둔다.
 *
 * 웹앱(sync.js)이 저장하는 실제 문서 구조:
 *   fields.kv.mapValue.fields.<키>.mapValue.fields.v.stringValue   (값이 없으면 v.nullValue)
 *   fields.kv.mapValue.fields.<키>.mapValue.fields.t.integerValue
 *   fields.updatedAt.integerValue
 *
 *   · yd_children                    → [{"id":"c...","name":"도현"}, ...]
 *   · yd_<아이id>_total_won          → 잔액 숫자 문자열 (예: "1200")
 *   · yd_<아이id>_quests             → [{"id":"q1","title":"...","won":100,...}, ...]
 *   · yd_<아이id>_st_yyyy-MM-dd_<id> → "none" / "pending" / "approved"
 */

// ▼ Firestore 프로젝트 ID — 웹앱의 firebase-config.js 에 넣은 projectId 와 반드시 같아야 합니다!
const val FIREBASE_PROJECT_ID = "yongdon-mission"
const val FAMILY_COLLECTION = "yd_family_boards"

/** 웹앱 DEFAULT_QUESTS 기본 미션 id (app.js 와 동일한 순서) */
val DEFAULT_QUEST_IDS: List<String> = listOf("q1", "q2", "q3", "q4", "q5", "q6")
const val DEFAULT_QUEST_COUNT = 6

/** 기기 로컬 설정 (가족 코드 · 활성 아이). 웹앱의 WebView 브리지와 위젯 설정 화면이 함께 쓴다. */
object WidgetPrefs {
    private const val PREFS = "yongdon_widget_prefs"
    private const val KEY_FAMILY_CODE = "family_code"
    private const val KEY_ACTIVE_CHILD_ID = "active_child_id"
    private const val KEY_ACTIVE_CHILD_NAME = "active_child_name"

    private fun prefs(context: Context): SharedPreferences =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun isValidFamilyCode(code: String): Boolean = Regex("^[A-Z0-9]{6}$").matches(code)

    fun getFamilyCode(context: Context): String =
        prefs(context).getString(KEY_FAMILY_CODE, "").orEmpty().trim().uppercase()

    fun setFamilyCode(context: Context, code: String) {
        val normalized = code.trim().uppercase()
        if (isValidFamilyCode(normalized)) {
            prefs(context).edit().putString(KEY_FAMILY_CODE, normalized).apply()
        }
    }

    fun getActiveChildId(context: Context): String =
        prefs(context).getString(KEY_ACTIVE_CHILD_ID, "").orEmpty()

    fun getActiveChildName(context: Context): String =
        prefs(context).getString(KEY_ACTIVE_CHILD_NAME, "").orEmpty()

    fun setActiveChild(context: Context, id: String, name: String) {
        prefs(context).edit()
            .putString(KEY_ACTIVE_CHILD_ID, id)
            .putString(KEY_ACTIVE_CHILD_NAME, name)
            .apply()
    }
}

/**
 * 위젯에 보여 줄 값 한 묶음.
 * - childName     : 위젯에 표시할 아이 이름 (없으면 '용돈 미션판'만 표시)
 * - totalWon      : 돼지저금통 잔액 (yd_<아이id>_total_won)
 * - pendingCount  : 오늘 '확인 대기' 미션 수
 * - approvedCount : 오늘 '부모님 승인' 미션 수
 * - totalQuests   : 오늘 미션 전체 수 (기본 6개 + 추가한 미션)
 */
data class BoardSnapshot(
    val childName: String = "",
    val totalWon: Int = 0,
    val pendingCount: Int = 0,
    val approvedCount: Int = 0,
    val totalQuests: Int = DEFAULT_QUEST_COUNT,
    val updatedAt: Long = 0L,
    val fetchedAt: Long = 0L,
    val dayKey: String = "",
    val needsSetup: Boolean = false,
    val fromCache: Boolean = false,
    val error: String? = null
)

object BoardRepository {

    private const val CACHE_PREFS = "yongdon_widget_cache"
    private const val KEY_CACHE_KEY = "cacheKey"
    private const val KEY_CHILD_NAME = "childName"
    private const val KEY_TOTAL_WON = "totalWon"
    private const val KEY_PENDING = "pendingCount"
    private const val KEY_APPROVED = "approvedCount"
    private const val KEY_TOTAL_QUESTS = "totalQuests"
    private const val KEY_UPDATED_AT = "updatedAt"
    private const val KEY_FETCHED_AT = "fetchedAt"
    private const val KEY_DAY = "dayKey"

    fun docUrl(familyCode: String): String =
        "https://firestore.googleapis.com/v1/projects/$FIREBASE_PROJECT_ID/databases/(default)/documents/$FAMILY_COLLECTION/$familyCode"

    /** 네트워크에서 최신 값을 받아오고, 실패하면 마지막 성공 값을 돌려준다. (블로킹 — 백그라운드 스레드에서 호출) */
    fun load(context: Context): BoardSnapshot {
        val familyCode = WidgetPrefs.getFamilyCode(context)
        val activeChildId = WidgetPrefs.getActiveChildId(context)
        if (!WidgetPrefs.isValidFamilyCode(familyCode)) {
            return BoardSnapshot(
                needsSetup = true,
                childName = WidgetPrefs.getActiveChildName(context),
                dayKey = todayKey()
            )
        }
        return try {
            val body = httpGet(docUrl(familyCode))
            val snapshot = parseDocument(body, todayKey(), activeChildId)
            saveCache(context, snapshot, cacheKey(familyCode, activeChildId))
            snapshot
        } catch (e: Exception) {
            cached(context).copy(error = e.message ?: e.javaClass.simpleName)
        }
    }

    /** 마지막 성공 값(기기 캐시). 날짜가 바뀌었으면 오늘의 확인 대기/완료는 0으로 리셋한다. */
    fun cached(context: Context): BoardSnapshot {
        val familyCode = WidgetPrefs.getFamilyCode(context)
        val activeChildId = WidgetPrefs.getActiveChildId(context)
        val today = todayKey()
        val fallbackName = WidgetPrefs.getActiveChildName(context)

        if (!WidgetPrefs.isValidFamilyCode(familyCode)) {
            return BoardSnapshot(needsSetup = true, childName = fallbackName, dayKey = today, fromCache = true)
        }

        val prefs = context.applicationContext.getSharedPreferences(CACHE_PREFS, Context.MODE_PRIVATE)
        if (prefs.getString(KEY_CACHE_KEY, "") != cacheKey(familyCode, activeChildId)) {
            return BoardSnapshot(
                childName = fallbackName,
                totalQuests = DEFAULT_QUEST_COUNT,
                dayKey = today,
                fromCache = true
            )
        }
        val sameDay = prefs.getString(KEY_DAY, "") == today
        return BoardSnapshot(
            childName = prefs.getString(KEY_CHILD_NAME, fallbackName).orEmpty(),
            totalWon = prefs.getInt(KEY_TOTAL_WON, 0),
            pendingCount = if (sameDay) prefs.getInt(KEY_PENDING, 0) else 0,
            approvedCount = if (sameDay) prefs.getInt(KEY_APPROVED, 0) else 0,
            totalQuests = prefs.getInt(KEY_TOTAL_QUESTS, DEFAULT_QUEST_COUNT),
            updatedAt = prefs.getLong(KEY_UPDATED_AT, 0L),
            fetchedAt = prefs.getLong(KEY_FETCHED_AT, 0L),
            dayKey = today,
            fromCache = true
        )
    }

    /** Firestore REST 문서 JSON 문자열을 위젯용 값으로 바꾼다. */
    fun parseDocument(body: String, today: String, activeChildId: String): BoardSnapshot {
        val root = JSONObject(body)
        val fields = root.optJSONObject("fields") ?: JSONObject()
        val kvFields = fields.optJSONObject("kv")
            ?.optJSONObject("mapValue")
            ?.optJSONObject("fields")

        fun kvValue(key: String): String? {
            val entry = kvFields?.optJSONObject(key) ?: return null
            val entryFields = entry.optJSONObject("mapValue")?.optJSONObject("fields") ?: return null
            // 실제 저장 모양: { "v": { "stringValue": "pending" } } 또는 { "v": { "nullValue": null } }
            val v = entryFields.optJSONObject("v") ?: return null
            if (v.has("nullValue")) return null
            if (!v.has("stringValue")) return null
            return v.optString("stringValue", null)
        }

        // 아이 목록 → 지금 앱에서 보고 있는 아이(없으면 첫 번째 아이)
        val children = parseChildren(kvValue("yd_children"))
        val chosen = children.firstOrNull { it.first == activeChildId } ?: children.firstOrNull()
        val childId = chosen?.first ?: activeChildId
        val childName = chosen?.second ?: ""

        val questIds = parseQuestIds(kvValue("yd_${childId}_quests"))
        val questList = if (questIds.isNotEmpty()) questIds else DEFAULT_QUEST_IDS
        val totalQuests = if (questIds.isNotEmpty()) questIds.size else DEFAULT_QUEST_COUNT

        val totalWon = kvValue("yd_${childId}_total_won")?.trim()?.toIntOrNull()?.coerceAtLeast(0) ?: 0

        var pending = 0
        var approved = 0
        for (id in questList) {
            when (kvValue("yd_${childId}_st_${today}_$id")) {
                "pending" -> pending += 1
                "approved" -> approved += 1
            }
        }

        val updatedAt = fields.optJSONObject("updatedAt")?.optString("integerValue")?.toLongOrNull() ?: 0L

        return BoardSnapshot(
            childName = childName,
            totalWon = totalWon,
            pendingCount = pending,
            approvedCount = approved,
            totalQuests = totalQuests,
            updatedAt = updatedAt,
            fetchedAt = System.currentTimeMillis(),
            dayKey = today,
            needsSetup = false,
            fromCache = false,
            error = null
        )
    }

    private fun cacheKey(familyCode: String, childId: String): String = "$familyCode|$childId"

    private fun parseChildren(raw: String?): List<Pair<String, String>> {
        if (raw.isNullOrBlank()) return emptyList()
        return try {
            val arr = JSONArray(raw)
            val out = ArrayList<Pair<String, String>>()
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                val id = o.optString("id", "")
                if (id.isNotBlank()) out.add(id to o.optString("name", ""))
            }
            out
        } catch (e: Exception) {
            emptyList()
        }
    }

    private fun parseQuestIds(raw: String?): List<String> {
        if (raw.isNullOrBlank()) return emptyList()
        return try {
            val arr = JSONArray(raw)
            val ids = ArrayList<String>()
            for (i in 0 until arr.length()) {
                val id = arr.optJSONObject(i)?.optString("id", "") ?: ""
                if (id.isNotBlank()) ids.add(id)
            }
            ids
        } catch (e: Exception) {
            emptyList()
        }
    }

    private fun saveCache(context: Context, s: BoardSnapshot, cacheKey: String) {
        val prefs = context.applicationContext.getSharedPreferences(CACHE_PREFS, Context.MODE_PRIVATE)
        prefs.edit()
            .putString(KEY_CACHE_KEY, cacheKey)
            .putString(KEY_CHILD_NAME, s.childName)
            .putInt(KEY_TOTAL_WON, s.totalWon)
            .putInt(KEY_PENDING, s.pendingCount)
            .putInt(KEY_APPROVED, s.approvedCount)
            .putInt(KEY_TOTAL_QUESTS, s.totalQuests)
            .putLong(KEY_UPDATED_AT, s.updatedAt)
            .putLong(KEY_FETCHED_AT, s.fetchedAt)
            .putString(KEY_DAY, s.dayKey)
            .apply()
    }

    private fun httpGet(url: String): String {
        val conn = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 8000
            readTimeout = 8000
            useCaches = false
            setRequestProperty("Accept", "application/json")
        }
        try {
            val code = conn.responseCode
            if (code !in 200..299) {
                val errBody = conn.errorStream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
                if (code == 404) throw IllegalStateException("가족 코드를 찾지 못했어요")
                throw IllegalStateException("Firestore HTTP $code ${errBody.take(160)}")
            }
            return conn.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
        } finally {
            conn.disconnect()
        }
    }

    /** 기기 시간대 기준 오늘 날짜 키 (웹앱의 getTodayKey 와 같은 형식: yyyy-MM-dd) */
    fun todayKey(): String = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())

    /** 예: 1200 → "1,200원" */
    fun formatWon(won: Int): String = String.format(Locale.KOREA, "%,d원", won)

    /** 위젯 제목: 예 "🐷 도현 미션판" / 아이 정보가 없으면 "🐷 용돈 미션판" */
    fun titleLine(s: BoardSnapshot): String =
        if (s.childName.isNotBlank()) "🐷 ${s.childName} 미션판" else "🐷 용돈 미션판"

    /** 예: "확인 대기 1개 · 완료 2/6" */
    fun statusLine(s: BoardSnapshot): String =
        if (s.needsSetup) "가족 코드를 설정해 주세요"
        else "확인 대기 ${s.pendingCount}개 · 완료 ${s.approvedCount}/${s.totalQuests}"

    /** 위젯 아래 작은 줄: "오전 9:05 업데이트" / "오프라인 · 마지막 오전 9:05" 등 */
    fun updatedLine(s: BoardSnapshot): String {
        if (s.needsSetup) return "앱을 열거나 위젯 설정에서 가족 코드 입력"
        val timeText = if (s.fetchedAt > 0L) {
            SimpleDateFormat("a h:mm", Locale.KOREA).format(Date(s.fetchedAt))
        } else ""
        return when {
            s.error != null && s.fetchedAt > 0L -> "오프라인 · 마지막 $timeText"
            s.error != null -> "불러오지 못했어요 · 새로고침을 눌러 주세요"
            s.fetchedAt > 0L -> "$timeText 업데이트"
            else -> "새로고침을 눌러 주세요"
        }
    }
}
