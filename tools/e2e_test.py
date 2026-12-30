#!/usr/bin/env python3
"""용돈 미션판 웹앱 E2E 점검 스크립트 (Playwright + 로컬 http.server)

검증 흐름:
  1) 온보딩 '새 가족 만들기' (가족 코드 자동 생성 · 아이 이름 · 부모님 PIN 4자리)
  2) 다자녀 추가(2명 탭 전환) 및 아이별 독립 데이터
  3) 미션 체크 → 확인 대기 → 5초 유예 푸시 이벤트 → (다시 눌러 취소)
  4) 부모님 확인: PIN 키패드(오입력 차단) → 패널 진입 → PIN '••••' 가림/눈 토글
  5) 승인 / 반려 / 한번에 승인 / 승인 취소 → 잔액·내역 반영
  6) 보상 타이머 잠금→해제, 시작/일시정지, 보상 이름·평일/주말 시간 설정
  7) 미션 추가·수정·삭제 (미션별 금액), 아이 이름 변경, PIN 변경
  8) 용돈 내역(날짜별 details, 최근 날짜 펼침), 사용한 돈 기록
  9) 날짜 이동 ‹ › 오늘, 새로고침 후 데이터 유지
 10) 가족 코드로 참여(신규 코드) + 최대 5명 제한
 11) 가족 데이터 삭제 → 온보딩으로 복귀

사용법(예):
  LD_LIBRARY_PATH=... PLAYWRIGHT_BROWSERS_PATH=... python3 tools/e2e_test.py
환경변수가 없으면 시스템에 설치된 playwright 를 사용합니다.
"""
import os
import re
import socket
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WEBAPP = os.path.join(ROOT, "webapp")
SHOTS = os.path.join(ROOT, "store", "screenshots")

if os.environ.get("PW_LIBS"):
    sys.path.insert(0, os.environ["PW_LIBS"])

from playwright.sync_api import sync_playwright  # noqa: E402

failures = []
checks = 0


def ok(cond, msg):
    global checks
    checks += 1
    if cond:
        print("  PASS:", msg)
    else:
        print("  FAIL:", msg)
        failures.append(msg)
    return cond


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def enter_pin(page, pin):
    for ch in str(pin):
        page.click(f"#pinKeypad button[data-key='{ch}']")
    page.wait_for_timeout(260)


def mission(page, title):
    return page.locator(".mission-item", has_text=title).first


