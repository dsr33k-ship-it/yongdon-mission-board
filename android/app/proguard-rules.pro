# WebView 의 JavaScript 브리지(YongdonAndroid)는 이름이 그대로 보존되어야 합니다.
-keepclassmembers class com.yongdonmission.app.MainActivity$WebBridge {
    @android.webkit.JavascriptInterface <methods>;
}
-keepattributes JavascriptInterface
