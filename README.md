# 용돈 미션판 — Google Play 출시용 새 앱 프로젝트

> **우리 아이 칭찬·습관·용돈 관리** · 패키지명 `com.yongdonmission.app` · 버전 `1.0.0` (versionCode 1)
> 무료 · 광고 없음 · 인앱결제 없음 (실업급여 수급 중에도 안전한 구조)
>
> 기존 `도현이 미션판`(자산·GitHub·Netlify·Firebase `/dq_family_boards/dohyun-quest`)과는 **완전히 분리된** 새 프로젝트입니다.
> 기존 자산은 읽기만 했고 수정·삭제·배포하지 않았습니다.

---

## 1. 폴더 구조

```text
yongdon-mission-board/
├─ README.md                       ← 이 문서
├─ firestore.rules                 ← 가족 코드 기반 Firestore 보안 규칙 초안 (/yd_family_boards/{가족코드})
├─ webapp/                         ← 반응형 모바일 우선 PWA
│  ├─ index.html · styles.css · app.js
│  ├─ sync.js                      ← (선택) 가족 실시간 동기화 모듈 (Firebase 설정 있을 때만 동작)
│  ├─ firebase-config.js           ← 기본 null = 기기 단독 저장 모드 (인터넷 없이 100% 동작)
│  ├─ manifest.json · sw.js        ← PWA 설치 · 오프라인 캐시
│  ├─ icon-192.png · icon-512.png · icon-maskable-512.png
├─ legal/
│  └─ privacy-policy.html          ← Google Play 심사 필수 개인정보처리방침 (삭제 요청 방법 포함)
├─ android/                        ← 순수 Kotlin WebView 앱 + 4×2 홈 위젯 (가족 코드 연동)
│  ├─ .github/workflows/build-release-aab.yml   ← GitHub Actions 릴리스 AAB 빌드
│  ├─ app/…                        ← MainActivity · BoardRepository · MissionWidgetProvider · WidgetConfigActivity · BootReceiver
│  └─ tools/generate_android_assets.py · verify_project.py
├─ store/
│  ├─ icon-512x512.png             ← Play Console 앱 아이콘 (512×512)
│  ├─ feature-graphic-1024x500.png ← Play 스토어 그래픽 이미지 (1024×500)
│  ├─ STORE_LISTING.md             ← 스토어 제목·짧은/긴 설명·등급·데이터 보안·비공개 테스트 12명·14일 체크리스트
│  └─ screenshots/01~05*.png       ← 브라우저 E2E 테스트에서 실제로 촬영한 스크린샷 5장
└─ tools/
   ├─ generate_brand_assets.py     ← 노란 배경(#FFD43B) 돼지저금통 아이콘·그래픽 이미지 생성
   └─ e2e_test.py                  ← 로컬 서버 + Chromium(Playwright) 전체 흐름 자동 점검 (93개 항목)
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
| GitHub Actions `.aab` 빌드 + 키스토어 안내 | `android/.github/workflows/build-release-aab.yml` + `android/README.md` |

## 3. 데이터 구조 (localStorage / Firestore 공통)

```text
가족:  yd_family_code  yd_parent_pin  yd_children=[{id,name,createdAt},…]  yd_active_child(기기별)
아이:  yd_<id>_quests=[{id,group,title,won,timerOn},…]      미션 목록
       yd_<id>_total_won / earned_total / spent_total        잔액·누적
       yd_<id>_ledger=[{d:"12/30 수 21:05",t:"i"|"o",a,m},…]  용돈내역 (최대 5,000건)
       yd_<id>_st_<yyyy-MM-dd>_<questId> = pending|approved   날짜별 상태 (없으면 none)
       yd_<id>_unlock_<yyyy-MM-dd> = "1"                      보상 타이머 열림
       yd_<id>_reward_name / reward_min / reward_min_weekend  보상 타이머 설정
동기화: yd_push = {id,ts,from,childId,childName,questTitle,pendingCount}  확인 대기 알림 이벤트
기기별(동기화 제외): yd_active_child, yd_device_id, yd_push_seen, yd_is_parent, yd_ts, yd_family_code, yd_created_at
```

Firestore 문서 `/yd_family_boards/{가족코드}`: `{ kv: { "<키>": { v: "<문자열 또는 null>", t: <ms> } }, updatedAt: <ms> }`

## 4. 로컬에서 바로 실행·점검

```bash
# 웹앱 실행 (정적 서버)
cd webapp && python3 -m http.server 8080
# → 브라우저에서 http://localhost:8080/index.html

# 웹앱 전체 흐름 자동 점검 (온보딩→다자녀→확인 대기→PIN→승인/취소→타이머→내역→날짜→유지→참여→삭제)
python3 tools/e2e_test.py          # Playwright(Chromium) 필요 — 실제로 store/screenshots/ 갱신

# 안드로이드 프로젝트 정적 점검 (XML·리소스·R 참조·파싱 로직·워크플로 등 332개 항목)
cd android && python3 tools/verify_project.py
```

> 검증 결과: 웹앱 E2E **93/93 통과**, 안드로이드 정적 점검 **332/332 통과**.

## 5. 아라 님께 남은 다음 단계 (요약)

자세한 절차는 `store/STORE_LISTING.md` 6~7번, `android/README.md` 에 있습니다.

1. **웹앱 배포** — `webapp/` 폴더를 Netlify 등에 올려 HTTPS 주소 확보 → `android/gradle.properties` 의 `YONGGON_WEB_URL` 을 그 주소로 변경 (기본값은 `https://yongdon-mission.netlify.app/` 예약 주소입니다).
2. **(선택) 가족 동기화** — 새 Firebase 프로젝트(Spark 무료) → Firestore(asia-northeast3) → `firestore.rules` 게시 → 웹 앱 설정을 `webapp/firebase-config.js` 에 넣고, `android/.../BoardRepository.kt` 의 `FIREBASE_PROJECT_ID` 를 같은 프로젝트 ID 로 수정.
3. **개인정보처리방침 공개** — `legal/privacy-policy.html` 을 GitHub Pages 등에 올려 공개 URL 확보.
4. **GitHub 저장소 업로드** — 이 폴더는 로컬에 `git init` + 첫 커밋까지 준비돼 있습니다(원격 push 는 아직 안 함). 새 GitHub 저장소를 만든 뒤 push 하면 됩니다.
5. **업로드 키스토어 생성 + Secrets 등록** → Actions `Build release AAB` 실행 → `app-release.aab` 다운로드.
6. **Google Play 개발자 계정($25 일회성)** 가입 → 앱 만들기 → 스토어 등록정보·콘텐츠·데이터 보안 입력 → 비공개 테스트 **12명 · 14일** → 프로덕션 액세스 신청 → 출시.
