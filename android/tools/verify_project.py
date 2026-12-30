#!/usr/bin/env python3
"""용돈 미션판 안드로이드 프로젝트 자체 점검 스크립트 (java/gradle 없이 실행 가능)

확인 항목:
  1. 필수 파일 구조
  2. 모든 XML 문법 + 리소스 참조(@string/@color/...)가 실제로 정의돼 있는지
  3. AndroidManifest 의 클래스/리소스 연결 (MainActivity · 위젯 · 위젯 설정 · BootReceiver)
  4. Kotlin 코드의 R.* 참조 · 괄호 짝 · 핵심 키/브리지/Firestore 파싱 키
  5. 위젯 레이아웃 id · RemoteViews 지원 뷰 · 위젯 정보 xml (4x2 · 30분 · configure)
  6. 이미지 리소스 크기/존재
  7. Gradle 설정 (패키지명 · 버전 1.0.0 · versionCode 1 · 서명 프로퍼티 · SDK)
  8. GitHub Actions 릴리스 AAB 워크플로 YAML
  9. 가상 Firestore 문서를 같은 파싱 규칙으로 읽어 본 결과

사용법: python3 tools/verify_project.py
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app", "src", "main")
RES = os.path.join(APP, "res")
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
PACKAGE = "com.yongdonmission.app"

errors = []
checks = 0


def ok(cond, msg):
    global checks
    checks += 1
    if not cond:
        errors.append(msg)
    return cond


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


# ───────────────────────────── 1. 필수 파일 ─────────────────────────────
REQUIRED_FILES = [
    "settings.gradle", "build.gradle", "gradle.properties", ".gitignore",
    "app/build.gradle", "app/proguard-rules.pro",
    "app/src/main/AndroidManifest.xml",
    ".github/workflows/build-release-aab.yml",
    "app/src/main/java/com/yongdonmission/app/MainActivity.kt",
    "app/src/main/java/com/yongdonmission/app/BoardRepository.kt",
    "app/src/main/java/com/yongdonmission/app/MissionWidgetProvider.kt",
    "app/src/main/java/com/yongdonmission/app/WidgetConfigActivity.kt",
    "app/src/main/java/com/yongdonmission/app/BootReceiver.kt",
    "app/src/main/res/layout/activity_main.xml",
    "app/src/main/res/layout/widget_mission.xml",
    "app/src/main/res/layout/activity_widget_config.xml",
    "app/src/main/res/xml/mission_widget_info.xml",
    "app/src/main/res/values/strings.xml",
    "app/src/main/res/values/colors.xml",
    "app/src/main/res/values/themes.xml",
    "app/src/main/res/values-v27/themes.xml",
    "app/src/main/res/drawable/widget_bg.xml",
    "app/src/main/res/drawable/widget_header_bg.xml",
    "app/src/main/res/drawable/widget_refresh_bg.xml",
    "app/src/main/res/drawable/bg_window.xml",
    "app/src/main/res/drawable/btn_retry_bg.xml",
    "app/src/main/res/drawable/config_input_bg.xml",
    "app/src/main/res/drawable/btn_config_primary.xml",
    "app/src/main/res/drawable-v31/widget_bg.xml",
    "app/src/main/res/drawable-v31/widget_header_bg.xml",
    "app/src/main/res/drawable-nodpi/ic_splash_pig.png",
    "app/src/main/res/drawable-nodpi/widget_preview.png",
    "app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml",
    "app/src/main/res/mipmap-anydpi-v26/ic_launcher_round.xml",
]
for rel in REQUIRED_FILES:
    ok(os.path.exists(os.path.join(ROOT, rel)), f"필수 파일 없음: {rel}")

# ───────────────────────────── 2. XML 문법 + 리소스 수집 ─────────────────────────────
defined = {"string": set(), "color": set(), "style": set(), "dimen": set(),
           "bool": set(), "integer": set(), "array": set(), "id": set()}
xml_files = []

for base, _, files in os.walk(RES):
    for f in files:
        if f.endswith(".png") or f.endswith(".jpg") or f.endswith(".webp"):
            res_type = os.path.basename(base).split("-")[0]
            if res_type in ("drawable", "mipmap"):
                defined.setdefault(res_type, set()).add(f.rsplit(".", 1)[0])
        if f.endswith(".xml"):
            p = os.path.join(base, f)
            xml_files.append(p)
            try:
                tree = ET.parse(p)
            except ET.ParseError as e:
                ok(False, f"XML 문법 오류 {os.path.relpath(p, ROOT)}: {e}")
                continue
            folder = os.path.basename(base)
            res_type = folder.split("-")[0]
            name = f[:-4]
            if res_type == "values":
                for child in tree.getroot():
                    t = child.tag
                    n = child.attrib.get("name")
                    if not n:
                        continue
                    if t == "item":
                        t = child.attrib.get("type", "item")
                    if t in ("string", "color", "dimen", "bool", "integer", "array", "style"):
                        defined.setdefault(t, set()).add(n)
                    elif t == "string-array":
                        defined["array"].add(n)
            elif res_type in ("drawable", "mipmap", "layout", "xml", "anim", "raw", "color", "menu", "font"):
                defined.setdefault(res_type, set()).add(name)
            for el in tree.iter():
                for k, v in el.attrib.items():
                    if v.startswith("@+id/"):
                        defined.setdefault("id", set()).add(v[5:])

manifest_path = os.path.join(APP, "AndroidManifest.xml")
try:
    manifest = ET.parse(manifest_path).getroot()
except ET.ParseError as e:
    manifest = None
    ok(False, f"AndroidManifest.xml 문법 오류: {e}")

REF_RE = re.compile(r"@(\+?)([a-z]+)/([A-Za-z0-9_.]+)")
for p in xml_files + [manifest_path]:
    try:
        tree = ET.parse(p)
    except ET.ParseError:
        continue
    for el in tree.iter():
        for v in list(el.attrib.values()) + [(el.text or "").strip()]:
            if not isinstance(v, str):
                continue
            for plus, rtype, rname in REF_RE.findall(v):
                if plus == "+" or rtype in ("android", "id"):
                    continue
                ok(rname in defined.get(rtype, set()),
                   f"정의 안 된 리소스 참조 @{rtype}/{rname} ← {os.path.relpath(p, ROOT)}")

# ───────────────────────────── 3. Manifest 연결 ─────────────────────────────
app_gradle = read(os.path.join(ROOT, "app", "build.gradle"))
ns_match = re.search(r"namespace\s+['\"]([^'\"]+)['\"]", app_gradle)
namespace = ns_match.group(1) if ns_match else ""
ok(namespace == PACKAGE, f"namespace 가 {PACKAGE} 아님: {namespace}")
ok(re.search(r"applicationId\s+['\"]com\.yongdonmission\.app['\"]", app_gradle) is not None, "applicationId 불일치")

if manifest is not None:
    app = manifest.find("application")
    ok(app is not None, "manifest 에 <application> 없음")
    for cls_name in ("MainActivity", "MissionWidgetProvider", "WidgetConfigActivity", "BootReceiver", "BoardRepository"):
        path = os.path.join(APP, "java", *namespace.split("."), cls_name + ".kt")
        ok(os.path.exists(path), f"클래스 파일 없음: {cls_name}.kt")
        if os.path.exists(path):
            ok(re.search(rf"\b(class|object)\s+{cls_name}\b", read(path)) is not None,
               f"{cls_name}.kt 에 class/object {cls_name} 선언 없음")

    activities = {a.attrib.get(ANDROID_NS + "name"): a for a in app.findall("activity")}
    main_act = activities.get(".MainActivity")
    ok(main_act is not None, "MainActivity activity 없음")
    if main_act is not None:
        ok(main_act.attrib.get(ANDROID_NS + "exported") == "true", "MainActivity exported=true 아님")
        ok(main_act.attrib.get(ANDROID_NS + "theme") == "@style/Theme.Mission.Splash", "MainActivity 테마가 Theme.Mission.Splash 아님")
        actions = [a.attrib.get(ANDROID_NS + "name") for a in main_act.iter("action")]
        ok("android.intent.action.MAIN" in actions and "android.intent.category.LAUNCHER"
           in [c.attrib.get(ANDROID_NS + "name") for c in main_act.iter("category")], "MAIN/LAUNCHER 필터 없음")

    cfg_act = activities.get(".WidgetConfigActivity")
    ok(cfg_act is not None and cfg_act.attrib.get(ANDROID_NS + "exported") == "true", "WidgetConfigActivity exported=true 아님")
    if cfg_act is not None:
        ok("android.appwidget.action.APPWIDGET_CONFIGURE" in [a.attrib.get(ANDROID_NS + "name") for a in cfg_act.iter("action")],
           "WidgetConfigActivity APPWIDGET_CONFIGURE 필터 없음")

    receivers = {r.attrib.get(ANDROID_NS + "name"): r for r in app.findall("receiver")}
    w = receivers.get(".MissionWidgetProvider")
    ok(w is not None, "MissionWidgetProvider receiver 없음")
    if w is not None:
        ok(w.attrib.get(ANDROID_NS + "exported") == "true", "위젯 receiver exported=true 여야 함")
        actions = [a.attrib.get(ANDROID_NS + "name") for a in w.iter("action")]
        ok("android.appwidget.action.APPWIDGET_UPDATE" in actions, "위젯 APPWIDGET_UPDATE intent-filter 없음")
        meta = w.find("meta-data")
        ok(meta is not None and meta.attrib.get(ANDROID_NS + "name") == "android.appwidget.provider"
           and meta.attrib.get(ANDROID_NS + "resource") == "@xml/mission_widget_info", "위젯 meta-data 불일치")
    b = receivers.get(".BootReceiver")
    ok(b is not None and b.attrib.get(ANDROID_NS + "exported") == "true", "BootReceiver exported=true 아님")
    perms = [p.attrib.get(ANDROID_NS + "name") for p in manifest.findall("uses-permission")]
    for need in ("android.permission.INTERNET", "android.permission.ACCESS_NETWORK_STATE",
                 "android.permission.RECEIVE_BOOT_COMPLETED"):
        ok(need in perms, f"권한 없음: {need}")

# ───────────────────────────── 4. Kotlin 코드 점검 ─────────────────────────────
KT_DIR = os.path.join(APP, "java", *namespace.split("."))
kt_files = sorted(os.path.join(KT_DIR, f) for f in os.listdir(KT_DIR) if f.endswith(".kt"))
kt_all = "\n".join(read(p) for p in kt_files)

R_RE = re.compile(r"\bR\.(id|layout|string|color|drawable|mipmap|xml|dimen)\.([A-Za-z0-9_]+)")
for p in kt_files:
    for rtype, rname in R_RE.findall(read(p)):
        ok(rname in defined.get(rtype, set()),
           f"Kotlin R.{rtype}.{rname} 정의 없음 ({os.path.basename(p)})")

must_have_in_kotlin = {
    "Firestore 컬렉션": "yd_family_boards",
    "Firestore 프로젝트 ID 상수": 'FIREBASE_PROJECT_ID = "',
    "kv 구조": '"kv"',
    "mapValue": "mapValue",
    "stringValue": "stringValue",
    "nullValue 처리": "nullValue",
    "updatedAt": "updatedAt",
    "아이 목록 키": "yd_children",
    "아이별 잔액 키": "_total_won",
    "아이별 미션 키": "_quests",
    "아이별 상태 키": "_st_",
    "기본 미션 id 6개": '"q1", "q2", "q3", "q4", "q5", "q6"',
    "확인 대기 문구": "확인 대기",
    "완료 문구": "완료",
    "새로고침 브로드캐스트": "com.yongdonmission.app.action.WIDGET_REFRESH",
    "위젯 갱신 주기(xml)": "updatePeriodMillis",
    "SplashScreen": "installSplashScreen",
    "MIXED_CONTENT": "MIXED_CONTENT_ALWAYS_ALLOW",
    "domStorage": "domStorageEnabled = true",
    "databaseEnabled": "databaseEnabled = true",
    "allowFileAccess": "allowFileAccess = true",
    "javaScriptEnabled": "javaScriptEnabled = true",
    "JS 브리지 이름": '"YongdonAndroid"',
    "JS 브리지 메서드 setFamilyCode": "fun setFamilyCode",
    "JS 브리지 메서드 setActiveChild": "fun setActiveChild",
    "웹앱 주소 BuildConfig": "BuildConfig.APP_URL",
    "가족 코드 검증": "^[A-Z0-9]{6}$",
}
for label, needle in must_have_in_kotlin.items():
    target = kt_all if "xml" not in label else kt_all + read(os.path.join(RES, "xml", "mission_widget_info.xml"))
    ok(needle in target, f"필수 구현 누락 [{label}]: {needle}")


def kotlin_balance(text):
    """문자열·주석을 뺀 코드에서 (), {}, [] 짝이 맞는지 확인"""
    out = []
    i, n = 0, len(text)
    mode = None
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if mode == "line":
            if ch == "\n":
                mode = None
            i += 1
            continue
        if mode == "block":
            if ch == "*" and nxt == "/":
                mode = None
                i += 2
                continue
            i += 1
            continue
        if mode == "raw":
            if text[i:i + 3] == '"""':
                mode = None
                i += 3
                continue
            i += 1
            continue
        if mode in ('"', "'"):
            if ch == "\\":
                i += 2
                continue
            if ch == mode:
                mode = None
            i += 1
            continue
        if ch == "/" and nxt == "/":
            mode = "line"
            i += 2
            continue
        if ch == "/" and nxt == "*":
            mode = "block"
            i += 2
            continue
        if text[i:i + 3] == '"""':
            mode = "raw"
            i += 3
            continue
        if ch in ('"', "'"):
            mode = ch
            i += 1
            continue
        if ch in "(){}[]":
            out.append(ch)
        i += 1
    stack = []
    pairs = {")": "(", "}": "{", "]": "["}
    for c in out:
        if c in "({[":
            stack.append(c)
        else:
            if not stack or stack[-1] != pairs[c]:
                return False
            stack.pop()
    return not stack


