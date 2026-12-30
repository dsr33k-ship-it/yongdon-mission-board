# 용돈 미션판 — 안드로이드 앱 + 홈 화면 위젯

순수 Kotlin + XML + AppWidgetProvider 네이티브 프로젝트입니다.
메인 화면은 **용돈 미션판 웹앱**을 WebView로 띄우고, 홈 화면에는 **4×2 위젯**(가족 코드 연동 · 돼지저금통 잔액 · 오늘 확인 대기/완료 개수 · 새로고침)을 올립니다.
Google Play 스토어 정식 출시용 **릴리스 AAB** 를 GitHub Actions 로 빌드할 수 있게 구성돼 있습니다.

| 항목 | 값 |
|---|---|
| 패키지명 (applicationId / namespace) | `com.yongdonmission.app` |
| 앱 이름 | 용돈 미션판 |
| 버전 | `versionName "1.0.0"`, `versionCode 1` |
| compileSdk / targetSdk / minSdk | 34 / 34 / 24 (Android 7.0+) |
| Gradle / AGP / Kotlin | 8.7 / 8.5.2 / 1.9.24 |
| JDK | 17 |
| 웹앱 주소 (기본값) | `https://dsr33k-ship-it.github.io/yongdon-mission-board/` — `gradle.properties` 의 `YONGGON_WEB_URL` 로 변경 |
| 위젯 데이터 | Firestore REST `yd_family_boards/{가족코드}` (`BoardRepository.kt` 의 `FIREBASE_PROJECT_ID` 확인) |
| 비용 | 무료 · 광고 없음 · 인앱결제 없음 |

## 기능

1. **스플래시** — `androidx.core:core-splashscreen`. 배경 `#FFD43B`, 가운데 큰 돼지저금통(`res/drawable-nodpi/ic_splash_pig.png`).
2. **메인 화면 (`MainActivity`)** — WebView 로 웹앱 로드 (JavaScript · DOM Storage · Database · File Access 켜짐).
   인터넷이 없으면 노란 오프라인 안내 화면 + `다시 시도` 버튼.
3. **JavaScript 브리지 `window.YongdonAndroid`** — 웹앱이 열릴 때 가족 코드(`setFamilyCode`)와 지금 보고 있는 아이(`setActiveChild`)를 알려 주면
   위젯이 그 가족·아이의 데이터를 읽습니다. (`app.js` 의 `syncNativeState()` 가 호출)
4. **홈 화면 위젯 (`MissionWidgetProvider`, 4×2 · 리사이즈 가능)**
   - 노란 헤더 + 크림색 둥근 카드
   - `🐷 도현 미션판` / **돼지저금통 잔액**(예 `1,200원`) / **`확인 대기 1개 · 완료 2/6`** / `새로고침` 버튼
   - 위젯을 누르면 앱이 바로 열림
   - 30분마다 자동 갱신(`updatePeriodMillis="1800000"`), `새로고침` 클릭 시 즉시 REST 호출(백그라운드 스레드),
     앱이 열릴 때(`MainActivity.onResume`)와 재부팅 후(`BootReceiver`)에도 갱신
   - 인터넷이 없으면 기기에 캐시해 둔 마지막 값을 보여 주고 `오프라인 · 마지막 오전 9:05` 처럼 표시
   - 가족 코드가 없으면 `가족 코드를 설정해 주세요` 안내
5. **위젯 설정 (`WidgetConfigActivity`)** — 홈 화면에 위젯을 처음 놓을 때 가족 코드 6자리를 입력하는 화면.
   앱을 한 번이라도 열었다면 가족 코드가 이미 저장돼 있어 그대로 `저장`만 누르면 됩니다.

### Firestore 문서 구조 (웹앱 `sync.js` 가 저장하는 실제 모양)

```text
fields.kv.mapValue.fields.<키>.mapValue.fields.v.stringValue   (값이 없으면 v.nullValue)
fields.kv.mapValue.fields.<키>.mapValue.fields.t.integerValue
fields.updatedAt.integerValue
```

| 키 | 의미 | 위젯에서 쓰는 법 |
|---|---|---|
| `yd_children` | 아이 목록 JSON 배열 `[{"id":"c...","name":"도현"}, ...]` | 활성 아이(없으면 첫 아이) 선택 |
| `yd_<아이id>_total_won` | 그 아이의 돼지저금통 잔액 (문자열 숫자) | `1,200원` |
| `yd_<아이id>_quests` | 그 아이의 미션 JSON 배열 | 전체 미션 수 (기본 6개 + 추가 미션) |
| `yd_<아이id>_st_yyyy-MM-dd_<미션id>` | `none` / `pending` / `approved` | 오늘 날짜 키만 세어 `확인 대기 N개 · 완료 M/전체` |

기본 미션 id 6개: `q1, q2, q3, q4, q5, q6` (`webapp/app.js` `defaultQuests()` 와 동일).

> 위젯은 **가족 동기화를 켠 경우**(`webapp/firebase-config.js` 에 Firebase 설정 + `firestore.rules` 게시)에 실시간 값을 읽습니다.
> 기기 단독 저장 모드에서도 앱과 웹앱은 100% 동작하고, 위젯은 `가족 코드를 설정해 주세요` 안내를 보여 줍니다.

## 폴더 구조

