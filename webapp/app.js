/*
  용돈 미션판 — 메인 앱 로직 (바닐라 JS, 외부 프레임워크 없음)

  · 데이터는 전부 localStorage 에 저장 (yd_ 접두사) → 오프라인에서도 100% 동작
  · firebase-config.js 가 설정돼 있으면 sync.js 가 가족 코드별 Firestore 문서와 동기화
  · 다자녀: yd_children 배열(최대 5명) + 아이별 독립 키(yd_<childId>_...)
*/
(function () {
  "use strict";

  // ───────────────────────────── 상수 ─────────────────────────────
  var MAX_CHILDREN = 5;
  var MAX_LEDGER = 5000;
  var PENDING_PUSH_DELAY_MS = 5000;
  var DEFAULT_REWARD_NAME = "유튜브";
  var DEFAULT_REWARD_MIN = 60;          // 평일
  var DEFAULT_REWARD_MIN_WEEKEND = 90;  // 주말
  var CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  var DEFAULT_COUPONS = ["유튜브 30분권", "저녁 메뉴 선택권", "늦잠 쿠폰"];
  var MAX_COUPONS = 30;
  var MAX_BONUS = 100000;
  var GOAL_MIN_WON = 100;
  var GOAL_MAX_WON = 10000000;

  // 아이 프로필 이모티콘 20종 (앞쪽은 아이 얼굴 우선 → 기본 생성 순서)
  var CHILD_AVATARS = [
    "👦", "👧", "🧒", "👶", "🐶", "🐱", "🐰", "🐻", "🐼", "🦊",
    "🐯", "🦁", "🐨", "🐸", "🐥", "🐧", "🦄", "🦕", "🦖", "🐷"
  ];
  var PHOTO_SIZE = 160;       // 프로필 사진 가운데 정사각형 크롭 후 160×160
  var PHOTO_QUALITY = 0.78;   // JPEG 품질 (가볍게 압축해 localStorage 절약)
  var GUIDE_TOTAL = 3;        // 3장 미니 가이드

  var GROUPS = [
    { id: "morning", label: "아침", emoji: "☀️" },
    { id: "study", label: "공부", emoji: "✏️" },
    { id: "evening", label: "저녁", emoji: "🌙" },
    { id: "etc", label: "기타", emoji: "⭐" }
  ];

  function defaultQuests() {
    return [
      { id: "q1", group: "morning", title: "양치·세수·머리감기", won: 100, timerOn: false },
      { id: "q2", group: "morning", title: "아침 밥 잘 먹기", won: 100, timerOn: false },
      { id: "q3", group: "study", title: "책 10분 읽기", won: 100, timerOn: true },
      { id: "q4", group: "study", title: "숙제·공부하기", won: 100, timerOn: true },
      { id: "q5", group: "evening", title: "장난감·책상 정리정돈", won: 100, timerOn: true },
      { id: "q6", group: "evening", title: "제시간에 자기", won: 100, timerOn: false }
    ];
  }

  // ───────────────────────────── 유틸 ─────────────────────────────
  function $(id) { return document.getElementById(id); }
  function pad2(n) { return String(n).padStart(2, "0"); }
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function lsRemove(k) { try { localStorage.removeItem(k); } catch (e) {} }

  function dateKeyOf(d) {
    return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate());
  }
  function getTodayKey() { return dateKeyOf(new Date()); }
  function parseDateKey(key) {
    var p = String(key || getTodayKey()).split("-");
    return new Date(parseInt(p[0], 10), parseInt(p[1], 10) - 1, parseInt(p[2], 10), 12, 0, 0);
  }
  function shiftDateKey(key, delta) {
    var d = parseDateKey(key);
    d.setDate(d.getDate() + delta);
    return dateKeyOf(d);
  }
  function formatKoreanDate(key) {
    var d = parseDateKey(key);
    var days = ["일요일", "월요일", "화요일", "수요일", "목요일", "금요일", "토요일"];
    return (d.getMonth() + 1) + "월 " + d.getDate() + "일 " + days[d.getDay()];
  }
  function shortDate(key) {
    var d = parseDateKey(key);
    return (d.getMonth() + 1) + "/" + d.getDate();
  }
  function isWeekend(key) {
    var day = parseDateKey(key || getTodayKey()).getDay();
    return day === 0 || day === 6;
  }
  function fmtWon(n) { return Number(n || 0).toLocaleString("ko-KR") + "원"; }
  function fmtNum(n) { return Number(n || 0).toLocaleString("ko-KR"); }

  // ───────────────────────────── 상태 ─────────────────────────────
  var realToday = getTodayKey();
  var selectedDate = realToday;
  var pinBuffer = "";
  var pinRevealed = false;
  var editingQuestId = null;
  var bonusKind = "bonus";   // bonus | deduct
  var calYear = null;        // 달력에 보고 있는 달 (연)
  var calMonth = null;       // 달력에 보고 있는 달 (0-based)
  var pendingCreateCode = "";
  var guideIndex = 0;            // 3장 미니 가이드 현재 장 (0~2)
  var addChildAvatar = null;     // 아이 추가 모달에서 고른 이모티콘
  var addChildPhoto = null;      // 아이 추가 모달에서 고른 사진 Data URL
  var timers = {};             // childId|dateKey -> { running, remainingSec }
  var pendingPushTimers = {};  // childId|dateKey|questId -> timeoutId
  var toastTimer = null;
  var bigPopTimer = null;
  var audioCtx = null;

  // ───────────────────────────── 데이터 접근 ─────────────────────────────
  function getFamilyCode() { return (lsGet("yd_family_code") || "").toUpperCase(); }
  function setFamilyCode(c) { lsSet("yd_family_code", String(c || "").toUpperCase()); }
  function getPin() { return lsGet("yd_parent_pin") || ""; }
  function setPin(p) { lsSet("yd_parent_pin", String(p)); }

  function getChildren() {
    try {
      var a = JSON.parse(lsGet("yd_children") || "[]");
      return Array.isArray(a) ? a.filter(function (c) { return c && c.id; }) : [];
    } catch (e) { return []; }
  }
  function saveChildren(list) { lsSet("yd_children", JSON.stringify(list)); }
  function findChild(childId) {
    var list = getChildren();
    for (var i = 0; i < list.length; i++) if (list[i].id === childId) return list[i];
    return null;
  }
  function getActiveChildId() {
    var list = getChildren();
    if (!list.length) return null;
    var id = lsGet("yd_active_child");
    for (var i = 0; i < list.length; i++) if (list[i].id === id) return id;
    return list[0].id;
  }
  function getActiveChild() {
    var id = getActiveChildId();
    return id ? findChild(id) : null;
  }
  function setActiveChild(id) { lsSet("yd_active_child", id); }
  function ck(childId, suffix) { return "yd_" + childId + "_" + suffix; }

  function newChildId() {
    return "c" + Date.now().toString(36) + Math.floor(Math.random() * 46656).toString(36);
  }

  // ── 아이 프로필 (이모티콘 20종 / 사진 Data URL) ──
  function defaultAvatarFor(index) {
    return CHILD_AVATARS[((index % CHILD_AVATARS.length) + CHILD_AVATARS.length) % CHILD_AVATARS.length];
  }
  function childAvatar(ch) {
    if (ch && ch.avatar) return ch.avatar;
    var list = getChildren();
    var idx = 0;
    for (var i = 0; i < list.length; i++) if (ch && list[i].id === ch.id) idx = i;
    return defaultAvatarFor(idx);
  }
  // 예전에 저장된 아이(avatar 없음)는 기본 아이 이모티콘으로 한 번만 바꿔 둔다 (🐷 → 👦 등)
  function ensureChildAvatars() {
    var list = getChildren();
    if (!list.length) return;
    var changed = false;
    var next = list.map(function (c, i) {
      if (!c.avatar) {
        changed = true;
        return Object.assign({}, c, { avatar: defaultAvatarFor(i) });
      }
      return c;
    });
    if (changed) saveChildren(next);
  }
  function updateChildProfile(childId, patch) {
    var list = getChildren().map(function (c) {
      if (c.id !== childId) return c;
      var merged = Object.assign({}, c, patch);
      if (!merged.photo) delete merged.photo;
      if (!merged.avatar) merged.avatar = defaultAvatarFor(0);
      return merged;
    });
    saveChildren(list);
    return findChild(childId);
  }

  function createChild(name, avatar, photo) {
    var id = newChildId();
    var list = getChildren();
    var child = { id: id, name: name, avatar: avatar || defaultAvatarFor(list.length), createdAt: Date.now() };
    if (photo) child.photo = photo;
    list.push(child);
    saveChildren(list);
    lsSet(ck(id, "quests"), JSON.stringify(defaultQuests()));
    lsSet(ck(id, "total_won"), "0");
    lsSet(ck(id, "earned_total"), "0");
    lsSet(ck(id, "spent_total"), "0");
    lsSet(ck(id, "ledger"), "[]");
    lsSet(ck(id, "reward_name"), DEFAULT_REWARD_NAME);
    lsSet(ck(id, "reward_min"), String(DEFAULT_REWARD_MIN));
    lsSet(ck(id, "reward_min_weekend"), String(DEFAULT_REWARD_MIN_WEEKEND));
    lsSet(ck(id, "coupons"), JSON.stringify(DEFAULT_COUPONS.map(function (n, i) {
      return { id: "cp" + (i + 1), name: n, count: 0 };
    })));
    lsSet(ck(id, "coupon_req"), "[]");
    lsSet(ck(id, "coupon_log"), "[]");
    return id;
  }

  // 미션
  function loadQuests(childId) {
    var raw = lsGet(ck(childId, "quests"));
    if (raw) {
      try {
        var a = JSON.parse(raw);
        if (Array.isArray(a)) {
          return a.filter(function (q) { return q && q.id; }).map(function (q) {
            return {
              id: String(q.id),
              group: q.group || "etc",
              title: String(q.title || ""),
              won: Number(q.won || 0),
              timerOn: !!q.timerOn
            };
          });
        }
      } catch (e) {}
    }
    return defaultQuests();
  }
  function saveQuests(childId, list) { lsSet(ck(childId, "quests"), JSON.stringify(list)); }
  function findQuest(childId, questId) {
    var qs = loadQuests(childId);
    for (var i = 0; i < qs.length; i++) if (qs[i].id === questId) return qs[i];
    return null;
  }

  // 상태: none | pending | approved (날짜별 키 → 자정이 지나면 자연스럽게 새 미션판으로 초기화)
  function getStatus(childId, dateKey, questId) {
    return lsGet(ck(childId, "st_" + dateKey + "_" + questId)) || "none";
  }
  function setStatus(childId, dateKey, questId, st) {
    var k = ck(childId, "st_" + dateKey + "_" + questId);
    if (st === "none") lsRemove(k);
    else lsSet(k, st);
  }

  // 잔액·내역
  function loadMoney(childId) {
    var v = parseInt(lsGet(ck(childId, "total_won")), 10);
    return (!isNaN(v) && v >= 0) ? v : 0;
  }
  function loadSpentTotal(childId) {
    var v = parseInt(lsGet(ck(childId, "spent_total")), 10);
    return (!isNaN(v) && v >= 0) ? v : 0;
  }
  function loadEarnedTotal(childId) {
    var v = parseInt(lsGet(ck(childId, "earned_total")), 10);
    var cur = loadMoney(childId);
    var spent = loadSpentTotal(childId);
    if (isNaN(v)) return cur + spent;
    return Math.max(v, cur + spent);
  }
  function loadLedger(childId) {
    try {
      var raw = JSON.parse(lsGet(ck(childId, "ledger")) || "[]");
      if (!Array.isArray(raw)) return [];
      return raw.map(function (it) {
        if (!it || typeof it !== "object") return null;
        if (it.d !== undefined) {
          return { date: String(it.d || ""), type: it.t === "o" ? "out" : "in", amount: Number(it.a || 0), memo: String(it.m || ""), kind: String(it.k || "") };
        }
        return { date: String(it.date || ""), type: it.type === "out" ? "out" : "in", amount: Number(it.amount || 0), memo: String(it.memo || ""), kind: String(it.kind || "") };
      }).filter(Boolean);
    } catch (e) { return []; }
  }
  function stampNow() {
    var d = new Date();
    var days = ["일", "월", "화", "수", "목", "금", "토"];
    return (d.getMonth() + 1) + "/" + d.getDate() + " " + days[d.getDay()] + " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes());
  }
  function pushLedger(childId, type, amount, memo, kind) {
    var raw = [];
    try {
      var p = JSON.parse(lsGet(ck(childId, "ledger")) || "[]");
      if (Array.isArray(p)) raw = p;
    } catch (e) { raw = []; }
    var entry = { d: stampNow(), t: type === "out" ? "o" : "i", a: Number(amount || 0), m: String(memo || "") };
    if (kind) entry.k = String(kind);
    raw.unshift(entry);
    if (raw.length > MAX_LEDGER) raw = raw.slice(0, MAX_LEDGER);
    lsSet(ck(childId, "ledger"), JSON.stringify(raw));
  }

  // 장난감 목표 (아이별)
  function loadGoal(childId) {
    var raw = lsGet(ck(childId, "goal"));
    if (!raw) return null;
    try {
      var g = JSON.parse(raw);
      if (!g || !g.name || !(Number(g.amount) > 0)) return null;
      return { name: String(g.name), amount: Math.floor(Number(g.amount)) };
    } catch (e) { return null; }
  }
  function saveGoal(childId, goal) {
    if (!goal) lsRemove(ck(childId, "goal"));
    else lsSet(ck(childId, "goal"), JSON.stringify({ name: String(goal.name), amount: Math.floor(Number(goal.amount)) }));
  }

  // 보상 쿠폰 (아이별)
  function defaultCoupons() {
    return DEFAULT_COUPONS.map(function (n, i) { return { id: "cp" + (i + 1), name: n, count: 0 }; });
  }
  function loadCoupons(childId) {
    var raw = lsGet(ck(childId, "coupons"));
    if (raw === null) return defaultCoupons();
    try {
      var a = JSON.parse(raw);
      if (!Array.isArray(a)) return [];
      return a.filter(function (c) { return c && c.id; }).map(function (c) {
        return { id: String(c.id), name: String(c.name || ""), count: Math.max(0, parseInt(c.count, 10) || 0) };
      });
    } catch (e) { return []; }
  }
  function saveCoupons(childId, list) { lsSet(ck(childId, "coupons"), JSON.stringify(list)); }
  function couponTotalCount(childId) {
    return loadCoupons(childId).reduce(function (s, c) { return s + (Number(c.count) || 0); }, 0);
  }
  function loadCouponRequests(childId) {
    try {
      var a = JSON.parse(lsGet(ck(childId, "coupon_req")) || "[]");
      if (!Array.isArray(a)) return [];
      return a.filter(function (r) { return r && r.id; }).map(function (r) {
        return { id: String(r.id), ts: Number(r.ts || 0), d: String(r.d || ""), couponId: String(r.couponId || ""), name: String(r.name || "") };
      });
    } catch (e) { return []; }
  }
  function saveCouponRequests(childId, list) { lsSet(ck(childId, "coupon_req"), JSON.stringify(list)); }
  function loadCouponLog(childId) {
    try {
      var a = JSON.parse(lsGet(ck(childId, "coupon_log")) || "[]");
      if (!Array.isArray(a)) return [];
      return a.filter(function (x) { return x && x.act; }).map(function (x) {
        return { id: String(x.id || ""), ts: Number(x.ts || 0), d: String(x.d || ""), name: String(x.name || ""), act: String(x.act || ""), memo: String(x.memo || "") };
      });
    } catch (e) { return []; }
  }
  function pushCouponLog(childId, name, act, memo) {
    var list = loadCouponLog(childId);
    list.unshift({
      id: "cl" + Date.now().toString(36) + Math.floor(Math.random() * 1000).toString(36),
      ts: Date.now(), d: stampNow(), name: String(name || ""), act: String(act || ""), memo: String(memo || "")
    });
    if (list.length > 200) list = list.slice(0, 200);
    lsSet(ck(childId, "coupon_log"), JSON.stringify(list));
  }

  // 보상 타이머 설정
  function loadRewardName(childId) { return lsGet(ck(childId, "reward_name")) || DEFAULT_REWARD_NAME; }
  function loadRewardMinRaw(childId, kind) {
    var key = kind === "weekend" ? "reward_min_weekend" : "reward_min";
    var fallback = kind === "weekend" ? DEFAULT_REWARD_MIN_WEEKEND : DEFAULT_REWARD_MIN;
    var v = parseInt(lsGet(ck(childId, key)), 10);
    return (!isNaN(v) && v >= 5 && v <= 180) ? v : fallback;
  }
  function loadRewardMin(childId, dateKey) {
    return loadRewardMinRaw(childId, isWeekend(dateKey) ? "weekend" : "weekday");
  }

  function timerKey(childId, dateKey) { return childId + "|" + dateKey; }
  function getTimer(childId, dateKey) {
    var k = timerKey(childId, dateKey);
    if (!timers[k]) timers[k] = { running: false, remainingSec: loadRewardMin(childId, dateKey) * 60 };
    return timers[k];
  }
  function isTimerUnlocked(childId, dateKey) {
    if (lsGet(ck(childId, "unlock_" + dateKey)) === "1") return true;
    var qs = loadQuests(childId);
    for (var i = 0; i < qs.length; i++) {
      if (qs[i].timerOn && getStatus(childId, dateKey, qs[i].id) === "approved") return true;
    }
    return false;
  }
  function formatTimer(sec) {
    sec = Math.max(0, sec | 0);
    return pad2(Math.floor(sec / 60)) + ":" + pad2(sec % 60);
  }

  function countPendingForChild(childId, dateKey) {
    var qs = loadQuests(childId);
    var n = 0;
    for (var i = 0; i < qs.length; i++) if (getStatus(childId, dateKey, qs[i].id) === "pending") n++;
    return n;
  }

  // ───────────────────────────── 사운드 / 토스트 / 축하 ─────────────────────────────
  function playTone(kind) {
    try {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!audioCtx) audioCtx = new Ctx();
      if (audioCtx.state === "suspended") audioCtx.resume();
      var notes = kind === "success" ? [523, 659, 784]
        : kind === "alarm" ? [880, 880, 880, 1047]
        : [660, 520];
      var t0 = audioCtx.currentTime;
      notes.forEach(function (freq, idx) {
        var o = audioCtx.createOscillator();
        var g = audioCtx.createGain();
        o.type = "sine";
        o.frequency.value = freq;
        g.gain.setValueAtTime(0.0001, t0 + idx * 0.09);
        g.gain.exponentialRampToValueAtTime(0.12, t0 + idx * 0.09 + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, t0 + idx * 0.09 + 0.16);
        o.connect(g);
        g.connect(audioCtx.destination);
        o.start(t0 + idx * 0.09);
        o.stop(t0 + idx * 0.09 + 0.18);
      });
    } catch (e) {}
  }

  function showToast(msg) {
    var el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("show");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove("show"); }, 2200);
  }

  function showBigPop(icon, text) {
    var el = $("bigPop");
    if (!el) return;
    $("bigPopIcon").textContent = icon || "🎉";
    $("bigPopText").textContent = text || "완료!";
    el.classList.remove("show");
    void el.offsetWidth;
    el.classList.add("show");
    if (bigPopTimer) clearTimeout(bigPopTimer);
    bigPopTimer = setTimeout(function () { el.classList.remove("show"); }, 1550);
  }

  function burstConfetti() {
    var layer = $("confettiLayer");
    if (!layer) return;
    var colors = ["#FFD43B", "#FF8FB1", "#6FCF7F", "#FF922B", "#5EA8FF", "#FFFFFF"];
    for (var i = 0; i < 26; i++) {
      (function (node, delay) {
        node.className = "confetti";
        node.style.left = Math.random() * 100 + "vw";
        node.style.background = colors[i % colors.length];
        node.style.animationDelay = delay + "s";
        node.style.transform = "rotate(" + Math.floor(Math.random() * 180) + "deg)";
        layer.appendChild(node);
        setTimeout(function () { if (node.parentNode) node.parentNode.removeChild(node); }, 1700);
      })(document.createElement("i"), Math.random() * 0.25);
    }
  }

  // ───────────────────────────── 모달 ─────────────────────────────
  function openModal(id) {
    var m = $(id);
    if (!m) return;
    m.classList.add("open");
    m.setAttribute("aria-hidden", "false");
  }
  function closeModal(id) {
    var m = $(id);
    if (!m) return;
    m.classList.remove("open");
    m.setAttribute("aria-hidden", "true");
  }
  function isModalOpen(id) {
    var m = $(id);
    return !!(m && m.classList.contains("open"));
  }

  // ───────────────────────────── 돼지저금통 SVG ─────────────────────────────
  function buildPiggySvg(amount, uid) {
    var totalCoins = Math.floor(Math.max(0, Number(amount || 0)) / 100);
    var shown = Math.min(totalCoins, 24);
    var coinsHtml = "";
    var cols = 6;
    for (var i = 0; i < shown; i++) {
      var row = Math.floor(i / cols);
      var col = i % cols;
      var cx = 36 + col * 11 + (row % 2 === 1 ? 5 : 0);
      var cy = 64 - row * 7.5;
      var isBig = (i + 1) % 10 === 0;
      var fill = isBig ? "#FFD166" : "#FFB703";
      var stroke = isBig ? "#C97A00" : "#B87D00";
      coinsHtml += '<ellipse cx="' + cx + '" cy="' + cy + '" rx="6.2" ry="3.8" fill="' + fill + '" stroke="' + stroke + '" stroke-width="1.2"/>';
    }
    return '<svg viewBox="0 0 120 86" width="100%" height="100%" aria-hidden="true">' +
      '<defs><clipPath id="pigBody-' + uid + '"><ellipse cx="62" cy="46" rx="40" ry="27"/></clipPath></defs>' +
      '<rect x="38" y="66" width="10" height="12" rx="4" fill="#F497B6" stroke="#C24D71" stroke-width="2"/>' +
      '<rect x="74" y="66" width="10" height="12" rx="4" fill="#F497B6" stroke="#C24D71" stroke-width="2"/>' +
      '<path d="M100 42 C109 36, 111 46, 105 49" fill="none" stroke="#C24D71" stroke-width="2.5" stroke-linecap="round"/>' +
      '<path d="M36 26 L44 13 L53 24 Z" fill="#F7A8C2" stroke="#C24D71" stroke-width="2" stroke-linejoin="round"/>' +
      '<ellipse cx="62" cy="46" rx="40" ry="27" fill="#FFF1F5" stroke="#C24D71" stroke-width="2.5"/>' +
      '<g clip-path="url(#pigBody-' + uid + ')">' + coinsHtml + '</g>' +
      '<rect x="52" y="19" width="20" height="4" rx="2" fill="#8E2C4D"/>' +
      '<ellipse cx="22" cy="48" rx="9" ry="11" fill="#F7A8C2" stroke="#C24D71" stroke-width="2.2"/>' +
      '<circle cx="19" cy="46" r="1.6" fill="#8E2C4D"/><circle cx="24" cy="46" r="1.6" fill="#8E2C4D"/>' +
      '<circle cx="38" cy="39" r="2.7" fill="#2A1822"/><circle cx="37" cy="38" r="0.9" fill="#FFFFFF"/>' +
      '<path d="M52 29 C64 25, 80 28, 86 36" fill="none" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round" opacity="0.78"/>' +
      '</svg>';
  }

  // ───────────────────────────── 렌더 ─────────────────────────────
  function renderAll() {
    ensureChildAvatars();
    var hasFamily = !!getFamilyCode() && getChildren().length > 0;
    $("onboardingView").classList.toggle("hidden", hasFamily);
    $("boardView").classList.toggle("hidden", !hasFamily);
    if (!hasFamily) return;

    renderTabs();
    renderHeader();
    renderDateBar();
    renderBoard();
    if (isModalOpen("parentModal")) renderParentPanel();
    if (isModalOpen("moneyModal")) renderMoneyModal();
    if (isModalOpen("calendarModal")) renderCalendar();
    if (isModalOpen("couponModal")) renderCouponModal();
    syncNativeState();
  }

  function renderTabs() {
    var list = getChildren();
    var activeId = getActiveChildId();
    var el = $("childTabs");
    el.innerHTML = "";
    list.forEach(function (ch) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "child-tab" + (ch.id === activeId ? " active" : "");
      b.dataset.childId = ch.id;
      if (ch.photo) {
        // 프로필 사진 → 동그란 원형 사진
        b.classList.add("has-photo");
        var img = document.createElement("img");
        img.className = "tab-photo";
        img.src = ch.photo;
        img.alt = ch.name + " 프로필 사진";
        img.width = 24;
        img.height = 24;
        b.appendChild(img);
      } else {
        var em = document.createElement("span");
        em.className = "tab-emoji";
        em.setAttribute("aria-hidden", "true");
        em.textContent = childAvatar(ch);
        b.appendChild(em);
      }
      var nm = document.createElement("span");
      nm.textContent = ch.name;
      b.appendChild(nm);
      b.addEventListener("click", function () {
        if (ch.id === getActiveChildId()) return;
        setActiveChild(ch.id);
        renderAll();
      });
      el.appendChild(b);
    });
    var add = document.createElement("button");
    add.type = "button";
    add.className = "child-tab-add";
    add.id = "addChildTabBtn";
    add.textContent = list.length >= MAX_CHILDREN ? "최대 5명" : "+ 아이 추가";
    add.disabled = list.length >= MAX_CHILDREN;
    add.addEventListener("click", openAddChildModal);
    el.appendChild(add);
  }

  function renderHeader() {
    var code = getFamilyCode();
    $("familyCodeText").textContent = code;
    $("footCode").textContent = code;
    $("parentCodeText").textContent = code;
  }

  function renderDateBar() {
    var label = $("dateLabel");
    var isToday = selectedDate === realToday;
    label.textContent = formatKoreanDate(selectedDate) + (isToday ? "" : " (지난 날짜)");
    label.classList.toggle("past", !isToday);
    $("nextDayBtn").disabled = selectedDate >= realToday;
    $("todayBtn").classList.toggle("hidden", isToday);
  }

  function renderBoard() {
    var child = getActiveChild();
    if (!child) return;
    var childId = child.id;
    var quests = loadQuests(childId);
    var money = loadMoney(childId);

    $("piggySvgWrap").innerHTML = buildPiggySvg(money, childId);
    $("balanceText").textContent = fmtWon(money);
    $("spentText").textContent = "사용한 돈 " + fmtWon(loadSpentTotal(childId));

    renderGoalCard(childId, money);
    var couponTotal = couponTotalCount(childId);
    var couponBadge = $("couponCountBadge");
    couponBadge.textContent = String(couponTotal);
    couponBadge.classList.toggle("hidden", couponTotal === 0);

    var approved = 0, pending = 0;
    quests.forEach(function (q) {
      var st = getStatus(childId, selectedDate, q.id);
      if (st === "approved") approved++;
      else if (st === "pending") pending++;
    });
    $("doneCount").textContent = approved;
    $("totalCount").textContent = quests.length;
    $("progressFill").style.width = (quests.length ? Math.round((approved / quests.length) * 100) : 0) + "%";

    var hint = $("pendingHint");
    if (pending > 0) {
      hint.textContent = "확인 대기 " + pending + "개 · 부모님께 알려 주세요!";
      hint.classList.add("has-pending");
    } else {
      hint.textContent = approved > 0 ? "오늘 " + approved + "개 미션을 해냈어요!" : "미션을 마치면 눌러서 부모님께 알려요";
      hint.classList.remove("has-pending");
    }
    var badge = $("pendingBadge");
    badge.textContent = pending;
    badge.classList.toggle("hidden", pending === 0);

    renderTimer(childId);
    renderMissions(childId, quests);
  }

  function renderMissions(childId, quests) {
    var wrap = $("missionList");
    wrap.innerHTML = "";
    if (!quests.length) {
      var empty = document.createElement("div");
      empty.className = "empty-missions";
      empty.textContent = "아직 미션이 없어요. 부모님 확인 → 미션 관리에서 추가해 보세요!";
      wrap.appendChild(empty);
      return;
    }
    var knownGroups = {};
    GROUPS.forEach(function (g) { knownGroups[g.id] = true; });
    GROUPS.forEach(function (g) {
      var items = quests.filter(function (q) {
        return (knownGroups[q.group] ? q.group : "etc") === g.id;
      });
      if (!items.length) return;
      var head = document.createElement("div");
      head.className = "group-head";
      var em = document.createElement("span");
      em.className = "group-emoji";
      em.setAttribute("aria-hidden", "true");
      em.textContent = g.emoji;
      var lb = document.createElement("span");
      lb.textContent = g.label;
      var cnt = document.createElement("span");
      cnt.className = "group-count";
      var done = items.filter(function (q) { return getStatus(childId, selectedDate, q.id) === "approved"; }).length;
      cnt.textContent = done + " / " + items.length;
      head.appendChild(em); head.appendChild(lb); head.appendChild(cnt);
      wrap.appendChild(head);
      items.forEach(function (q) { wrap.appendChild(buildMissionEl(childId, q)); });
    });
  }

  function buildMissionEl(childId, q) {
    var st = getStatus(childId, selectedDate, q.id);
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "mission-item state-" + st;
    btn.dataset.questId = q.id;

    var check = document.createElement("span");
    check.className = "mission-check";
    check.setAttribute("aria-hidden", "true");
    check.textContent = st === "approved" ? "✓" : (st === "pending" ? "⏳" : "");

    var info = document.createElement("span");
    info.className = "mission-info";
    var title = document.createElement("span");
    title.className = "mission-title";
    title.textContent = q.title;
    var status = document.createElement("span");
    status.className = "mission-status";
    if (st === "pending") status.textContent = "확인 대기 · 다시 누르면 취소돼요";
    else if (st === "approved") status.textContent = "부모님이 승인했어요";
    else status.textContent = q.timerOn ? "완료하면 보상 시간이 열려요" : "미션을 마치면 눌러요";
    info.appendChild(title);
    info.appendChild(status);

    var won = document.createElement("span");
    won.className = "mission-won";
    won.textContent = fmtWon(q.won);

    btn.appendChild(check);
    btn.appendChild(info);
    btn.appendChild(won);
    btn.addEventListener("click", function () { onMissionTap(childId, q); });
    return btn;
  }

  function renderTimer(childId) {
    var card = $("timerCard");
    var unlocked = isTimerUnlocked(childId, selectedDate);
    var t = getTimer(childId, selectedDate);
    var minutes = loadRewardMin(childId, selectedDate);
    card.classList.toggle("locked", !unlocked);
    card.classList.toggle("unlocked", unlocked && !t.running);
    card.classList.toggle("running", t.running);

    $("rewardNameText").textContent = loadRewardName(childId);
    $("timerRuleText").textContent = "평일 " + loadRewardMinRaw(childId, "weekday") + "분 · 주말 " + loadRewardMinRaw(childId, "weekend") + "분";
    $("timerDisplay").textContent = formatTimer(t.remainingSec);

    var startBtn = $("timerStartBtn");
    startBtn.disabled = !unlocked;
    startBtn.textContent = t.running ? "일시정지" : (t.remainingSec > 0 && t.remainingSec < minutes * 60 ? "계속 하기" : "시작");
    $("timerResetBtn").disabled = !unlocked;

    var dayWord = isWeekend(selectedDate) ? "주말" : "평일";
    var desc;
    if (!unlocked) desc = dayWord + " " + minutes + "분 · 공부 미션을 부모님이 승인하면 열려요!";
    else if (t.running) desc = "타이머가 끝나면 바로 쉬기! ⏰";
    else if (t.remainingSec <= 0) desc = "보상 시간을 다 썼어요! 내일 다시 시작해요";
    else if (t.remainingSec < minutes * 60) desc = "잠깐 멈췄어요 · " + dayWord + " " + minutes + "분";
    else desc = dayWord + " 보상 시간 열림! 시작 버튼을 눌러 주세요";
    $("timerDesc").textContent = desc;
  }

  // ───────────────────────────── 미션 체크 / 5초 유예 푸시 ─────────────────────────────
  function pushTimerKey(childId, dateKey, questId) { return childId + "|" + dateKey + "|" + questId; }
  function cancelPendingPush(childId, dateKey, questId) {
    var k = pushTimerKey(childId, dateKey, questId);
    if (pendingPushTimers[k]) {
      clearTimeout(pendingPushTimers[k]);
      delete pendingPushTimers[k];
    }
  }
  function schedulePendingPush(childId, dateKey, questId, title) {
    cancelPendingPush(childId, dateKey, questId);
    var k = pushTimerKey(childId, dateKey, questId);
    pendingPushTimers[k] = setTimeout(function () {
      delete pendingPushTimers[k];
      // 5초 뒤에도 여전히 '확인 대기'일 때만 부모님 기기로 알림
      if (getStatus(childId, dateKey, questId) !== "pending") return;
      if (dateKey !== getTodayKey()) return;
      var child = findChild(childId);
      var pendingCount = countPendingForChild(childId, dateKey);
      if (window.YDSync && typeof window.YDSync.emitPush === "function") {
        window.YDSync.emitPush({
          childId: childId,
          childName: child ? child.name : "우리 아이",
          questTitle: title,
          pendingCount: pendingCount
        });
      }
      updateBadge();
    }, PENDING_PUSH_DELAY_MS);
  }

  function onMissionTap(childId, q) {
    var st = getStatus(childId, selectedDate, q.id);
    if (st === "approved") {
      showToast("이미 부모님이 승인한 미션이에요");
      return;
    }
    if (st === "pending") {
      cancelPendingPush(childId, selectedDate, q.id);
      setStatus(childId, selectedDate, q.id, "none");
      playTone("tick");
      renderAll();
      showToast("확인 대기를 취소했어요");
      return;
    }
    setStatus(childId, selectedDate, q.id, "pending");
    playTone("tick");
    schedulePendingPush(childId, selectedDate, q.id, q.title);
    renderAll();
    showToast("확인 대기! 부모님이 승인하면 용돈이 쌓여요");
  }

  // ───────────────────────────── 승인 / 반려 / 취소 ─────────────────────────────
  function approveQuest(childId, dateKey, q) {
    if (getStatus(childId, dateKey, q.id) === "approved") return 0;
    cancelPendingPush(childId, dateKey, q.id);
    setStatus(childId, dateKey, q.id, "approved");
    var add = Number(q.won || 0);
    // 잔액을 바꾸기 전에 누적 값을 먼저 읽어 계산한다 (이중 계산 방지)
    var prevMoney = loadMoney(childId);
    var prevEarned = loadEarnedTotal(childId);
    lsSet(ck(childId, "total_won"), String(prevMoney + add));
    lsSet(ck(childId, "earned_total"), String(prevEarned + add));
    pushLedger(childId, "in", add, q.title + (dateKey !== realToday ? " (" + shortDate(dateKey) + ")" : ""));
    if (q.timerOn) {
      lsSet(ck(childId, "unlock_" + dateKey), "1");
      var t = getTimer(childId, dateKey);
      if (!t.running && t.remainingSec <= 0) t.remainingSec = loadRewardMin(childId, dateKey) * 60;
    }
    return add;
  }

  function rejectQuest(childId, dateKey, q) {
    cancelPendingPush(childId, dateKey, q.id);
    setStatus(childId, dateKey, q.id, "none");
    renderAll();
    showToast("'" + q.title + "' 미션을 반려했어요");
  }

  function cancelApprovedQuest(childId, dateKey, q) {
    if (getStatus(childId, dateKey, q.id) !== "approved") return 0;
    setStatus(childId, dateKey, q.id, "none");
    var sub = Number(q.won || 0);
    var prevMoney = loadMoney(childId);
    var prevEarned = loadEarnedTotal(childId);
    var nextMoney = Math.max(0, prevMoney - sub);
    var nextEarned = Math.max(nextMoney + loadSpentTotal(childId), prevEarned - sub);
    lsSet(ck(childId, "total_won"), String(nextMoney));
    lsSet(ck(childId, "earned_total"), String(nextEarned));
    pushLedger(childId, "out", sub, q.title + " 승인 취소" + (dateKey !== realToday ? " (" + shortDate(dateKey) + ")" : ""));
    return sub;
  }

  function handleApproveOne(childId, q) {
    var add = approveQuest(childId, selectedDate, q);
    renderAll();
    playTone("success");
    showBigPop("🎉", "'" + q.title + "' 승인! +" + fmtWon(add));
    burstConfetti();
  }

  function handleApproveAll(childId) {
    var quests = loadQuests(childId);
    var pendings = quests.filter(function (q) { return getStatus(childId, selectedDate, q.id) === "pending"; });
    if (!pendings.length) return;
    var total = 0;
    pendings.forEach(function (q) { total += approveQuest(childId, selectedDate, q); });
    renderAll();
    playTone("success");
    showBigPop("🎉", pendings.length + "개 한번에 승인! +" + fmtWon(total));
    burstConfetti();
  }

  function handleCancelApproval(childId, q) {
    var sub = cancelApprovedQuest(childId, selectedDate, q);
    renderAll();
    showToast("'" + q.title + "' 승인을 취소했어요 (-" + fmtWon(sub) + ")");
  }

  // ───────────────────────────── 부모님 확인 패널 ─────────────────────────────
  function openPinModal() {
    pinBuffer = "";
    updatePinDots();
    openModal("pinModal");
  }
  function updatePinDots() {
    var dots = document.querySelectorAll("#pinDots .pin-dot");
    for (var i = 0; i < dots.length; i++) dots[i].classList.toggle("filled", i < pinBuffer.length);
  }
  function onKeypadKey(key) {
    if (key === "clear") { pinBuffer = ""; updatePinDots(); return; }
    if (key === "back") { pinBuffer = pinBuffer.slice(0, -1); updatePinDots(); return; }
    if (!/^\d$/.test(key)) return;
    if (pinBuffer.length >= 4) return;
    pinBuffer += key;
    updatePinDots();
    if (pinBuffer.length === 4) {
      setTimeout(function () {
        if (pinBuffer.length !== 4) return;
        var saved = getPin();
        if (saved && pinBuffer === saved) {
          pinBuffer = "";
          updatePinDots();
          closeModal("pinModal");
          openParentPanel();
        } else {
          var dotsEl = $("pinDots");
          dotsEl.classList.add("shake");
          setTimeout(function () { dotsEl.classList.remove("shake"); }, 340);
          pinBuffer = "";
          updatePinDots();
          showToast("PIN이 맞지 않아요. 다시 눌러 주세요");
        }
      }, 120);
    }
  }

  function openParentPanel() {
    lsSet("yd_is_parent", "1");
    pinRevealed = false;
    $("pinChangeForm").classList.add("hidden");
    $("pinNewInput").value = "";
    $("pinNewConfirm").value = "";
    $("bonusAmountInput").value = "";
    $("bonusMemoInput").value = "";
    $("bonusError").classList.add("hidden");
    setBonusKind("bonus");
    clearBonusChipActive();
    renderParentPanel();
    refreshNotifyStatus();
    openModal("parentModal");
  }

  function renderParentPanel() {
    var child = getActiveChild();
    if (!child) return;
    var childId = child.id;

    $("parentDateLabel").textContent = formatKoreanDate(selectedDate) + (selectedDate !== realToday ? " · 지난 날짜" : " · 오늘");

    $("pinValue").textContent = pinRevealed ? (getPin() || "••••") : "••••";
    var eye = $("pinEyeBtn");
    eye.textContent = pinRevealed ? "🙈" : "👁";
    eye.classList.toggle("active", pinRevealed);
    eye.setAttribute("aria-label", pinRevealed ? "PIN 숨기기" : "PIN 보기");
    eye.title = pinRevealed ? "PIN 숨기기" : "PIN 보기";

    $("manageChildName").textContent = child.name;
    $("childSettingsName").textContent = child.name;
    $("parentCodeText").textContent = getFamilyCode();
    renderChildAvatarSection(child);

    if (document.activeElement !== $("childNameInput")) $("childNameInput").value = child.name;
    if (document.activeElement !== $("rewardNameInput")) $("rewardNameInput").value = loadRewardName(childId);
    if (document.activeElement !== $("rewardMinInput")) $("rewardMinInput").value = loadRewardMinRaw(childId, "weekday");
    if (document.activeElement !== $("rewardMinWeekendInput")) $("rewardMinWeekendInput").value = loadRewardMinRaw(childId, "weekend");

    var quests = loadQuests(childId);
    var pendings = quests.filter(function (q) { return getStatus(childId, selectedDate, q.id) === "pending"; });
    var approveds = quests.filter(function (q) { return getStatus(childId, selectedDate, q.id) === "approved"; });

    $("pendingCountChip").textContent = pendings.length;
    $("approvedCountChip").textContent = approveds.length;
    $("approveAllBtn").classList.toggle("hidden", pendings.length < 2);

    renderPendingList(childId, pendings);
    renderApprovedList(childId, approveds);
    renderBonusSection(child);
    renderGoalSection(child);
    renderCouponSection(child);
    renderManageList(childId, quests);
  }

  function rowEmpty(el, text) {
    var d = document.createElement("div");
    d.className = "row-empty";
    d.textContent = text;
    el.appendChild(d);
  }

  function renderPendingList(childId, pendings) {
    var el = $("pendingList");
    el.innerHTML = "";
    if (!pendings.length) { rowEmpty(el, "확인 대기 중인 미션이 없어요"); return; }
    pendings.forEach(function (q) {
      var row = document.createElement("div");
      row.className = "pending-row";
      var main = document.createElement("div");
      main.className = "row-main";
      var t = document.createElement("span");
      t.className = "row-title";
      t.textContent = q.title;
      var s = document.createElement("span");
      s.className = "row-sub";
      s.textContent = fmtWon(q.won);
      main.appendChild(t);
      main.appendChild(s);

      var acts = document.createElement("div");
      acts.className = "row-actions";
      var ok = document.createElement("button");
      ok.type = "button";
      ok.className = "btn btn-green btn-sm";
      ok.textContent = "승인";
      ok.addEventListener("click", function () { handleApproveOne(childId, q); });
      var no = document.createElement("button");
      no.type = "button";
      no.className = "btn btn-coral-soft btn-sm";
      no.textContent = "반려";
      no.addEventListener("click", function () { rejectQuest(childId, selectedDate, q); });
      acts.appendChild(ok);
      acts.appendChild(no);

      row.appendChild(main);
      row.appendChild(acts);
      el.appendChild(row);
    });
  }

  function renderApprovedList(childId, approveds) {
    var el = $("approvedList");
    el.innerHTML = "";
    if (!approveds.length) { rowEmpty(el, "이 날짜에 승인된 미션이 아직 없어요"); return; }
    approveds.forEach(function (q) {
      var row = document.createElement("div");
      row.className = "approved-row";
      var main = document.createElement("div");
      main.className = "row-main";
      var t = document.createElement("span");
      t.className = "row-title";
      t.textContent = q.title;
      var s = document.createElement("span");
      s.className = "row-sub";
      s.textContent = "+" + fmtWon(q.won) + " 적립됨";
      main.appendChild(t);
      main.appendChild(s);

      var acts = document.createElement("div");
      acts.className = "row-actions";
      var cancel = document.createElement("button");
      cancel.type = "button";
      cancel.className = "btn btn-soft btn-sm";
      cancel.textContent = "승인 취소";
      cancel.addEventListener("click", function () { handleCancelApproval(childId, q); });
      acts.appendChild(cancel);

      row.appendChild(main);
      row.appendChild(acts);
      el.appendChild(row);
    });
  }

  function renderManageList(childId, quests) {
    var el = $("manageQuestList");
    el.innerHTML = "";
    if (!quests.length) { rowEmpty(el, "미션이 없어요. '+ 미션 추가'로 만들어 보세요"); return; }
    var groupLabel = {};
    GROUPS.forEach(function (g) { groupLabel[g.id] = g.label; });
    quests.forEach(function (q) {
      var row = document.createElement("div");
      row.className = "manage-row";
      var main = document.createElement("div");
      main.className = "row-main";
      var t = document.createElement("span");
      t.className = "row-title";
      t.textContent = q.title;
      var s = document.createElement("span");
      s.className = "row-sub";
      var subText = (groupLabel[q.group] || "기타") + " · " + fmtWon(q.won);
      if (q.timerOn) subText += " · ⏰";
      s.textContent = subText;
      main.appendChild(t);
      main.appendChild(s);

      var acts = document.createElement("div");
      acts.className = "row-actions";
      var edit = document.createElement("button");
      edit.type = "button";
      edit.className = "btn btn-soft btn-sm";
      edit.textContent = "수정";
      edit.addEventListener("click", function () { openQuestModal(q); });
      var del = document.createElement("button");
      del.type = "button";
      del.className = "btn btn-coral-soft btn-sm";
      del.textContent = "삭제";
      del.addEventListener("click", function () { deleteQuest(q); });
      acts.appendChild(edit);
      acts.appendChild(del);

      row.appendChild(main);
      row.appendChild(acts);
      el.appendChild(row);
    });
  }

  function togglePinReveal() {
    pinRevealed = !pinRevealed;
    $("pinValue").textContent = pinRevealed ? (getPin() || "••••") : "••••";
    var eye = $("pinEyeBtn");
    eye.textContent = pinRevealed ? "🙈" : "👁";
    eye.classList.toggle("active", pinRevealed);
    eye.setAttribute("aria-label", pinRevealed ? "PIN 숨기기" : "PIN 보기");
    eye.title = pinRevealed ? "PIN 숨기기" : "PIN 보기";
  }

  function savePinChange() {
    var v = $("pinNewInput").value.trim();
    var v2 = $("pinNewConfirm").value.trim();
    if (!/^\d{4}$/.test(v)) { showToast("새 PIN은 숫자 4자리로 입력해 주세요"); return; }
    if (v !== v2) { showToast("새 PIN이 서로 달라요"); return; }
    setPin(v);
    $("pinNewInput").value = "";
    $("pinNewConfirm").value = "";
    $("pinChangeForm").classList.add("hidden");
    pinRevealed = false;
    renderParentPanel();
    showToast("부모님 PIN을 바꿨어요!");
  }

  function saveRewardSettings() {
    var child = getActiveChild();
    if (!child) return;
    var name = $("rewardNameInput").value.trim() || DEFAULT_REWARD_NAME;
    var wk = parseInt($("rewardMinInput").value, 10);
    var we = parseInt($("rewardMinWeekendInput").value, 10);
    if (isNaN(wk) || wk < 5 || wk > 180 || isNaN(we) || we < 5 || we > 180) {
      showToast("5~180분 사이로 입력해 주세요");
      return;
    }
    lsSet(ck(child.id, "reward_name"), name);
    lsSet(ck(child.id, "reward_min"), String(wk));
    lsSet(ck(child.id, "reward_min_weekend"), String(we));
    var t = getTimer(child.id, selectedDate);
    if (!t.running) t.remainingSec = loadRewardMin(child.id, selectedDate) * 60;
    renderAll();
    showToast("저장! 평일 " + wk + "분 · 주말 " + we + "분 · " + name);
  }

  function saveChildName() {
    var child = getActiveChild();
    if (!child) return;
    var name = $("childNameInput").value.trim();
    if (!name) { showToast("아이 이름을 입력해 주세요"); return; }
    var list = getChildren().map(function (c) {
      return c.id === child.id ? Object.assign({}, c, { name: name }) : c;
    });
    saveChildren(list);
    renderAll();
    showToast("아이 이름을 저장했어요");
  }

  // ───────────────────────────── 장난감 목표 게이지 ─────────────────────────────
  function calcGoalPct(balance, amount) {
    if (!(amount > 0)) return 0;
    return Math.max(0, Math.min(100, Math.floor((balance / amount) * 100)));
  }
  function applyGoalView(box, els, goal, money) {
    if (!goal) {
      box.classList.remove("achieved");
      els.name.textContent = "";
      els.name.classList.add("hidden");
      els.fill.style.width = "0%";
      els.fill.parentNode.classList.add("hidden");
      els.figures.textContent = "";
      els.figures.classList.add("hidden");
      els.pct.textContent = "";
      els.achieved.textContent = "";
      els.achieved.classList.add("hidden");
      els.empty.classList.remove("hidden");
      return;
    }
    var pct = calcGoalPct(money, goal.amount);
    var achieved = money >= goal.amount;
    box.classList.toggle("achieved", achieved);
    els.empty.classList.add("hidden");
    els.name.textContent = goal.name;
    els.name.classList.remove("hidden");
    els.fill.parentNode.classList.remove("hidden");
    els.fill.style.width = pct + "%";
    els.figures.textContent = fmtNum(money) + " / " + fmtWon(goal.amount) + " · " + pct + "%";
    els.figures.classList.remove("hidden");
    els.pct.textContent = pct + "%";
    if (achieved) {
      els.achieved.textContent = "🎉 목표 달성! " + goal.name + " " + fmtWon(goal.amount) + " 모았어요!";
      els.achieved.classList.remove("hidden");
    } else {
      els.achieved.textContent = "";
      els.achieved.classList.add("hidden");
    }
  }
  function renderGoalCard(childId, money) {
    applyGoalView($("goalCard"), {
      name: $("goalName"), fill: $("goalFill"), figures: $("goalFigures"),
      pct: $("goalPct"), achieved: $("goalAchieved"), empty: $("goalEmpty")
    }, loadGoal(childId), money);
  }
  function renderCouponGoal(childId) {
    applyGoalView($("couponGoalBox"), {
      name: $("cgName"), fill: $("cgFill"), figures: $("cgFigures"),
      pct: $("cgPct"), achieved: $("cgAchieved"), empty: $("cgEmpty")
    }, loadGoal(childId), loadMoney(childId));
  }
  function renderGoalSection(child) {
    var childId = child.id;
    $("goalChildName").textContent = child.name;
    var goal = loadGoal(childId);
    if (document.activeElement !== $("goalNameInput")) $("goalNameInput").value = goal ? goal.name : "";
    if (document.activeElement !== $("goalAmountInput")) $("goalAmountInput").value = goal ? goal.amount : "";
    $("goalClearBtn").classList.toggle("hidden", !goal);
    $("goalCurrentText").textContent = goal
      ? ("현재 목표: " + goal.name + " · " + fmtWon(goal.amount) + " (" + calcGoalPct(loadMoney(childId), goal.amount) + "%)")
      : "아직 목표가 없어요";
  }
  function saveGoalFromPanel() {
    var child = getActiveChild();
    if (!child) return;
    var name = $("goalNameInput").value.trim();
    var amtRaw = String($("goalAmountInput").value).trim();
    var amount = parseInt(amtRaw, 10);
    if (!name) { showToast("목표 이름을 입력해 주세요 (예: 레고 세트)"); return; }
    if (!amtRaw || isNaN(amount) || amount < GOAL_MIN_WON || amount > GOAL_MAX_WON) {
      showToast("목표 금액은 " + fmtWon(GOAL_MIN_WON) + "~" + fmtWon(GOAL_MAX_WON) + " 사이로 입력해 주세요");
      return;
    }
    saveGoal(child.id, { name: name, amount: amount });
    renderAll();
    showToast("장난감 목표를 저장했어요: " + name + " " + fmtWon(amount));
  }
  function clearGoalFromPanel() {
    var child = getActiveChild();
    if (!child) return;
    saveGoal(child.id, null);
    renderAll();
    showToast("장난감 목표를 지웠어요");
  }

  // ───────────────────────────── 월간 '참 잘했어요' 도장 달력 ─────────────────────────────
  function openCalendar() {
    if (!getActiveChild()) return;
    var base = parseDateKey(selectedDate);
    calYear = base.getFullYear();
    calMonth = base.getMonth();
    renderCalendar();
    openModal("calendarModal");
  }
  function shiftCalendarMonth(delta) {
    if (calYear === null || calMonth === null) return;
    var d = new Date(calYear, calMonth + delta, 1, 12, 0, 0);
    calYear = d.getFullYear();
    calMonth = d.getMonth();
    renderCalendar();
  }
  function computeDayStatus(childId, quests, dateKey) {
    var total = quests.length;
    var done = 0;
    for (var i = 0; i < quests.length; i++) {
      if (getStatus(childId, dateKey, quests[i].id) === "approved") done++;
    }
    return { total: total, done: done };
  }
  function renderCalendar() {
    var child = getActiveChild();
    if (!child || calYear === null || calMonth === null) return;
    var childId = child.id;
    var quests = loadQuests(childId);
    $("calMonthLabel").textContent = calYear + "년 " + (calMonth + 1) + "월";
    var grid = $("calGrid");
    grid.innerHTML = "";
    var firstDow = new Date(calYear, calMonth, 1).getDay();
    var daysInMonth = new Date(calYear, calMonth + 1, 0).getDate();
    for (var b = 0; b < firstDow; b++) {
      var blank = document.createElement("div");
      blank.className = "cal-cell blank";
      grid.appendChild(blank);
    }
    var successDays = 0, doneMissions = 0;
    for (var day = 1; day <= daysInMonth; day++) {
      var dk = calYear + "-" + pad2(calMonth + 1) + "-" + pad2(day);
      var st = computeDayStatus(childId, quests, dk);
      var isFuture = dk > realToday;
      var isToday = dk === realToday;
      var status = "none";
      if (!isFuture && st.total > 0 && st.done > 0 && st.done >= st.total) {
        status = "full";
        successDays++;
        doneMissions += st.done;
      } else if (!isFuture && st.done > 0) {
        status = "partial";
        doneMissions += st.done;
      }
      var cls = "cal-cell status-" + status + (isFuture ? " future" : "") + (isToday ? " today" : "");
      var cell = document.createElement("button");
      cell.type = "button";
      cell.className = cls;
      cell.dataset.date = dk;
      cell.dataset.status = status;
      cell.dataset.done = String(st.done);
      cell.dataset.total = String(st.total);
      if (isFuture) cell.disabled = true;
      var num = document.createElement("span");
      num.className = "cal-day";
      num.textContent = String(day);
      cell.appendChild(num);
      var stamp = document.createElement("span");
      stamp.className = "cal-stamp";
      if (status === "full") {
        stamp.classList.add("stamp-full");
        stamp.textContent = "⭐";
        stamp.title = "참 잘했어요";
      } else if (status === "partial") {
        stamp.classList.add("stamp-partial");
        stamp.textContent = "✓";
      }
      cell.appendChild(stamp);
      var ratio = document.createElement("span");
      ratio.className = "cal-ratio";
      if (status !== "none") ratio.textContent = st.done + "/" + st.total;
      cell.appendChild(ratio);
      if (!isFuture) {
        (function (key) {
          cell.addEventListener("click", function () { jumpToDate(key); });
        })(dk);
      }
      grid.appendChild(cell);
    }
    $("calSummary").innerHTML = "이번 달 성공 <b>" + successDays + "일</b> · 완료 미션 총 <b>" + doneMissions + "개</b>";
  }
  function jumpToDate(dateKey) {
    if (dateKey > realToday) return;
    selectedDate = dateKey;
    closeModal("calendarModal");
    renderAll();
    showToast(formatKoreanDate(dateKey) + " 미션판으로 이동했어요");
  }

  // ───────────────────────────── 보상 쿠폰함 (아이 화면) ─────────────────────────────
  function openCouponModal() {
    if (!getActiveChild()) return;
    renderCouponModal();
    openModal("couponModal");
  }
  function renderCouponModal() {
    var child = getActiveChild();
    if (!child) return;
    var childId = child.id;
    $("couponModalTitle").textContent = "🎟️ " + child.name + " 보상 쿠폰함";
    renderCouponGoal(childId);
    var coupons = loadCoupons(childId);
    var reqs = loadCouponRequests(childId);
    var listEl = $("couponList");
    listEl.innerHTML = "";
    if (!coupons.length) {
      rowEmpty(listEl, "아직 쿠폰이 없어요. 부모님이 쿠폰을 만들어 주시면 여기에 보여요!");
    } else {
      coupons.forEach(function (c) {
        var row = document.createElement("div");
        row.className = "coupon-row" + (c.count > 0 ? "" : " empty");
        row.dataset.couponId = c.id;
        var info = document.createElement("div");
        info.className = "coupon-info";
        var nm = document.createElement("span");
        nm.className = "coupon-name";
        nm.textContent = c.name;
        var cnt = document.createElement("span");
        cnt.className = "coupon-count";
        cnt.textContent = "보유 " + c.count + "장";
        info.appendChild(nm);
        info.appendChild(cnt);
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-green btn-sm coupon-use-btn";
        var pending = reqs.some(function (r) { return r.couponId === c.id; });
        if (pending) { btn.disabled = true; btn.textContent = "요청 중"; }
        else if (c.count <= 0) { btn.disabled = true; btn.textContent = "사용 요청"; }
        else { btn.textContent = "사용 요청"; }
        btn.addEventListener("click", function () { requestCouponUse(childId, c.id); });
        row.appendChild(info);
        row.appendChild(btn);
        listEl.appendChild(row);
      });
    }
    var logEl = $("couponLog");
    logEl.innerHTML = "";
    var log = loadCouponLog(childId);
    if (!log.length) {
      rowEmpty(logEl, "아직 쿠폰 내역이 없어요");
    } else {
      var actLabel = { issue: "발급", use: "사용 완료", request: "사용 요청", deny: "요청 거절" };
      log.slice(0, 30).forEach(function (it) {
        var row = document.createElement("div");
        row.className = "coupon-log-row act-" + it.act;
        var left = document.createElement("div");
        left.className = "coupon-log-left";
        var nm = document.createElement("span");
        nm.className = "coupon-log-name";
        nm.textContent = it.name;
        var dt = document.createElement("span");
        dt.className = "coupon-log-date";
        dt.textContent = it.d;
        left.appendChild(nm);
        left.appendChild(dt);
        var chip = document.createElement("span");
        chip.className = "coupon-log-chip act-" + it.act;
        chip.textContent = actLabel[it.act] || it.act;
        row.appendChild(left);
        row.appendChild(chip);
        logEl.appendChild(row);
      });
    }
  }
  function requestCouponUse(childId, couponId) {
    var coupons = loadCoupons(childId);
    var target = null;
    coupons.forEach(function (x) { if (x.id === couponId) target = x; });
    if (!target) return;
    if (target.count <= 0) { showToast("보유한 쿠폰이 없어요"); return; }
    var reqs = loadCouponRequests(childId);
    if (reqs.some(function (r) { return r.couponId === couponId; })) {
      showToast("이미 사용 요청을 보냈어요");
      return;
    }
    reqs.push({
      id: "cr" + Date.now().toString(36) + Math.floor(Math.random() * 1000).toString(36),
      ts: Date.now(), d: stampNow(), couponId: couponId, name: target.name
    });
    saveCouponRequests(childId, reqs);
    pushCouponLog(childId, target.name, "request", "");
    playTone("tick");
    renderAll();
    showToast("부모님께 '" + target.name + "' 사용 요청을 보냈어요!");
  }

  // ───────────────────────────── 보상 쿠폰 관리 (부모님 패널) ─────────────────────────────
  function renderCouponSection(child) {
    var childId = child.id;
    $("couponChildName").textContent = child.name;
    var coupons = loadCoupons(childId);
    var reqs = loadCouponRequests(childId);
    var reqEl = $("couponReqList");
    reqEl.innerHTML = "";
    if (reqs.length) {
      var head = document.createElement("div");
      head.className = "coupon-req-head";
      head.textContent = "🎟️ 사용 요청 " + reqs.length + "건";
      reqEl.appendChild(head);
      reqs.forEach(function (r) {
        var row = document.createElement("div");
        row.className = "coupon-req-row";
        row.dataset.reqId = r.id;
        var main = document.createElement("div");
        main.className = "row-main";
        var t = document.createElement("span");
        t.className = "row-title";
        t.textContent = r.name;
        var s = document.createElement("span");
        s.className = "row-sub";
        s.textContent = "사용 요청 · " + r.d;
        main.appendChild(t);
        main.appendChild(s);
        var acts = document.createElement("div");
        acts.className = "row-actions";
        var ok = document.createElement("button");
        ok.type = "button";
        ok.className = "btn btn-green btn-sm";
        ok.textContent = "승인";
        ok.addEventListener("click", function () { approveCouponRequest(childId, r.id); });
        var no = document.createElement("button");
        no.type = "button";
        no.className = "btn btn-coral-soft btn-sm";
        no.textContent = "거절";
        no.addEventListener("click", function () { denyCouponRequest(childId, r.id); });
        acts.appendChild(ok);
        acts.appendChild(no);
        row.appendChild(main);
        row.appendChild(acts);
        reqEl.appendChild(row);
      });
    } else {
      rowEmpty(reqEl, "아이의 사용 요청이 아직 없어요");
    }

    var listEl = $("couponManageList");
    listEl.innerHTML = "";
    if (!coupons.length) {
      rowEmpty(listEl, "쿠폰이 없어요. 아래에서 새 쿠폰을 추가해 보세요");
    } else {
      coupons.forEach(function (c) {
        var row = document.createElement("div");
        row.className = "coupon-manage-row";
        row.dataset.couponId = c.id;
        var main = document.createElement("div");
        main.className = "row-main";
        var t = document.createElement("span");
        t.className = "row-title";
        t.textContent = c.name;
        var s = document.createElement("span");
        s.className = "row-sub";
        s.textContent = "보유 " + c.count + "장";
        main.appendChild(t);
        main.appendChild(s);
        var acts = document.createElement("div");
        acts.className = "row-actions";
        var issue = document.createElement("button");
        issue.type = "button";
        issue.className = "btn btn-green btn-sm";
        issue.textContent = "+1 발급";
        issue.addEventListener("click", function () { issueCoupon(childId, c.id); });
        var use = document.createElement("button");
        use.type = "button";
        use.className = "btn btn-soft btn-sm";
        use.textContent = "사용";
        if (c.count <= 0) use.disabled = true;
        use.addEventListener("click", function () { useCouponDirect(childId, c.id); });
        var del = document.createElement("button");
        del.type = "button";
        del.className = "btn btn-coral-soft btn-sm";
        del.textContent = "삭제";
        del.addEventListener("click", function () { deleteCoupon(childId, c.id); });
        acts.appendChild(issue);
        acts.appendChild(use);
        acts.appendChild(del);
        row.appendChild(main);
        row.appendChild(acts);
        listEl.appendChild(row);
      });
    }
  }
  function issueCoupon(childId, couponId) {
    var coupons = loadCoupons(childId);
    var found = null;
    coupons = coupons.map(function (c) {
      if (c.id === couponId) { found = { id: c.id, name: c.name, count: c.count + 1 }; return found; }
      return c;
    });
    if (!found) return;
    saveCoupons(childId, coupons);
    pushCouponLog(childId, found.name, "issue", "");
    playTone("tick");
    renderAll();
    showToast("'" + found.name + "' 1장 발급! (보유 " + found.count + "장)");
  }
  function useCouponDirect(childId, couponId) {
    var coupons = loadCoupons(childId);
    var ok = false, nm = "", left = 0;
    coupons = coupons.map(function (c) {
      if (c.id === couponId && c.count > 0) { ok = true; nm = c.name; left = c.count - 1; return { id: c.id, name: c.name, count: c.count - 1 }; }
      return c;
    });
    if (!ok) { showToast("남은 쿠폰이 없어요"); return; }
    saveCoupons(childId, coupons);
    pushCouponLog(childId, nm, "use", "");
    playTone("success");
    renderAll();
    showToast("'" + nm + "' 사용 처리했어요 (보유 " + left + "장)");
  }
  function deleteCoupon(childId, couponId) {
    var coupons = loadCoupons(childId);
    var target = null;
    coupons.forEach(function (c) { if (c.id === couponId) target = c; });
    if (!target) return;
    if (!window.confirm("'" + target.name + "' 쿠폰을 삭제할까요? 남은 쿠폰과 사용 요청도 함께 지워져요.")) return;
    saveCoupons(childId, coupons.filter(function (c) { return c.id !== couponId; }));
    saveCouponRequests(childId, loadCouponRequests(childId).filter(function (r) { return r.couponId !== couponId; }));
    renderAll();
    showToast("'" + target.name + "' 쿠폰을 삭제했어요");
  }
  function addCouponFromPanel() {
    var child = getActiveChild();
    if (!child) return;
    var name = $("couponAddInput").value.trim();
    if (!name) { showToast("새 쿠폰 이름을 입력해 주세요"); return; }
    var coupons = loadCoupons(child.id);
    if (coupons.some(function (c) { return c.name === name; })) { showToast("같은 이름의 쿠폰이 이미 있어요"); return; }
    if (coupons.length >= MAX_COUPONS) { showToast("쿠폰은 최대 " + MAX_COUPONS + "종까지 만들 수 있어요"); return; }
    coupons.push({ id: "cp" + Date.now().toString(36) + Math.floor(Math.random() * 1000).toString(36), name: name, count: 0 });
    saveCoupons(child.id, coupons);
    $("couponAddInput").value = "";
    renderAll();
    showToast("'" + name + "' 쿠폰을 추가했어요!");
  }
  function approveCouponRequest(childId, reqId) {
    var reqs = loadCouponRequests(childId);
    var req = null;
    reqs.forEach(function (r) { if (r.id === reqId) req = r; });
    if (!req) return;
    var coupons = loadCoupons(childId);
    var c = null;
    coupons.forEach(function (x) { if (x.id === req.couponId) c = x; });
    if (!c) { showToast("쿠폰을 찾을 수 없어요"); return; }
    if (c.count <= 0) { showToast("남은 쿠폰이 없어요. 먼저 +1 발급을 해 주세요"); return; }
    c.count -= 1;
    saveCoupons(childId, coupons);
    saveCouponRequests(childId, reqs.filter(function (r) { return r.id !== reqId; }));
    pushCouponLog(childId, c.name, "use", "");
    playTone("success");
    renderAll();
    showBigPop("🎟️", "'" + c.name + "' 사용 승인!");
    burstConfetti();
    showToast("'" + c.name + "' 사용 요청을 승인했어요 (보유 " + c.count + "장)");
  }
  function denyCouponRequest(childId, reqId) {
    var reqs = loadCouponRequests(childId);
    var req = null;
    reqs.forEach(function (r) { if (r.id === reqId) req = r; });
    if (!req) return;
    saveCouponRequests(childId, reqs.filter(function (r) { return r.id !== reqId; }));
    pushCouponLog(childId, req.name, "deny", "");
    renderAll();
    showToast("'" + req.name + "' 사용 요청을 거절했어요");
  }

  // ───────────────────────────── 빠른 보너스 / 차감 ─────────────────────────────
  function setBonusKind(kind) {
    bonusKind = kind === "deduct" ? "deduct" : "bonus";
    $("bonusKindBonus").classList.toggle("active", bonusKind === "bonus");
    $("bonusKindDeduct").classList.toggle("active", bonusKind === "deduct");
  }
  function clearBonusChipActive() {
    var chips = document.querySelectorAll("#bonusQuick .bonus-chip");
    for (var i = 0; i < chips.length; i++) chips[i].classList.remove("active");
  }
  function renderBonusSection(child) {
    $("bonusBalanceHint").textContent = "현재 " + child.name + " 잔액 " + fmtWon(loadMoney(child.id));
    $("bonusKindBonus").classList.toggle("active", bonusKind === "bonus");
    $("bonusKindDeduct").classList.toggle("active", bonusKind === "deduct");
  }
  function applyBonusDeduct() {
    var child = getActiveChild();
    if (!child) return;
    var err = $("bonusError");
    err.classList.add("hidden");
    var amtRaw = String($("bonusAmountInput").value).trim();
    var amt = parseInt(amtRaw, 10);
    var memo = $("bonusMemoInput").value.trim();
    function fail(msg) {
      err.textContent = msg;
      err.classList.remove("hidden");
      showToast(msg);
    }
    if (!amtRaw || isNaN(amt) || amt <= 0) return fail("금액을 1원 이상 입력해 주세요");
    if (amt > MAX_BONUS) return fail("한 번에 " + fmtWon(MAX_BONUS) + "까지 입력할 수 있어요");
    var childId = child.id;
    if (bonusKind === "bonus") {
      var prevMoney = loadMoney(childId);
      var prevEarned = loadEarnedTotal(childId);
      lsSet(ck(childId, "total_won"), String(prevMoney + amt));
      lsSet(ck(childId, "earned_total"), String(prevEarned + amt));
      pushLedger(childId, "in", amt, memo || "보너스", "bonus");
      playTone("success");
      $("bonusAmountInput").value = "";
      $("bonusMemoInput").value = "";
      setBonusKind("bonus");
      clearBonusChipActive();
      renderAll();
      showBigPop("🎁", "'" + child.name + "' 보너스 +" + fmtWon(amt));
      burstConfetti();
      showToast("보너스 +" + fmtWon(amt) + " 반영!" + (memo ? " (" + memo + ")" : ""));
    } else {
      var money = loadMoney(childId);
      var actual = Math.min(amt, money);
      if (actual <= 0) return fail("잔액이 0원이라 차감할 수 없어요");
      lsSet(ck(childId, "total_won"), String(money - actual));
      lsSet(ck(childId, "spent_total"), String(loadSpentTotal(childId) + actual));
      pushLedger(childId, "out", actual, memo || "차감", "deduct");
      playTone("tick");
      $("bonusAmountInput").value = "";
      $("bonusMemoInput").value = "";
      setBonusKind("bonus");
      clearBonusChipActive();
      renderAll();
      showBigPop("➖", "'" + child.name + "' 차감 -" + fmtWon(actual));
      showToast(actual < amt
        ? ("잔액이 부족해 " + fmtWon(actual) + "만 차감했어요")
        : ("차감 -" + fmtWon(actual) + " 반영!" + (memo ? " (" + memo + ")" : "")));
    }
  }

  // ───────────────────────────── 미션 추가/수정/삭제 ─────────────────────────────
  function showQuestError(msg) {
    var el = $("questFormError");
    el.textContent = msg;
    el.classList.remove("hidden");
  }

  function openQuestModal(quest) {
    editingQuestId = quest ? quest.id : null;
    $("questModalTitle").textContent = quest ? "미션 수정" : "미션 추가";
    $("questTitleInput").value = quest ? quest.title : "";
    $("questWonInput").value = quest ? quest.won : 100;
    var knownGroups = GROUPS.some(function (g) { return quest && g.id === quest.group; });
    $("questGroupSelect").value = quest ? (knownGroups ? quest.group : "etc") : "study";
    $("questTimerCheck").checked = quest ? !!quest.timerOn : false;
    $("questFormError").classList.add("hidden");
    $("questDeleteBtn").classList.toggle("hidden", !quest);
    openModal("questModal");
    setTimeout(function () { try { $("questTitleInput").focus(); } catch (e) {} }, 150);
  }

  function saveQuestFromModal() {
    var child = getActiveChild();
    if (!child) return;
    var title = $("questTitleInput").value.trim();
    var wonRaw = String($("questWonInput").value).trim();
    var won = wonRaw === "" ? 100 : parseInt(wonRaw, 10);
    var group = $("questGroupSelect").value;
    var timerOn = $("questTimerCheck").checked;
    if (!title) { showQuestError("미션 이름을 입력해 주세요"); return; }
    if (isNaN(won) || won < 0 || won > 100000) { showQuestError("금액은 0원~100,000원 사이로 입력해 주세요"); return; }

    var list = loadQuests(child.id);
    var wasEditing = !!editingQuestId;
    if (editingQuestId) {
      var found = false;
      list = list.map(function (q) {
        if (q.id !== editingQuestId) return q;
        found = true;
        return { id: q.id, group: group, title: title, won: won, timerOn: timerOn };
      });
      if (!found) { showQuestError("수정할 미션을 찾을 수 없어요"); return; }
    } else {
      list.push({
        id: "q" + Date.now().toString(36) + Math.floor(Math.random() * 1000).toString(36),
        group: group,
        title: title,
        won: won,
        timerOn: timerOn
      });
    }
    saveQuests(child.id, list);
    editingQuestId = null;
    closeModal("questModal");
    renderAll();
    showToast(wasEditing ? "미션을 수정했어요" : "새 미션을 추가했어요!");
  }

  function deleteQuest(quest) {
    var child = getActiveChild();
    if (!child || !quest) return;
    if (!window.confirm("'" + quest.title + "' 미션을 삭제할까요?")) return;
    var list = loadQuests(child.id).filter(function (q) { return q.id !== quest.id; });
    saveQuests(child.id, list);
    renderAll();
    showToast("미션을 삭제했어요");
  }

  // ───────────────────────────── 아이 추가 ─────────────────────────────
  function openAddChildModal() {
    if (getChildren().length >= MAX_CHILDREN) {
      showToast("아이는 최대 5명까지 추가할 수 있어요");
      return;
    }
    $("addChildName").value = "";
    $("addChildError").classList.add("hidden");
    addChildAvatar = defaultAvatarFor(getChildren().length);
    addChildPhoto = null;
    try { $("addChildPhotoInput").value = ""; } catch (e) {}
    renderAddChildAvatarUi();
    openModal("addChildModal");
    setTimeout(function () { try { $("addChildName").focus(); } catch (e) {} }, 150);
  }
  function addChildFromModal() {
    var name = $("addChildName").value.trim();
    var err = $("addChildError");
    function fail(msg) { err.textContent = msg; err.classList.remove("hidden"); }
    if (!name) return fail("아이 이름을 입력해 주세요");
    var list = getChildren();
    if (list.length >= MAX_CHILDREN) return fail("아이는 최대 5명까지 추가할 수 있어요");
    if (list.some(function (c) { return c.name === name; })) return fail("같은 이름의 아이가 이미 있어요");
    var id = createChild(name, addChildAvatar, addChildPhoto);
    addChildAvatar = null;
    addChildPhoto = null;
    setActiveChild(id);
    closeModal("addChildModal");
    renderAll();
    playTone("success");
    showToast("'" + name + "' 미션판을 만들었어요!");
  }

  // ───────────────────────────── 용돈 내역 / 사용 ─────────────────────────────
  function openMoneyModal() {
    if (!getActiveChild()) return;
    renderMoneyModal();
    openModal("moneyModal");
  }
  function renderMoneyModal() {
    var child = getActiveChild();
    if (!child) return;
    $("moneyModalTitle").textContent = child.name + " 용돈 내역";
    $("moneyBalance").textContent = fmtWon(loadMoney(child.id));
    $("moneyEarned").textContent = fmtWon(loadEarnedTotal(child.id));
    $("moneySpent").textContent = fmtWon(loadSpentTotal(child.id));
    fillLedger($("ledgerList"), loadLedger(child.id));
  }
  function fillLedger(el, ledger) {
    el.innerHTML = "";
    if (!ledger.length) {
      var e = document.createElement("div");
      e.className = "ledger-empty";
      e.textContent = "아직 용돈 내역이 없어요.";
      el.appendChild(e);
      return;
    }
    var groups = [], groupMap = {};
    ledger.forEach(function (item) {
      var full = String(item.date || "");
      var m = full.match(/^(\S+\s+\S+)\s+(\S+)$/);
      var dayKey = m ? m[1] : (full || "기타");
      var timePart = m ? m[2] : "";
      if (!groupMap[dayKey]) {
        groupMap[dayKey] = { key: dayKey, items: [], earn: 0, spend: 0 };
        groups.push(groupMap[dayKey]);
      }
      var g = groupMap[dayKey];
      var isSpend = item.type === "out";
      var amt = Number(item.amount || 0);
      if (isSpend) g.spend += amt; else g.earn += amt;
      g.items.push({ time: timePart, isSpend: isSpend, amount: amt, memo: item.memo || "", kind: item.kind || "" });
    });

    groups.forEach(function (g, idx) {
      var details = document.createElement("details");
      details.className = "ledger-group";
      if (idx === 0) details.open = true; // 가장 최근 날짜만 기본 펼침

      var summary = document.createElement("summary");
      var left = document.createElement("span");
      left.className = "ledger-sum-left";
      left.textContent = g.key + " · " + g.items.length + "건";
      var right = document.createElement("span");
      right.className = "ledger-sum-right";
      if (g.earn > 0) {
        var eSp = document.createElement("span");
        eSp.className = "ledger-sum-earn";
        eSp.textContent = "+" + fmtWon(g.earn);
        right.appendChild(eSp);
      }
      if (g.spend > 0) {
        var sSp = document.createElement("span");
        sSp.className = "ledger-sum-spend";
        sSp.textContent = "-" + fmtWon(g.spend);
        right.appendChild(sSp);
      }
      var chev = document.createElement("span");
      chev.className = "ledger-chev";
      chev.textContent = details.open ? "▾" : "▸";
      details.addEventListener("toggle", function () { chev.textContent = details.open ? "▾" : "▸"; });
      right.appendChild(chev);
      summary.appendChild(left);
      summary.appendChild(right);
      details.appendChild(summary);

      var body = document.createElement("div");
      body.className = "ledger-body";
      g.items.forEach(function (it) {
        var row = document.createElement("div");
        row.className = "ledger-row";
        var rLeft = document.createElement("div");
        rLeft.className = "ledger-row-left";
        if (it.time) {
          var tm = document.createElement("span");
          tm.className = "ledger-time";
          tm.textContent = it.time;
          rLeft.appendChild(tm);
        }
        var memo = document.createElement("span");
        memo.className = "ledger-memo";
        memo.textContent = it.memo || (it.isSpend ? "사용" : "용돈 받음");
        if (it.kind === "bonus" || it.kind === "deduct") {
          var tag = document.createElement("span");
          tag.className = "ledger-tag " + it.kind;
          tag.textContent = it.kind === "bonus" ? "보너스" : "차감";
          rLeft.appendChild(tag);
        }
        rLeft.appendChild(memo);
        var amt = document.createElement("strong");
        amt.className = "ledger-amt " + (it.isSpend ? "out" : "in");
        amt.textContent = (it.isSpend ? "-" : "+") + fmtWon(it.amount);
        row.appendChild(rLeft);
        row.appendChild(amt);
        body.appendChild(row);
      });
      details.appendChild(body);
      el.appendChild(details);
    });
  }

  function onSpendSubmit(ev) {
    ev.preventDefault();
    var child = getActiveChild();
    if (!child) return;
    var amt = parseInt($("spendAmount").value, 10);
    var memo = $("spendMemo").value.trim();
    if (isNaN(amt) || amt <= 0) { showToast("금액을 확인해 주세요"); return; }
    var money = loadMoney(child.id);
    if (amt > money) {
      showToast("잔액(" + fmtWon(money) + ")보다 많이 쓸 수 없어요");
      return;
    }
    lsSet(ck(child.id, "total_won"), String(money - amt));
    lsSet(ck(child.id, "spent_total"), String(loadSpentTotal(child.id) + amt));
    pushLedger(child.id, "out", amt, memo || "사용");
    $("spendAmount").value = "";
    $("spendMemo").value = "";
    renderAll();
    showToast("사용한 돈 " + fmtWon(amt) + " 기록 완료!");
  }

  // ───────────────────────────── 타이머 ─────────────────────────────
  function onTimerStart() {
    var child = getActiveChild();
    if (!child) return;
    if (!isTimerUnlocked(child.id, selectedDate)) {
      showToast("보상 타이머는 미션을 승인하면 열려요");
      return;
    }
    var t = getTimer(child.id, selectedDate);
    if (t.running) {
      t.running = false;
      renderTimer(child.id);
      showToast("타이머를 잠깐 멈췄어요");
      return;
    }
    if (t.remainingSec <= 0) {
      showToast("오늘 보상 시간을 다 썼어요");
      return;
    }
    t.running = true;
    playTone("tick");
    renderTimer(child.id);
  }
  function onTimerReset() {
    var child = getActiveChild();
    if (!child) return;
    var t = getTimer(child.id, selectedDate);
    t.running = false;
    t.remainingSec = loadRewardMin(child.id, selectedDate) * 60;
    renderTimer(child.id);
    showToast("타이머를 " + loadRewardMin(child.id, selectedDate) + "분으로 맞췄어요");
  }
  function tickTimers() {
    var active = getActiveChild();
    var activeChanged = false;
    Object.keys(timers).forEach(function (k) {
      var t = timers[k];
      if (!t.running) return;
      t.remainingSec -= 1;
      if (t.remainingSec <= 0) {
        t.remainingSec = 0;
        t.running = false;
        playTone("alarm");
        showToast("보상 시간이 끝났어요! ⏰");
      }
      if (active && k === timerKey(active.id, selectedDate)) activeChanged = true;
    });
    if (active && activeChanged) renderTimer(active.id);
  }

  function checkMidnight() {
    var nowKey = getTodayKey();
    if (nowKey === realToday) return;
    var wasToday = selectedDate === realToday;
    realToday = nowKey;
    if (wasToday) selectedDate = realToday;
    // 자정 초기화: 미션 체크·타이머·격려 문구만 리셋 (날짜별 키라 자동으로 새 미션판이 됨)
    timers = {};
    if (isModalOpen("pinModal")) closeModal("pinModal");
    renderAll();
  }

  // ───────────────────────────── 알림 / 위젯 브리지 ─────────────────────────────
  function updateBadge() {
    var total = 0;
    var today = getTodayKey();
    getChildren().forEach(function (ch) { total += countPendingForChild(ch.id, today); });
    try {
      if (total > 0 && navigator.setAppBadge) navigator.setAppBadge(total).catch(function () {});
      else if (total === 0 && navigator.clearAppBadge) navigator.clearAppBadge().catch(function () {});
    } catch (e) {}
  }

  function showNotification(title, opts) {
    if (!("Notification" in window)) return;
    if (navigator.serviceWorker && navigator.serviceWorker.ready) {
      navigator.serviceWorker.ready.then(function (reg) {
        if (reg && reg.showNotification) return reg.showNotification(title, opts);
        new Notification(title, opts);
      }).catch(function () { try { new Notification(title, opts); } catch (e) {} });
    } else {
      try { new Notification(title, opts); } catch (e) {}
    }
  }

  function handleRemotePush(ev) {
    updateBadge();
    var title = (ev.childName || "우리 아이") + " 미션 완료! 🎉";
    var body = (ev.questTitle || "미션") + " 확인해 주세요!" + (ev.pendingCount > 1 ? " (대기 " + ev.pendingCount + "개)" : "");
    if (!("Notification" in window) || Notification.permission !== "granted") {
      showToast(title + " " + body);
      return;
    }
    showNotification(title, {
      body: body,
      icon: "./icon-192.png",
      badge: "./icon-192.png",
      tag: "yd-pending-" + (ev.id || ev.ts),
      renotify: true
    });
  }

  function refreshNotifyStatus() {
    var st = $("notifyStatus"), btn = $("notifyBtn"), test = $("notifyTestBtn");
    if (!st || !btn) return;
    if (!("Notification" in window)) {
      st.textContent = "알림: 이 기기에서 지원하지 않아요";
      st.classList.remove("on");
      btn.classList.add("hidden");
      test.classList.add("hidden");
      return;
    }
    var p = Notification.permission;
    if (p === "granted") {
      st.textContent = "알림: 켜짐 ✓";
      st.classList.add("on");
      btn.classList.add("hidden");
      test.classList.remove("hidden");
    } else if (p === "denied") {
      st.textContent = "알림: 기기 설정에서 차단됨";
      st.classList.remove("on");
      btn.classList.add("hidden");
      test.classList.add("hidden");
    } else {
      st.textContent = "알림: 꺼짐";
      st.classList.remove("on");
      btn.classList.remove("hidden");
      btn.textContent = "알림 켜기";
      test.classList.add("hidden");
    }
  }

  function requestNotify() {
    if (!("Notification" in window)) { showToast("이 브라우저에서는 알림을 쓸 수 없어요"); return; }
    if (Notification.permission === "granted") { refreshNotifyStatus(); return; }
    Notification.requestPermission().then(function (res) {
      refreshNotifyStatus();
      if (res === "granted") {
        lsSet("yd_is_parent", "1");
        showToast("알림이 켜졌어요!");
      } else {
        showToast("알림 권한이 허용되지 않았어요");
      }
    }).catch(function () {});
  }

  function testNotify() {
    if (!("Notification" in window) || Notification.permission !== "granted") { requestNotify(); return; }
    var child = getActiveChild();
    showNotification("용돈 미션판 알림 테스트", {
      body: (child ? child.name : "우리 아이") + " 미션이 확인 대기 중일 때 이렇게 알려 드려요! 🎉",
      icon: "./icon-192.png",
      badge: "./icon-192.png",
      tag: "yd-test"
    });
    showToast("알림 테스트를 보냈어요!");
  }

  // 안드로이드 WebView 앱이면 가족 코드·활성 아이를 위젯에 알려 준다
  function syncNativeState() {
    try {
      var bridge = window.YongdonAndroid || window.AndroidWidget;
      if (!bridge) return;
      var code = getFamilyCode();
      if (bridge.setFamilyCode) bridge.setFamilyCode(code);
      var child = getActiveChild();
      if (child && bridge.setActiveChild) bridge.setActiveChild(child.id, child.name);
    } catch (e) {}
  }

  // ───────────────────────────── 온보딩 ─────────────────────────────
  function showOnboardingStep(step) {
    $("obChoose").classList.toggle("hidden", step !== "choose");
    $("obCreate").classList.toggle("hidden", step !== "create");
    $("obJoin").classList.toggle("hidden", step !== "join");
  }
  function generateFamilyCode() {
    var code = "";
    for (var i = 0; i < 6; i++) code += CODE_CHARS.charAt(Math.floor(Math.random() * CODE_CHARS.length));
    return code;
  }
  function startCreateFlow() {
    pendingCreateCode = generateFamilyCode();
    $("obCodeDisplay").textContent = pendingCreateCode;
    $("obChildName").value = "";
    $("obPin").value = "";
    $("obPinConfirm").value = "";
    $("obCreateError").classList.add("hidden");
    showOnboardingStep("create");
    setTimeout(function () { try { $("obChildName").focus(); } catch (e) {} }, 120);
  }
  function finishCreateWithCode(code, name, pin) {
    setFamilyCode(code);
    setPin(pin);
    var id = createChild(name);
    setActiveChild(id);
    lsSet("yd_created_at", String(Date.now()));
    showOnboardingStep("choose");
    $("obJoinSetup").classList.add("hidden");
    renderAll();
    initSync();
    updateBadge();
    playTone("success");
    showBigPop("🎉", "용돈 미션판 시작!");
    burstConfetti();
    // 처음 시작 직후 3장 미니 가이드를 자동으로 한 번 보여 줌
    setTimeout(function () { maybeShowGuide(); }, 320);
  }
  function submitCreate() {
    var err = $("obCreateError");
    function fail(msg) { err.textContent = msg; err.classList.remove("hidden"); }
    var name = $("obChildName").value.trim();
    var pin = $("obPin").value.trim();
    var pin2 = $("obPinConfirm").value.trim();
    if (!name) return fail("아이 이름을 입력해 주세요");
    if (name.length > 12) return fail("아이 이름은 12자까지 입력할 수 있어요");
    if (!/^\d{4}$/.test(pin)) return fail("부모님 PIN은 숫자 4자리로 정해 주세요");
    if (pin !== pin2) return fail("PIN이 서로 달라요. 한 번 더 확인해 주세요");
    finishCreateWithCode(pendingCreateCode, name, pin);
  }
  function submitJoin() {
    var err = $("obJoinError");
    var codeInput = $("obJoinCode");
    var code = codeInput.value.trim().toUpperCase();
    codeInput.value = code;
    $("obJoinSetup").classList.add("hidden");
    err.classList.add("hidden");
    if (!/^[A-Z0-9]{6}$/.test(code)) {
      err.textContent = "가족 코드는 영문 대문자와 숫자 6자리예요";
      err.classList.remove("hidden");
      return;
    }
    var btn = $("obJoinStartBtn");
    btn.disabled = true;
    btn.textContent = "가족 코드 확인 중…";

    function done(result) {
      btn.disabled = false;
      btn.textContent = "참여하기";
      if (result && result.exists && result.kv && result.kv.yd_children && result.kv.yd_children.v) {
        // 가족 보드 발견 → 원격 데이터를 이 기기에 적용하고 바로 참여
        if (window.YDSync && window.YDSync.applyKv) window.YDSync.applyKv(result.kv);
        setFamilyCode(code);
        var kids = getChildren();
        if (kids.length) setActiveChild(kids[0].id);
        renderAll();
        initSync();
        updateBadge();
        showToast("'" + code + "' 가족 미션판에 참여했어요!");
        // 가족 코드로 처음 참여한 기기에도 3장 미니 가이드 자동 표시
        setTimeout(function () { maybeShowGuide(); }, 320);
      } else {
        var configured = !!(window.YDSync && window.YDSync.isConfigured && window.YDSync.isConfigured());
        $("obJoinSetupHint").textContent = configured
          ? "앗, 이 가족 코드를 찾지 못했어요. 이 코드로 새로 시작해 주세요."
          : "지금은 이 기기에만 저장하는 모드예요. 아이 이름과 부모님 PIN을 정해 이 코드로 시작해 주세요.";
        $("obJoinSetup").classList.remove("hidden");
        $("obJoinSetupError").classList.add("hidden");
      }
    }

    if (window.YDSync && window.YDSync.isConfigured && window.YDSync.isConfigured()) {
      window.YDSync.fetchFamily(code).then(done).catch(function () { done(null); });
    } else {
      done(null);
    }
  }
  function submitJoinSetup() {
    var code = $("obJoinCode").value.trim().toUpperCase();
    var err = $("obJoinSetupError");
    function fail(msg) { err.textContent = msg; err.classList.remove("hidden"); }
    var name = $("obJoinChildName").value.trim();
    var pin = $("obJoinPin").value.trim();
    var pin2 = $("obJoinPinConfirm").value.trim();
    if (!/^[A-Z0-9]{6}$/.test(code)) return fail("가족 코드 6자리를 다시 확인해 주세요");
    if (!name) return fail("아이 이름을 입력해 주세요");
    if (!/^\d{4}$/.test(pin)) return fail("부모님 PIN은 숫자 4자리로 정해 주세요");
    if (pin !== pin2) return fail("PIN이 서로 달라요. 한 번 더 확인해 주세요");
    $("obJoinChildName").value = "";
    $("obJoinPin").value = "";
    $("obJoinPinConfirm").value = "";
    finishCreateWithCode(code, name, pin);
  }

  // ───────────────────────────── 동기화 ─────────────────────────────
  function initSync() {
    var el = $("syncModeText");
    if (!window.YDSync || typeof window.YDSync.init !== "function") {
      if (el) el.textContent = "오프라인 저장 모드";
      return;
    }
    window.YDSync.init({
      onChange: function () {
        renderAll();
        updateBadge();
        if (isModalOpen("parentModal")) refreshNotifyStatus();
      },
      onPush: handleRemotePush,
      onReady: function (ok) {
        var modeEl = $("syncModeText");
        if (modeEl) modeEl.textContent = ok ? "가족 실시간 동기화 연결됨" : "오프라인 저장 모드";
        if (ok) syncNativeState();
      }
    });
  }

  function copyFamilyCode() {
    var code = getFamilyCode();
    if (!code) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(code).then(function () {
        showToast("가족 코드 " + code + " 복사 완료!");
      }).catch(function () { fallbackCopy(code); });
    } else {
      fallbackCopy(code);
    }
  }
  function fallbackCopy(text) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      showToast("가족 코드 " + text + " 복사 완료!");
    } catch (e) {
      showToast("가족 코드: " + text);
    }
  }

  function deleteFamilyData() {
    if (!window.confirm("모든 아이의 미션·용돈 기록과 가족 코드가 지워져요.\n정말 삭제할까요?")) return;
    if (!window.confirm("삭제하면 되돌릴 수 없어요. 한 번 더 확인할게요 — 삭제할까요?")) return;
    var code = getFamilyCode();
    var configured = !!(window.YDSync && window.YDSync.isConfigured && window.YDSync.isConfigured());

    function finish() {
      if (window.YDSync && typeof window.YDSync.disconnect === "function") window.YDSync.disconnect();
      if (window.YDSync && typeof window.YDSync.deleteAllLocal === "function") {
        window.YDSync.deleteAllLocal();
      } else {
        try {
          var keys = [];
          for (var i = 0; i < localStorage.length; i++) {
            var k = localStorage.key(i);
            if (k && k.indexOf("yd_") === 0) keys.push(k);
          }
          keys.forEach(function (k) { try { localStorage.removeItem(k); } catch (e) {} });
        } catch (e) {}
      }
      timers = {};
      pendingPushTimers = {};
      closeModal("parentModal");
      showOnboardingStep("choose");
      renderAll();
      showToast("가족 데이터를 모두 삭제했어요");
    }

    if (configured && window.YDSync.deleteRemote) {
      window.YDSync.deleteRemote(code).then(finish).catch(finish);
    } else {
      finish();
    }
  }

  // ───────────────────────────── 서비스워커 ─────────────────────────────
  function registerServiceWorker() {
    if (!("serviceWorker" in navigator)) return;
    if (location.protocol !== "https:" && location.hostname !== "localhost" && location.hostname !== "127.0.0.1") return;
    function doRegister() {
      navigator.serviceWorker.register("./sw.js").catch(function (err) {
        if (window.console && console.warn) console.warn("[SW] 등록 실패:", err);
      });
    }
    if (document.readyState === "complete") doRegister();
    else window.addEventListener("load", doRegister);
  }

  // ───────────────────────────── 아이 프로필 (이모티콘·사진) ─────────────────────────────
  function buildAvatarPicker(container, selected) {
    if (!container) return;
    container.innerHTML = "";
    CHILD_AVATARS.forEach(function (em) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "avatar-chip" + (em === selected ? " active" : "");
      b.dataset.avatar = em;
      b.textContent = em;
      b.setAttribute("aria-label", "아이 이모티콘 " + em);
      b.setAttribute("aria-pressed", em === selected ? "true" : "false");
      container.appendChild(b);
    });
  }

  // 고른 사진을 가운데 정사각형으로 잘라 160×160 JPEG Data URL 로 만든다
  function fileToAvatarPhoto(file) {
    return new Promise(function (resolve, reject) {
      if (!file || !/^image\//.test(file.type || "")) { reject(new Error("이미지 파일만 올릴 수 있어요")); return; }
      var reader = new FileReader();
      reader.onerror = function () { reject(new Error("사진을 읽지 못했어요")); };
      reader.onload = function () {
        var img = new Image();
        img.onerror = function () { reject(new Error("사진을 열지 못했어요")); };
        img.onload = function () {
          try {
            var w = img.naturalWidth || img.width;
            var h = img.naturalHeight || img.height;
            var side = Math.min(w, h);
            var sx = Math.floor((w - side) / 2);
            var sy = Math.floor((h - side) / 2);
            var canvas = document.createElement("canvas");
            canvas.width = PHOTO_SIZE;
            canvas.height = PHOTO_SIZE;
            var ctx = canvas.getContext("2d");
            ctx.fillStyle = "#FFFFFF";
            ctx.fillRect(0, 0, PHOTO_SIZE, PHOTO_SIZE);
            ctx.drawImage(img, sx, sy, side, side, 0, 0, PHOTO_SIZE, PHOTO_SIZE);
            resolve(canvas.toDataURL("image/jpeg", PHOTO_QUALITY));
          } catch (e) { reject(new Error("사진을 준비하지 못했어요")); }
        };
        img.src = reader.result;
      };
      reader.readAsDataURL(file);
    });
  }

  function setAvatarPreview(el, emoji, photo) {
    if (!el) return;
    el.innerHTML = "";
    if (photo) {
      var img = document.createElement("img");
      img.src = photo;
      img.alt = "";
      el.appendChild(img);
    } else {
      el.textContent = emoji || "👦";
    }
  }

  // 아이 추가 모달: 칩·미리보기 상태
  function renderAddChildAvatarUi() {
    var list = getChildren();
    var emoji = addChildAvatar || defaultAvatarFor(list.length);
    buildAvatarPicker($("addChildAvatarPicker"), addChildPhoto ? null : emoji);
    setAvatarPreview($("addChildAvatarPreview"), emoji, addChildPhoto);
    $("addChildPhotoClearBtn").classList.toggle("hidden", !addChildPhoto);
    $("addChildPhotoBtn").textContent = addChildPhoto ? "📷 사진 바꾸기" : "📷 사진 올리기";
  }
  function onAddChildPickAvatar(em) {
    addChildAvatar = em;
    addChildPhoto = null;   // 이모티콘을 고르면 사진 대신 이모티콘이 보여요
    renderAddChildAvatarUi();
  }
  function onAddChildPhotoPicked(file) {
    fileToAvatarPhoto(file).then(function (dataUrl) {
      addChildPhoto = dataUrl;
      renderAddChildAvatarUi();
      showToast("사진을 동그랗게 준비했어요!");
    }).catch(function (e) {
      showToast((e && e.message) || "사진을 준비하지 못했어요");
    });
  }

  // 부모님 확인 패널: 현재 아이 프로필 칩·미리보기
  function renderChildAvatarSection(child) {
    if (!child) return;
    buildAvatarPicker($("childAvatarPicker"), child.photo ? null : childAvatar(child));
    setAvatarPreview($("childAvatarPreview"), childAvatar(child), child.photo);
    $("childPhotoClearBtn").classList.toggle("hidden", !child.photo);
    $("childPhotoBtn").textContent = child.photo ? "📷 사진 바꾸기" : "📷 사진 올리기";
    $("childAvatarPicker").dataset.childId = child.id;
  }
  function onChildPickAvatar(em) {
    var child = getActiveChild();
    if (!child) return;
    updateChildProfile(child.id, { avatar: em, photo: null });
    renderAll();
    showToast("아이 이모티콘 " + em + "(으)로 바꿨어요");
  }
  function onChildPhotoPicked(file) {
    var child = getActiveChild();
    if (!child) return;
    fileToAvatarPhoto(file).then(function (dataUrl) {
      updateChildProfile(child.id, { photo: dataUrl });
      renderAll();
      showToast("아이 프로필 사진을 바꿨어요!");
    }).catch(function (e) {
      showToast((e && e.message) || "사진을 준비하지 못했어요");
    });
  }
  function clearChildPhoto() {
    var child = getActiveChild();
    if (!child || !child.photo) return;
    updateChildProfile(child.id, { photo: null });
    renderAll();
    showToast("사진을 지우고 이모티콘으로 돌아왔어요");
  }

  // ───────────────────────────── 3장 미니 가이드 ─────────────────────────────
  function renderGuide() {
    var slides = document.querySelectorAll("#guideSlides .guide-slide");
    for (var i = 0; i < slides.length; i++) slides[i].classList.toggle("active", i === guideIndex);
    var dots = document.querySelectorAll("#guideDots .guide-dot");
    for (var j = 0; j < dots.length; j++) {
      dots[j].classList.toggle("active", j === guideIndex);
      dots[j].setAttribute("aria-selected", j === guideIndex ? "true" : "false");
    }
    $("guideStepText").textContent = (guideIndex + 1) + " / " + GUIDE_TOTAL;
    $("guidePrevBtn").disabled = guideIndex <= 0;
    $("guideNextBtn").textContent = guideIndex >= GUIDE_TOTAL - 1 ? "시작하기!" : "다음";
  }
  function openGuide(startIndex) {
    guideIndex = Math.max(0, Math.min(GUIDE_TOTAL - 1, startIndex || 0));
    renderGuide();
    openModal("guideModal");
  }
  function closeGuide() {
    lsSet("yd_guide_seen", "1");
    closeModal("guideModal");
  }
  function maybeShowGuide() {
    if (lsGet("yd_guide_seen") === "1") return;
    openGuide(0);
  }
  function replayGuide() {
    closeModal("helpModal");
    openGuide(0);
  }

  // ───────────────────────────── 이벤트 연결 ─────────────────────────────
  function bindEvents() {
    // 온보딩
    $("obNewFamilyBtn").addEventListener("click", startCreateFlow);
    $("obJoinFamilyBtn").addEventListener("click", function () {
      $("obJoinCode").value = "";
      $("obJoinError").classList.add("hidden");
      $("obJoinSetup").classList.add("hidden");
      showOnboardingStep("join");
      setTimeout(function () { try { $("obJoinCode").focus(); } catch (e) {} }, 120);
    });
    $("obCreateBackBtn").addEventListener("click", function () { showOnboardingStep("choose"); });
    $("obJoinBackBtn").addEventListener("click", function () { showOnboardingStep("choose"); });
    $("obRegenCodeBtn").addEventListener("click", function () {
      pendingCreateCode = generateFamilyCode();
      $("obCodeDisplay").textContent = pendingCreateCode;
    });
    $("obCreateStartBtn").addEventListener("click", submitCreate);
    $("obJoinStartBtn").addEventListener("click", submitJoin);
    $("obJoinSetupStartBtn").addEventListener("click", submitJoinSetup);
    $("obJoinCode").addEventListener("keydown", function (e) {
      if (e.key === "Enter") submitJoin();
    });
    $("obPinConfirm").addEventListener("keydown", function (e) {
      if (e.key === "Enter") submitCreate();
    });

    // 상단 / 날짜
    $("familyCodeChip").addEventListener("click", copyFamilyCode);
    $("helpBtn").addEventListener("click", function () { openModal("helpModal"); });
    $("guideReplayBtn").addEventListener("click", replayGuide);
    $("guidePrevBtn").addEventListener("click", function () {
      if (guideIndex > 0) { guideIndex--; renderGuide(); }
    });
    $("guideNextBtn").addEventListener("click", function () {
      if (guideIndex < GUIDE_TOTAL - 1) { guideIndex++; renderGuide(); }
      else closeGuide();
    });
    $("guideSkipBtn").addEventListener("click", closeGuide);
    $("guideDots").addEventListener("click", function (e) {
      var dot = e.target && e.target.closest ? e.target.closest(".guide-dot") : null;
      if (!dot) return;
      guideIndex = parseInt(dot.getAttribute("data-guide-dot"), 10) || 0;
      renderGuide();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && isModalOpen("guideModal")) closeGuide();
      else if (e.key === "Escape" && isModalOpen("helpModal")) closeModal("helpModal");
    });
    $("prevDayBtn").addEventListener("click", function () {
      selectedDate = shiftDateKey(selectedDate, -1);
      renderAll();
    });
    $("nextDayBtn").addEventListener("click", function () {
      var next = shiftDateKey(selectedDate, 1);
      if (next > realToday) return;
      selectedDate = next;
      renderAll();
    });
    $("todayBtn").addEventListener("click", function () {
      selectedDate = realToday;
      renderAll();
    });

    // 보드
    $("piggyCard").addEventListener("click", openMoneyModal);
    $("piggyCard").addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openMoneyModal(); }
    });
    $("parentBtn").addEventListener("click", openPinModal);
    $("timerStartBtn").addEventListener("click", onTimerStart);
    $("timerResetBtn").addEventListener("click", onTimerReset);
    $("calendarBtn").addEventListener("click", openCalendar);
    $("couponBtn").addEventListener("click", openCouponModal);

    // 월간 도장 달력
    $("calPrevBtn").addEventListener("click", function () { shiftCalendarMonth(-1); });
    $("calNextBtn").addEventListener("click", function () { shiftCalendarMonth(1); });

    // 모달 닫기 (배경 클릭 + ✕ 버튼)
    document.addEventListener("click", function (e) {
      var t = e.target && e.target.closest ? e.target.closest("[data-close]") : null;
      if (!t) return;
      var closeId = t.getAttribute("data-close");
      if (closeId === "guideModal") closeGuide();   // 가이드를 닫으면 '봤음'으로 저장
      else closeModal(closeId);
    });

    // 용돈 내역
    $("spendForm").addEventListener("submit", onSpendSubmit);

    // PIN 키패드
    $("pinKeypad").addEventListener("click", function (e) {
      var btn = e.target && e.target.closest ? e.target.closest("button[data-key]") : null;
      if (btn) onKeypadKey(btn.getAttribute("data-key"));
    });
    document.addEventListener("keydown", function (e) {
      if (!isModalOpen("pinModal")) return;
      if (/^\d$/.test(e.key)) { onKeypadKey(e.key); }
      else if (e.key === "Backspace") { onKeypadKey("back"); }
      else if (e.key === "Escape") { closeModal("pinModal"); }
    });

    // 부모님 확인 패널
    $("pinEyeBtn").addEventListener("click", togglePinReveal);
    $("pinChangeToggleBtn").addEventListener("click", function () {
      $("pinChangeForm").classList.toggle("hidden");
      if (!$("pinChangeForm").classList.contains("hidden")) {
        try { $("pinNewInput").focus(); } catch (e) {}
      }
    });
    $("pinSaveBtn").addEventListener("click", savePinChange);
    $("approveAllBtn").addEventListener("click", function () {
      var child = getActiveChild();
      if (child) handleApproveAll(child.id);
    });
    $("addQuestBtn").addEventListener("click", function () { openQuestModal(null); });
    $("saveRewardBtn").addEventListener("click", saveRewardSettings);
    $("saveChildNameBtn").addEventListener("click", saveChildName);
    $("notifyBtn").addEventListener("click", requestNotify);
    $("notifyTestBtn").addEventListener("click", testNotify);
    $("copyCodeBtn2").addEventListener("click", copyFamilyCode);
    $("deleteFamilyBtn").addEventListener("click", deleteFamilyData);

    // 빠른 보너스 / 차감
    $("bonusKindBonus").addEventListener("click", function () { setBonusKind("bonus"); });
    $("bonusKindDeduct").addEventListener("click", function () { setBonusKind("deduct"); });
    $("bonusQuick").addEventListener("click", function (e) {
      var chip = e.target && e.target.closest ? e.target.closest(".bonus-chip") : null;
      if (!chip) return;
      clearBonusChipActive();
      chip.classList.add("active");
      setBonusKind(chip.getAttribute("data-kind"));
      $("bonusAmountInput").value = chip.getAttribute("data-amt");
      $("bonusError").classList.add("hidden");
    });
    $("bonusSaveBtn").addEventListener("click", applyBonusDeduct);

    // 장난감 목표
    $("goalSaveBtn").addEventListener("click", saveGoalFromPanel);
    $("goalClearBtn").addEventListener("click", clearGoalFromPanel);

    // 보상 쿠폰 관리
    $("couponAddBtn").addEventListener("click", addCouponFromPanel);
    $("couponAddInput").addEventListener("keydown", function (e) {
      if (e.key === "Enter") addCouponFromPanel();
    });

    // 아이 추가
    $("addChildConfirmBtn").addEventListener("click", addChildFromModal);
    $("addChildName").addEventListener("keydown", function (e) {
      if (e.key === "Enter") addChildFromModal();
    });
    // 아이 추가 모달 — 이모티콘 칩 / 사진 올리기·지우기
    $("addChildAvatarPicker").addEventListener("click", function (e) {
      var chip = e.target && e.target.closest ? e.target.closest(".avatar-chip") : null;
      if (chip) onAddChildPickAvatar(chip.getAttribute("data-avatar"));
    });
    $("addChildPhotoBtn").addEventListener("click", function () { try { $("addChildPhotoInput").click(); } catch (e) {} });
    $("addChildPhotoInput").addEventListener("change", function () {
      var input = $("addChildPhotoInput");
      var file = input.files && input.files[0];
      if (file) onAddChildPhotoPicked(file);
      try { input.value = ""; } catch (e) {}
    });
    $("addChildPhotoClearBtn").addEventListener("click", function () {
      addChildPhoto = null;
      renderAddChildAvatarUi();
    });
    // 부모님 확인 패널 — 아이 프로필 이모티콘 칩 / 사진 올리기·지우기
    $("childAvatarPicker").addEventListener("click", function (e) {
      var chip = e.target && e.target.closest ? e.target.closest(".avatar-chip") : null;
      if (chip) onChildPickAvatar(chip.getAttribute("data-avatar"));
    });
    $("childPhotoBtn").addEventListener("click", function () { try { $("childPhotoInput").click(); } catch (e) {} });
    $("childPhotoInput").addEventListener("change", function () {
      var input = $("childPhotoInput");
      var file = input.files && input.files[0];
      if (file) onChildPhotoPicked(file);
      try { input.value = ""; } catch (e) {}
    });
    $("childPhotoClearBtn").addEventListener("click", clearChildPhoto);

    // 미션 편집
    $("questSaveBtn").addEventListener("click", saveQuestFromModal);
    $("questDeleteBtn").addEventListener("click", function () {
      var q = editingQuestId ? findQuest(getActiveChildId(), editingQuestId) : null;
      if (!q) return;
      if (!window.confirm("'" + q.title + "' 미션을 삭제할까요?")) return;
      var childId = getActiveChildId();
      saveQuests(childId, loadQuests(childId).filter(function (x) { return x.id !== q.id; }));
      editingQuestId = null;
      closeModal("questModal");
      renderAll();
      showToast("미션을 삭제했어요");
    });
  }

  // ───────────────────────────── 시작 ─────────────────────────────
  function bootstrap() {
    bindEvents();
    var hasFamily = !!getFamilyCode() && getChildren().length > 0;
    if (hasFamily) {
      renderAll();
      initSync();
      updateBadge();
      // 아직 미니 가이드를 안 봤으면(예: 가이드 도중 닫음) 다시 보여 줌
      setTimeout(function () { maybeShowGuide(); }, 250);
    } else {
      showOnboardingStep("choose");
      renderAll();
    }
    setInterval(tickTimers, 1000);
    setInterval(checkMidnight, 30000);
    registerServiceWorker();
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) {
        checkMidnight();
        if (getFamilyCode() && getChildren().length) renderAll();
      }
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bootstrap);
  else bootstrap();
})();