for p in kt_files:
    ok(kotlin_balance(read(p)), f"Kotlin 괄호/중괄호 짝이 맞지 않음: {os.path.basename(p)}")
for cls in ("MainActivity", "BoardRepository", "MissionWidgetProvider", "WidgetConfigActivity", "BootReceiver"):
    src = read(os.path.join(KT_DIR, cls + ".kt"))
    ok(f"package {PACKAGE}" in src, f"{cls}.kt 패키지 선언 불일치")

br_src = read(os.path.join(KT_DIR, "BoardRepository.kt"))
ok('optJSONObject("v")' in br_src and 'optString("stringValue"' in br_src,
   "BoardRepository 가 kv 항목의 v.stringValue 구조를 읽지 않음")
ok('"yd_${childId}_total_won"' in br_src and '"yd_${childId}_st_${today}_$id"' in br_src,
   "BoardRepository 아이별 키 조합이 app.js 스키마와 다름")

# 위젯 레이아웃 id
widget_layout_ids = set()
wl = ET.parse(os.path.join(RES, "layout", "widget_mission.xml")).getroot()
for el in wl.iter():
    for k, v in el.attrib.items():
        if v.startswith("@+id/"):
            widget_layout_ids.add(v[5:])
for need in ("widget_root", "widget_header", "widget_title", "widget_refresh",
             "widget_body", "widget_balance", "widget_status", "widget_updated"):
    ok(need in widget_layout_ids, f"widget_mission.xml 에 id 없음: {need}")

