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
 12) [v1.1] 빠른 보너스 / 차감 (금액·구분·한 줄 메모 → 잔액·용돈내역 파랑/빨강 반영)
 13) [v1.1] 장난감 목표 게이지 (진행률·달성 축하)
 14) [v1.1] 보상 쿠폰 발급·추가·삭제 / 아이 사용 요청 → 부모님 승인·거절·바로 사용
 15) [v1.1] 월간 '참 잘했어요' 도장 달력 (전체 완료 별·일부 완료 비율·요약·월 이동·날짜 점프)
 16) [v1.2] 처음 시작 직후 3장 미니 가이드 자동 표시 (점 인디케이터·이전/다음·시작하기!·새로고침 재노출 안 됨)
 17) [v1.2] 상단 ? 도움말 버튼 → 사용법 시트 8섹션·개인정보처리방침 링크·3장 미니 가이드 다시 보기
 18) [v1.2] 아이 프로필: 이모티콘 20종 칩 · 사진 올리기(가운데 크롭 160×160 JPEG → 동그란 탭 사진) · 사진 지우기

사용법(예):
  LD_LIBRARY_PATH=... PLAYWRIGHT_BROWSERS_PATH=... python3 tools/e2e_test.py
환경변수가 없으면 시스템에 설치된 playwright 를 사용합니다.
"""
import datetime
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WEBAPP = os.path.join(ROOT, "webapp")
SHOTS = os.path.join(ROOT, "store", "screenshots")
FAKE_PNG = os.path.join(tempfile.gettempdir(), "yd_fake_avatar.png")


def make_fake_avatar_png(path, w=120, h=60):
    """가운데 정사각형(30..90)만 초록·바깥은 빨강인 120×60 PNG → 가운데 크롭 검증용"""
    rows = []
    for _ in range(h):
        row = bytearray([0])
        for x in range(w):
            row += bytes([0, 200, 0]) if 30 <= x < 90 else bytes([230, 20, 20])
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def header_metrics(page):
    """상단바(브랜드·가족 코드·? 버튼) 위치 측정"""
    return page.evaluate("""() => {
      const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return {l:b.left, r:b.right, t:b.top, b:b.bottom, w:b.width, h:b.height}; };
      return { brand:r('.brand'), code:r('#familyCodeChip'), help:r('#helpBtn'), row:r('.topbar-row'), scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth };
    }""")


def assert_header_single_row(page, ok, tag):
    hm = header_metrics(page)
    ok(hm["brand"] and hm["code"] and hm["help"], f"{tag}: 헤더 요소(브랜드·가족 코드·? 버튼) 모두 표시")
    ok(hm["brand"]["r"] <= hm["code"]["l"] + 0.01, f"{tag}: 브랜드와 가족 코드 겹침 없음")
    ok(hm["code"]["r"] <= hm["help"]["l"] + 0.01, f"{tag}: 가족 코드와 ? 버튼 겹침 없음")
    ok(hm["help"]["r"] <= hm["row"]["r"] + 0.5, f"{tag}: ? 버튼이 헤더 안에 들어옴")
    centers = [round((hm[k]["t"] + hm[k]["b"]) / 2, 1) for k in ("brand", "code", "help")]
    ok(max(centers) - min(centers) <= 4, f"{tag}: 한 줄 정렬 (세로 중심 {centers})")
    ok(hm["row"]["h"] <= 44, f"{tag}: 줄바꿈 없음 (행 높이 {hm['row']['h']:.1f}px)")
    ok(hm["scrollW"] <= hm["innerW"], f"{tag}: 가로 넘침 없음 ({hm['scrollW']} ≤ {hm['innerW']})")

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

    # ── [v1.2] 처음 시작 직후 3장 미니 가이드 자동 표시 ──
    page.wait_for_timeout(500)
    ok(page.is_visible("#guideModal.open"), "새 가족 만들기 직후 3장 미니 가이드 자동 표시")
    g1 = page.inner_text("#guideSlides .guide-slide.active")
    ok(page.locator("#guideSlides .guide-slide.active").count() == 1 and "미션 체크" in g1 and "부모님 승인" in g1, "가이드 1장: 🐷 미션 체크 → 부모님 승인!")
    ok("확인 대기" in g1 and "부모님 확인" in g1 and "돼지저금통" in g1, "가이드 1장 안내 문구 (확인 대기 · 부모님 확인 · 돼지저금통)")
    ok(page.locator("#guideDots .guide-dot").count() == 3, "가이드 점 인디케이터 3개")
    ok(page.locator("#guideDots .guide-dot.active").count() == 1 and "active" in (page.locator("#guideDots .guide-dot").nth(0).get_attribute("class") or ""), "1장: 점 인디케이터 첫 번째 활성")
    ok(page.inner_text("#guideStepText").strip() == "1 / 3", "가이드 장 표시 1 / 3")
    ok(page.is_disabled("#guidePrevBtn"), "1장: 이전 버튼 비활성")
    ok(page.inner_text("#guideNextBtn").strip() == "다음", "1장: 다음 버튼")
    ok(page.is_visible("#guideSkipBtn") and page.is_visible("#guideModal .guide-close"), "우측 상단 건너뛰기·× 버튼 표시")
    page.wait_for_timeout(2000)   # 시작 축하 팝업이 사라진 뒤 스크린샷
    page.screenshot(path=os.path.join(SHOTS, "09-mini-guide.png"))
    page.click("#guideNextBtn")
    page.wait_for_timeout(300)
    g2 = page.inner_text("#guideSlides .guide-slide.active")
    ok("다자녀" in g2 and "가족 코드" in g2 and "+ 아이 추가" in g2, "2장: 👨‍👩‍👧‍👦 우리 집 다자녀 & 가족 코드")
    ok(page.inner_text("#guideStepText").strip() == "2 / 3" and "active" in (page.locator("#guideDots .guide-dot").nth(1).get_attribute("class") or ""), "2장: 점 인디케이터 두 번째 활성")
    ok(page.is_enabled("#guidePrevBtn"), "2장: 이전 버튼 활성")
    page.click("#guideNextBtn")
    page.wait_for_timeout(300)
    g3 = page.inner_text("#guideSlides .guide-slide.active")
    ok("달력" in g3 and "쿠폰" in g3 and "보너스" in g3 and "차감" in g3, "3장: 📅 달력 · 🎟️ 쿠폰 · ⭐ 보너스/차감")
    ok(page.inner_text("#guideNextBtn").strip() == "시작하기!", "3장: 마지막 버튼 '시작하기!'")
    ok("active" in (page.locator("#guideDots .guide-dot").nth(2).get_attribute("class") or ""), "3장: 점 인디케이터 세 번째 활성")
    page.click("#guidePrevBtn")
    page.wait_for_timeout(250)
    ok(page.inner_text("#guideStepText").strip() == "2 / 3" and page.inner_text("#guideNextBtn").strip() == "다음", "이전 버튼 → 2장으로 복귀")
    page.click("#guideNextBtn")
    page.wait_for_timeout(250)
    page.click("#guideNextBtn")   # 시작하기!
    page.wait_for_timeout(300)
    ok(not page.is_visible("#guideModal.open"), "시작하기! → 가이드 닫힘")
    ok(page.evaluate("localStorage.getItem('yd_guide_seen')") == "1", "yd_guide_seen 저장")
    ok(page.locator("#childTabs .child-tab").first.locator(".tab-emoji").inner_text().strip() == "👦", "첫 아이 기본 이모티콘 👦 (🐷 아님)")
    ok(page.is_visible("#helpBtn") and page.get_attribute("#helpBtn", "aria-label") == "사용법 도움말", "상단 ? 도움말 버튼 표시 (aria-label=사용법 도움말)")
    assert_header_single_row(page, ok, "390×844 헤더")

    # 2) 다자녀 추가
    page.click("#addChildTabBtn")
    page.wait_for_timeout(250)
    ok(page.is_visible("#addChildModal.open"), "아이 추가 모달 열림")
    ok(page.locator("#addChildAvatarPicker .avatar-chip").count() == 20, "아이 추가 모달: 이모티콘 20종 칩")
    avatars = [c.get_attribute("data-avatar") for c in page.locator("#addChildAvatarPicker .avatar-chip").all()]
    ok(avatars[:5] == ["👦", "👧", "🧒", "👶", "🐶"], f"이모티콘 앞 5종 순서 👦👧🧒👶🐶 — {avatars[:5]}")
    ok("🐷" in avatars and "🦄" in avatars and "🦕" in avatars, "이모티콘에 귀여운 동물·캐릭터 포함 (🐷 🦄 🦕)")
    ok(page.locator("#addChildAvatarPicker .avatar-chip.active").get_attribute("data-avatar") == "👧", "두 번째 아이 기본 이모티콘 👧 자동 선택")
    ok(page.is_visible("#addChildPhotoBtn") and page.locator("#addChildPhotoInput").count() == 1 and page.get_attribute("#addChildPhotoInput", "accept") == "image/*", "아이 추가 모달: 📷 사진 올리기 버튼·image/* 입력")
    page.locator("#addChildAvatarPicker .avatar-chip[data-avatar='🐰']").click()
    page.wait_for_timeout(150)
    ok(page.locator("#addChildAvatarPicker .avatar-chip.active").get_attribute("data-avatar") == "🐰" and page.inner_text("#addChildAvatarPreview").strip() == "🐰", "칩 탭 → 선택 이모티콘 🐰 · 미리보기 반영")
    page.fill("#addChildName", "지민")
    page.click("#addChildConfirmBtn")
    page.wait_for_timeout(400)
    tabs = page.locator("#childTabs .child-tab")
    ok(tabs.count() == 2, "아이 2명 탭 표시")
    ok("지민" in page.locator("#childTabs .child-tab.active").inner_text(), "새 아이 '지민' 탭이 활성")
    ok(tabs.nth(1).locator(".tab-emoji").inner_text().strip() == "🐰", "지민 탭: 고른 이모티콘 🐰 표시")
    ok(page.evaluate("JSON.parse(localStorage.getItem('yd_children'))[1].avatar") == "🐰", "yd_children[1].avatar = 🐰 저장")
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
    ok(not page.is_visible("#guideModal.open"), "새로고침 후 3장 미니 가이드 자동 재노출 안 됨")
    assert_header_single_row(page, ok, "새로고침 390×844 헤더")

    # ── [v1.2] 상단 ? 도움말 버튼 → 한눈에 보는 사용법 시트 ──
    page.click("#helpBtn")
    page.wait_for_timeout(450)
    ok(page.is_visible("#helpModal.open"), "상단 ? 버튼 → 사용법 시트 열림")
    ok(page.inner_text("#guideReplayBtn").strip() == "✨ 3장 미니 가이드 다시 보기", "사용법 시트 맨 위: '✨ 3장 미니 가이드 다시 보기' 버튼")
    items = page.locator("#helpList .help-item")
    ok(items.count() == 8, f"사용법 섹션 8개 ({items.count()})")
    help_text = page.inner_text("#helpModal")
    for kw in ["아이 미션 체크", "부모님 확인", "PIN 숨김", "변경", "다자녀", "가족 코드", "참 잘했어요 달력", "보상 쿠폰", "장난감 목표", "빠른 보너스", "차감", "자정 자동 초기화", "날짜 이동", "보상 타이머"]:
        ok(kw in help_text, f"사용법 시트에 '{kw}' 요약 포함")
    link = page.locator("#helpModal a.help-privacy-link")
    ok(link.count() == 1 and "privacy-policy.html" in (link.get_attribute("href") or "") and link.inner_text().strip() == "개인정보처리방침 보기", "맨 아래 개인정보처리방침 보기 링크 (privacy-policy.html)")
    page.screenshot(path=os.path.join(SHOTS, "10-help-sheet.png"))
    page.click("#guideReplayBtn")
    page.wait_for_timeout(400)
    ok(not page.is_visible("#helpModal.open") and page.is_visible("#guideModal.open"), "미니 가이드 다시 보기 → 사용법 시트 닫히고 가이드 열림")
    ok(page.inner_text("#guideStepText").strip() == "1 / 3" and "미션 체크" in page.inner_text("#guideSlides .guide-slide.active"), "다시 보기 → 가이드 1장부터 다시 시작")
    ok(page.is_disabled("#guidePrevBtn"), "다시 본 가이드 1장: 이전 비활성")
    page.click("#guideNextBtn")
    page.wait_for_timeout(250)
    page.click("#guideNextBtn")
    page.wait_for_timeout(250)
    ok(page.inner_text("#guideNextBtn").strip() == "시작하기!", "다시 본 가이드도 3장 마지막 '시작하기!'")
    page.click("#guideSkipBtn")
    page.wait_for_timeout(300)
    ok(not page.is_visible("#guideModal.open") and page.is_visible("#boardView"), "건너뛰기 → 가이드 닫힘")
    page.click("#helpBtn")
    page.wait_for_timeout(350)
    ok(page.is_visible("#helpModal.open"), "? 버튼 다시 → 사용법 시트 열림")
    page.click("#helpModal .close-btn")
    page.wait_for_timeout(250)
    ok(not page.is_visible("#helpModal.open"), "사용법 시트 ✕ 닫기")


    # PIN 변경 반영 확인 (새 PIN만 통과)
    page.click("#parentBtn")
    page.wait_for_timeout(200)
    enter_pin(page, "1234")
    page.wait_for_timeout(300)
    ok(page.is_visible("#pinModal.open"), "변경 전 PIN 1234는 거부")
    enter_pin(page, "5678")
    page.wait_for_timeout(400)
    ok(page.is_visible("#parentModal.open"), "변경한 PIN 5678로 진입")

    # ── [v1.2] 아이 프로필: 이모티콘 20종 칩 · 사진 올리기(가운데 크롭 → 동그란 원형 사진) ──
    ok(page.locator("#childAvatarPicker .avatar-chip").count() == 20, "부모님 확인 아이 설정: 이모티콘 20종 칩")
    ok(page.locator("#childAvatarPicker .avatar-chip.active").get_attribute("data-avatar") == "👦", "도현 현재 이모티콘 👦 칩 활성")
    ok(page.is_visible("#childPhotoBtn") and page.locator("#childPhotoInput").count() == 1 and page.get_attribute("#childPhotoInput", "accept") == "image/*", "아이 설정: 📷 사진 올리기 버튼·image/* 입력")
    page.locator("#childAvatarPicker .avatar-chip[data-avatar='🦊']").click()
    page.wait_for_timeout(300)
    ok(page.locator("#childTabs .child-tab.active .tab-emoji").inner_text().strip() == "🦊", "칩 탭 → 도현 탭 이모티콘 🦊")
    page.locator("#childAvatarPicker .avatar-chip[data-avatar='👦']").click()
    page.wait_for_timeout(300)
    ok(page.locator("#childTabs .child-tab.active .tab-emoji").inner_text().strip() == "👦", "칩 탭 → 이모티콘 👦로 되돌림")
    page.set_input_files("#childPhotoInput", FAKE_PNG)
    page.wait_for_timeout(900)
    pdata = page.evaluate("""() => { const k = JSON.parse(localStorage.getItem('yd_children')).find(c => c.name === '도현'); return k.photo || ''; }""")
    ok(pdata.startswith("data:image/jpeg;base64,"), "사진 올리기 → JPEG Data URL 저장")
    ok(0 < len(pdata) < 40000, f"사진 Data URL 가볍게 압축 ({len(pdata)}자 < 40,000)")
    ph = page.evaluate("""() => {
      const img = document.querySelector('#childTabs .child-tab.active img.tab-photo');
      if (!img) return null;
      const st = getComputedStyle(img); const b = img.getBoundingClientRect();
      return { radius: st.borderRadius, fit: st.objectFit, w: img.naturalWidth, h: img.naturalHeight, bw: b.width, bh: b.height };
    }""")
    ok(ph is not None and ph["w"] == 160 and ph["h"] == 160, f"사진 → 160×160 리사이즈 ({ph and (ph['w'], ph['h'])})")
    ok(ph is not None and ph["radius"] == "50%" and ph["fit"] == "cover", f"탭 사진 동그랗게 (border-radius {ph and ph['radius']}, object-fit {ph and ph['fit']})")
    ok(ph is not None and 22 <= ph["bw"] <= 24.5 and 22 <= ph["bh"] <= 24.5, f"탭 사진 크기 24px ({ph and round(ph['bw'], 1)}×{ph and round(ph['bh'], 1)})")
    ok(page.locator("#childTabs .child-tab.active .tab-emoji").count() == 0, "사진이 있으면 이모티콘 대신 동그란 사진 표시")
    crop = page.evaluate("""async (u) => {
      const img = new Image(); img.src = u; await img.decode();
      const c = document.createElement('canvas'); c.width = 160; c.height = 160;
      const ctx = c.getContext('2d'); ctx.drawImage(img, 0, 0);
      return Array.from(ctx.getImageData(20, 80, 1, 1).data).slice(0, 3);
    }""", pdata)
    ok(crop[1] > 140 and crop[0] < 90, f"가운데 정사각형 크롭 확인 (바깥 빨강 대신 가운데 초록 픽셀 {crop})")
    ok(page.is_visible("#childPhotoClearBtn") and page.inner_text("#childPhotoBtn").strip() == "📷 사진 바꾸기", "사진 등록 후 '사진 지우기' 버튼 표시")
    ok(page.locator("#childAvatarPreview img").count() == 1, "부모님 패널 미리보기에도 동그란 사진 표시")

    # ── 12) [v1.1] 빠른 보너스 / 차감 (한 줄 메모) ──
    ok(page.is_visible("#bonusSection"), "부모님 패널: 빠른 보너스/차감 섹션 표시")
    ok("150원" in page.inner_text("#bonusBalanceHint"), "보너스 섹션: 현재 잔액 안내 150원")
    page.click("#bonusSaveBtn")
    page.wait_for_timeout(150)
    ok(page.is_visible("#bonusError") and "금액" in page.inner_text("#bonusError"), "금액 비었을 때 저장 안내")
    page.locator("#bonusQuick .bonus-chip", has_text="+500").click()
    page.wait_for_timeout(150)
    ok(page.input_value("#bonusAmountInput") == "500", "빠른 버튼 +500 → 금액 입력")
    ok(page.locator("#bonusKindBonus.active").count() == 1, "빠른 버튼 +500 → 보너스(+) 구분 활성")
    page.fill("#bonusMemoInput", "정리 스스로 잘해서")
    page.click("#bonusSaveBtn")
    page.wait_for_timeout(400)
    ok(page.inner_text("#balanceText").strip() == "650원", "보너스 +500 → 잔액 650원")
    ok(page.input_value("#bonusAmountInput") == "" and page.input_value("#bonusMemoInput") == "", "보너스 저장 후 입력칸 비워짐")
    page.locator("#bonusQuick .bonus-chip", has_text="-100").click()
    page.wait_for_timeout(150)
    ok(page.locator("#bonusKindDeduct.active").count() == 1, "빠른 버튼 -100 → 차감(-) 구분 활성")
    page.fill("#bonusMemoInput", "짜증 내서")
    page.click("#bonusSaveBtn")
    page.wait_for_timeout(400)
    ok(page.inner_text("#balanceText").strip() == "550원", "차감 -100 → 잔액 550원")
    # 08-bonus-deduct.png — 입력 예시를 채운 보너스/차감 섹션
    page.locator("#bonusQuick .bonus-chip", has_text="+500").click()
    page.fill("#bonusMemoInput", "숙제 먼저 해서")
    page.locator("#bonusSection").scroll_into_view_if_needed()
    page.wait_for_timeout(2300)
    page.screenshot(path=os.path.join(SHOTS, "08-bonus-deduct.png"))
    # 용돈내역에 파랑/빨강 + 태그 + 메모 반영
    page.click("#parentModal .close-btn")
    page.wait_for_timeout(250)
    page.click("#piggyCard")
    page.wait_for_timeout(350)
    ok(page.is_visible("#moneyModal.open"), "보너스/차감 후 용돈 내역 모달")
    ok(page.inner_text("#moneyBalance").strip() == "550원", "내역: 잔액 550원")
    ok(page.inner_text("#moneySpent").strip() == "150원", "내역: 사용한 돈 150원 (사용 50 + 차감 100)")
    ok(page.locator("#ledgerList .ledger-row").count() == 7, "내역 7건 (보너스·차감 2건 추가)")
    bonus_row = page.locator("#ledgerList .ledger-row", has_text="정리 스스로 잘해서")
    ok(bonus_row.count() == 1 and bonus_row.locator(".ledger-amt.in").count() == 1 and "+500원" in bonus_row.inner_text(), "보너스 내역: 파랑(+) +500원 · 메모 표시")
    ok(bonus_row.locator(".ledger-tag.bonus").count() == 1, "보너스 내역: '보너스' 태그")
    deduct_row = page.locator("#ledgerList .ledger-row", has_text="짜증 내서")
    ok(deduct_row.count() == 1 and deduct_row.locator(".ledger-amt.out").count() == 1 and "-100원" in deduct_row.inner_text(), "차감 내역: 빨강(-) -100원 · 메모 표시")
    ok(deduct_row.locator(".ledger-tag.deduct").count() == 1, "차감 내역: '차감' 태그")
    page.click("#moneyModal .close-btn")
    page.wait_for_timeout(250)

    # 부모님 패널 재진입 (PIN 5678)
    page.click("#parentBtn")
    page.wait_for_timeout(250)
    enter_pin(page, "5678")
    page.wait_for_timeout(450)
    ok(page.is_visible("#parentModal.open"), "부모님 패널 재진입 (PIN 5678)")
    ok(page.input_value("#bonusAmountInput") == "" and page.input_value("#bonusMemoInput") == "", "패널 재진입 시 보너스 입력칸 초기화")

    # ── 13) [v1.1] 장난감 목표 게이지 ──
    ok(page.is_visible("#goalSection"), "부모님 패널: 장난감 목표 섹션 표시")
    page.fill("#goalNameInput", "레고 세트")
    page.fill("#goalAmountInput", "20000")
    page.click("#goalSaveBtn")
    page.wait_for_timeout(350)
    ok(page.input_value("#goalNameInput") == "레고 세트" and page.input_value("#goalAmountInput") == "20000", "목표 저장 후 입력값 유지")
    ok("레고 세트" in page.inner_text("#goalCurrentText") and "20,000원" in page.inner_text("#goalCurrentText"), "현재 목표 요약 표시")
    goal_fig = page.inner_text("#goalFigures").strip()
    ok(goal_fig == "550 / 20,000원 · 2%", f"목표 게이지 문구 '{goal_fig}'")
    ok(page.inner_text("#goalPct").strip() == "2%", "목표 진행률 2%")
    ok(page.evaluate("document.getElementById('goalFill').style.width") == "2%", "목표 게이지 바 너비 2%")
    ok(page.locator("#goalCard.achieved").count() == 0 and not page.is_visible("#goalAchieved"), "목표 미달성 → 달성 축하 숨김")
    ok(page.inner_text("#goalName").strip() == "레고 세트", "메인 카드 목표 이름 표시")
    # 달성 축하
    page.fill("#goalNameInput", "공룡 인형")
    page.fill("#goalAmountInput", "500")
    page.click("#goalSaveBtn")
    page.wait_for_timeout(350)
    ok(page.locator("#goalCard.achieved").count() == 1, "목표 금액 이상 모으면 달성 스타일")
    ok(page.is_visible("#goalAchieved") and "목표 달성" in page.inner_text("#goalAchieved") and "공룡 인형" in page.inner_text("#goalAchieved"), "목표 달성 축하 문구")
    ok(page.inner_text("#goalPct").strip() == "100%", "달성 시 진행률 100%")
    ok(page.inner_text("#goalFigures").strip() == "550 / 500원 · 100%", f"달성 게이지 문구 '{page.inner_text('#goalFigures').strip()}'")
    ok(page.evaluate("document.getElementById('goalFill').style.width") == "100%", "달성 시 게이지 바 100%")

    # ── 14) [v1.1] 보상 쿠폰 발급·관리 ──
    ok(page.is_visible("#couponSection"), "부모님 패널: 보상 쿠폰 관리 섹션 표시")
    crows = page.locator("#couponManageList .coupon-manage-row")
    ok(crows.count() == 3, "기본 쿠폰 템플릿 3종")
    for nm in ["유튜브 30분권", "저녁 메뉴 선택권", "늦잠 쿠폰"]:
        ok(page.locator("#couponManageList .coupon-manage-row", has_text=nm).count() == 1, f"기본 쿠폰 '{nm}' 있음")
    ok("보유 0장" in page.locator("#couponManageList .coupon-manage-row", has_text="유튜브 30분권").inner_text(), "기본 쿠폰 보유 0장")
    page.locator("#couponManageList .coupon-manage-row", has_text="유튜브 30분권").locator("button", has_text="+1 발급").click()
    page.wait_for_timeout(300)
    ok("보유 1장" in page.locator("#couponManageList .coupon-manage-row", has_text="유튜브 30분권").inner_text(), "+1 발급 → 보유 1장")
    page.fill("#couponAddInput", "영화 보기권")
    page.click("#couponAddBtn")
    page.wait_for_timeout(300)
    ok(crows.count() == 4, "새 쿠폰 '영화 보기권' 추가 → 4종")
    page.locator("#couponManageList .coupon-manage-row", has_text="영화 보기권").locator("button", has_text="+1 발급").click()
    page.wait_for_timeout(250)
    ok("보유 1장" in page.locator("#couponManageList .coupon-manage-row", has_text="영화 보기권").inner_text(), "새 쿠폰 발급 → 보유 1장")
    page.locator("#couponManageList .coupon-manage-row", has_text="늦잠 쿠폰").locator("button", has_text="삭제").click()
    page.wait_for_timeout(350)
    ok(page.locator("#couponManageList .coupon-manage-row", has_text="늦잠 쿠폰").count() == 0, "쿠폰 삭제 → 목록에서 제거")
    ok(crows.count() == 3, "쿠폰 삭제 후 3종")
    page.click("#parentModal .close-btn")
    page.wait_for_timeout(250)
    ok(page.inner_text("#couponCountBadge").strip() == "2", "메인 보상 쿠폰함 배지 2장")

    # ── 15) [v1.1] 아이 쿠폰함: 사용 요청 → 부모님 승인·거절·바로 사용 ──
    page.click("#couponBtn")
    page.wait_for_timeout(350)
    ok(page.is_visible("#couponModal.open"), "보상 쿠폰함 모달 열림")
    ok("도현" in page.inner_text("#couponModalTitle"), "쿠폰함 제목에 아이 이름")
    ok(page.inner_text("#cgFigures").strip() == "550 / 500원 · 100%", "쿠폰함 상단 목표 게이지 표시")
    ok(page.locator("#couponGoalBox.achieved").count() == 1 and page.is_visible("#cgAchieved"), "쿠폰함 상단 목표 달성 표시")
    yt_row = page.locator("#couponList .coupon-row", has_text="유튜브 30분권")
    ok("보유 1장" in yt_row.inner_text(), "쿠폰함: 유튜브 30분권 보유 1장")
    ok(yt_row.locator("button", has_text="사용 요청").is_enabled(), "보유 쿠폰 → 사용 요청 버튼 활성")
    ok(page.locator("#couponList .coupon-row", has_text="저녁 메뉴 선택권").locator("button").is_disabled(), "보유 0장 쿠폰 → 사용 요청 비활성")
    yt_row.locator("button", has_text="사용 요청").click()
    page.wait_for_timeout(350)
    yt_row = page.locator("#couponList .coupon-row", has_text="유튜브 30분권")
    ok(yt_row.locator("button").is_disabled() and "요청 중" in yt_row.inner_text(), "사용 요청 → 버튼 '요청 중' 비활성")
    ok(page.locator("#couponLog .coupon-log-row").first.locator(".coupon-log-chip").inner_text().strip() == "사용 요청", "쿠폰 내역 맨 위 '사용 요청' 기록")
    page.click("#couponModal .close-btn")
    page.wait_for_timeout(250)
    page.click("#parentBtn")
    page.wait_for_timeout(250)
    enter_pin(page, "5678")
    page.wait_for_timeout(450)
    req_rows = page.locator("#couponReqList .coupon-req-row")
    ok(req_rows.count() == 1 and "유튜브 30분권" in req_rows.first.inner_text(), "부모님 패널: 사용 요청 1건 표시")
    req_rows.first.locator("button", has_text="승인").click()
    page.wait_for_timeout(450)
    ok(page.locator("#couponReqList .coupon-req-row").count() == 0, "사용 요청 승인 → 요청 목록 비움")
    ok("보유 0장" in page.locator("#couponManageList .coupon-manage-row", has_text="유튜브 30분권").inner_text(), "사용 승인 → 쿠폰 1장 차감 (보유 0장)")
    page.click("#parentModal .close-btn")
    page.wait_for_timeout(250)
    page.click("#couponBtn")
    page.wait_for_timeout(300)
    ok(page.is_visible("#couponModal.open"), "쿠폰함 재열림")
    page.locator("#couponList .coupon-row", has_text="영화 보기권").locator("button", has_text="사용 요청").click()
    page.wait_for_timeout(300)
    page.click("#couponModal .close-btn")
    page.wait_for_timeout(250)
    page.click("#parentBtn")
    page.wait_for_timeout(250)
    enter_pin(page, "5678")
    page.wait_for_timeout(450)
    req_rows = page.locator("#couponReqList .coupon-req-row")
    ok(req_rows.count() == 1 and "영화 보기권" in req_rows.first.inner_text(), "두 번째 사용 요청 '영화 보기권' 도착")
    req_rows.first.locator("button", has_text="거절").click()
    page.wait_for_timeout(350)
    ok(page.locator("#couponReqList .coupon-req-row").count() == 0, "사용 요청 거절 → 요청 목록 비움")
    ok("보유 1장" in page.locator("#couponManageList .coupon-manage-row", has_text="영화 보기권").inner_text(), "거절 시 쿠폰 수 유지 (보유 1장)")
    page.locator("#couponManageList .coupon-manage-row", has_text="영화 보기권").locator("button", has_text="사용").click()
    page.wait_for_timeout(350)
    ok("보유 0장" in page.locator("#couponManageList .coupon-manage-row", has_text="영화 보기권").inner_text(), "부모님 바로 사용 처리 → 보유 0장")
    # 07-coupons-goal.png — 다시 1장씩 발급 후 쿠폰함 화면
    page.locator("#couponManageList .coupon-manage-row", has_text="유튜브 30분권").locator("button", has_text="+1 발급").click()
    page.wait_for_timeout(250)
    page.locator("#couponManageList .coupon-manage-row", has_text="영화 보기권").locator("button", has_text="+1 발급").click()
    page.wait_for_timeout(250)
    ok("보유 1장" in page.locator("#couponManageList .coupon-manage-row", has_text="유튜브 30분권").inner_text(), "스크린샷 준비: 유튜브 30분권 1장")
    page.click("#parentModal .close-btn")
    page.wait_for_timeout(250)
    page.click("#couponBtn")
    page.wait_for_timeout(350)
    ok(page.is_visible("#couponModal.open"), "보상 쿠폰함 다시 열림")
    ok(page.inner_text("#couponCountBadge").strip() == "2", "메인 배지 2장")
    ok(page.locator("#couponList .coupon-row", has_text="유튜브 30분권").locator("button").is_enabled(), "재발급 후 사용 요청 가능")
    log_count = page.locator("#couponLog .coupon-log-row").count()
    ok(log_count == 9, f"쿠폰 내역 9건 누적 (발급·사용 요청·사용·거절) — {log_count}건")
    page.wait_for_timeout(2200)
    page.screenshot(path=os.path.join(SHOTS, "07-coupons-goal.png"))
    page.click("#couponModal .close-btn")
    page.wait_for_timeout(250)

    # ── 16) [v1.1] 월간 '참 잘했어요' 도장 달력 ──
    today_d = datetime.date.today()
    past_days = []
    for k in range(1, 28):
        d = today_d - datetime.timedelta(days=k)
        if d.year == today_d.year and d.month == today_d.month:
            past_days.append(d)
    seed_plan = {}
    if len(past_days) >= 1:
        seed_plan[past_days[0].strftime("%Y-%m-%d")] = 6   # 전체 완료 (황금 별)
    if len(past_days) >= 2:
        seed_plan[past_days[1].strftime("%Y-%m-%d")] = 3   # 일부 완료 (3/6)
    if len(past_days) >= 3:
        seed_plan[past_days[2].strftime("%Y-%m-%d")] = 6   # 전체 완료 (황금 별)
    seed_info = page.evaluate("""(seeds) => {
      const kids = JSON.parse(localStorage.getItem('yd_children') || '[]');
      const ch = kids.find(c => c.name === '도현');
      const quests = JSON.parse(localStorage.getItem('yd_' + ch.id + '_quests') || '[]');
      const ids = quests.map(q => q.id);
      Object.keys(seeds).forEach(dk => {
        ids.forEach(id => localStorage.removeItem('yd_' + ch.id + '_st_' + dk + '_' + id));
        for (let i = 0; i < seeds[dk] && i < ids.length; i++) {
          localStorage.setItem('yd_' + ch.id + '_st_' + dk + '_' + ids[i], 'approved');
        }
      });
      return { childId: ch.id, questCount: ids.length };
    }""", seed_plan)
    quest_count = seed_info["questCount"]
    today_key = today_d.strftime("%Y-%m-%d")
    expected_success = sum(1 for n in seed_plan.values() if n >= quest_count)
    expected_total = sum(seed_plan.values()) + 2  # 오늘 승인 2건
    page.reload(wait_until="domcontentloaded")
    page.wait_for_timeout(900)
    ok(page.is_visible("#boardView"), "달력 준비: 새로고침 후 미션판")
    ok(page.locator("#childTabs .child-tab.active img.tab-photo").count() == 1, "새로고침 → 프로필 사진 탭 유지")
    ok(page.locator("#childTabs .child-tab")
         .nth(1).locator(".tab-emoji").inner_text().strip() == "🐰", "새로고침 → 지민 이모티콘 🐰 유지")
    ok(page.inner_text("#balanceText").strip() == "550원", "새로고침 → 잔액 550원 유지")
    ok(page.inner_text("#doneCount").strip() == "2", "새로고침 → 오늘 승인 2건 유지")
    ok(page.locator("#goalCard.achieved").count() == 1 and "공룡 인형" in page.inner_text("#goalName"), "새로고침 → 장난감 목표 유지")
    ok(page.inner_text("#couponCountBadge").strip() == "2", "새로고침 → 쿠폰 2장 유지")
    page.click("#calendarBtn")
    page.wait_for_timeout(450)
    ok(page.is_visible("#calendarModal.open"), "참 잘했어요 달력 모달 열림")
    month_label = page.inner_text("#calMonthLabel").strip()
    ok(month_label == f"{today_d.year}년 {today_d.month}월", f"달력 현재 달 표시 '{month_label}'")
    summary = page.inner_text("#calSummary").strip()
    ok(summary == f"이번 달 성공 {expected_success}일 · 완료 미션 총 {expected_total}개", f"달력 요약 문구 '{summary}'")
    ok(page.locator("#calGrid .cal-cell.status-full").count() == expected_success, f"전체 완료 날짜 칸 {expected_success}개")
    full_key = past_days[0].strftime("%Y-%m-%d")
    full_cell = page.locator(f'#calGrid .cal-cell[data-date="{full_key}"]')
    ok(full_cell.get_attribute("data-status") == "full" and full_cell.locator(".cal-stamp.stamp-full").inner_text().strip() == "⭐", "전체 완료 날짜 → 황금 별 도장")
    ok(full_cell.locator(".cal-ratio").inner_text().strip() == f"{quest_count}/{quest_count}", "전체 완료 날짜 → 6/6 표시")
    part_key = past_days[1].strftime("%Y-%m-%d")
    part_cell = page.locator(f'#calGrid .cal-cell[data-date="{part_key}"]')
    ok(part_cell.get_attribute("data-status") == "partial" and part_cell.locator(".cal-stamp.stamp-partial").count() == 1, "일부 완료 날짜 → 체크 도장")
    ok(part_cell.locator(".cal-ratio").inner_text().strip() == f"3/{quest_count}", "일부 완료 날짜 → 3/6 표시")
    today_cell = page.locator(f'#calGrid .cal-cell[data-date="{today_key}"]')
    ok(today_cell.get_attribute("data-status") == "partial" and today_cell.locator(".cal-ratio").inner_text().strip() == f"2/{quest_count}" and "today" in (today_cell.get_attribute("class") or ""), "오늘 날짜 → 2/6 체크 도장 · 오늘 강조")
    ok(page.locator("#calGrid .cal-cell.status-none:not(.future)").count() >= 1, "미션 기록 없는 날짜 → 빈 칸")
    tomorrow = today_d + datetime.timedelta(days=1)
    if tomorrow.month == today_d.month:
        fut_cell = page.locator(f'#calGrid .cal-cell[data-date="{tomorrow.strftime("%Y-%m-%d")}"]')
        ok(fut_cell.is_disabled() and "future" in (fut_cell.get_attribute("class") or ""), "다음 날(미래) 셀 비활성")
    # 월 이동 ‹ ›
    prev_month_date = today_d.replace(day=1) - datetime.timedelta(days=1)
    page.click("#calPrevBtn")
    page.wait_for_timeout(250)
    prev_label = page.inner_text("#calMonthLabel").strip()
    ok(prev_label == f"{prev_month_date.year}년 {prev_month_date.month}월", f"‹ 이전 달 이동 '{prev_label}'")
    ok(page.locator("#calGrid .cal-cell.status-full").count() == 0, "이전 달에는 기록 없음 (빈 달력)")
    page.click("#calNextBtn")
    page.wait_for_timeout(250)
    ok(page.inner_text("#calMonthLabel").strip() == month_label, "› 다음 달 → 현재 달 복귀")
    next_month_date = (today_d.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
    page.click("#calNextBtn")
    page.wait_for_timeout(250)
    ok(page.inner_text("#calMonthLabel").strip() == f"{next_month_date.year}년 {next_month_date.month}월", "› 다음 달 이동")
    page.click("#calPrevBtn")
    page.wait_for_timeout(250)
    ok(page.inner_text("#calMonthLabel").strip() == month_label, "‹ 이전 달 → 현재 달 복귀")
    page.wait_for_timeout(600)
    page.screenshot(path=os.path.join(SHOTS, "06-calendar-stamps.png"))
    # 날짜 셀 탭 → 해당 날짜 미션판으로 바로 이동
    page.locator(f'#calGrid .cal-cell[data-date="{part_key}"]').click()
    page.wait_for_timeout(450)
    ok(not page.is_visible("#calendarModal.open"), "날짜 셀 탭 → 달력 닫힘")
    ok("지난 날짜" in page.inner_text("#dateLabel"), "날짜 셀 탭 → 지난 날짜로 이동")
    ok(page.locator(".mission-item.state-approved").count() == 3, "이동한 날짜의 승인 미션 3개 표시")
    ok(page.inner_text("#doneCount").strip() == "3", "이동한 날짜 완료 개수 3")
    page.click("#todayBtn")
    page.wait_for_timeout(300)
    ok(page.inner_text("#doneCount").strip() == "2" and "지난 날짜" not in page.inner_text("#dateLabel"), "오늘 버튼 → 오늘 미션판 복귀")

    # 11) 가족 데이터 삭제
    page.click("#parentBtn")
    page.wait_for_timeout(250)
    enter_pin(page, "5678")
    page.wait_for_timeout(450)
    ok(page.is_visible("#parentModal.open"), "삭제 전 부모님 패널 재진입")
    # ── [v1.2] 사진 지우기 → 이모티콘 복귀 ──
    ok(page.is_visible("#childPhotoClearBtn"), "사진이 있는 아이: '사진 지우기' 버튼 표시")
    page.click("#childPhotoClearBtn")
    page.wait_for_timeout(400)
    ok(page.locator("#childTabs .child-tab.active img.tab-photo").count() == 0 and page.locator("#childTabs .child-tab.active .tab-emoji").inner_text().strip() == "👦", "사진 지우기 → 이모티콘 👦 복귀")
    pr = page.evaluate("""() => { const k = JSON.parse(localStorage.getItem('yd_children')).find(c => c.name === '도현'); return { photo: k.photo || null, avatar: k.avatar }; }""")
    ok(pr["photo"] is None and pr["avatar"] == "👦", f"사진 지우기 → yd_children photo 제거 · avatar 유지 ({pr})")
    ok(page.locator("#childPhotoClearBtn").count() == 1 and not page.is_visible("#childPhotoClearBtn"), "사진 지운 뒤 '사진 지우기' 버튼 숨김")
    page.click("#deleteFamilyBtn")
    page.wait_for_timeout(900)
    ok(page.is_visible("#onboardingView"), "가족 데이터 삭제 → 온보딩으로 복귀")
    left = page.evaluate("Object.keys(localStorage).filter(k => k.indexOf('yd_') === 0).length")
    ok(left == 0, f"가족 데이터 삭제 → yd_ 키 0개 (남은 키 {left}) — 미니 가이드 '봤음'도 초기화")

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

    # ── [v1.2] 가족 코드로 참여 직후에도 3장 미니 가이드 자동 표시 ──
    page.wait_for_timeout(500)
    ok(page.is_visible("#guideModal.open"), "가족 코드 참여 직후에도 3장 미니 가이드 자동 표시")
    ok(page.inner_text("#guideStepText").strip() == "1 / 3" and "미션 체크" in page.inner_text("#guideSlides .guide-slide.active"), "참여 직후 가이드 1장부터 시작")
    page.click("#guideSkipBtn")
    page.wait_for_timeout(300)
    ok(not page.is_visible("#guideModal.open") and page.evaluate("localStorage.getItem('yd_guide_seen')") == "1", "건너뛰기 → 가이드 닫힘 · yd_guide_seen 저장")
    assert_header_single_row(page, ok, "참여 390×844 헤더")

    # 최대 5명까지 추가
    for nm in ["수아", "민준", "서연", "하준"]:
        page.click("#addChildTabBtn")
        page.wait_for_timeout(180)
        page.fill("#addChildName", nm)
        page.click("#addChildConfirmBtn")
        page.wait_for_timeout(300)
    ok(page.locator("#childTabs .child-tab").count() == 5, "아이 5명 탭")
    five = [page.locator("#childTabs .child-tab").nth(i).locator(".tab-emoji").inner_text().strip() for i in range(5)]
    ok(five == ["👦", "👧", "🧒", "👶", "🐶"], f"아이 5명 기본 이모티콘 순서 👦👧🧒👶🐶 — {five}")
    ok(not page.is_enabled("#addChildTabBtn") and "최대 5명" in page.inner_text("#addChildTabBtn"), "5명 도달 → 추가 버튼 비활성")
    ok(page.evaluate("JSON.parse(localStorage.getItem('yd_children')).length") == 5, "yd_children 5명 저장")
    ok(len(errors) == 0, f"참여 흐름 페이지 오류 없음 ({errors[:2]})")
    ctx.close()


def main():
    os.makedirs(SHOTS, exist_ok=True)
    make_fake_avatar_png(FAKE_PNG)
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
