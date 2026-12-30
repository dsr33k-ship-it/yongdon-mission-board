/*
  용돈 미션판 — (선택) 가족 실시간 동기화 모듈

  · firebase-config.js 에 FIREBASE_CONFIG 가 설정된 경우에만 동작합니다.
    설정이 없거나 인터넷/CDN 문제가 생기면 조용히 기기 단독 저장 모드로 동작합니다.
  · Firestore 경로: /yd_family_boards/{가족코드}  (문서 1개에 kv 맵)
      fields.kv.mapValue.fields.<키>.mapValue.fields.v.stringValue
      fields.kv.mapValue.fields.<키>.mapValue.fields.t.integerValue
      fields.updatedAt.integerValue
    (안드로이드 위젯 BoardRepository.kt 가 같은 구조를 REST 로 읽습니다.)
  · localStorage 의 'yd_' 로 시작하는 키 중 기기별 키를 뺀 나머지를 동기화합니다.
      - 기기별(동기화 제외): yd_active_child, yd_device_id, yd_push_seen, yd_is_parent, yd_ts, yd_family_code, yd_created_at
  · 각 키는 로컬 변경 시각(yd_ts)을 갖고, 마지막 쓰기가 이긴(last-write-wins) 방식으로 합칩니다.
*/
(function () {
  "use strict";

  var cfg = (typeof window !== "undefined") ? window.FIREBASE_CONFIG : null;
  var COLLECTION = (typeof window !== "undefined" && window.YD_FAMILY_COLLECTION) || "yd_family_boards";
  var CDN = "https://www.gstatic.com/firebasejs/10.12.2/";

  var PUSH_DEBOUNCE_MS = 600;
  var enabled = false;      // Firestore 연결 완료
  var loading = false;
  var db = null;
  var docRef = null;
  var familyCode = null;
  var unsubscribe = null;
  var onChangeCb = null;
  var onPushCb = null;
  var onReadyCb = null;
  var pushTimer = null;
  var applyingRemote = false;
  var scriptPromises = {};

  // 원본 Storage 메서드 (원격 값 적용 시 재귀 방지용)
  var origSetItem = Storage.prototype.setItem;
  var origRemoveItem = Storage.prototype.removeItem;

  function log() {
    if (window.console && console.info) console.info.apply(console, ["[YDSync]"].concat(Array.prototype.slice.call(arguments)));
  }
  function warn() {
    if (window.console && console.warn) console.warn.apply(console, ["[YDSync]"].concat(Array.prototype.slice.call(arguments)));
  }
  function now() { return Date.now(); }
  function rawGet(key) { try { return localStorage.getItem(key); } catch (e) { return null; } }
  function rawSet(key, val) { try { origSetItem.call(localStorage, key, val); } catch (e) {} }
  function rawRemove(key) { try { origRemoveItem.call(localStorage, key); } catch (e) {} }

  function isConfigured() {
    return !!(cfg && cfg.apiKey && cfg.projectId);
  }

  function isSyncedKey(key) {
    if (!key || key.indexOf("yd_") !== 0) return false;
    if (key === "yd_active_child" || key === "yd_device_id" || key === "yd_push_seen" ||
        key === "yd_is_parent" || key === "yd_ts" || key === "yd_family_code" ||
        key === "yd_created_at" || key === "yd_guide_seen") return false;
    return true;
  }

  function getDeviceId() {
    var id = rawGet("yd_device_id");
    if (!id) {
      id = "dev-" + now().toString(36) + "-" + Math.floor(Math.random() * 1e8).toString(36);
      rawSet("yd_device_id", id);
    }
    return id;
  }

  function readTs() {
    try { var p = JSON.parse(rawGet("yd_ts") || "{}"); return (p && typeof p === "object") ? p : {}; }
    catch (e) { return {}; }
  }
  function writeTs(ts) { rawSet("yd_ts", JSON.stringify(ts)); }

  function touchKey(key) {
    var ts = readTs();
    ts[key] = now();
    writeTs(ts);
  }

  function schedulePush() {
    if (!enabled || !docRef) return;
    if (pushTimer) clearTimeout(pushTimer);
    pushTimer = setTimeout(function () { pushTimer = null; push(); }, PUSH_DEBOUNCE_MS);
  }

  // ── localStorage 쓰기/삭제를 가로채 변경 시각 기록 + 동기화 예약 ──
  Storage.prototype.setItem = function (key, value) {
    origSetItem.apply(this, arguments);
    if (this === window.localStorage && !applyingRemote && isSyncedKey(key)) {
      touchKey(key);
      schedulePush();
    }
  };
  Storage.prototype.removeItem = function (key) {
    origRemoveItem.apply(this, arguments);
    if (this === window.localStorage && !applyingRemote && isSyncedKey(key)) {
      touchKey(key);
      schedulePush();
    }
  };

  function collectSyncedKeys() {
    var keys = {};
    try {
      for (var i = 0; i < localStorage.length; i++) {
        var k = localStorage.key(i);
        if (isSyncedKey(k)) keys[k] = true;
      }
    } catch (e) {}
    var ts = readTs();
    Object.keys(ts).forEach(function (k) { if (isSyncedKey(k)) keys[k] = true; });
    return Object.keys(keys);
  }

  // 현재 로컬 값들을 Firestore 문서 kv 로 합쳐 올린다 (트랜잭션, 마지막 쓰기 우선)
  function push() {
    if (!enabled || !docRef) return Promise.resolve();
    var keys = collectSyncedKeys();
    var ts = readTs();
    var payload = {};
    keys.forEach(function (k) {
      var v = rawGet(k);
      if (v === null && !(k in ts)) return;
      payload[k] = { v: v, t: Number(ts[k] || now()) };
    });
    if (Object.keys(payload).length === 0) return Promise.resolve();

    return db.runTransaction(function (tx) {
      return tx.get(docRef).then(function (snap) {
        var curKv = (snap.exists && snap.data() && snap.data().kv) ? snap.data().kv : {};
        var next = {};
        Object.keys(curKv).forEach(function (rk) { next[rk] = curKv[rk]; });
        var changed = false;
        Object.keys(payload).forEach(function (lk) {
          var mine = payload[lk];
          var remote = curKv[lk];
          var rt = (remote && remote.t) ? Number(remote.t) : 0;
          var rv = remote ? (remote.v === undefined ? null : remote.v) : null;
          if (!remote || mine.t >= rt) {
            if (!remote || rv !== mine.v) {
              next[lk] = { v: mine.v, t: mine.t };
              changed = true;
            }
          }
        });
        if (!changed) return null;
        tx.set(docRef, { kv: next, updatedAt: now() });
        return null;
      });
    }).catch(function (err) {
      warn("push 실패:", err && err.message ? err.message : err);
    });
  }

  // 원격 kv 를 로컬에 적용. 선택적으로 true 반환 (하나라도 바뀌면)
  function applyKv(kv) {
    if (!kv || typeof kv !== "object") return false;
    var ts = readTs();
    var changed = false;
    applyingRemote = true;
    try {
      Object.keys(kv).forEach(function (k) {
        if (!isSyncedKey(k)) return;
        var entry = kv[k] || {};
        var v = (entry.v === undefined) ? null : entry.v;
        var rt = Number(entry.t || 0);
        var lt = Number(ts[k] || 0);
        var localV = rawGet(k);
        if (v === null) {
          if (localV !== null && rt > lt) {
            rawRemove(k);
            ts[k] = rt;
            changed = true;
          }
          return;
        }
        if (rt > lt && localV !== v) {
          rawSet(k, v);
          ts[k] = rt;
          changed = true;
        }
      });
      writeTs(ts);
    } finally {
      applyingRemote = false;
    }
    return changed;
  }

  function checkPushEvent(kv) {
    var entry = kv && kv["yd_push"];
    if (!entry || !entry.v) return;
    var ev;
    try { ev = JSON.parse(entry.v); } catch (e) { return; }
    if (!ev || !ev.ts) return;
    var seen = Number(rawGet("yd_push_seen") || 0);
    if (Number(ev.ts) <= seen) return;
    rawSet("yd_push_seen", String(ev.ts));
    if (ev.from === getDeviceId()) return;
    if (onPushCb) { try { onPushCb(ev); } catch (e) {} }
  }

  // 5초 유예 뒤 부모님 기기 알림용 이벤트를 가족 보드에 기록 (동기화되면 다른 기기에 알림)
  function emitPush(payload) {
    var ev = {
      id: "p" + now().toString(36),
      ts: now(),
      from: getDeviceId(),
      childId: payload.childId || "",
      childName: payload.childName || "우리 아이",
      questTitle: payload.questTitle || "미션",
      pendingCount: payload.pendingCount || 1
    };
    // 이 키도 yd_ 로 시작하므로 Storage 가로채기를 통해 자동으로 동기화 예약됨
    try { localStorage.setItem("yd_push", JSON.stringify(ev)); } catch (e) {}
    return ev;
  }

  function loadScript(src) {
    if (scriptPromises[src]) return scriptPromises[src];
    scriptPromises[src] = new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = src;
      s.async = true;
      var timer = setTimeout(function () { reject(new Error("스크립트 시간 초과: " + src)); }, 12000);
      s.onload = function () { clearTimeout(timer); resolve(); };
      s.onerror = function () { clearTimeout(timer); reject(new Error("스크립트 로드 실패: " + src)); };
      document.head.appendChild(s);
    }).catch(function (err) { delete scriptPromises[src]; throw err; });
    return scriptPromises[src];
  }

  function ensureSdk() {
    if (db && window.firebase && window.firebase.apps && window.firebase.apps.length) {
      return Promise.resolve(db);
    }
    return loadScript(CDN + "firebase-app-compat.js")
      .then(function () { return loadScript(CDN + "firebase-firestore-compat.js"); })
      .then(function () {
        if (!window.firebase.apps.length) window.firebase.initializeApp(cfg);
        db = window.firebase.firestore();
        return db;
      });
  }

  function init(opts) {
    opts = opts || {};
    onChangeCb = opts.onChange || null;
    onPushCb = opts.onPush || null;
    onReadyCb = opts.onReady || null;
    familyCode = (rawGet("yd_family_code") || "").toUpperCase();
    if (unsubscribe) { try { unsubscribe(); } catch (e) {} unsubscribe = null; }
    enabled = false;
    docRef = null;

    if (!familyCode) return;
    if (!isConfigured()) {
      log("Firebase 설정 없음 → 기기 단독 저장 모드");
      if (onReadyCb) onReadyCb(false);
      return;
    }
    if (loading) return;
    loading = true;

    ensureSdk().then(function () {
      docRef = db.collection(COLLECTION).doc(familyCode);
      enabled = true;
      loading = false;
      log("연결 준비 완료:", COLLECTION + "/" + familyCode);
      if (onReadyCb) onReadyCb(true);

      docRef.get().then(function (snap) {
        if (snap.exists) {
          var kv = (snap.data() || {}).kv || {};
          var changed = applyKv(kv);
          checkPushEvent(kv);
          if (changed && onChangeCb) onChangeCb({ mode: "synced" });
        }
        return push();
      }).catch(function (err) { warn("초기 읽기 실패:", err && err.message ? err.message : err); });

      unsubscribe = docRef.onSnapshot(function (snap) {
        if (!snap.exists) return;
        var data = snap.data() || {};
        var kv = data.kv || {};
        var changed = applyKv(kv);
        checkPushEvent(kv);
        if (changed && onChangeCb) onChangeCb({ mode: "synced" });
      }, function (err) {
        warn("실시간 구독 오류:", err && err.message ? err.message : err);
      });
    }).catch(function (err) {
      loading = false;
      enabled = false;
      warn("Firebase 연결 실패 → 기기 단독 저장 모드:", err && err.message ? err.message : err);
      if (onReadyCb) onReadyCb(false);
    });
  }

  // 온보딩 '가족 코드로 참여' — 저장된 가족 보드를 한 번 읽어 온다
  function fetchFamily(code) {
    code = String(code || "").toUpperCase();
    if (!isConfigured()) return Promise.resolve(null);
    var timeout = new Promise(function (resolve) { setTimeout(function () { resolve(null); }, 6000); });
    var work = ensureSdk().then(function () {
      return db.collection(COLLECTION).doc(code).get();
    }).then(function (snap) {
      if (!snap.exists) return { exists: false, kv: {} };
      var data = snap.data() || {};
      return { exists: true, kv: data.kv || {} };
    }).catch(function (err) {
      warn("가족 코드 조회 실패:", err && err.message ? err.message : err);
      return null;
    });
    return Promise.race([work, timeout]);
  }

  function deleteRemote(code) {
    code = (code || familyCode || rawGet("yd_family_code") || "").toUpperCase();
    if (!code || !isConfigured()) return Promise.resolve(false);
    return ensureSdk().then(function () {
      return db.collection(COLLECTION).doc(code).delete();
    }).then(function () { return true; }).catch(function (err) {
      warn("원격 삭제 실패:", err && err.message ? err.message : err);
      return false;
    });
  }

  function disconnect() {
    if (pushTimer) { clearTimeout(pushTimer); pushTimer = null; }
    if (unsubscribe) { try { unsubscribe(); } catch (e) {} unsubscribe = null; }
    enabled = false;
    docRef = null;
    familyCode = null;
  }

  // 가족 데이터 삭제: 가로채기(wrapper)를 잠시 끄고 yd_ 로 시작하는 로컬 키를 모두 지운다
  function deleteAllLocal() {
    if (pushTimer) { clearTimeout(pushTimer); pushTimer = null; }
    applyingRemote = true;
    try {
      var keys = [];
      for (var i = 0; i < localStorage.length; i++) {
        var k = localStorage.key(i);
        if (k && k.indexOf("yd_") === 0) keys.push(k);
      }
      keys.forEach(function (k) { rawRemove(k); });
    } finally {
      applyingRemote = false;
    }
  }

  window.YDSync = {
    isConfigured: isConfigured,
    isEnabled: function () { return enabled; },
    init: init,
    disconnect: disconnect,
    deleteAllLocal: deleteAllLocal,
    push: push,
    applyKv: applyKv,
    fetchFamily: fetchFamily,
    deleteRemote: deleteRemote,
    emitPush: emitPush,
    getDeviceId: getDeviceId,
    _isSyncedKey: isSyncedKey
  };
})();