```text
android/
├─ .github/workflows/build-release-aab.yml   ← GitHub Actions: 릴리스 AAB 자동 빌드 + Artifact 업로드
├─ settings.gradle · build.gradle · gradle.properties · .gitignore
├─ app/
│  ├─ build.gradle · proguard-rules.pro
│  └─ src/main/
│     ├─ AndroidManifest.xml
│     ├─ java/com/yongdonmission/app/
│     │  ├─ MainActivity.kt            ← 스플래시 + WebView + JS 브리지 + 오프라인 화면
│     │  ├─ MissionWidgetProvider.kt   ← 홈 화면 위젯 (4×2)
│     │  ├─ BoardRepository.kt         ← 가족 코드 설정(WidgetPrefs) · Firestore REST 호출·파싱·캐시
│     │  ├─ WidgetConfigActivity.kt    ← 위젯 배치 시 가족 코드 입력 화면
│     │  └─ BootReceiver.kt            ← 재부팅 후 위젯 갱신
│     └─ res/
│        ├─ layout/activity_main.xml · widget_mission.xml · activity_widget_config.xml
│        ├─ drawable* / mipmap*        ← 노란 돼지 아이콘, 위젯 배경, 미리보기
│        ├─ values/strings.xml · colors.xml · themes.xml (+ values-v27)
│        └─ xml/mission_widget_info.xml
└─ tools/
   ├─ generate_android_assets.py       ← ../webapp/icon-512.png 로 아이콘·스플래시·위젯 미리보기 생성
   └─ verify_project.py                ← java/gradle 없이 XML·리소스·R 참조·파싱 키 자체 점검 + 가상 문서 파싱 테스트
```

## 릴리스 서명 준비 (한 번만)

Play Console 에 올리는 **업로드 키스토어**를 만듭니다. 키스토어 파일과 비밀번호는 절대 저장소에 커밋하지 마세요.

```bash
keytool -genkeypair -v -keystore upload-keystore.jks -alias upload -keyalg RSA -keysize 2048 -validity 10000
#  → 이름/조직/비밀번호 등을 물어봅니다. 기억해 두세요.
base64 -w0 upload-keystore.jks > upload-keystore.b64     # (macOS: base64 -i upload-keystore.jks -o upload-keystore.b64)
```

GitHub 저장소 → **Settings → Secrets and variables → Actions → New repository secret** 에 4개를 등록합니다.

| Secret 이름 | 값 |
|---|---|
| `KEYSTORE_BASE64` | `upload-keystore.b64` 파일 내용 전체 |
| `KEYSTORE_PASSWORD` | 키스토어 비밀번호 |
| `KEY_ALIAS` | `upload` |
| `KEY_PASSWORD` | 키 비밀번호 (보통 키스토어 비밀번호와 같음) |

(로컬에서 빌드할 때는 `gradle bundleRelease -PRELEASE_KEYSTORE_FILE=/경로/upload-keystore.jks -PRELEASE_KEYSTORE_PASSWORD=... -PRELEASE_KEY_ALIAS=upload -PRELEASE_KEY_PASSWORD=...`)

## GitHub Actions 로 AAB 받기

1. GitHub 에 새 저장소(예: `yongdon-mission-android`)를 만들고 이 `android/` 폴더 내용을 push 합니다.
   - `main` 에 push 하면 상단의 빌드가 **수동 실행 전용(`workflow_dispatch`)** 이라 자동으로 돌지 않습니다.
2. **Actions 탭 → Build release AAB → Run workflow** (또는 `v1.0.0` 태그 push).
3. 3~6분 뒤 실행 화면 아래 **Artifacts → `yongdon-mission-release-aab`** 를 받아 압축을 풀면 **`app-release.aab`** 가 나옵니다.
4. Play Console → 앱 → **테스트/프로덕션 → 새 버전 만들기 → App Bundle 업로드** 에 `app-release.aab` 를 올립니다.
   (첫 업로드 전에는 앱 만들기에서 패키지명 `com.yongdonmission.app` 으로 앱을 먼저 등록합니다.)

## 웹앱 주소 바꾸기

웹앱은 GitHub Pages 에 무료 배포되어 있습니다 — `https://dsr33k-ship-it.github.io/yongdon-mission-board/`

- 주소가 바뀌면 `gradle.properties` 의 `YONGGON_WEB_URL=https://...` 를 실제 주소로 수정 후 커밋, 또는
- Actions 실행 시 `web_url` 입력란에 주소를 넣기.
- 저장소 루트의 `.github/workflows/build-release-aab.yml` 이 Actions 탭에 보이는 빌드 워크플로입니다 (`android/` 폴더에서 실행).
  이 `android/.github/workflows/` 사본은 `android/` 폴더만 따로 저장소로 쓸 때를 위한 것입니다.

## 로컬에서 빌드 (선택)

Android Studio(최신)에서 이 폴더를 열고 Run, 또는 JDK 17 + Android SDK 가 있으면:

```bash
gradle assembleDebug        # → app/build/outputs/apk/debug/app-debug.apk (직접 설치 테스트용)
gradle bundleRelease -P...  # → app/build/outputs/bundle/release/app-release.aab (Play 업로드용)
```

## 자체 점검

```bash
python3 tools/verify_project.py
```

XML 문법, 모든 `@string/@color/@drawable...` 참조, Manifest 클래스 연결, Kotlin `R.*` 참조, 이미지 크기,
Gradle 설정, 워크플로 YAML, 그리고 **가상 Firestore 문서를 같은 파싱 규칙으로 읽어 본 결과**를 확인합니다.