def run_main_flow(browser, url):
    print("\n== 메인 흐름 (390x844 모바일) ==")
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
    page = ctx.new_page()
    console_errors = []
    page.on("pageerror", lambda e: console_errors.append("pageerror: " + str(e)))
    page.on("console", lambda m: console_errors.append("console: " + m.text) if m.type == "error" and "fonts" not in m.text and "ERR_" not in m.text else None)
    page.on("dialog", lambda d: d.accept())

    page.goto(url + "/index.html", wait_until="domcontentloaded")
    page.wait_for_timeout(900)
    try:
        page.evaluate("document.fonts && document.fonts.ready")
    except Exception:
        pass
    page.wait_for_timeout(400)

    # 1) 온보딩
    ok(page.is_visible("#onboardingView"), "첫 실행: 온보딩 화면 표시")
    ok(not page.is_visible("#boardView"), "첫 실행: 미션판은 숨김")
    page.screenshot(path=os.path.join(SHOTS, "01-onboarding.png"))
    page.click("#obNewFamilyBtn")
    page.wait_for_timeout(250)
    code = page.inner_text("#obCodeDisplay").strip()
    ok(re.fullmatch(r"[A-Z0-9]{6}", code) is not None, f"가족 코드 자동 생성 6자리: {code}")

    page.fill("#obChildName", "도현")
    page.fill("#obPin", "1234")
    page.fill("#obPinConfirm", "1234")
    page.click("#obCreateStartBtn")
    page.wait_for_timeout(600)
    ok(page.is_visible("#boardView"), "새 가족 만들기 → 미션판 진입")
    ok(page.inner_text("#familyCodeText").strip() == code, "상단 가족 코드 표시 일치")
    ok(page.inner_text("#balanceText").strip() == "0원", "초기 잔액 0원")
    ok(page.locator(".mission-item").count() == 6, "기본 미션 6개 생성")
    ok(page.locator(".mission-item.state-none").count() == 6, "모든 미션 초기 상태 none")
    ok(page.locator("#timerCard.locked").count() == 1 and not page.is_enabled("#timerStartBtn"), "보상 타이머 초기 잠김")

    # 2) 다자녀 추가
    page.click("#addChildTabBtn")
    page.wait_for_timeout(200)
    page.fill("#addChildName", "지민")
    page.click("#addChildConfirmBtn")
    page.wait_for_timeout(400)
    tabs = page.locator("#childTabs .child-tab")
    ok(tabs.count() == 2, "아이 2명 탭 표시")
    ok("지민" in page.locator("#childTabs .child-tab.active").inner_text(), "새 아이 '지민' 탭이 활성")
    ok(page.inner_text("#balanceText").strip() == "0원", "지민 잔액 0원 (독립)")
    ok(page.locator(".mission-item").count() == 6, "지민 미션판 6개 (독립)")

    # 도현으로 전환
    page.locator("#childTabs .child-tab", has_text="도현").click()
    page.wait_for_timeout(300)
    ok("도현" in page.locator("#childTabs .child-tab.active").inner_text(), "도현 탭 전환")

    # 3) 미션 체크 → 확인 대기 → 5초 유예 푸시 → 취소
    mission(page, "책 10분 읽기").click()
    page.wait_for_timeout(250)
    ok(page.locator(".mission-item.state-pending", has_text="책 10분 읽기").count() == 1, "미션 탭 → 확인 대기 상태")
    ok(page.inner_text("#pendingBadge").strip() == "1", "확인 대기 배지 1")
    ok("확인 대기 1개" in page.inner_text("#pendingHint"), "확인 대기 안내 문구")
    mission(page, "양치·세수·머리감기").click()
    page.wait_for_timeout(250)
    ok(page.inner_text("#pendingBadge").strip() == "2", "확인 대기 배지 2")
    # 다시 눌러 취소
    mission(page, "양치·세수·머리감기").click()
    page.wait_for_timeout(250)
    ok(page.locator(".mission-item.state-none", has_text="양치·세수·머리감기").count() == 1, "확인 대기 다시 탭 → 취소(none)")
    # 다시 체크해서 2개 대기 상태로 스크린샷 (토스트 사라지고 맨 위로)
    mission(page, "양치·세수·머리감기").click()
    page.wait_for_timeout(250)
    ok(page.inner_text("#pendingBadge").strip() == "2", "취소 후 재체크 → 대기 2")
    page.wait_for_timeout(2300)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(SHOTS, "02-board.png"))

    # 5초 유예 푸시 이벤트
    page.wait_for_timeout(5400)
    push_raw = page.evaluate("localStorage.getItem('yd_push')")
    ok(bool(push_raw) and "책 10분 읽기" in (push_raw or "") or "양치" in (push_raw or ""), "5초 유예 뒤 yd_push 이벤트 기록됨")

    # 4) 부모님 확인: PIN 키패드
    page.click("#parentBtn")
    page.wait_for_timeout(300)
    ok(page.is_visible("#pinModal.open"), "부모님 확인 → PIN 키패드 모달")
    page.screenshot(path=os.path.join(SHOTS, "05-pin-keypad.png"))
    enter_pin(page, "0000")
    page.wait_for_timeout(300)
    ok(page.is_visible("#pinModal.open") and not page.is_visible("#parentModal.open"), "틀린 PIN → 패널 진입 차단")
    enter_pin(page, "1234")
    page.wait_for_timeout(500)
    ok(page.is_visible("#parentModal.open"), "맞는 PIN → 부모님 확인 패널 진입")

    # PIN 가림/눈 토글
    ok(page.inner_text("#pinValue").strip() == "••••", "부모님 패널 PIN 기본 가림 '••••'")
    page.wait_for_timeout(2300)
    page.screenshot(path=os.path.join(SHOTS, "03-parent-pin-masked.png"))
    page.click("#pinEyeBtn")
    page.wait_for_timeout(150)
    ok(page.inner_text("#pinValue").strip() == "1234", "눈 아이콘 → PIN 보기 ('1234')")
    page.click("#pinEyeBtn")
    page.wait_for_timeout(150)
    ok(page.inner_text("#pinValue").strip() == "••••", "눈 아이콘 다시 → PIN 가림")

    # 승인 → 잔액 반영 + 타이머 해제
    row = page.locator("#pendingList .pending-row", has_text="책 10분 읽기")
    row.locator("button.btn-green").click()
    page.wait_for_timeout(500)
    ok(page.inner_text("#balanceText").strip() == "100원", "승인 → 잔액 100원")
    ok(page.locator("#timerCard.unlocked").count() == 1 and page.is_enabled("#timerStartBtn"), "타이머 미션 승인 → 보상 타이머 열림")
    ok(page.locator("#approvedList .approved-row").count() == 1, "승인 완료 목록 1건")

    # 승인 취소 → 잔액 차감
    page.locator("#approvedList .approved-row", has_text="책 10분 읽기").locator("button", has_text="승인 취소").click()
    page.wait_for_timeout(400)
    ok(page.inner_text("#balanceText").strip() == "0원", "승인 취소 → 잔액 0원으로 차감")
    ok(page.locator("#approvedList .approved-row").count() == 0, "승인 취소 → 목록에서 제거")

    # 반려
    page.locator("#pendingList .pending-row", has_text="양치·세수·머리감기").locator("button", has_text="반려").click()
    page.wait_for_timeout(350)
    ok(page.locator("#pendingList .pending-row").count() == 0, "반려 → 확인 대기에서 제거")
    page.click("#parentModal .close-btn")
    page.wait_for_timeout(250)
    ok(page.locator(".mission-item.state-none", has_text="양치·세수·머리감기").count() == 1, "반려된 미션은 none 상태")

    # 다시 2개 체크 → 한번에 승인
    mission(page, "책 10분 읽기").click()
    page.wait_for_timeout(200)
    mission(page, "숙제·공부하기").click()
    page.wait_for_timeout(200)
    ok(page.inner_text("#pendingBadge").strip() == "2", "2개 재체크 → 확인 대기 2")
    page.click("#parentBtn")
    page.wait_for_timeout(200)
    enter_pin(page, "1234")
    page.wait_for_timeout(400)
    ok(page.is_visible("#approveAllBtn"), "대기 2개 → '한번에 승인' 버튼 표시")
    page.click("#approveAllBtn")
    page.wait_for_timeout(500)
    ok(page.inner_text("#balanceText").strip() == "200원", "한번에 승인 → 잔액 200원")
    ok(page.inner_text("#doneCount").strip() == "2", "완료 개수 2")
    ok(page.locator("#approvedList .approved-row").count() == 2, "승인 완료 목록 2건")

    # 미션 관리: 추가 → 수정 → 삭제
    page.click("#addQuestBtn")
    page.wait_for_timeout(250)
    ok(page.is_visible("#questModal.open"), "미션 추가 모달 열림")
    page.fill("#questTitleInput", "물 마시기")
    page.fill("#questWonInput", "200")
    page.select_option("#questGroupSelect", "morning")
    page.click("#questSaveBtn")
    page.wait_for_timeout(350)
    ok(page.locator(".mission-item", has_text="물 마시기").count() == 1, "미션 추가됨")
    ok("200원" in page.locator(".mission-item", has_text="물 마시기").inner_text(), "미션별 금액 200원 반영")
    mrow = page.locator("#manageQuestList .manage-row", has_text="물 마시기")
    mrow.locator("button", has_text="수정").click()
    page.wait_for_timeout(250)
    page.fill("#questWonInput", "300")
    page.click("#questSaveBtn")
    page.wait_for_timeout(300)
    ok("300원" in page.locator(".mission-item", has_text="물 마시기").inner_text(), "미션 금액 수정 300원")
    page.locator("#manageQuestList .manage-row", has_text="물 마시기").locator("button", has_text="삭제").click()
    page.wait_for_timeout(350)
    ok(page.locator(".mission-item", has_text="물 마시기").count() == 0, "미션 삭제됨")

    # 보상 타이머 설정 변경
    page.fill("#rewardNameInput", "게임")
    page.fill("#rewardMinInput", "30")
    page.fill("#rewardMinWeekendInput", "45")
    page.click("#saveRewardBtn")
    page.wait_for_timeout(350)
    ok(page.inner_text("#rewardNameText").strip() == "게임", "보상 이름 변경 '게임'")
    ok("평일 30분" in page.inner_text("#timerRuleText") and "주말 45분" in page.inner_text("#timerRuleText"), "평일 30분 · 주말 45분 저장")

    # 아이 이름 변경
    page.fill("#childNameInput", "도현이")
    page.click("#saveChildNameBtn")
    page.wait_for_timeout(300)
    ok("도현이" in page.locator("#childTabs .child-tab").first.inner_text(), "아이 이름 변경 → 탭 반영")
    page.fill("#childNameInput", "도현")
    page.click("#saveChildNameBtn")
    page.wait_for_timeout(250)

    # PIN 변경 1234 → 5678
    page.click("#pinChangeToggleBtn")
    page.wait_for_timeout(150)
    page.fill("#pinNewInput", "5678")
    page.fill("#pinNewConfirm", "5678")
    page.click("#pinSaveBtn")
    page.wait_for_timeout(350)
    ok(page.inner_text("#pinValue").strip() == "••••", "PIN 변경 후에도 기본 가림 '••••'")
    page.click("#pinEyeBtn")
    ok(page.inner_text("#pinValue").strip() == "5678", "PIN 변경 확인 5678")
    page.click("#pinEyeBtn")
    page.click("#parentModal .close-btn")
    page.wait_for_timeout(250)

    # 6) 보상 타이머 동작
    ok(page.inner_text("#timerDisplay").strip() == "30:00", "타이머 표시 30:00 (평일 30분)")
    ok(page.is_enabled("#timerStartBtn"), "타이머 시작 버튼 활성")
    page.click("#timerStartBtn")
    page.wait_for_timeout(2300)
    ok(page.inner_text("#timerStartBtn").strip() == "일시정지", "타이머 시작 → 일시정지 버튼")
    disp = page.inner_text("#timerDisplay").strip()
    minutes, secs = [int(x) for x in disp.split(":")]
    ok(minutes * 60 + secs < 30 * 60, f"타이머 카운트다운 {disp} < 30:00")
    page.click("#timerStartBtn")
    page.wait_for_timeout(200)
    ok(page.inner_text("#timerStartBtn").strip() in ("계속 하기", "시작"), "타이머 일시정지")

    # 7) 다자녀 독립 확인
    page.locator("#childTabs .child-tab", has_text="지민").click()
    page.wait_for_timeout(300)
    ok(page.inner_text("#balanceText").strip() == "0원", "지민 잔액 0원 (도현과 독립)")
    ok(page.inner_text("#doneCount").strip() == "0", "지민 완료 0 (독립)")
    ok(page.inner_text("#rewardNameText").strip() == "유튜브", "지민 보상 이름 기본값 (독립)")
    page.locator("#childTabs .child-tab", has_text="도현").click()
    page.wait_for_timeout(300)
    ok(page.inner_text("#balanceText").strip() == "200원", "도현 복귀 → 잔액 200원 유지")

    # 8) 용돈 내역 + 사용 기록
    page.click("#piggyCard")
    page.wait_for_timeout(350)
    ok(page.is_visible("#moneyModal.open"), "돼지저금통 탭 → 용돈 내역 모달")
    ok(page.inner_text("#moneyBalance").strip() == "200원", "내역: 잔액 200원")
    ok(page.inner_text("#moneyEarned").strip() == "200원", "내역: 받은 돈 200원")
    ok(page.locator("#ledgerList details.ledger-group").count() == 1, "용돈 내역 날짜별 details 1그룹")
    ok(page.locator("#ledgerList details.ledger-group").first.get_attribute("open") is not None, "최근 날짜 그룹 기본 펼침")
    ok(page.locator("#ledgerList .ledger-row").count() == 4, "내역 4건(승인·취소·한번에 승인 2건)")
    page.fill("#spendAmount", "50")
    page.fill("#spendMemo", "문구점")
    page.click("#spendForm button[type=submit]")
    page.wait_for_timeout(400)
    ok(page.inner_text("#moneyBalance").strip() == "150원", "사용 50원 → 잔액 150원")
    ok(page.inner_text("#moneySpent").strip() == "50원", "사용한 돈 50원")
    ok(page.locator("#ledgerList .ledger-row").count() == 5, "내역 5건(사용 1건 추가)")
    page.wait_for_timeout(2300)
    page.screenshot(path=os.path.join(SHOTS, "04-money-ledger.png"))
    page.click("#moneyModal .close-btn")
    page.wait_for_timeout(250)
    ok(page.inner_text("#spentText").strip() == "사용한 돈 50원", "메인 카드 사용한 돈 표시")

    # 9) 날짜 이동
    page.click("#prevDayBtn")
    page.wait_for_timeout(300)
    ok("지난 날짜" in page.inner_text("#dateLabel"), "‹ 이전 날짜 이동")
    ok(page.locator(".mission-item.state-none").count() == 6, "지난 날짜는 미션 체크 없음 (날짜별 분리)")
    ok(page.is_visible("#todayBtn") and page.is_enabled("#nextDayBtn"), "[오늘] 버튼 표시 · › 활성")
    page.click("#todayBtn")
    page.wait_for_timeout(300)
    ok("지난 날짜" not in page.inner_text("#dateLabel"), "오늘 버튼 → 오늘로 복귀")
    ok(page.locator(".mission-item.state-approved").count() == 2, "오늘 승인 2건 유지")
    ok(not page.is_enabled("#nextDayBtn"), "오늘에서는 › 비활성")

    # 10) 새로고침 후 유지
    page.reload(wait_until="domcontentloaded")
    page.wait_for_timeout(900)
    ok(page.is_visible("#boardView") and not page.is_visible("#onboardingView"), "새로고침 → 온보딩 없이 미션판 유지")
    ok(page.inner_text("#familyCodeText").strip() == code, "새로고침 → 가족 코드 유지")
    ok("도현" in page.locator("#childTabs .child-tab.active").inner_text(), "새로고침 → 활성 아이 유지")
    ok(page.inner_text("#balanceText").strip() == "150원", "새로고침 → 잔액 150원 유지")
    ok(page.inner_text("#rewardNameText").strip() == "게임", "새로고침 → 보상 이름 '게임' 유지")
    ok(page.inner_text("#timerDisplay").strip() == "30:00", "새로고침 → 타이머 30:00")

    # PIN 변경 반영 확인 (새 PIN만 통과)
    page.click("#parentBtn")
    page.wait_for_timeout(200)
    enter_pin(page, "1234")
    page.wait_for_timeout(300)
    ok(page.is_visible("#pinModal.open"), "변경 전 PIN 1234는 거부")
    enter_pin(page, "5678")
    page.wait_for_timeout(400)
    ok(page.is_visible("#parentModal.open"), "변경한 PIN 5678로 진입")

    # 11) 가족 데이터 삭제
    page.click("#deleteFamilyBtn")
    page.wait_for_timeout(900)
    ok(page.is_visible("#onboardingView"), "가족 데이터 삭제 → 온보딩으로 복귀")
    left = page.evaluate("Object.keys(localStorage).filter(k => k.indexOf('yd_') === 0).length")
    ok(left == 0, f"가족 데이터 삭제 → yd_ 키 0개 (남은 키 {left})")

    ok(len(console_errors) == 0, f"콘솔/페이지 오류 없음 (오류: {console_errors[:3]})")
    ctx.close()


