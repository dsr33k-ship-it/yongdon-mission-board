/*
  ─────────────────────────────────────────────────────────────
  용돈 미션판 — (선택) 가족 실시간 동기화 설정
  ─────────────────────────────────────────────────────────────

  · 기본값은 null 이라서, 각 기기가 자기 안(localStorage)에만 기록하는
    "기기 단독 저장 모드"로 100% 정상 동작합니다. 인터넷이 없어도 됩니다.

  · 같은 가족 코드를 쓰는 여러 기기(부모님 폰 · 아이 폰/태블릿)가
    미션 체크·승인·잔액·용돈내역을 실시간으로 함께 쓰려면,
    새 Firebase 프로젝트(Spark 무료 플랜)를 만들고
    Firestore에서 데이터베이스(asia-northeast3 권장)를 만든 뒤
    웹 앱 설정 값으로 아래 null 을 바꿔 주세요.

  · 저장 위치: /yd_family_boards/{가족코드}  (문서 1개에 kv 맵)
      - 예전 '도현이 미션판'의 /dq_family_boards/dohyun-quest 와는 완전히 분리된 경로입니다.
      - 보안 규칙 초안은 프로젝트 루트의 firestore.rules 를 그대로 게시하세요.

  · 안드로이드 위젯(android/...)은 같은 Firestore 프로젝트를 REST로 읽습니다.
    android/app/src/main/java/com/yongdonmission/app/BoardRepository.kt 의
    FIREBASE_PROJECT_ID 도 같은 프로젝트 ID 로 바꿔 주세요.

  · 설정이 잘못되거나 인터넷/CDN 문제가 생겨도 앱 화면과 기능은 멈추지 않고
    기기 단독 저장 모드로 계속 동작합니다. (콘솔에 [YDSync] 안내만 출력)

  ▼ 예시 (주석을 풀고 실제 값으로 바꿔 주세요)

  window.FIREBASE_CONFIG = {
    apiKey: "AIzaSy...",
    authDomain: "yongdon-mission.firebaseapp.com",
    projectId: "yongdon-mission",
    storageBucket: "yongdon-mission.firebasestorage.app",
    messagingSenderId: "1234567890",
    appId: "1:1234567890:web:abcdef1234567890"
  };
*/

window.FIREBASE_CONFIG = null;

// 가족 보드 컬렉션 이름 (고정 — firestore.rules 와 같아야 합니다)
window.YD_FAMILY_COLLECTION = "yd_family_boards";
