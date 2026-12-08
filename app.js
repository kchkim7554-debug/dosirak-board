"use strict";
/* =====================================================================
   🍱 도시락 관리 — 화면 · Firebase 실시간 동기화 · 관리자 권한
   ---------------------------------------------------------------------
   저장 위치(Firebase RTDB, grandfirst-board 와 같은 프로젝트):
     /board/dosirak/records/{id}       {date, person, mealType, price, at, by}
     /board/dosirak/settlements/{ym}   {collectDate, remitDate, memo, invoice:{img,at,by}, receipt:{…}}
     /board/dosirak/info/{id}          {title, date, cat, desc, img, sort, at, updatedAt, by}
     /board/dosirak/config             {pinHash}
   · 일반(조회) 사용자: 달력 · 리스트 · 월말 예상 · 정산 표 · 관련 정보 · 사진 팝업만
   · 관리자(암호): 식수 추가/삭제 + 정산 등록·수정 + 관련 정보 등록·수정·삭제 까지
   · 주소에 ?sandbox=1 을 붙이면 /board/dosirak/sandbox 로 따로 저장하고 관리자로 열린다
     (배포 전 점검·시연용 — 실제 데이터와 섞이지 않는다)
   ===================================================================== */
var App = (function () {
  var C = window.DS_CORE;
  var ENV = window.DS_ENV || {};
  var LS = ENV.lsPrefix || "ds.";
  var ROOT = ENV.dbRoot || "board/dosirak";
  var ADMIN_PW_SALT = "dosirak-board|";
  /* 관리자 암호의 SHA-256 — 평문은 소스에도 DB에도 두지 않는다.
     (게시판 관리와 같은 암호를 쓰되 salt 는 이 앱 전용으로 다르게) */
  var DEFAULT_PW_HASH = "c13528da9c0b89b84b80d4c81537b0e3e18b7d187e92567b706f33f5227f5ed4";

  var FB_CONFIG = {
    apiKey: "AIzaSyDl9QEY_NSwR4CB4ln71m9vfbF9pbbN7uI",
    authDomain: "grandfirst-board.firebaseapp.com",
    databaseURL: "https://grandfirst-board-default-rtdb.asia-southeast1.firebasedatabase.app",
    projectId: "grandfirst-board",
    storageBucket: "grandfirst-board.firebasestorage.app",
    messagingSenderId: "411291957122",
    appId: "1:411291957122:web:7d1f75d58719c447aa019b"
  };

  var S = {
    ym: "", view: "main", records: [], settles: {}, info: [], config: {},
    admin: false, connected: false, loaded: false, sandbox: false, db: null,
    edit: null, pending: null, demo: false, infoEdit: null
  };
  var DAY_NOTES_LEGACY = {};   /* 옛 dosirak.html 의 수기 메모(있으면 함께 보여 준다) */

  /* ---------- 작은 도구 ---------- */
  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }
  function todayStr() { return C.ymd(new Date()); }
  function nowIso() { return new Date().toISOString(); }
  function curYm() { return todayStr().slice(0, 7); }

  var toastTimer = null;
  function toast(msg) {
    var t = $("toast");
    if (!t) return;
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.hidden = true; }, 2600);
  }

  /* ---------- 시트 · 스크롤 잠금 ---------- */
  var OV_IDS = ["ovList", "ovMeal", "ovSettle", "ovInfo", "ovInfoView", "ovAdmin", "setSheet", "ovInstall", "lightbox"];
  var LOCK = { on: false, y: 0 };

  /* ---------- 뒤로가기 ↔ 화면 (2026-12-08 카일 제보) ---------- */
  /* 안드로이드 시스템 뒤로가기(<)가 앱을 나가 버리지 않고 '보던 화면으로' 돌아가게 한다.
     보기(달력·정산·관련 정보)와 열린 시트를 한 덩어리로 묶어 히스토리 한 칸에 적어 두고,
     popstate(뒤로가기·앞으로가기)가 오면 그 칸의 상태로 화면을 맞춘다.
     앱 안의 닫기(✕·ESC·바깥 누름)와 헤더 < 도 history.back() 으로 같은 길을 되돌려
     화면과 히스토리가 어긋나지 않는다 — 닫은 뒤 뒤로가기를 한 번 더 눌러야 하는 일이 없다. */
  var NAV = { ovs: [], i: 0, quiet: false, applying: false };

  function navHash() {
    return S.view === "settle" ? "#/settle" : (S.view === "info" ? "#/info" : "#/");
  }
  function navUrl() {
    try { return location.pathname + location.search + navHash(); } catch (e) { return navHash(); }
  }
  /* 지금 화면을 히스토리 칸에 적을 모양으로 — 보기 + 열린 시트(맨 끝이 맨 위) + 칸 번호 */
  function navState() { return { v: S.view, ovs: NAV.ovs.slice(), i: NAV.i }; }
  /* push=true 면 새 칸(앞으로 가기), false 면 지금 칸의 상태만 고친다 */
  function navWrite(push) {
    if (NAV.quiet || NAV.applying) return;
    if (push) NAV.i++;
    try {
      if (push) history.pushState(navState(), "", navUrl());
      else history.replaceState(navState(), "", navUrl());
    } catch (e) {}
  }
  /* 앱이 쌓은 칸이 남아 있으면 한 칸 되돌린다 — 화면은 popstate(navApply)가 맞춘다 */
  function navBack() {
    if (NAV.i > 0) {
      try { history.back(); return true; } catch (e) {}
    }
    return false;
  }
  function navDrop(id) {
    var i = NAV.ovs.indexOf(id);
    if (i >= 0) NAV.ovs.splice(i, 1);
  }
  /* 히스토리 칸의 상태로 화면 맞추기 — 뒤로가기·앞으로가기 모두 이 함수만 쓴다(멱등) */
  function navApply(st) {
    st = (st && typeof st === "object") ? st : {};
    var view = st.v === "settle" ? "settle" : (st.v === "info" ? "info" : "main");
    var want = [];
    (Array.isArray(st.ovs) ? st.ovs : []).forEach(function (id) {
      if (OV_IDS.indexOf(id) >= 0 && want.indexOf(id) < 0) want.push(id);
    });
    NAV.applying = true;
    NAV.ovs = want;
    OV_IDS.forEach(function (id) {
      var el = $(id);
      if (el && el.hidden !== (want.indexOf(id) < 0)) el.hidden = want.indexOf(id) < 0;
    });
    var changed = S.view !== view;
    S.view = view;
    /* 보기가 바뀔 때만 맨 위로 — 시트만 닫힐 때는 보던 자리를 그대로 둔다 */
    if (changed) { applyView(); render(); }
    NAV.applying = false;
    syncLock();
  }
  function onPop(ev) {
    var st = ev && ev.state;
    if (!st || typeof st !== "object" || typeof st.i !== "number") {
      /* 이 앱이 만들지 않은 칸 — 주소를 직접 바꿔 생긴 기록이거나 다른 문서에서 넘어온 기록이다.
         지금 주소가 가리키는 보기로 맞추고 열린 시트는 닫는다(시트가 남은 채 굳지 않게). */
      NAV.i = 0;
      var h = String(location.hash || "").replace(/^#\/?/, "");
      navApply({ v: h === "settle" ? "settle" : (h === "info" ? "info" : "main"), ovs: [] });
      return;
    }
    NAV.i = st.i;
    navApply(st);
  }

  function openOv(id) {
    var el = $(id);
    if (!el) return;
    var top = NAV.ovs.length ? NAV.ovs[NAV.ovs.length - 1] : "";
    el.hidden = false;
    if (NAV.ovs.indexOf(id) >= 0) navDrop(id);   /* 이미 있으면 맨 위로 올린다 */
    NAV.ovs.push(id);
    navWrite(top !== id);                        /* 새로 연 시트 = 히스토리 한 칸 */
    syncLock();
  }
  function closeOv(id) {
    var el = $(id);
    if (!el) return;
    var open = NAV.ovs.indexOf(id) >= 0;
    if (!open) { el.hidden = true; syncLock(); return; }
    el.hidden = true;
    navDrop(id);
    /* 앱 안에서 닫았다 — 쌓아 둔 히스토리 한 칸도 같이 되돌린다(없으면 지금 칸만 고친다) */
    if (!NAV.quiet && !NAV.applying && navBack()) { syncLock(); return; }
    navWrite(false);
    syncLock();
  }
  /* 시트가 하나라도 열려 있으면 뒤 화면을 잠그고, 다 닫혔으면 반드시 풀어 준다.
     (잠금이 남으면 .lock 의 overflow:hidden/position:fixed 때문에 화면이 통째로 굳는다) */
  function syncLock() {
    var open = false;
    OV_IDS.forEach(function (id) {
      var el = $(id);
      if (el && !el.hidden) open = true;
    });
    if (open) {
      if (LOCK.on) return;
      LOCK.y = window.pageYOffset || 0;
      document.documentElement.classList.add("lock");
      document.body.classList.add("lock");
      document.body.style.top = (-LOCK.y) + "px";
      LOCK.on = true;
    } else {
      var wasLocked = LOCK.on || document.body.classList.contains("lock") ||
        document.documentElement.classList.contains("lock");
      document.documentElement.classList.remove("lock");
      document.body.classList.remove("lock");
      document.body.style.top = "";
      LOCK.on = false;
      if (wasLocked) window.scrollTo(0, LOCK.y || 0);
    }
  }

  /* ---------- 관리자 ---------- */
  async function hashPw(pw) {
    if (!window.crypto || !crypto.subtle) return null;
    try {
      var buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(ADMIN_PW_SALT + pw));
      return Array.prototype.map.call(new Uint8Array(buf), function (b) {
        return b.toString(16).padStart(2, "0");
      }).join("");
    } catch (e) { return null; }
  }
  function expectedHash() { return (S.config && S.config.pinHash) || DEFAULT_PW_HASH; }

  function loadSession() {
    try { S.admin = localStorage.getItem(LS + "admin") === "1"; } catch (e) { S.admin = false; }
    if (S.sandbox) S.admin = true;
  }
  function saveSession() {
    try {
      if (S.admin) localStorage.setItem(LS + "admin", "1");
      else localStorage.removeItem(LS + "admin");
    } catch (e) {}
  }
  function renderChip() {
    var chip = $("admChip");
    if (!chip) return;
    chip.classList.toggle("on", !!S.admin);
    $("admChipText").textContent = S.admin ? "Admin" : "조회";
    chip.querySelector("use").setAttribute("href", S.admin ? "#i-unlock" : "#i-lock");
    var btn = $("setAdminBtn");
    if (btn) btn.textContent = S.admin ? "관리자 로그아웃" : "관리자 인증";
    var fab = $("fabAdd");
    if (fab) fab.hidden = !S.admin || S.view !== "main";
    var add = $("addMonth");
    if (add) add.hidden = !S.admin;
    var infAdd = $("addInfo");
    if (infAdd) infAdd.hidden = !S.admin;
    var infSave = $("inSave");
    if (infSave) infSave.hidden = !S.admin;
    /* 하단 버튼이 + (FAB) 밑으로 들어가지 않도록 CSS 가 body.admin 을 본다 */
    document.body.classList.toggle("admin", !!S.admin);
  }
  function openAdminSheet(pending) {
    S.pending = pending || null;
    var el = $("pwInput");
    if (el) el.value = "";
    openOv("ovAdmin");
    setTimeout(function () { if (el) el.focus(); }, 200);
  }
  function withAdmin(fn) {
    if (S.admin) { fn(); return; }
    openAdminSheet(fn);
  }

  async function submitPw() {
    var pw = String(($("pwInput") || {}).value || "");
    if (!pw) { toast("관리자 암호를 입력하세요"); return; }
    var h = await hashPw(pw);
    if (!h) { toast("이 브라우저에서는 인증할 수 없습니다 — https 주소로 열어 주세요"); return; }
    if (h !== expectedHash()) {
      $("pwInput").value = "";
      $("pwInput").focus();
      toast("암호가 맞지 않습니다");
      return;
    }
    S.admin = true;
    saveSession();
    renderChip();
    toast("관리자로 인증되었습니다");
    var p = S.pending; S.pending = null;
    if (p) {
      /* 인증 시트 자리를 이어 열 시트가 그대로 물려받는다 — 히스토리 칸을 하나만 쓰도록
         '닫기'와 '열기'를 한 번에 처리한다(닫았다 열면 뒤로가기 기록이 두 칸 어긋난다). */
      NAV.quiet = true;
      closeOv("ovAdmin");
      NAV.quiet = false;
      setTimeout(function () {
        NAV.quiet = true;
        try { p(); } finally { NAV.quiet = false; navWrite(false); }
      }, 80);
    } else {
      closeOv("ovAdmin");   /* 그냥 닫기 — 히스토리 한 칸도 같이 되돌린다 */
      render();
    }
  }

  /* ---------- Firebase ---------- */
  function toRecordArray(val) {
    if (!val) return [];
    var out = [];
    Object.keys(val).forEach(function (k) {
      var r = val[k];
      if (!r || typeof r !== "object") return;
      out.push({
        id: k, date: String(r.date || ""), person: r.person || "",
        mealType: r.mealType || "", price: +r.price || 0,
        at: +r.at || 0, by: r.by || ""
      });
    });
    out.sort(function (a, b) { return (a.date + a.mealType).localeCompare(b.date + b.mealType); });
    return out;
  }

  function startFirebase() {
    if (typeof firebase === "undefined" || !firebase || !firebase.initializeApp) { startDemo("오프라인"); return; }
    try {
      firebase.initializeApp(FB_CONFIG);
      S.db = firebase.database();
    } catch (e) { startDemo("연결 실패"); return; }

    S.db.ref(".info/connected").on("value", function (s) {
      S.connected = !!s.val();
      setInfo();
    });
    S.db.ref(ROOT + "/config").on("value", function (s) { S.config = s.val() || {}; });
    S.db.ref(ROOT + "/records").on("value", function (s) {
      S.records = toRecordArray(s.val());
      S.loaded = true;
      render();
    }, function (e) {
      startDemo("읽기 실패");
    });
    S.db.ref(ROOT + "/settlements").on("value", function (s) {
      S.settles = s.val() || {};
      render();
    });
    S.db.ref(ROOT + "/info").on("value", function (s) {
      S.info = C.infoList(s.val());
      renderInfo();
    }, function () {
      S.info = [];
      renderInfo();
    });
    setTimeout(function () { if (!S.loaded && !S.demo) startDemo("응답 없음"); }, 8000);
  }

  /* Firebase 를 못 쓰는 환경(파일로 열기·비행기 모드)에서도 보기용으로 뜨게 */
  function startDemo(reason) {
    if (S.demo) return;
    S.demo = true;
    S.db = null;
    try {
      var saved = localStorage.getItem(LS + "demoRecords");
      S.records = saved ? JSON.parse(saved) : [];
    } catch (e) { S.records = []; }
    S.settles = {};
    S.loaded = true;
    setInfo(reason);
    render();
  }
  function setInfo(reason) {
    var el = $("setInfo");
    if (!el) return;
    var txt = S.demo
      ? "오프라인 보기 모드 (" + (reason || "연결 안 됨") + ") — 기록은 이 기기에만 저장됩니다"
      : (S.connected ? "실시간 연결됨 — 같은 링크를 연 사람과 바로 공유됩니다" : "연결 중…");
    el.textContent = txt;
  }

  function fbSet(path, val) {
    if (!S.db) { saveDemo(); return Promise.resolve(true); }
    return S.db.ref(path).set(val).then(function () { return true; })
      .catch(function (e) { toast("저장 실패: " + ((e && e.message) || e)); return false; });
  }
  function fbRemove(path) {
    if (!S.db) { saveDemo(); return Promise.resolve(true); }
    return S.db.ref(path).remove().then(function () { return true; })
      .catch(function (e) { toast("삭제 실패: " + ((e && e.message) || e)); return false; });
  }
  function saveDemo() {
    try { localStorage.setItem(LS + "demoRecords", JSON.stringify(S.records)); } catch (e) {}
    render();
  }

  /* ---------- 새 항목 빨간 점(unread) ---------- */
  /* 이 기기에서 [관련 정보]·[거래명세서, 정산 결과]를 마지막으로 열어 본 상태를
     localStorage 에 남기고, 그 뒤로 새 글·수정이 있으면 버튼 오른쪽 위에 빨간 점을 보여 준다.
     키에 ROOT 를 넣어 ?sandbox=1 테스트 데이터와 실제 데이터가 서로의 점을 건드리지 않게 한다. */
  var DOT_IDS = { info: "infoDot", settle: "settleDot" };
  var DOT_LABEL = { info: "관련 정보", settle: "거래명세서, 도시락대금 정산 결과" };
  function seenKey(kind) {
    return LS + "seen." + kind + "." + String(ROOT).replace(/[^a-z0-9]+/gi, "_");
  }
  function readSeen(kind) {
    try {
      var v = JSON.parse(localStorage.getItem(seenKey(kind)) || "null");
      return (v && typeof v === "object") ? v : null;
    } catch (e) { return null; }
  }
  function writeSeen(kind, mark) {
    try { localStorage.setItem(seenKey(kind), JSON.stringify(mark)); } catch (e) {}
  }
  function currentMark(kind) {
    return kind === "settle" ? C.settleReadMark(S.settles) : C.infoReadMark(S.info);
  }
  /* 지금 그 화면을 보고 있으면 '확인함'으로 남긴다. 빈 목록은 남기지 않는다 —
     아직 데이터가 오지 않은 상태로 덮어쓰면 지난번에 본 상태를 잊고 점이 다시 뜨기 때문이다. */
  function syncDots() {
    var here = S.view === "settle" ? "settle" : (S.view === "info" ? "info" : "");
    ["info", "settle"].forEach(function (kind) {
      var cur = currentMark(kind);
      if (here === kind && cur.n > 0) writeSeen(kind, cur);
      var on = C.hasUnread(here === kind ? cur : readSeen(kind), cur);
      var el = $(DOT_IDS[kind]);
      if (!el) return;
      el.hidden = !on;
      var btn = el.parentNode;
      if (btn && btn.setAttribute) {
        btn.setAttribute("aria-label", DOT_LABEL[kind] + (on ? " — 새 항목 있음" : ""));
      }
    });
  }

  /* ---------- 렌더 ---------- */
  function render() {
    renderHeader();
    renderSummary();
    renderCalendar();
    renderSettle();
    renderInfo();
    renderChip();
    setInfo();
    syncDots();
  }

  function renderHeader() {
    if (S.view === "settle") {
      $("ttlSub").textContent = "도시락 관리";
      $("ttlMain").textContent = "도시락 대금 정산";
      $("navNext").hidden = true;
      $("navPrev").setAttribute("aria-label", "달력으로");
    } else if (S.view === "info") {
      $("ttlSub").textContent = "도시락 관리";
      $("ttlMain").textContent = "관련 정보";
      $("navNext").hidden = true;
      $("navPrev").setAttribute("aria-label", "달력으로");
    } else {
      $("ttlSub").textContent = S.sandbox ? "도시락 관리 · 테스트" : "도시락 관리";
      $("ttlMain").textContent = C.ymLabel(S.ym);
      $("navNext").hidden = false;
      $("navPrev").setAttribute("aria-label", "이전 달");
    }
  }

  function renderSummary() {
    var st = C.monthStats(S.records, S.ym);
    var fx = C.forecast(S.records, S.ym, todayStr());
    $("sumMeals").textContent = st.meals;
    $("sumAmount").textContent = C.won(st.amount);
    $("kimMeals").textContent = st.byPerson["김기춘"].meals;
    $("kimAmount").textContent = C.won(st.byPerson["김기춘"].amount);
    $("choMeals").textContent = st.byPerson["조명수"].meals;
    $("choAmount").textContent = C.won(st.byPerson["조명수"].amount);

    $("fxKimMeals").textContent = fx.kim.meals;
    $("fxKimAmount").textContent = C.won(fx.kim.amount);
    $("fxChoMeals").textContent = fx.cho.meals;
    $("fxChoAmount").textContent = C.won(fx.cho.amount);
    $("fxTotalMeals").textContent = fx.total.meals;
    $("fxTotalAmount").textContent = C.won(fx.total.amount);
    $("fxLabel").textContent = (+S.ym.slice(5, 7)) + "월 말";
    $("fxBadge").textContent = fx.addedMeals > 0 ? "+" + fx.addedMeals + "식" : "확정";
    $("fxBasis").textContent = "기준: " + fx.basis;
  }

  function renderCalendar() {
    var grid = $("calGrid");
    if (!grid) return;
    var y = +S.ym.slice(0, 4), m = +S.ym.slice(5, 7);
    var firstDay = new Date(y, m - 1, 1).getDay();
    var dim = C.daysInMonth(S.ym);
    var today = todayStr();
    var html = "";
    var i;
    for (i = 0; i < firstDay; i++) html += '<div class="day empty"></div>';
    for (var d = 1; d <= dim; d++) {
      var dateStr = S.ym + "-" + C.pad2(d);
      var dow = (firstDay + d - 1) % 7;
      var cls = dow === 0 ? " sun" : (dow === 6 ? " sat" : "");
      var st = C.dayStats(S.records, dateStr);
      var note = C.dayNote(S.records, dateStr) || (DAY_NOTES_LEGACY[dateStr] || []).join("·");
      var num = d === +today.slice(8, 10) && S.ym === today.slice(0, 7)
        ? '<span class="daytoday">' + d + "</span>"
        : "<span>" + d + "</span>";
      html += '<button class="day" data-act="day" data-date="' + dateStr + '">' +
        '<span class="daynum' + cls + '">' + num + "</span>" +
        (note ? '<span class="note">' + esc(note) + "</span>" : "") +
        (st.amount > 0 ? '<span class="cost">' + C.won(st.amount) + "</span>" : "") +
        "</button>";
    }
    var total = firstDay + dim;
    var rest = (7 - (total % 7)) % 7;
    for (i = 0; i < rest; i++) html += '<div class="day empty"></div>';
    grid.innerHTML = html;
  }

  /* ---------- 리스트 시트 ---------- */
  function openList(mode, dateStr) {
    var list;
    var title = "", sub = "";
    if (dateStr) {
      list = C.recordsOn(S.records, dateStr);
      title = C.korDate(dateStr) + " 내역";
    } else if (mode === "kim" || mode === "cho") {
      var person = mode === "kim" ? "김기춘" : "조명수";
      list = C.monthRecords(S.records, S.ym).filter(function (r) { return r.person === person; });
      title = person + " " + (+S.ym.slice(5, 7)) + "월 리스트";
    } else {
      list = C.monthRecords(S.records, S.ym);
      title = (+S.ym.slice(5, 7)) + "월 전체 리스트";
    }
    list = list.slice().sort(function (a, b) {
      return (a.date + (a.person === "김기춘" ? "0" : "1") + a.mealType)
        .localeCompare(b.date + (b.person === "김기춘" ? "0" : "1") + b.mealType);
    });
    var meals = list.length, amount = C.sumPrice(list);
    sub = "총 " + meals + "식 / " + C.won(amount) + "원 · " + (S.admin ? "관리자" : "조회 전용");

    $("listTitle").textContent = title;
    $("listSub").textContent = sub;
    document.querySelector("#ovList .sh-b").innerHTML = '<div class="sumline">총 ' + meals + "식 / " + C.won(amount) + "원</div>" +
      bodyRows(list);
    openOv("ovList");
  }

  function bodyRows(list) {
    if (!list.length) return '<div class="empty-note">등록된 내역이 없습니다.</div>';
    return list.map(function (r) {
      var p = C.dateParts(r.date) || { md: r.date };
      return '<div class="mrow">' +
        '<span><b>' + esc(r.person) + "</b> " + p.md + " <span style=\"color:#64748b\">(" + esc(r.mealType) + ")</span></span>" +
        '<span style="display:flex;align-items:center;gap:6px"><span class="p">' + C.won(r.price) + "원</span>" +
        (S.admin ? '<button class="x" data-act="del-meal" data-id="' + esc(r.id) + '"><svg class="ic"><use href="#i-x"/></svg></button>' : "") +
        "</span></div>";
    }).join("");
  }

  /* ---------- 식수 추가 시트 ---------- */
  function openMealSheet(dateStr) {
    if (!S.admin) { withAdmin(function () { openMealSheet(dateStr); }); return; }
    $("mDate").value = dateStr || todayStr();
    $("mPrice").value = C.UNIT_PRICE;
    renderMealExisting();
    openOv("ovMeal");
  }
  function renderMealExisting() {
    var d = $("mDate").value;
    var list = C.recordsOn(S.records, d);
    var box = $("mExisting");
    if (!list.length) { box.innerHTML = '<div class="empty-note" style="padding:8px 0">등록된 내역이 없습니다.</div>'; return; }
    box.innerHTML = '<div class="sumline" style="margin:0 0 7px">' + list.length + "식 / " + C.won(C.sumPrice(list)) + "원</div>" +
      list.map(function (r) {
        return '<div class="mrow"><span><b>' + esc(r.person) + "</b> " + esc(r.mealType) + ' <span style="color:#94a3b8">(' + C.won(r.price) + '원)</span></span>' +
          '<button class="x" data-act="del-meal" data-id="' + esc(r.id) + '"><svg class="ic"><use href="#i-x"/></svg></button></div>';
      }).join("");
  }
  function addMeal() {
    if (!S.admin) { toast("관리자만 기록할 수 있습니다"); return; }
    var date = $("mDate").value;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) { toast("날짜를 선택해 주세요"); return; }
    var rec = {
      date: date,
      person: $("mPerson").value,
      mealType: $("mType").value,
      price: parseInt($("mPrice").value, 10) || C.UNIT_PRICE,
      at: Date.now(),
      by: "Admin"
    };
    var id = date.replace(/-/g, "") + "-" + rec.person + "-" + rec.mealType + "-" + Date.now().toString(36).slice(-4);
    if (S.db) {
      fbSet(ROOT + "/records/" + id, rec).then(function (ok) { if (ok) toast("추가했습니다"); });
    } else {
      S.records.push(Object.assign({ id: id }, rec));
      saveDemo();
      toast("추가했습니다 (오프라인)");
    }
    setTimeout(renderMealExisting, 250);
  }
  function delMeal(id) {
    if (!S.admin) { toast("관리자만 삭제할 수 있습니다"); return; }
    var rec = S.records.filter(function (r) { return r.id === id; })[0];
    if (!rec) return;
    if (!confirm((C.dateParts(rec.date) || {}).md + " " + rec.person + " " + rec.mealType + " 내역을 삭제할까요?")) return;
    if (S.db) fbRemove(ROOT + "/records/" + id).then(function (ok) { if (ok) toast("삭제했습니다"); });
    else { S.records = S.records.filter(function (r) { return r.id !== id; }); saveDemo(); toast("삭제했습니다 (오프라인)"); }
    setTimeout(renderMealExisting, 250);
  }

  /* ---------- 정산 표 ---------- */
  function settleMonths() {
    var months = C.monthList(S.records, S.settles);
    if (!months.length) months = [curYm()];
    return months;
  }

  function renderSettle() {
    var box = $("stTable");
    if (!box) return;
    var months = settleMonths();
    var html = '<div class="st-row hd">' +
      "<div>년월</div><div>거래명세서</div><div>수신일</div><div>대금송금일</div><div>현금영수증</div></div>";

    months.forEach(function (ym) {
      var row = C.settleRow(ym, S.settles[ym]);
      var st = C.monthStats(S.records, ym);
      html += '<div class="st-row" data-ym="' + ym + '">';

      /* 년월 — 년월 + 총 식수·총액 두 줄만 (개인 금액은 넣지 않는다) */
      html += '<button class="st-c" data-act="st-edit" data-ym="' + ym + '">' +
        '<span class="st-ym">' + C.ymLabel(ym) + "</span>" +
        '<span class="st-meals">' + st.meals + "식 · " + C.won(st.amount) + "원</span>" +
        "</button>";

      /* 거래명세서 · 현금영수증 */
      html += docCell(ym, "invoice", row.invoiceImg);
      /* 수신일 · 대금송금일 */
      html += dateCell(ym, row.collectDate);
      html += dateCell(ym, row.remitDate, true);
      html += docCell(ym, "receipt", row.receiptImg);
      html += "</div>";
    });
    box.innerHTML = html;

    var need = months.filter(function (ym) { return !C.settleRow(ym, S.settles[ym]).hasInvoice; }).length;
    $("stFoot").textContent = months.length + "개월 · 거래명세서 미등록 " + need + "건" +
      (S.admin ? " · 칸을 눌러 등록·수정할 수 있습니다" : "");
    var add = $("addMonth");
    if (add) add.hidden = !S.admin;
  }

  function docCell(ym, kind, img) {
    var label = C.DOC_KINDS[kind];
    if (img) {
      return '<button class="st-c" data-act="st-doc" data-ym="' + ym + '" data-kind="' + kind + '" aria-label="' + label + ' 사진 보기">' +
        '<img class="st-thumb" src="' + img + '" alt="' + label + '">' +
        "</button>";
    }
    return '<button class="st-c" data-act="st-edit" data-ym="' + ym + '">' +
      (S.admin ? '<span class="st-add"><svg class="ic"><use href="#i-plus"/></svg></span>'
        : '<span class="st-empty">미등록</span>') +
      "</button>";
  }

  function dateCell(ym, dateStr, isRemit) {
    var parts = C.dateParts(dateStr);
    return '<button class="st-c" data-act="st-edit" data-ym="' + ym + '">' +
      (parts
        ? '<span class="st-d">' + parts.y + '</span><span class="st-md">' + parts.md + "</span>"
        : '<span class="st-empty">' + (isRemit ? "미입력" : "미입력") + "</span>") +
      "</button>";
  }

  /* ---------- 정산 등록·수정 시트 ---------- */
  function openSettleSheet(ym) {
    if (!S.admin) { withAdmin(function () { openSettleSheet(ym); }); return; }
    var isNew = !ym;
    var cand = null;
    if (isNew) {
      /* 아직 정산 행이 없는 달만 후보로 — 기본값은 '이번 달 다음 달' */
      var have = {};
      C.monthList(S.records, S.settles).forEach(function (k) { have[k] = 1; });
      cand = [];
      var base = C.monthList(S.records, S.settles)[0] || curYm();
      for (var i = 1; i <= 8; i++) {
        var k = C.shiftYm(base, i);
        if (!have[k] && cand.indexOf(k) < 0) cand.push(k);
      }
      if (!cand.length) cand = [C.shiftYm(base, 1)];
      ym = cand[0];
    }
    var row = C.settleRow(ym, S.settles[ym] || {});
    S.edit = {
      ym: ym, isNew: isNew, cand: cand,
      invoiceImg: row.invoiceImg, invoiceAt: row.invoiceAt,
      receiptImg: row.receiptImg, receiptAt: row.receiptAt,
      collectDate: row.collectDate, remitDate: row.remitDate, memo: row.memo || "",
      exists: !!S.settles[ym]
    };
    $("stETitle").textContent = isNew ? "정산 등록" : C.ymLabel(ym) + " 정산";
    $("stESub").textContent = isNew ? "등록할 달을 고르고 사진·날짜를 넣으세요" : "관리자만 수정할 수 있습니다";
    $("stEBody").innerHTML = settleFormHtml(S.edit);
    openOv("ovSettle");
  }

  function settleFormHtml(e) {
    var st = C.monthStats(S.records, e.ym);
    var html = "";
    if (e.isNew && e.cand && e.cand.length) {
      html += '<div class="fld"><label>년월</label><div class="chipline">' +
        e.cand.map(function (k) {
          return '<button class="chip' + (k === e.ym ? " on" : "") + '" data-act="st-pick-ym" data-ym="' + k + '">' +
            C.ymLabel(k) + "</button>";
        }).join("") + "</div></div>";
    }
    html += '<div class="fld"><label>' + (e.isNew ? "이 달 정산 내용" : "년월") + '</label><div class="sumline" style="margin:0">' +
      C.ymLabel(e.ym) + " · " + st.meals + "식 " + C.won(st.amount) + "원</div></div>";
    html += upBlock("invoice", "거래명세서 사진", e.invoiceImg, e.invoiceAt);
    html += '<div class="row2">' +
      '<div class="fld"><label>수신일</label><input type="date" class="in" id="stECollect" value="' + esc(e.collectDate) + '"></div>' +
      '<div class="fld"><label>대금송금일</label><input type="date" class="in" id="stERemit" value="' + esc(e.remitDate) + '"></div>' +
      "</div>";
    html += upBlock("receipt", "현금영수증 사진", e.receiptImg, e.receiptAt);
    html += '<div class="fld"><label>메모 (선택)</label><input type="text" class="in" id="stEMemo" value="' + esc(e.memo) + '" placeholder="예: 11월분 정산 완료"></div>';
    if (!e.isNew && e.exists) {
      html += '<button class="mini warn" data-act="st-del" style="margin-top:2px">이 달 정산 내용 삭제</button>';
    }
    html += '<input type="file" class="filehide" id="fileInvoice" accept="image/*"><input type="file" class="filehide" id="fileReceipt" accept="image/*">';
    return html;
  }

  function upBlock(kind, title, img, at) {
    var stamp = at ? C.dotDate(String(at).slice(0, 10)) : "";
    return '<div class="fld"><label>' + title + "</label>" +
      '<div class="up" id="up-' + kind + '">' +
      (img ? '<img class="up-thumb" src="' + img + '" alt="' + title + '">'
        : '<div class="up-none"><svg class="ic"><use href="#i-image"/></svg></div>') +
      '<div class="up-b"><div class="up-t">' + (img ? "등록됨" : "사진 없음") + "</div>" +
      '<div class="up-s">' + (img ? (stamp ? stamp + " 등록" : "등록됨") : "촬영하거나 앨범에서 고르세요") + "</div>" +
      '<div class="up-btns"><button class="mini ' + (img ? "" : "solid") + '" data-act="pick" data-kind="' + kind + '">' +
      (img ? "바꾸기" : "사진 선택") + "</button>" +
      (img ? '<button class="mini warn" data-act="pick-clear" data-kind="' + kind + '">삭제</button>' : "") +
      "</div></div></div></div>";
  }

  function readImage(file, max, quality) {
    return new Promise(function (resolve, reject) {
      var fr = new FileReader();
      fr.onerror = function () { reject(new Error("파일을 읽지 못했습니다")); };
      fr.onload = function () {
        var img = new Image();
        img.onerror = function () { reject(new Error("사진을 열지 못했습니다")); };
        img.onload = function () {
          try {
            var size = C.fitSize(img.naturalWidth || img.width, img.naturalHeight || img.height, max);
            var cv = document.createElement("canvas");
            cv.width = size.w; cv.height = size.h;
            var ctx = cv.getContext("2d");
            ctx.fillStyle = "#fff";
            ctx.fillRect(0, 0, size.w, size.h);
            ctx.drawImage(img, 0, 0, size.w, size.h);
            resolve(cv.toDataURL("image/jpeg", quality));
          } catch (e) { reject(e); }
        };
        img.src = fr.result;
      };
      fr.readAsDataURL(file);
    });
  }

  function pickImage(kind, file) {
    if (!file) return;
    toast("사진을 줄이는 중…");
    readImage(file, 1200, 0.72).then(function (dataUrl) {
      var bytes = C.dataUrlBytes(dataUrl);
      if (S.edit) {
        if (kind === "invoice") {
          S.edit.invoiceImg = dataUrl;
          S.edit.invoiceAt = nowIso();
          if (!$("stECollect").value) $("stECollect").value = todayStr();
        } else {
          S.edit.receiptImg = dataUrl;
          S.edit.receiptAt = nowIso();
        }
      }
      refreshUp(kind);
      toast("사진을 넣었습니다 (" + Math.round(bytes / 1024) + "KB)");
    }).catch(function (e) { toast("사진을 넣지 못했습니다: " + ((e && e.message) || e)); });
  }

  function refreshUp(kind) {
    if (!S.edit) return;
    var holder = $("up-" + kind);
    if (!holder) return;
    var img = kind === "invoice" ? S.edit.invoiceImg : S.edit.receiptImg;
    var at = kind === "invoice" ? S.edit.invoiceAt : S.edit.receiptAt;
    var wrap = document.createElement("div");
    wrap.innerHTML = upBlock(kind, (C.DOC_KINDS[kind]) + " 사진", img, at);
    var fresh = wrap.querySelector(".fld");
    var outer = (holder.closest && holder.closest(".fld")) || holder.parentNode;
    outer.parentNode.replaceChild(fresh, outer);
  }

  function saveSettle() {
    if (!S.edit) return;
    if (!S.admin) { toast("관리자만 저장할 수 있습니다"); return; }
    var e = S.edit;
    var collect = ($("stECollect") || {}).value || "";
    var remit = ($("stERemit") || {}).value || "";
    var memo = ($("stEMemo") || {}).value || "";
    if (e.invoiceImg && !collect) collect = todayStr();     /* 업로드하면 수신일 자동 기록 */
    var obj = {
      ym: e.ym,
      collectDate: collect,
      remitDate: remit,
      memo: memo,
      invoice: e.invoiceImg ? { img: e.invoiceImg, at: e.invoiceAt || nowIso(), by: "Admin" } : null,
      receipt: e.receiptImg ? { img: e.receiptImg, at: e.receiptAt || nowIso(), by: "Admin" } : null,
      updatedAt: Date.now()
    };
    if (S.db) {
      fbSet(ROOT + "/settlements/" + e.ym, obj).then(function (ok) {
        if (!ok) return;
        closeOv("ovSettle");
        toast(C.ymLabel(e.ym) + " 정산을 저장했습니다");
      });
    } else {
      S.settles[e.ym] = obj;
      closeOv("ovSettle");
      saveDemo();
      toast("저장했습니다 (오프라인)");
    }
  }

  function deleteSettle() {
    if (!S.edit || !S.admin) return;
    var ym = S.edit.ym;
    if (!confirm(C.ymLabel(ym) + " 정산 내용(사진·날짜)을 지웁니다. 계속할까요?")) return;
    if (S.db) {
      fbRemove(ROOT + "/settlements/" + ym).then(function (ok) {
        if (ok) { closeOv("ovSettle"); toast("삭제했습니다"); }
      });
    } else {
      delete S.settles[ym];
      closeOv("ovSettle");
      saveDemo();
      toast("삭제했습니다");
    }
  }

  /* ---------- 사진 팝업 ---------- */
  function openPhoto(ym, kind) {
    var row = C.settleRow(ym, S.settles[ym] || {});
    var img = kind === "invoice" ? row.invoiceImg : row.receiptImg;
    if (!img) return;
    $("lbImg").src = img;
    $("lbImg").classList.remove("zoom");
    $("lbCap").innerHTML = C.ymLabel(ym) + " · " + C.DOC_KINDS[kind] +
      "<em>" + (kind === "invoice" ? row.collectDate ? "수신일 " + C.dotDate(row.collectDate) : ""
        : row.remitDate ? "대금송금일 " + C.dotDate(row.remitDate) : "") + "</em>";
    openOv("lightbox");
  }

  /* ---------- 관련 정보(용기·가격·연락처·결산 자료) ---------- */
  function findInfo(id) {
    return S.info.filter(function (it) { return it.id === id; })[0] || null;
  }

  function renderInfo() {
    var box = $("infoList");
    if (!box) return;
    var add = $("addInfo");
    if (add) add.hidden = !S.admin;
    var cnt = $("infoCount");
    if (cnt) cnt.textContent = S.info.length + "건";
    var foot = $("infoFoot");
    if (!S.info.length) {
      box.innerHTML = '<div class="inf-empty">아직 등록된 관련 정보가 없습니다.' +
        (S.admin ? "<br>[관련 정보 추가]로 첫 항목을 올려 보세요." : "") + "</div>";
      if (foot) foot.textContent = S.admin ? "" : "관리자만 추가·수정할 수 있습니다";
      syncDots();
      return;
    }
    box.innerHTML = S.info.map(infoCardHtml).join("");
    if (foot) {
      foot.textContent = S.info.length + "건 · " + (S.admin
        ? "카드의 [수정]으로 고치고 [삭제]로 지울 수 있습니다"
        : "관리자만 추가·수정할 수 있습니다");
    }
    syncDots();   /* 관련 정보 화면을 보고 있으면 빨간 점을 지운다(실시간 수신 포함) */
  }

  function infoCardHtml(it) {
    var d = C.infoWhen(it);
    return '<article class="inf-card" data-id="' + esc(it.id) + '">' +
      '<button class="inf-open" data-act="info-open" data-id="' + esc(it.id) + '">' +
      (it.img
        ? '<img class="inf-thumb" src="' + it.img + '" alt="" loading="lazy">'
        : '<span class="inf-thumb none"><svg class="ic"><use href="#i-image"/></svg></span>') +
      '<span class="inf-body">' +
      '<span class="inf-t">' + esc(it.title) + "</span>" +
      '<span class="inf-meta">' + (d ? '<span class="inf-date">' + d + "</span>" : "") +
      (it.cat ? '<span class="inf-cat">' + esc(it.cat) + "</span>" : "") + "</span>" +
      (it.desc ? '<span class="inf-desc">' + esc(it.desc) + "</span>" : "") +
      "</span></button>" +
      (S.admin
        ? '<div class="inf-tools">' +
        '<button class="mini" data-act="info-edit" data-id="' + esc(it.id) + '">수정</button>' +
        '<button class="mini warn" data-act="info-del" data-id="' + esc(it.id) + '">삭제</button>' +
        "</div>"
        : "") +
      "</article>";
  }

  /* 카드 누름 — 사진이 있으면 크게, 없으면 글만 시트로 */
  function openInfo(id) {
    var it = findInfo(id);
    if (!it) return;
    if (!it.img) {
      $("infVTitle").textContent = it.title;
      var d = C.infoWhen(it);
      $("infVMeta").textContent = ([d, it.cat].filter(Boolean).join(" · ")) || "관련 정보";
      $("infVBody").innerHTML = it.desc
        ? '<div class="inf-view-desc">' + esc(it.desc) + "</div>"
        : '<div class="empty-note">설명이 없습니다.</div>';
      openOv("ovInfoView");
      return;
    }
    var sub = [C.infoWhen(it), it.cat].filter(Boolean).join(" · ");
    var desc = it.desc ? (it.desc.length > 60 ? it.desc.slice(0, 60) + "…" : it.desc) : "";
    $("lbImg").src = it.img;
    $("lbImg").classList.remove("zoom");
    $("lbZoom").textContent = "확대";
    $("lbCap").innerHTML = esc(it.title) +
      "<em>" + esc(sub) + (desc ? " · " + esc(desc) : "") + "</em>";
    openOv("lightbox");
  }

  /* ---------- 관련 정보 등록·수정 시트 (관리자) ---------- */
  function openInfoSheet(id) {
    if (!S.admin) { withAdmin(function () { openInfoSheet(id); }); return; }
    var it = id ? findInfo(id) : null;
    if (id && !it) { toast("항목을 찾지 못했습니다"); return; }
    S.infoEdit = it
      ? { id: it.id, title: it.title, date: it.date, cat: it.cat, desc: it.desc, img: it.img, sort: it.sort, at: it.at }
      : { id: "", title: "", date: todayStr(), cat: "", desc: "", img: "", sort: 0, at: 0 };
    $("infTitle").textContent = it ? "관련 정보 수정" : "관련 정보 추가";
    $("infSub").textContent = it ? "관리자만 수정할 수 있습니다" : "제목과 사진을 넣어 등록하세요 (관리자)";
    $("inBody").innerHTML = infoFormHtml(S.infoEdit);
    openOv("ovInfo");
  }

  function infoFormHtml(e) {
    return '<div class="fld"><label>제목</label><input type="text" class="in" id="inTitle" value="' + esc(e.title) +
      '" placeholder="예: 2026.04 도시락 용기 변경 안내"></div>' +
      '<div class="row2">' +
      '<div class="fld"><label>날짜</label><input type="date" class="in" id="inDate" value="' + esc(e.date) + '"></div>' +
      '<div class="fld"><label>분류 (선택)</label><input type="text" class="in" id="inCat" value="' + esc(e.cat) +
      '" placeholder="단가표 · 결산"></div>' +
      "</div>" +
      '<div class="fld"><label>설명 (선택)</label><textarea class="in" id="inDesc" placeholder="연락처 · 적용일 · 금액처럼 나중에 볼 내용">' +
      esc(e.desc) + "</textarea></div>" +
      infoUpHtml(e.img) +
      '<input type="file" class="filehide" id="fileInfo" accept="image/*">' +
      (e.id ? '<button class="mini warn" data-act="info-del" data-id="' + esc(e.id) + '" style="margin-top:2px">이 관련 정보 삭제</button>' : "");
  }

  function infoUpHtml(img) {
    var kb = img ? Math.round(C.dataUrlBytes(img) / 1024) : 0;
    return '<div class="fld"><label>사진</label><div class="up" id="up-info">' +
      (img ? '<img class="up-thumb" src="' + img + '" alt="관련 정보 사진">'
        : '<div class="up-none"><svg class="ic"><use href="#i-image"/></svg></div>') +
      '<div class="up-b"><div class="up-t">' + (img ? "등록됨" : "사진 없음") + "</div>" +
      '<div class="up-s">' + (img
        ? (kb ? kb + "KB · 저장하면 함께 올라갑니다" : "저장하면 함께 올라갑니다")
        : "촬영하거나 앨범에서 고르세요 (자동 압축)") + "</div>" +
      '<div class="up-btns"><button class="mini ' + (img ? "" : "solid") + '" data-act="pick-info">' +
      (img ? "바꾸기" : "사진 선택") + "</button>" +
      (img ? '<button class="mini warn" data-act="pick-info-clear">삭제</button>' : "") +
      "</div></div></div></div>";
  }

  function refreshInfoUp() {
    var holder = $("inBody");
    if (!holder || !S.infoEdit) return;
    var old = holder.querySelector("#up-info");
    if (!old) return;
    var outer = (old.closest && old.closest(".fld")) || old.parentNode;
    var wrap = document.createElement("div");
    wrap.innerHTML = infoUpHtml(S.infoEdit.img);
    outer.parentNode.replaceChild(wrap.querySelector(".fld"), outer);
  }

  function pickInfo(file) {
    if (!file) return;
    toast("사진을 줄이는 중…");
    readImage(file, 1200, 0.72).then(function (dataUrl) {
      if (!S.infoEdit) return;
      S.infoEdit.img = dataUrl;
      refreshInfoUp();
      toast("사진을 넣었습니다 (" + Math.round(C.dataUrlBytes(dataUrl) / 1024) + "KB)");
    }).catch(function (e) { toast("사진을 넣지 못했습니다: " + ((e && e.message) || e)); });
  }

  function saveInfo() {
    if (!S.admin) { toast("관리자만 등록할 수 있습니다"); return; }
    var e = S.infoEdit;
    if (!e) return;
    var title = String(($("inTitle") || {}).value || "").trim();
    if (!title) { toast("제목을 입력해 주세요"); ($("inTitle") || {}).focus && $("inTitle").focus(); return; }
    var isNew = !e.id;
    var id = e.id || ("info-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5));
    var obj = {
      title: title,
      date: C.isoDate(($("inDate") || {}).value || ""),
      cat: String(($("inCat") || {}).value || "").trim(),
      desc: String(($("inDesc") || {}).value || "").trim(),
      img: e.img || "",
      sort: isNew ? C.infoTopSort(S.info) : (e.sort || 0),
      at: isNew ? Date.now() : (e.at || Date.now()),
      updatedAt: Date.now(),
      by: "Admin"
    };
    if (S.db) {
      fbSet(ROOT + "/info/" + id, obj).then(function (ok) {
        if (!ok) return;
        S.infoEdit = null;
        closeOv("ovInfo");
        toast(isNew ? "관련 정보를 등록했습니다" : "관련 정보를 수정했습니다");
      });
    } else {
      var map = {};
      S.info.forEach(function (it) { map[it.id] = it; });
      map[id] = obj;
      S.info = C.infoList(map);
      S.infoEdit = null;
      closeOv("ovInfo");
      renderInfo();
      toast(isNew ? "등록했습니다 (오프라인)" : "수정했습니다 (오프라인)");
    }
  }

  function deleteInfo(id) {
    if (!S.admin) { toast("관리자만 삭제할 수 있습니다"); return; }
    var it = findInfo(id);
    if (!it) return;
    if (!confirm("‘" + it.title + "’ 관련 정보를 삭제할까요? 사진도 함께 지워집니다.")) return;
    if (S.infoEdit && S.infoEdit.id === id) S.infoEdit = null;
    if (S.db) {
      fbRemove(ROOT + "/info/" + id).then(function (ok) {
        if (ok) { closeOv("ovInfo"); toast("삭제했습니다"); }
      });
    } else {
      S.info = S.info.filter(function (x) { return x.id !== id; });
      closeOv("ovInfo");
      renderInfo();
      toast("삭제했습니다 (오프라인)");
    }
  }

  /* ---------- 화면 전환 ---------- */
  function applyView() {
    $("viewMain").hidden = S.view !== "main";
    $("viewSettle").hidden = S.view !== "settle";
    $("viewInfo").hidden = S.view !== "info";
    $("fabAdd").hidden = S.view !== "main" || !S.admin;
    try { window.scrollTo(0, 0); } catch (e) {}   /* 화면을 바꾸면 그 화면 맨 위부터 */
  }
  function go(view) {
    view = view === "settle" ? "settle" : (view === "info" ? "info" : "main");
    var changed = S.view !== view;
    S.view = view;
    applyView();
    render();
    navWrite(changed);   /* 화면이 바뀌면 히스토리 한 칸 — 뒤로가기로 돌아올 수 있게 */
  }
  /* 앱 안의 '뒤로' — 열린 시트를 먼저, 없으면 보기를 한 단계 되돌린다 */
  function goBack() {
    var top = NAV.ovs.length ? NAV.ovs[NAV.ovs.length - 1] : "";
    if (top) { closeOv(top); return; }
    if (S.view === "main") return;
    if (navBack()) return;                  /* popstate 가 달력으로 되돌린다 */
    S.view = "main";
    applyView();
    render();
    navWrite(false);                        /* 되돌릴 칸이 없으면(주소로 바로 연 화면) 지금 칸만 */
  }
  function route() {
    var h = String(location.hash || "").replace(/^#\/?/, "");
    S.view = h === "settle" ? "settle" : (h === "info" ? "info" : "main");
    applyView();
    render();
  }

  /* ---------- 이벤트 ---------- */
  function bind() {
    document.addEventListener("click", function (ev) {
      var t = ev.target;
      var el = t && t.closest ? t.closest("[data-act]") : null;
      var closeEl = tCLosest(t, "[data-close]");
      if (closeEl) { closeOv(closeEl.getAttribute("data-close")); return; }
      if (!el) return;
      var act = el.getAttribute("data-act");
      if (act === "list") { ev.preventDefault(); openList(el.getAttribute("data-mode")); }
      else if (act === "settle") { ev.preventDefault(); go("settle"); }
      else if (act === "day") {
        var d = el.getAttribute("data-date");
        if (S.admin) openMealSheet(d); else openList(null, d);
      }
      else if (act === "del-meal") { ev.preventDefault(); ev.stopPropagation(); delMeal(el.getAttribute("data-id")); }
      else if (act === "st-edit") {
        var ym = el.getAttribute("data-ym");
        if (S.admin) openSettleSheet(ym); else toast("관리자만 등록·수정할 수 있습니다");
      }
      else if (act === "st-doc") { openPhoto(el.getAttribute("data-ym"), el.getAttribute("data-kind")); }
      else if (act === "st-del") { deleteSettle(); }
      else if (act === "st-pick-ym") {
        if (!S.edit) return;
        S.edit.collectDate = ($("stECollect") || {}).value || "";
        S.edit.remitDate = ($("stERemit") || {}).value || "";
        S.edit.memo = ($("stEMemo") || {}).value || "";
        S.edit.ym = el.getAttribute("data-ym");
        $("stETitle").textContent = "정산 등록";
        $("stEBody").innerHTML = settleFormHtml(S.edit);
      }
      else if (act === "pick") {
        var k = el.getAttribute("data-kind");
        var f = $(k === "invoice" ? "fileInvoice" : "fileReceipt");
        if (f) f.click();
      }
      else if (act === "pick-clear") {
        var k2 = el.getAttribute("data-kind");
        if (S.edit) {
          if (k2 === "invoice") { S.edit.invoiceImg = ""; S.edit.invoiceAt = ""; }
          else { S.edit.receiptImg = ""; S.edit.receiptAt = ""; }
        }
        refreshUp(k2);
      }
      else if (act === "info") { ev.preventDefault(); go("info"); }
      else if (act === "info-open") { ev.preventDefault(); openInfo(el.getAttribute("data-id")); }
      else if (act === "info-edit") { ev.preventDefault(); ev.stopPropagation(); openInfoSheet(el.getAttribute("data-id")); }
      else if (act === "info-del") { ev.preventDefault(); ev.stopPropagation(); deleteInfo(el.getAttribute("data-id")); }
      else if (act === "pick-info") { ev.preventDefault(); var fInfo = $("fileInfo"); if (fInfo) fInfo.click(); }
      else if (act === "pick-info-clear") {
        ev.preventDefault();
        if (S.infoEdit) { S.infoEdit.img = ""; refreshInfoUp(); }
      }
      else if (act === "admin") {
        if (S.admin) {
          S.admin = false; saveSession(); renderChip();
          closeOv("setSheet");
          toast("관리자에서 나왔습니다 — 조회 화면입니다");
          render();
        } else {
          /* 설정 시트 → 인증 시트: 한 칸을 갈아 끼운다(뒤로가기 기록이 어긋나지 않게) */
          NAV.quiet = true;
          try { closeOv("setSheet"); openAdminSheet(null); }
          finally { NAV.quiet = false; }
          navWrite(false);
        }
      }
      else if (act === "reload") { reloadData(); }
    });

    document.addEventListener("change", function (ev) {
      var t = ev.target;
      if (!t) return;
      if (t.id === "mDate") renderMealExisting();
      if (t.id === "fileInvoice") pickImage("invoice", t.files && t.files[0]);
      if (t.id === "fileReceipt") pickImage("receipt", t.files && t.files[0]);
      if (t.id === "fileInfo") pickInfo(t.files && t.files[0]);
    });

    $("navPrev").addEventListener("click", function () {
      if (S.view !== "main" || NAV.ovs.length) { goBack(); return; }
      S.ym = C.shiftYm(S.ym, -1);
      render();
    });
    $("navNext").addEventListener("click", function () {
      S.ym = C.shiftYm(S.ym, 1);
      render();
    });
    $("admChip").addEventListener("click", function () { openOv("setSheet"); });
    $("fabAdd").addEventListener("click", function () { openMealSheet(todayStr()); });
    $("mAdd").addEventListener("click", addMeal);
    $("pwOk").addEventListener("click", submitPw);
    $("pwInput").addEventListener("keydown", function (e) { if (e.key === "Enter") submitPw(); });
    $("stSave").addEventListener("click", saveSettle);
    $("addMonth").addEventListener("click", function () { openSettleSheet(null); });
    $("addInfo").addEventListener("click", function () { openInfoSheet(null); });
    $("inSave").addEventListener("click", saveInfo);
    $("lbClose").addEventListener("click", function () { closeOv("lightbox"); });
    $("lbZoom").addEventListener("click", function () {
      $("lbImg").classList.toggle("zoom");
      $("lbZoom").textContent = $("lbImg").classList.contains("zoom") ? "맞추기" : "확대";
    });
    $("lbImg").addEventListener("click", function () { $("lbZoom").click(); });
    $("lightbox").addEventListener("click", function (e) { if (e.target.id === "lightbox") closeOv("lightbox"); });
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape") return;
      ["ovList", "ovMeal", "ovSettle", "ovInfo", "ovInfoView", "ovAdmin", "setSheet", "ovInstall", "lightbox"].forEach(function (id) {
        var el = $(id); if (el && !el.hidden) closeOv(id);
      });
    });
    window.addEventListener("hashchange", route);
    /* 안드로이드 시스템 뒤로가기(<) — 앱을 나가지 않고 보던 화면으로 */
    window.addEventListener("popstate", onPop);
    /* 화면 회전·주소창 표시/숨김처럼 보이는 높이가 바뀔 때 다시 맞춘다 */
    window.addEventListener("resize", fitHeight);
    window.addEventListener("orientationchange", fitHeight);
    if (window.visualViewport) window.visualViewport.addEventListener("resize", fitHeight);
    /* 뒤로 가기·bfcache 복귀 때도 열린 시트가 없으면 잠금을 반드시 풀어 둔다 */
    window.addEventListener("pageshow", function () { syncLock(); fitHeight(); });
  }

  /* 설정 시트의 [데이터 새로고침] — 페이지를 통째로 새로 읽지 않고
     지금 보고 있는 달·화면·스크롤 위치를 그대로 둔 채 Firebase 에서 다시 받아 온다.
     (예전 location.reload() 는 화면이 다시 그려지며 높이 계산이 어긋나
      하단 버튼이 잘린 채 스크롤이 막히는 원인이 됐다 — 2026-11-29) */
  function reloadData() {
    closeOv("setSheet");
    if (!S.db) { render(); toast("오프라인 데이터를 다시 읽었습니다"); return; }
    toast("데이터를 새로 불러오는 중…");
    S.db.ref(ROOT).once("value").then(function (snap) {
      var v = snap.val() || {};
      S.records = toRecordArray(v.records);
      S.settles = v.settlements || {};
      S.info = C.infoList(v.info);
      S.config = v.config || {};
      S.loaded = true;
      render();
      toast("데이터를 새로 불러왔습니다");
    }).catch(function (e) {
      toast("새로고침 실패 — 연결을 확인해 주세요");
    });
  }

  function tCLosest(t, sel) {
    var el = t;
    while (el && el !== document) {
      if (el.matches && el.matches(sel)) return el;
      el = el.parentNode;
    }
    return null;
  }

  /* pwa.js(설치 시트)가 같은 시트 열기·닫기를 쓰도록 노출 — 스크롤 잠금이 한 곳에서 돈다 */
  window.DS_UI = { openOv: openOv, closeOv: closeOv };

  /* ---------- 시작 ---------- */
  function boot() {
    var q = {};
    try { q = new URLSearchParams(location.search); } catch (e) {}
    if (q.get("sandbox") === "1") { ROOT = ROOT + "/sandbox"; S.sandbox = true; }
    S.ym = (q.get("ym") || "").match(/^\d{4}-\d{2}$/) ? q.get("ym") : curYm();
    loadSession();
    bind();
    fitHeight();
    renderChip();
    /* 히스토리의 기준 칸 — 여기에 지금 화면 상태를 적어 둔다 */
    NAV.i = 0;
    NAV.ovs = [];
    var deep = String(window.location.hash || "");
    var deepView = /^#\/settle$/.test(deep) ? "settle" : (/^#\/info$/.test(deep) ? "info" : "");
    if (deepView) {
      /* 주소로 서브화면을 바로 열었다 — 뒤로가기 한 번이면 달력으로 오도록 그 앞 칸을 심는다
         (주소를 먼저 읽어 두고 바꾸다 — replaceState 가 해시를 바꾸면 다시 읽을 수 없다) */
      S.view = deepView;
      applyView();
      render();
      try { history.replaceState({ v: "main", ovs: [], i: 0 }, "", location.pathname + location.search + "#/"); } catch (e) {}
      NAV.i = 1;
      try { history.pushState(navState(), "", navUrl()); } catch (e) {}
    } else {
      try { history.replaceState({ v: "main", ovs: [], i: 0 }, "", navUrl()); } catch (e) {}
      if (deep) route(); else render();
    }
    startFirebase();
  }

  /* 화면 높이를 '지금 실제로 보이는 높이'(visualViewport)로 잡아 둔다.
     인앱 브라우저·독립 실행 앱 중에는 100dvh·100svh 가 실제 화면보다 큰 값으로 계산돼
     본문 아래가 시스템 바에 가린 채 스크롤도 되지 않는 기기가 있다(2026-11-29 카일 제보).
     CSS 는 body{min-height:var(--vvh,100svh)} 로 이 값을 먼저 쓴다. */
  function fitHeight() {
    try {
      var vv = window.visualViewport;
      var h = vv && vv.height ? Math.round(vv.height) : 0;
      var root = document.documentElement;
      if (h > 240) root.style.setProperty("--vvh", h + "px");
      else root.style.removeProperty("--vvh");
    } catch (e) {}
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  /* 테스트용(순수 함수는 core.js) — 화면 조작 없이 상태만 본다 */
  return {
    state: function () { return S; },
    setRecords: function (arr) { S.records = arr || []; render(); },
    openSettleSheet: openSettleSheet,
    reloadData: reloadData,
    openList: openList,
    openInfoSheet: openInfoSheet,
    renderInfo: renderInfo,
    go: go, render: render, syncDots: syncDots,
    goBack: goBack,
    nav: function () { return { i: NAV.i, ovs: NAV.ovs.slice() }; },
    settleFormHtml: settleFormHtml,
    infoFormHtml: infoFormHtml
  };
})();
if (typeof globalThis !== "undefined") { try { globalThis.__dsApp = App; } catch (e) {} }