def run_join_flow(browser, url):
    print("\n== 가족 코드 참여 / 최대 5명 ==")
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url + "/index.html", wait_until="domcontentloaded")
    page.wait_for_timeout(800)

    page.click("#obJoinFamilyBtn")
    page.wait_for_timeout(200)
    page.fill("#obJoinCode", "abc")
    page.click("#obJoinStartBtn")
    page.wait_for_timeout(200)
    ok(page.is_visible("#obJoinError") and "6자리" in page.inner_text("#obJoinError"), "가족 코드 형식 오류 안내")
    page.fill("#obJoinCode", "abc234")
    page.click("#obJoinStartBtn")
    page.wait_for_timeout(500)
    ok(page.is_visible("#obJoinSetup"), "로컬 모드: 새 코드 → 코드로 새로 시작 안내 표시")
    page.fill("#obJoinChildName", "지민")
    page.fill("#obJoinPin", "1111")
    page.fill("#obJoinPinConfirm", "1111")
    page.click("#obJoinSetupStartBtn")
    page.wait_for_timeout(600)
    ok(page.is_visible("#boardView"), "가족 코드 참여 → 미션판 진입")
    ok(page.inner_text("#familyCodeText").strip() == "ABC234", "입력한 가족 코드 대문자 정규화 표시")

    # 최대 5명까지 추가
    for nm in ["수아", "민준", "서연", "하준"]:
        page.click("#addChildTabBtn")
        page.wait_for_timeout(180)
        page.fill("#addChildName", nm)
        page.click("#addChildConfirmBtn")
        page.wait_for_timeout(300)
    ok(page.locator("#childTabs .child-tab").count() == 5, "아이 5명 탭")
    ok(not page.is_enabled("#addChildTabBtn") and "최대 5명" in page.inner_text("#addChildTabBtn"), "5명 도달 → 추가 버튼 비활성")
    ok(page.evaluate("JSON.parse(localStorage.getItem('yd_children')).length") == 5, "yd_children 5명 저장")
    ok(len(errors) == 0, f"참여 흐름 페이지 오류 없음 ({errors[:2]})")
    ctx.close()


def main():
    os.makedirs(SHOTS, exist_ok=True)
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    srv = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
        cwd=WEBAPP, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            try:
                run_main_flow(browser, url)
                run_join_flow(browser, url)
            finally:
                browser.close()
    except Exception:
        traceback.print_exc()
        failures.append("스크립트 예외 발생")
    finally:
        srv.terminate()

    print(f"\n결과: {checks - len(failures)}/{checks} 통과")
    if failures:
        print("실패 목록:")
        for f in failures:
            print("  -", f)
        sys.exit(1)
    print("모두 통과!")


if __name__ == "__main__":
    main()
