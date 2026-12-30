# 용돈 미션판 — Google Play 출시용 새 앱 프로젝트

> **우리 아이 칭찬·습관·용돈 관리** · 패키지명 `com.yongdonmission.app` · 버전 `1.0.0` (versionCode 1)
> 무료 · 광고 없음 · 인앱결제 없음 (실업급여 수급 중에도 안전한 구조)
>
> **v1.2 사용 설명·아이 프로필 업데이트** — ❓ 상단 `?` 도움말 시트 · 🐷 처음 시작 직후 **3장 미니 가이드** · 👦 아이 이모티콘 20종 + 📷 프로필 사진(동그랗게)
> **v1.1 풀옵션 업데이트** — 📅 월간 '참 잘했어요' 도장 달력 · 🎯 보상 쿠폰함 & 장난감 목표 게이지 · ⭐ 보너스/차감 한 줄 메모
> (기존 `도현이 미션판`은 그대로 두고, 이 프로젝트만 v1.2로 확장했습니다.)
>
> 기존 `도현이 미션판`(자산·GitHub·Netlify·Firebase `/dq_family_boards/dohyun-quest`)과는 **완전히 분리된** 새 프로젝트입니다.
> 기존 자산은 읽기만 했고 수정·삭제·배포하지 않았습니다.

### 🌐 라이브 주소 (GitHub Pages · 무료)

| 항목 | 주소 |
|---|---|
| 웹앱 바로 열기 | **https://dsr33k-ship-it.github.io/yongdon-mission-board/** |
| 개인정보처리방침 | **https://dsr33k-ship-it.github.io/yongdon-mission-board/privacy-policy.html** |
| GitHub 저장소 | https://github.com/dsr33k-ship-it/yongdon-mission-board |

---

## 1. 폴더 구조

```text
yongdon-mission-board/
├─ README.md                       ← 이 문서
├─ firestore.rules                 ← 가족 코드 기반 Firestore 보안 규칙 초안 (/yd_family_boards/{가족코드})
├─ .github/workflows/
│  ├─ deploy-pages.yml             ← GitHub Pages 자동 배포 (webapp/ + legal/privacy-policy.html → /privacy-policy.html)
│  └─ build-release-aab.yml        ← Actions 탭에서 바로 실행하는 릴리스 AAB 빌드 (android/ 에서 실행)
├─ webapp/                         ← 반응형 모바일 우선 PWA
│  ├─ index.html · styles.css · app.js
│  ├─ sync.js                      ← (선택) 가족 실시간 동기화 모듈 (Firebase 설정 있을 때만 동작)
│  ├─ firebase-config.js           ← 기본 null = 기기 단독 저장 모드 (인터넷 없이 100% 동작)
│  ├─ manifest.json · sw.js        ← PWA 설치 · 오프라인 캐시
│  ├─ icon-192.png · icon-512.png · icon-maskable-512.png
├─ legal/
│  └─ privacy-policy.html          ← Google Play 심사 필수 개인정보처리방침 (삭제 요청 방법 포함)
├─ android/                        ← 순수 Kotlin WebView 앱 + 4×2 홈 위젯 (가족 코드 연동)
│  ├─ .github/workflows/build-release-aab.yml   ← (android/ 폴더만 따로 저장소로 쓸 때용 사본)
│  ├─ app/…                        ← MainActivity · BoardRepository · MissionWidgetProvider · WidgetConfigActivity · BootReceiver
│  └─ tools/generate_android_assets.py · verify_project.py
├─ store/
│  ├─ icon-512x512.png             ← Play Console 앱 아이콘 (512×512)
│  ├─ feature-graphic-1024x500.png ← Play 스토어 그래픽 이미지 (1024×500)
│  ├─ STORE_LISTING.md             ← 스토어 제목·짧은/긴 설명·등급·데이터 보안·비공개 테스트 12명·14일 체크리스트
│  └─ screenshots/01~10*.png       ← 브라우저 E2E 테스트에서 실제로 촬영한 스크린샷 10장
└─ tools/
   ├─ generate_brand_assets.py     ← 노란 배경(#FFD43B) 돼지저금통 아이콘·그래픽 이미지 생성
   └─ e2e_test.py                  ← 로컬 서버 + Chromium(Playwright) 전체 흐름 자동 점검 (286개 항목)
```

## 2. 확정 기획 반영 내역