ALLOWED_WIDGET_VIEWS = {"LinearLayout", "FrameLayout", "RelativeLayout", "GridLayout", "TextView",
                        "ImageView", "ImageButton", "Button", "ProgressBar", "ViewStub", "Space"}
for el in wl.iter():
    tag = el.tag.split("}")[-1]
    ok(tag in ALLOWED_WIDGET_VIEWS, f"RemoteViews 에서 지원 안 될 수 있는 뷰: {tag}")

# 위젯 정보 xml
wi = ET.parse(os.path.join(RES, "xml", "mission_widget_info.xml")).getroot()
ok(wi.attrib.get(ANDROID_NS + "updatePeriodMillis") == "1800000", "updatePeriodMillis != 1800000")
ok("horizontal" in (wi.attrib.get(ANDROID_NS + "resizeMode") or ""), "resizeMode horizontal 아님")
ok("vertical" in (wi.attrib.get(ANDROID_NS + "resizeMode") or ""), "resizeMode vertical 아님")
ok(wi.attrib.get(ANDROID_NS + "initialLayout") == "@layout/widget_mission", "initialLayout 불일치")
ok(wi.attrib.get(ANDROID_NS + "targetCellWidth") == "4" and wi.attrib.get(ANDROID_NS + "targetCellHeight") == "2",
   "targetCellWidth/Height 4x2 아님")
