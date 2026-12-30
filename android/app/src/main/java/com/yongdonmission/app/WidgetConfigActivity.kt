package com.yongdonmission.app

import android.appwidget.AppWidgetManager
import android.content.Intent
import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity

/**
 * 홈 화면에 위젯을 놓을 때 가족 코드(6자리)를 입력하는 설정 화면.
 * (앱을 한 번이라도 열었다면 이미 가족 코드가 저장돼 있어 그대로 확인만 누르면 된다.)
 */
class WidgetConfigActivity : AppCompatActivity() {

    private var appWidgetId = AppWidgetManager.INVALID_APPWIDGET_ID

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setResult(RESULT_CANCELED)

        appWidgetId = intent?.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID)
            ?: AppWidgetManager.INVALID_APPWIDGET_ID

        setContentView(R.layout.activity_widget_config)

        val input = findViewById<EditText>(R.id.familyCodeInput)
        val errorText = findViewById<TextView>(R.id.configError)
        val savedCode = WidgetPrefs.getFamilyCode(this)
        val activeName = WidgetPrefs.getActiveChildName(this)

        if (savedCode.isNotEmpty()) input.setText(savedCode)
        if (activeName.isNotEmpty()) {
            findViewById<TextView>(R.id.configHint).text = getString(R.string.widget_config_hint_saved, activeName)
        }

        findViewById<Button>(R.id.saveButton).setOnClickListener {
            val code = input.text.toString().trim().uppercase()
            if (!WidgetPrefs.isValidFamilyCode(code)) {
                errorText.text = getString(R.string.widget_config_error)
                errorText.visibility = TextView.VISIBLE
                return@setOnClickListener
            }
            WidgetPrefs.setFamilyCode(this, code)
            MissionWidgetProvider.requestRefresh(this)
            val result = Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, appWidgetId)
            setResult(RESULT_OK, result)
            finish()
        }

        findViewById<Button>(R.id.cancelButton).setOnClickListener { finish() }
    }
}