| 기획 항목 | 구현 |
|---|---|
| 앱 이름 `용돈 미션판` / 부제 `우리 아이 칭찬·습관·용돈 관리` | 매니페스트·웹앱·스토어 문서 전체 반영 |
| 패키지명 `com.yongdonmission.app`, `1.0.0`, `versionCode 1` | `android/app/build.gradle` |
| 다자녀 최대 5명 (탭 + `+ 아이 추가`, 아이별 독립) | 상단 탭 · `yd_children`(≤5) · 아이별 독립 키(`yd_<id>_*`) — 미션·잔액·용돈내역·보상 타이머 모두 분리 |
| 6자리 가족 코드(영문 대문자+숫자) 집별 데이터 분리 | 온보딩 `새 가족 만들기`(자동 생성, 혼동 글자 I·O·0·1 제외) / `가족 코드로 참여` |
| Firestore 경로 `/yd_family_boards/{familyCode}` 완전 분리 | `sync.js` (문서 1개·`kv` 맵·키별 타임스탬프 LWW) + `firestore.rules` 초안 |
| 오프라인/localStorage 완전 동작 | `firebase-config.js` 기본 `null` → 기기 단독 저장 모드, Firebase CDN 실패 시에도 계속 동작 |
| 부모님 PIN 보안 개선 | 기본값 1234 하드코딩 제거 → 온보딩에서 직접 4자리 설정 / 부모님 확인 패널에서 `••••` 기본 가림 + 눈 아이콘 보기·숨기기 + 변경 |
| 미션 추가·수정·삭제 + 미션별 개별 금액 | 부모님 확인 → 미션 관리 (이름·금액·시간대·타이머 연결) |
| 확인 대기(5초 유예 후 푸시 구조) → 승인/반려/한번에 승인/개별 승인 취소 | 5초 유예 타이머 뒤 `yd_push` 이벤트 기록 → 동기화된 부모님 기기에 알림 + 배지. 승인·반려·한번에 승인·승인 취소 모두 구현 |
| 날짜 이동(`‹` `›` `오늘`) · 자정 자동 초기화 | 날짜별 상태 키(`yd_<id>_st_<날짜>_<미션>`) → 자정이 지나면 미션 체크·타이머만 새로 시작, 잔액·내역·설정·미션 유지 |
| 보상 타이머 (평일/주말 자동 전환 + 보상 이름 자유 설정) | `보상 이름`·`평일 분`·`주말 분` 설정, 타이머 연결 미션을 승인하면 열림, 시작/일시정지/다시 맞춤 |
| 분홍 유리 돼지저금통 · 사용한 돈 · 용돈내역(최대 5,000건, 날짜별 `<details>`, 최근 날짜 펼침) | `buildPiggySvg` · `MAX_LEDGER = 5000` · 날짜 그룹 `<details>` 첫 그룹 `open` |
| 밝고 친근한 노란 테마 `#FFD43B` | `styles.css` · 아이콘 · 위젯 · 스플래시 · 스토어 그래픽 |
| 홈 화면 4×2 위젯 (가족 코드 연동) | `MissionWidgetProvider` + `WidgetConfigActivity` + 앱의 JS 브리지(`YongdonAndroid`)로 가족 코드·활성 아이 자동 전달 |
| GitHub Actions `.aab` 빌드 + 키스토어 안내 | `android/.github/workflows/build-release-aab.yml` + 루트 `.github/workflows/build-release-aab.yml` + `android/README.md` |
| **[v1.1] 📅 월간 '참 잘했어요' 도장 달력** | 메인 상단 `참 잘했어요 달력` 버튼 → 월간 달력 모달. `‹`/`›` 이전·다음 달 이동, 전체 완료 날짜는 **황금 별(⭐)**, 일부 완료 날짜는 **체크 도장 + `3/6`** 비율, 기록 없는 날은 빈 칸. 상단에 **"이번 달 성공 n일 · 완료 미션 총 m개"** 요약, 날짜 칸을 탭하면 그 날짜의 미션판으로 바로 이동. 아이별 독립·날짜별 상태 키(`yd_<id>_st_<날짜>_<미션>`)를 그대로 계산 |
| **[v1.1] 🎯 장난감 목표 게이지** | 메인 카드 + 쿠폰함 상단에 표시. 부모님 확인 패널에서 아이별 목표 이름·금액 설정(`레고 세트 / 20,000원`). 현재 돼지저금통 잔액 기준 **진행률 바 + `550 / 20,000원 · 2%`**, 목표 금액 이상 모으면 **🎉 목표 달성!** 축하 카드(금색)로 전환 |
| **[v1.1] 🎟️ 보상 쿠폰함** | 기본 템플릿 `유튜브 30분권 · 저녁 메뉴 선택권 · 늦잠 쿠폰` + 자유 추가/삭제(최대 30종). 부모님 PIN 패널에서 **+1 발급**, 아이는 메인 `보상 쿠폰함`에서 **사용 요청** → 부모님이 **승인(1장 차감)** 또는 **거절**, 부모님이 **바로 사용 처리**도 가능. 발급·사용 요청·사용 완료·요청 거절을 날짜와 함께 내역에 기록 |
| **[v1.1] ⭐ 빠른 보너스 / 차감 한 줄 메모** | 부모님 확인 패널의 `빠른 보너스 / 차감` 섹션. 빠른 버튼 `+100` `+500` `+1000` `-100` `-500` 또는 금액 직접 입력 + 구분(`+ 보너스` / `- 차감`) + 한 줄 이유 메모 → 저장 즉시 돼지저금통 잔액·용돈내역에 반영(보너스는 파랑 `+`, 차감은 빨강 `-`, `보너스`/`차감` 태그 + 메모 표시). 차감은 잔액까지만 |
| **[v1.2] 🐷 3장 미니 가이드** | `새 가족 만들기` 또는 `가족 코드로 참여`로 메인 미션판에 처음 진입하면 **자동으로 1회** 표시(`yd_guide_seen`, 기기별 키라 동기화 제외 · `가족 데이터 삭제` 시 초기화). 1장 🐷 미션 체크 → 부모님 승인! / 2장 👨‍👩‍👧‍👦 다자녀 & 가족 코드 / 3장 📅 달력 · 🎟️ 쿠폰 · ⭐ 보너스/차감. 점 인디케이터(● ○ ○), `이전`/`다음`, 마지막 장 `시작하기!`, 우측 상단 `건너뛰기`·`✕` |
| **[v1.2] ❓ 상단 `?` 도움말 시트** | 메인 헤더 가족 코드 옆 `?` 원형 버튼(`aria-label="사용법 도움말"`) → `한눈에 보는 사용법` 시트. 맨 위 **`✨ 3장 미니 가이드 다시 보기`**(1장부터 다시), 8개 요약(아이 미션 체크 / 부모님 확인 & PIN 숨김·변경 / 다자녀 & 가족 코드 / 참 잘했어요 달력 / 보상 쿠폰 & 장난감 목표 / 빠른 보너스·차감 / 자정 자동 초기화 & 날짜 이동 / 보상 타이머), 맨 아래 `개인정보처리방침 보기` 링크. 390px 폭에서도 한 줄 유지 |
| **[v1.2] 👦 아이 프로필 — 이모티콘 20종 + 📷 사진(동그랗게)** | 상단 아이 탭 기본 이모티콘을 동물(🐷) 대신 **아이 얼굴**로: `👦 👧 🧒 👶 🐶` 순서 + `🐱 🐰 🐻 🐼 🦊 🐯 🦁 🐨 🐸 🐥 🐧 🦄 🦕 🦖 🐷` 총 20종(기본 생성 순서 `👦👧🧒👶🐶`, 예전 기록의 `🐷`는 첫 아이부터 `👦`으로 자동 이관). `아이 추가` 모달·`부모님 확인 → 아이 설정`에서 칩 그리드로 탭 선택, `📷 사진 올리기`로 고른 사진은 Canvas로 **가운데 정사각형 크롭 → 160×160 JPEG(품질 0.78)** Data URL로 압축 저장 후 상단 탭에 **24px 원형 사진**(`border-radius:50%; object-fit:cover`)으로 표시. `사진 지우기`로 이모티콘 복귀. 앱 로고·돼지저금통 🐷는 그대로 유지 |