ok(wi.attrib.get(ANDROID_NS + "previewImage") == "@drawable/widget_preview", "previewImage 불일치")
ok(wi.attrib.get(ANDROID_NS + "configure") == "com.yongdonmission.app.WidgetConfigActivity",
   "위젯 configure 가 WidgetConfigActivity 아님")

# 색/테마
colors_root = ET.parse(os.path.join(RES, "values", "colors.xml")).getroot()
colors = {c.attrib["name"]: c.text.strip().upper() for c in colors_root.findall("color")}
ok(colors.get("brand_yellow") == "#FFD43B", "brand_yellow 가 #FFD43B 아님")
themes = read(os.path.join(RES, "values", "themes.xml"))
ok("windowSplashScreenBackground\">@color/brand_yellow" in themes, "windowSplashScreenBackground 설정 없음")
ok("windowSplashScreenAnimatedIcon\">@drawable/ic_splash_pig" in themes, "windowSplashScreenAnimatedIcon 설정 없음")
ok("postSplashScreenTheme\">@style/Theme.Mission" in themes, "postSplashScreenTheme 설정 없음")
ok('name="Theme.Mission.Config"' in themes, "Theme.Mission.Config 스타일 없음")
ok("android:windowBackground\">@drawable/bg_window" in themes, "windowBackground 노란 배경 설정 없음")
bg_window = read(os.path.join(RES, "drawable", "bg_window.xml"))
ok("@color/brand_yellow" in bg_window, "bg_window 색이 brand_yellow 아님")

