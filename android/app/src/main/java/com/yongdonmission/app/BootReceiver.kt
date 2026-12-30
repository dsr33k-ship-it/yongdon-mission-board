package com.yongdonmission.app

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** 휴대폰을 다시 켜면 홈 화면 위젯을 최신 값으로 새로고침 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED) {
            MissionWidgetProvider.requestRefresh(context)
        }
    }
}