## 3. 데이터 구조 (localStorage / Firestore 공통)

```text
가족:  yd_family_code  yd_parent_pin  yd_children=[{id,name,avatar,photo?,createdAt},…]  yd_active_child(기기별)  yd_guide_seen(기기별, 미니 가이드 봤음)
아이:  yd_<id>_quests=[{id,group,title,won,timerOn},…]      미션 목록
       yd_<id>_total_won / earned_total / spent_total        잔액·누적
       yd_<id>_ledger=[{d:"12/30 수 21:05",t:"i"|"o",a,m,k?},…]  용돈내역 (최대 5,000건, k:"bonus"|"deduct")
       yd_<id>_st_<yyyy-MM-dd>_<questId> = pending|approved   날짜별 상태 (없으면 none)
       yd_<id>_unlock_<yyyy-MM-dd> = "1"                      보상 타이머 열림
       yd_<id>_reward_name / reward_min / reward_min_weekend  보상 타이머 설정
       yd_<id>_goal = {name,amount}                           장난감 목표 (없으면 목표 없음)
       yd_<id>_coupons=[{id,name,count},…]                    보상 쿠폰 종류·보유 수량
       yd_<id>_coupon_req=[{id,ts,d,couponId,name},…]         아이의 쿠폰 사용 요청(승인 대기)
       yd_<id>_coupon_log=[{id,ts,d,name,act,memo},…]         쿠폰 내역 (act: issue|use|request|deny, 최대 200건)
동기화: yd_push = {id,ts,from,childId,childName,questTitle,pendingCount}  확인 대기 알림 이벤트
기기별(동기화 제외): yd_active_child, yd_device_id, yd_push_seen, yd_is_parent, yd_ts, yd_family_code, yd_created_at, yd_guide_seen
```