# ───────────────────────────── 5. 이미지 ─────────────────────────────
try:
    from PIL import Image
    src_icon = os.path.join(ROOT, "..", "webapp", "icon-512.png")
    splash = Image.open(os.path.join(RES, "drawable-nodpi", "ic_splash_pig.png"))
    ok(splash.size == (432, 432), f"ic_splash_pig 크기 이상: {splash.size}")
    prev = Image.open(os.path.join(RES, "drawable-nodpi", "widget_preview.png"))
    ok(prev.size == (640, 260), f"widget_preview 크기 이상: {prev.size}")
    for dpi, scale in {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}.items():
        fg = Image.open(os.path.join(RES, f"drawable-{dpi}", "ic_launcher_foreground.png"))
        exp = int(round(108 * scale))
        ok(fg.size == (exp, exp), f"ic_launcher_foreground({dpi}) 크기 {fg.size} != {exp}")
        ic = Image.open(os.path.join(RES, f"mipmap-{dpi}", "ic_launcher.png"))
        ok(ic.size == (int(round(48 * scale)),) * 2, f"ic_launcher({dpi}) 크기 이상: {ic.size}")
        rc = Image.open(os.path.join(RES, f"mipmap-{dpi}", "ic_launcher_round.png"))
        ok(rc.mode == "RGBA" and rc.getpixel((0, 0))[3] == 0, f"ic_launcher_round({dpi}) 모서리가 둥글지 않음")
    if os.path.exists(src_icon):
        ok(Image.open(src_icon).size == (512, 512), "원본 아이콘 확인 실패")
except Exception as e:  # noqa: BLE001
    ok(False, f"이미지 점검 중 오류: {e}")