> v1.1 신규 키(`_goal`, `_coupons`, `_coupon_req`, `_coupon_log`, ledger `k`)는 모두 `yd_<아이id>_` 접두사라 자동으로 가족 동기화 대상이며, 아이마다 독립 관리됩니다.
> v1.2 아이 프로필(`avatar` 이모티콘 / `photo` 160×160 JPEG Data URL 약 10~25KB)은 `yd_children` 안에 함께 저장되며, 사진은 기기 안에 축소 저장되고 외부로 무단 전송되지 않습니다(개인정보처리방침 반영).

Firestore 문서 `/yd_family_boards/{가족코드}`: `{ kv: { "<키>": { v: "<문자열 또는 null>", t: <ms> } }, updatedAt: <ms> }`

## 4. 로컬에서 바로 실행·점검

```bash
# 웹앱 실행 (정적 서버)
cd webapp && python3 -m http.server 8080
# → 브라우저에서 http://localhost:8080/index.html

# 웹앱 전체 흐름 자동 점검 (온보딩→다자녀→확인 대기→PIN→승인/취소→타이머→내역→날짜→유지→참여→보너스/차감→목표→쿠폰→도장 달력→삭제)
python3 tools/e2e_test.py          # Playwright(Chromium) 필요 — 실제로 store/screenshots/ 갱신 (01~10)

# 안드로이드 프로젝트 정적 점검 (XML·리소스·R 참조·파싱 로직·워크플로 등 332개 항목)
cd android && python3 tools/verify_project.py
```

> 검증 결과: 웹앱 E2E **186/186 통과**, 안드로이드 정적 점검 **332/332 통과**.

## 5. 아라 님께 남은 다음 단계 (요약)

자세한 절차는 `store/STORE_LISTING.md` 6~7번, `android/README.md` 에 있습니다.

1. ~~**웹앱 배포**~~ — **완료(v1.1)**: GitHub Pages 무료 배포 **https://dsr33k-ship-it.github.io/yongdon-mission-board/** → `android/gradle.properties` 의 `YONGGON_WEB_URL` 도 이 주소로 업데이트했습니다.
2. **(선택) 가족 동기화** — 새 Firebase 프로젝트(Spark 무료) → Firestore(asia-northeast3) → `firestore.rules` 게시 → 웹 앱 설정을 `webapp/firebase-config.js` 에 넣고, `android/.../BoardRepository.kt` 의 `FIREBASE_PROJECT_ID` 를 같은 프로젝트 ID 로 수정.
3. ~~**개인정보처리방침 공개**~~ — **완료(v1.1)**: **https://dsr33k-ship-it.github.io/yongdon-mission-board/privacy-policy.html**
4. ~~**GitHub 저장소 업로드**~~ — **완료(v1.1)**: 공개 저장소 **https://github.com/dsr33k-ship-it/yongdon-mission-board** 에 push (push 하면 Pages 가 자동 재배포).
5. **업로드 키스토어 생성 + Secrets 4개 등록** → Actions `Build release AAB` 실행 → `app-release.aab` 다운로드.
6. **Google Play 개발자 계정($25 일회성)** 가입 → 앱 만들기 → 스토어 등록정보·콘텐츠·데이터 보안 입력 → 비공개 테스트 **12명 · 14일** → 프로덕션 액세스 신청 → 출시.

> v1.1 기능을 Play 스토어에 올리기 전에 `app/build.gradle` 의 `versionCode`를 1 올리고 `versionName`을 `1.1.0`으로 바꾸는 것을 권장합니다(아직 Play Console 에 업로드한 적이 없으면 1.0.0 그대로 첫 업로드도 가능).