# ───────────────────────────── 6. Gradle 설정 ─────────────────────────────
def brace_balance(text):
    depth = 0
    for line in text.splitlines():
        line = line.split("//", 1)[0]
        depth += line.count("{") - line.count("}")
        if depth < 0:
            return False
    return depth == 0


for g in ("settings.gradle", "build.gradle", "app/build.gradle"):
    txt = read(os.path.join(ROOT, g))
    ok(brace_balance(txt), f"{g} 중괄호 짝이 맞지 않음")
ok("include ':app'" in read(os.path.join(ROOT, "settings.gradle")), "settings.gradle 에 include ':app' 없음")
ok("com.android.application' version '8.5.2'" in read(os.path.join(ROOT, "build.gradle")), "AGP 8.5.2 선언 없음")
ok("org.jetbrains.kotlin.android' version '1.9.24'" in read(os.path.join(ROOT, "build.gradle")), "Kotlin 1.9.24 선언 없음")
ok(re.search(r"compileSdk\s+34\b", app_gradle) is not None, "compileSdk 34 아님")
ok(re.search(r"targetSdk\s+34\b", app_gradle) is not None, "targetSdk 34 아님")
ok(re.search(r"minSdk\s+24\b", app_gradle) is not None, "minSdk 24 아님")
ok(re.search(r"versionCode\s+1\b", app_gradle) is not None, "versionCode 1 아님")
ok(re.search(r'versionName\s+"1\.0\.0"', app_gradle) is not None, "versionName 1.0.0 아님")
ok('buildConfigField "String", "APP_URL"' in app_gradle, "APP_URL buildConfigField 없음")
ok('buildFeatures' in app_gradle and 'buildConfig true' in app_gradle, "buildConfig true 없음")
for prop in ("RELEASE_KEYSTORE_FILE", "RELEASE_KEYSTORE_PASSWORD", "RELEASE_KEY_ALIAS", "RELEASE_KEY_PASSWORD"):
    ok(prop in app_gradle, f"릴리스 서명 프로퍼티 없음: {prop}")
for dep in ("androidx.core:core-ktx:1.13.1", "androidx.appcompat:appcompat:1.7.0", "androidx.core:core-splashscreen:1.0.1"):
    ok(dep in app_gradle, f"의존성 없음: {dep}")
gp = read(os.path.join(ROOT, "gradle.properties"))
ok("android.useAndroidX=true" in gp, "android.useAndroidX=true 없음")
ok("YONGGON_WEB_URL=" in gp, "gradle.properties 에 YONGGON_WEB_URL 없음")

# ───────────────────────────── 7. GitHub Actions 워크플로 ─────────────────────────────
try:
    import yaml
    wf_text = read(os.path.join(ROOT, ".github", "workflows", "build-release-aab.yml"))
    wf = yaml.safe_load(wf_text)
    on_block = wf.get("on", wf.get(True))
    ok(on_block is not None and "workflow_dispatch" in on_block, "워크플로 workflow_dispatch 트리거 없음")
    jobs = wf.get("jobs", {})
    ok(len(jobs) >= 1, "워크플로 jobs 없음")
    job = list(jobs.values())[0]
    steps = job.get("steps", [])
    uses = [str(s.get("uses", "")) for s in steps]
    ok(any(u.startswith("actions/checkout@v4") for u in uses), "actions/checkout@v4 없음")
    ok(any(u.startswith("actions/setup-java@v4") for u in uses), "actions/setup-java@v4 없음")
    java_step = next((s for s in steps if str(s.get("uses", "")).startswith("actions/setup-java@v4")), {})
    ok(str(java_step.get("with", {}).get("java-version")) == "17", "JDK 17 아님")
    ok(str(java_step.get("with", {}).get("distribution")) == "temurin", "temurin 배포판 아님")
    ok(any(u.startswith("android-actions/setup-android@v3") for u in uses), "android-actions/setup-android@v3 없음")
    ok(any(u.startswith("gradle/actions/setup-gradle@v4") for u in uses), "gradle/actions/setup-gradle@v4 없음")
    g_step = next((s for s in steps if str(s.get("uses", "")).startswith("gradle/actions/setup-gradle@v4")), {})
    ok(str(g_step.get("with", {}).get("gradle-version")) == "8.7", "Gradle 8.7 아님")
    all_run = "\n".join(str(s.get("run", "")) for s in steps)
    all_env = "\n".join(str(s.get("env", "")) + str(s.get("run", "")) for s in steps)
    ok("gradle bundleRelease" in all_run, "gradle bundleRelease 단계 없음")
    for secret in ("KEYSTORE_BASE64", "KEYSTORE_PASSWORD", "KEY_ALIAS", "KEY_PASSWORD"):
        ok(f"secrets.{secret}" in all_env, f"워크플로에서 secrets.{secret} 사용 없음")
    ok("-PRELEASE_KEYSTORE_FILE" in all_run and "-PRELEASE_KEY_ALIAS" in all_run, "서명 gradle 프로퍼티 전달 없음")
    up = next((s for s in steps if str(s.get("uses", "")).startswith("actions/upload-artifact@v4")), {})
    ok(up.get("with", {}).get("path") == "app/build/outputs/bundle/release/app-release.aab", "AAB artifact 경로 불일치")
    ok(str(up.get("with", {}).get("if-no-files-found")) == "error", "if-no-files-found: error 아님")
    ok("rm -f release.keystore" in all_run, "키스토어 정리 단계 없음")
except Exception as e:  # noqa: BLE001
    ok(False, f"워크플로 YAML 점검 오류: {e}")

# ───────────────────────────── 8. Firestore 문서 파싱 로직 검증 ─────────────────────────────
DEFAULT_IDS = ["q1", "q2", "q3", "q4", "q5", "q6"]


def kv_entry(value):
    return {"mapValue": {"fields": {"v": {"stringValue": value} if value is not None else {"nullValue": None},
                                    "t": {"integerValue": "1767000000000"}}}}


def make_doc(kv: dict, updated_at=1767000000000):
    fields = {"kv": {"mapValue": {"fields": {k: kv_entry(v) for k, v in kv.items()}}},
              "updatedAt": {"integerValue": str(updated_at)}}
    return {"name": "projects/test/databases/(default)/documents/yd_family_boards/TEST01", "fields": fields}


def parse_like_kotlin(doc: dict, today: str, active_child_id: str) -> dict:
    """BoardRepository.parseDocument 와 같은 규칙(JavaScript/Android 공통)을 파이썬으로 재현"""
    fields = doc.get("fields", {})
    kv_fields = fields.get("kv", {}).get("mapValue", {}).get("fields", {})

    def kv_value(key):
        entry = kv_fields.get(key)
        if not entry:
            return None
        ef = entry.get("mapValue", {}).get("fields", {})
        v = ef.get("v", {})
        if "nullValue" in v or "stringValue" not in v:
            return None
        return v["stringValue"]

    children = []
    raw_children = kv_value("yd_children")
    if raw_children:
        for c in json.loads(raw_children):
            if c.get("id"):
                children.append((c["id"], c.get("name", "")))
    chosen = next((c for c in children if c[0] == active_child_id), children[0] if children else None)
    child_id = chosen[0] if chosen else active_child_id
    child_name = chosen[1] if chosen else ""

    quest_ids = []
    raw_quests = kv_value(f"yd_{child_id}_quests")
    if raw_quests:
        quest_ids = [q.get("id") for q in json.loads(raw_quests) if q.get("id")]
    quest_list = quest_ids if quest_ids else DEFAULT_IDS
    total_quests = len(quest_ids) if quest_ids else len(DEFAULT_IDS)

    try:
        total_won = max(0, int((kv_value(f"yd_{child_id}_total_won") or "").strip() or "0"))
    except ValueError:
        total_won = 0

    pending = approved = 0
    for qid in quest_list:
        st = kv_value(f"yd_{child_id}_st_{today}_{qid}")
        if st == "pending":
            pending += 1
        elif st == "approved":
            approved += 1

    updated = int(fields.get("updatedAt", {}).get("integerValue", "0"))
    return {"childName": child_name, "totalWon": total_won, "pendingCount": pending,
            "approvedCount": approved, "totalQuests": total_quests, "updatedAt": updated}


today = "2026-12-30"
children_json = json.dumps([{"id": "c1", "name": "도현"}, {"id": "c2", "name": "지민"}], ensure_ascii=False)
quests_c1 = json.dumps([{"id": "q1", "group": "morning", "title": "양치", "won": 100, "timerOn": False},
                        {"id": "q2", "group": "morning", "title": "밥", "won": 100, "timerOn": False},
                        {"id": "q3", "group": "study", "title": "책", "won": 100, "timerOn": True},
                        {"id": "q7", "group": "etc", "title": "물 마시기", "won": 200, "timerOn": False}], ensure_ascii=False)
sample_kv = {
    "yd_children": children_json,
    "yd_c1_quests": quests_c1,
    "yd_c1_total_won": "1200",
    "yd_c2_total_won": "50",
    "yd_c1_st_2026-12-30_q1": "approved",
    "yd_c1_st_2026-12-30_q3": "pending",
    "yd_c1_st_2026-12-30_q7": "pending",
    "yd_c1_st_2026-12-29_q2": "approved",   # 어제 기록은 오늘 집계에서 빠져야 함
}
doc = make_doc(sample_kv)

# 활성 아이 = 도현(c1)
r1 = parse_like_kotlin(doc, today, "c1")
ok(r1["childName"] == "도현", f"파싱: 활성 아이 이름 {r1['childName']}")
ok(r1["totalWon"] == 1200, f"파싱: 잔액 {r1['totalWon']}")
ok(r1["pendingCount"] == 2, f"파싱: 확인 대기 {r1['pendingCount']} (기대 2)")
ok(r1["approvedCount"] == 1, f"파싱: 완료 {r1['approvedCount']} (기대 1)")
ok(r1["totalQuests"] == 4, f"파싱: 전체 미션 {r1['totalQuests']} (기대 4)")
ok(r1["updatedAt"] == 1767000000000, "파싱: updatedAt")

# 활성 아이 = 지민(c2) — 독립 데이터
r2 = parse_like_kotlin(doc, today, "c2")
ok(r2["childName"] == "지민" and r2["totalWon"] == 50, f"파싱: 둘째 아이 독립 데이터 {r2}")
ok(r2["pendingCount"] == 0 and r2["approvedCount"] == 0 and r2["totalQuests"] == 6,
   "파싱: 미션 목록 없는 아이는 기본 6개/0건으로 표시")

# 활성 아이 id 가 없으면 첫 번째 아이
r3 = parse_like_kotlin(doc, today, "")
ok(r3["childName"] == "도현" and r3["totalWon"] == 1200, "파싱: 활성 아이 없으면 첫 번째 아이 사용")

# 빈/누락 값 안전성
r4 = parse_like_kotlin(make_doc({}), today, "c1")
ok(r4["totalWon"] == 0 and r4["pendingCount"] == 0 and r4["totalQuests"] == 6, "파싱: 빈 문서 안전 처리")

# 웹앱이 저장하는 스키마 키와 Kotlin 상수가 같은지 (정적 교차 확인)
webapp_app = read(os.path.join(ROOT, "..", "webapp", "app.js"))
ok('"yd_children"' in webapp_app and 'ck(id, "total_won")' in webapp_app and
   'ck(childId, "st_" + dateKey + "_" + questId)' in webapp_app and 'ck(childId, "quests")' in webapp_app,
   "웹앱 스키마 키(yd_children / _total_won / _st_ / _quests) 불일치")
ok(all(f'id: "{qid}"' in webapp_app for qid in DEFAULT_IDS), "웹앱 기본 미션 id 6개와 불일치")

print(f"점검 {checks}개 · 통과 {checks - len(errors)}개 · 실패 {len(errors)}개")
if errors:
    for e in errors:
        print("  실패:", e)
    sys.exit(1)
print("안드로이드 프로젝트 점검 모두 통과!")
