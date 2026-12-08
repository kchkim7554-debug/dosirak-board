#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""도시락 관리 — 단위 테스트 (Node 없이 QuickJS 로 core.js 를 돌린다).

    python3 test/run_tests.py            전체 검사
    python3 test/run_tests.py --verbose  통과 항목도 모두 출력

검사 범위
  1. core.js 순수 계산 — 돈·날짜·집계·월말 예상·정산 행
  2. 배포 데이터(10월 42식 346,500원 · 11월 46식 379,500원) 재현
  3. 관련 정보 정렬·날짜 정규화(용기·가격·연락처·결산)
  4. index.html 껍데기 — 앱 이름·5컬럼 정산 표·관련 정보 화면·버튼·스크립트 순서
  5. 버전 일치( index.html · pwa.js · sw.js · version.json · manifest.json )
  6. 관리자 암호 해시(평문 미포함) 확인
  7. app.js · pwa.js 문법 검사
  8. 관련 정보 권한(관리자만 등록·수정·삭제)·경로(/info)
 12. 안드로이드 뒤로가기(<) — 히스토리 연동(시트·화면 되돌리기)
"""
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

try:
    import quickjs
except ImportError:
    sys.exit("quickjs 모듈이 필요합니다: pip install quickjs")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VERBOSE = "--verbose" in sys.argv

PASS = 0
FAIL = 0
FAILED = []


def ok(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        if VERBOSE:
            print("  ✓ " + name)
    else:
        FAIL += 1
        FAILED.append(name + (("  → " + str(extra)) if extra else ""))
        print("  ✗ " + name + (("  → " + str(extra)) if extra else ""))


def eq(name, got, want):
    ok(name, got == want, "기대 %r / 실제 %r" % (want, got))


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def section(title):
    print("\n[" + title + "]")


# ---------------------------------------------------------------- 준비
ctx = quickjs.Context()
ctx.eval(read("core.js"))
ctx.eval("""
var SEED = (function(){
  var out = [];
  var OCT = [1,7,13,15,17,19,21,23,27,31], NOV = [2,4,6,10,12,14,16,18,20,24];
  function add(d, p, m){ out.push({id:d+"-"+p+"-"+m, date:d, person:p, mealType:m, price:8250}); }
  var P = ["김기춘","조명수"], M = ["중식","석식"];
  function pad(n){ return (n<10?"0":"")+n; }
  OCT.forEach(function(day){ P.forEach(function(p){ M.forEach(function(m){ add("2026-10-"+pad(day), p, m); }); }); });
  NOV.forEach(function(day){ P.forEach(function(p){ M.forEach(function(m){ add("2026-11-"+pad(day), p, m); }); }); });
  P.forEach(function(p){ add("2026-11-26", p, "석식"); });
  P.forEach(function(p){ M.forEach(function(m){ add("2026-11-28", p, m); }); });
  M.forEach(function(m){ add("2026-10-29", "조명수", m); });
  return out;
})();
var C = DS_CORE;
""")

# ---------------------------------------------------------------- 1. 기본 계산
section("1. 돈 · 날짜")
eq("won(0)", ctx.eval("C.won(0)"), "0")
eq("won(8250)", ctx.eval("C.won(8250)"), "8,250")
eq("won(379500)", ctx.eval("C.won(379500)"), "379,500")
eq("won(1234567)", ctx.eval("C.won(1234567)"), "1,234,567")
eq("won 문자열 숫자", ctx.eval("C.won('346500')"), "346,500")
eq("ymLabel(2026-11)", ctx.eval("C.ymLabel('2026-11')"), "2026년 11월")
eq("ymLabel(2027-01)", ctx.eval("C.ymLabel('2027-01')"), "2027년 1월")
eq("shiftYm +1", ctx.eval("C.shiftYm('2026-11', 1)"), "2026-12")
eq("shiftYm +2 해 넘김", ctx.eval("C.shiftYm('2026-12', 1)"), "2027-01")
eq("shiftYm -1", ctx.eval("C.shiftYm('2026-01', -1)"), "2025-12")
eq("validYm 정상", ctx.eval("C.validYm('2026-11')"), True)
eq("validYm 13월", ctx.eval("C.validYm('2026-13')"), False)
eq("validYm 빈 값", ctx.eval("C.validYm('')"), False)
eq("daysInMonth 2026-11", ctx.eval("C.daysInMonth('2026-11')"), 30)
eq("daysInMonth 2026-12", ctx.eval("C.daysInMonth('2026-12')"), 31)
eq("daysInMonth 2028-02(윤년)", ctx.eval("C.daysInMonth('2028-02')"), 29)
eq("dateParts", ctx.eval("JSON.stringify(C.dateParts('2026-11-30'))"), '{"y":"2026","md":"11.30"}')
eq("dateParts 빈 값", ctx.eval("C.dateParts('')"), None)
eq("isoDate 점 표기", ctx.eval("C.isoDate('2026.12.3')"), "2026-12-03")
eq("isoDate 슬래시", ctx.eval("C.isoDate('2026/12/03')"), "2026-12-03")
eq("isoDate 이상값", ctx.eval("C.isoDate('12월')"), "")
eq("dotDate", ctx.eval("C.dotDate('2026-11-30')"), "2026.11.30")
eq("korDate", ctx.eval("C.korDate('2026-11-28')"), "2026년 11월 28일")
eq("weekdayKo 2026-11-28", ctx.eval("C.weekdayKo('2026-11-28')"), "토")

# ---------------------------------------------------------------- 2. 집계
section("2. 식수 집계 (10월·11월 실제 데이터)")
eq("전체 기록 수", ctx.eval("SEED.length"), 88)
eq("10월 식수", ctx.eval("C.monthStats(SEED,'2026-10').meals"), 42)
eq("10월 금액", ctx.eval("C.monthStats(SEED,'2026-10').amount"), 346500)
eq("10월 김기춘", ctx.eval("C.monthStats(SEED,'2026-10').byPerson['김기춘'].meals"), 20)
eq("10월 조명수", ctx.eval("C.monthStats(SEED,'2026-10').byPerson['조명수'].meals"), 22)
eq("11월 식수", ctx.eval("C.monthStats(SEED,'2026-11').meals"), 46)
eq("11월 금액", ctx.eval("C.monthStats(SEED,'2026-11').amount"), 379500)
eq("11월 김기춘", ctx.eval("C.monthStats(SEED,'2026-11').byPerson['김기춘'].meals"), 23)
eq("11월 조명수 금액", ctx.eval("C.monthStats(SEED,'2026-11').byPerson['조명수'].amount"), 189750)
eq("11-26 하루 2식", ctx.eval("C.dayStats(SEED,'2026-11-26').meals"), 2)
eq("11-26 금액", ctx.eval("C.dayStats(SEED,'2026-11-26').amount"), 16500)
eq("11-26 메모", ctx.eval("C.dayNote(SEED,'2026-11-26')"), "중식0·석식2")
eq("11-28 메모 없음(정상 4식)", ctx.eval("C.dayNote(SEED,'2026-11-28')"), "")
eq("기록 없는 날 메모 없음", ctx.eval("C.dayNote(SEED,'2026-11-27')"), "")
eq("11-27 3식이면 메모", ctx.eval("C.dayNote([{date:'2026-11-27',person:'김기춘',mealType:'중식',price:8250},"
                                "{date:'2026-11-27',person:'김기춘',mealType:'석식',price:8250},"
                                "{date:'2026-11-27',person:'조명수',mealType:'중식',price:8250}],'2026-11-27')"),
   "중식2·석식1")
eq("이상한 기록은 무시", ctx.eval("C.monthStats([null, 1, {date:'2026-11-02',person:'김기춘',mealType:'중식',price:8250},'x'],'2026-11').meals"), 1)

# ---------------------------------------------------------------- 3. 월말 예상
section("3. 월말 예상")
eq("11-28 기준 남은 짝수 근무일", ctx.eval("JSON.stringify(C.remainingWorkDays('2026-11',SEED,'2026-11-28'))"), "[30]")
eq("11-28 예상 합계 식수", ctx.eval("C.forecast(SEED,'2026-11','2026-11-28').total.meals"), 50)
eq("11-28 예상 합계 금액", ctx.eval("C.forecast(SEED,'2026-11','2026-11-28').total.amount"), 412500)
eq("11-28 예상 조명수 금액", ctx.eval("C.forecast(SEED,'2026-11','2026-11-28').cho.amount"), 206250)
eq("11-28 추가 식수", ctx.eval("C.forecast(SEED,'2026-11','2026-11-28').addedMeals"), 4)
eq("11-28 배지 문구", ctx.eval("C.forecast(SEED,'2026-11','2026-11-28').addedMeals > 0 ? '+' + C.forecast(SEED,'2026-11','2026-11-28').addedMeals + '식' : '확정'"), "+4식")
eq("기준 문구에 남은 날짜", ctx.eval("C.forecast(SEED,'2026-11','2026-11-28').basis.indexOf('30일 근무') >= 0"), True)
eq("기준 문구에 4식", ctx.eval("C.forecast(SEED,'2026-11','2026-11-28').basis.indexOf('1일 × 4식 = +4식') >= 0"), True)
eq("지난 달은 확정", ctx.eval("C.forecast(SEED,'2026-10','2026-11-28').confirmed"), True)
eq("지난 달 예상 = 현재", ctx.eval("C.forecast(SEED,'2026-10','2026-11-28').total.amount"), 346500)
eq("11-30 기록 후엔 확정", ctx.eval("C.forecast(SEED.concat([{date:'2026-11-30',person:'김기춘',mealType:'중식',price:8250}]),'2026-11','2026-11-30').addedMeals"), 0)
eq("일요일은 근무일 아님(2026-11-29)", ctx.eval("C.remainingWorkDays('2026-11',[],'2026-11-27').indexOf(29) < 0"), True)
eq("공휴일 제외(2026-12-25)", ctx.eval("C.remainingWorkDays('2026-12',[],'2026-12-23').indexOf(25) < 0"), True)
eq("짝수일만(2026-12)", ctx.eval("JSON.stringify(C.remainingWorkDays('2026-12',[],'2026-12-01'))"), "[2,4,8,10,12,14,16,18,22,24,26,28,30]")
eq("단가 기본값", ctx.eval("C.forecast([],'2026-11','2026-11-01').avgUnit"), 8250)

# ---------------------------------------------------------------- 4. 정산
section("4. 도시락 대금 정산")
eq("settleRow 빈 값", ctx.eval("JSON.stringify(C.settleRow('2026-11',null))"),
   json.dumps({"ym": "2026-11", "invoiceImg": "", "invoiceAt": "", "invoiceBy": "",
               "receiptImg": "", "receiptAt": "", "receiptBy": "",
               "collectDate": "", "remitDate": "", "memo": "", "updatedAt": 0,
               "hasInvoice": False, "hasReceipt": False}, ensure_ascii=False, separators=(",", ":")))
row = {"collectDate": "2026.12.02", "remitDate": "2026-12-03",
       "invoice": {"img": "data:image/jpeg;base64,AAA", "at": "2026-12-02T01:00:00Z", "by": "Admin"},
       "receipt": {"img": "data:image/jpeg;base64,BBB", "at": "2026-12-03T01:00:00Z"}}
eq("settleRow 년월", ctx.eval("C.settleRow('2026-11',%s).ym" % json.dumps(row)), "2026-11")
eq("settleRow 수신일 정규화", ctx.eval("C.settleRow('2026-11',%s).collectDate" % json.dumps(row)), "2026-12-02")
eq("settleRow 사진 있음", ctx.eval("C.settleRow('2026-11',%s).hasInvoice" % json.dumps(row)), True)
eq("settleRow 현금영수증 있음", ctx.eval("C.settleRow('2026-11',%s).hasReceipt" % json.dumps(row)), True)
eq("옛 형식(문자열) 사진도 읽기", ctx.eval("C.settleRow('2026-11',{invoice:'data:image/png;base64,ZZZ'}).invoiceImg"), "data:image/png;base64,ZZZ")
eq("정산 완료 판정", ctx.eval("C.settleState(C.settleRow('2026-11',%s))" % json.dumps(row)), "done")
eq("진행 중 판정", ctx.eval("C.settleState(C.settleRow('2026-11',{invoice:{img:'x'}}))"), "part")
eq("미등록 판정", ctx.eval("C.settleState(C.settleRow('2026-11',{}))"), "none")
eq("미등록 문구", ctx.eval("C.settleStateLabel(C.settleRow('2026-11',{}))"), "미등록")
eq("월 목록(최신 먼저)", ctx.eval("JSON.stringify(C.monthList(SEED,{'2026-12':{}}))"), '["2026-12","2026-11","2026-10"]')
eq("월 목록 — 기록만 있어도 포함", ctx.eval("JSON.stringify(C.monthList(SEED,{}))"), '["2026-11","2026-10"]')
eq("월 목록 — 이상한 키 제외", ctx.eval("JSON.stringify(C.monthList([],{'2026-13':{}, 'x':{}, '2026-01':{}}))"), '["2026-01"]')
eq("사진 크기 계산(빈 값)", ctx.eval("C.dataUrlBytes('')"), 0)
ok("사진 크기 계산(base64)", 70000 < ctx.eval("C.dataUrlBytes('data:image/jpeg;base64,' + 'A'.repeat(100000))") < 76000,
   ctx.eval("C.dataUrlBytes('data:image/jpeg;base64,' + 'A'.repeat(100000))"))
eq("긴 변 줄이기(가로)", ctx.eval("JSON.stringify(C.fitSize(2400,1200,1200))"), '{"w":1200,"h":600}')
eq("긴 변 줄이기(세로)", ctx.eval("JSON.stringify(C.fitSize(800,3200,1200))"), '{"w":300,"h":1200}')
eq("작은 사진은 그대로", ctx.eval("JSON.stringify(C.fitSize(800,600,1200))"), '{"w":800,"h":600}')
eq("크기 0 은 그대로", ctx.eval("JSON.stringify(C.fitSize(0,0,1200))"), '{"w":0,"h":0}')

# ---------------------------------------------------------------- 4B. 관련 정보
section("4B. 관련 정보(용기·가격·연락처·결산)")
eq("infoItem 기본값", ctx.eval("JSON.stringify(C.infoItem('x', null))"),
   json.dumps({"id": "x", "title": "", "date": "", "cat": "", "desc": "", "img": "",
               "sort": 999, "at": 0, "updatedAt": 0}, ensure_ascii=False, separators=(",", ":")))
inf_node = {
    "b": {"title": "B", "date": "2026-05-28", "sort": 2, "img": "data:image/jpeg;base64,AA"},
    "a": {"title": "A", "date": "2026.11.3", "sort": 1, "cat": "단가표", "desc": "설명"},
    "c": {"title": "C", "sort": 3},
    "junk": "x",
}
node_js = json.dumps(inf_node, ensure_ascii=False)
eq("infoList 순서(sort 순)", ctx.eval("JSON.stringify(C.infoList(%s).map(function(i){return i.id;}))" % node_js),
   '["a","b","c"]')
eq("infoList 이상한 값 무시", ctx.eval("C.infoList(%s).length" % node_js), 3)
eq("infoList 빈 값", ctx.eval("C.infoList(null).length"), 0)
eq("infoList 날짜 정규화", ctx.eval("C.infoList(%s)[0].date" % node_js), "2026-11-03")
eq("infoWhen 점 표기", ctx.eval("C.infoWhen(C.infoList(%s)[0])" % node_js), "2026.11.03")
eq("infoWhen 날짜 없음", ctx.eval("C.infoWhen(C.infoList(%s)[2])" % node_js), "")
eq("infoItem 사진·분류 보존", ctx.eval("C.infoList(%s)[0].cat + '|' + (C.infoList(%s)[1].img ? 'img' : '')"
   % (node_js, node_js)), "단가표|img")
eq("sort 없으면 999", ctx.eval("C.infoList({'x':{title:'X'}})[0].sort"), 999)
eq("sort 같으면 날짜 최신 먼저",
   ctx.eval("JSON.stringify(C.infoList({'x':{title:'X',date:'2026-01-01',sort:1},'y':{title:'Y',date:'2026-09-09',sort:1}}).map(function(i){return i.id;}))"),
   '["y","x"]')
eq("새 항목 sort = 맨 위", ctx.eval("C.infoTopSort([{sort:3},{sort:1},{sort:5}])"), 0)
eq("첫 항목 sort = 1", ctx.eval("C.infoTopSort([])"), 1)
eq("sort 글자도 읽기", ctx.eval("C.infoTopSort([{sort:'4'}])"), 3)

# ---------------------------------------------------------------- 5. index.html 껍데기
section("5. index.html 껍데기")
html = read("index.html")
ok("앱 이름 '도시락 관리' (title)", "<title>도시락 관리</title>" in html)
ok("상단 제목 '도시락 관리'", 'id="ttlSub"' in html and '>도시락 관리<' in html)
ok("manifest 연결", 'rel="manifest" href="manifest.json"' in html)
ok("테마 컬러", 'name="theme-color"' in html)
ok("viewport-fit(안전영역)", "viewport-fit=cover" in html)
for bid in ["sumMeals", "sumAmount", "kimMeals", "kimAmount", "choMeals", "choAmount",
            "fxKimMeals", "fxChoMeals", "fxTotalMeals", "fxTotalAmount", "fxBasis",
            "calGrid", "stTable", "addMonth", "admChip", "fabAdd", "setSheet", "lightbox"]:
    ok("요소 #" + bid, ('id="%s"' % bid) in html)
ok("김기춘 리스트 버튼", 'data-mode="kim"' in html and "김기춘 리스트" in html)
ok("조명수 리스트 버튼", 'data-mode="cho"' in html and "조명수 리스트" in html)
ok("총 리스트 버튼", 'data-mode="total"' in html and "총 리스트" in html)
ok("정산 버튼 문구", "거래명세서, 도시락대금 정산 결과" in html)
ok("정산 화면 제목", "도시락 대금 정산" in html)
ok("내역 추가 시트 순서 — 날짜 → 선택 날짜 등록 내역 → 입력 폼(이름·구분·단가)",
   html.index('id="mDate"') < html.index('id="mExisting"') < html.index('id="mPerson"') < html.index('id="mPrice"'))
ok("관련 정보 버튼(📋)", 'data-act="info"' in html and "📋" in html and "관련 정보" in html)
for bid in ["viewInfo", "infoList", "infoCount", "infoFoot", "addInfo",
            "ovInfo", "inBody", "inSave", "infTitle", "ovInfoView", "infVBody"]:
    ok("관련 정보 요소 #" + bid, ('id="%s"' % bid) in html)
ok("관련 정보 화면 제목", 'id="viewInfo"' in html and "용기·가격 안내" in html)
ok("관련 정보 버튼은 정산 버튼과 같은 줄(높이 유지)",
   ".act.wide{grid-column:1/3" in html and ".act.info{grid-column:3/4" in html)
# 2026-11-29 카일 요청 — 정산 버튼 바탕을 민트색으로(네이비 → 민트, 진한 글씨)
_wide = re.search(r"\.act\.wide\{([^}]*)\}", html).group(1)
ok("정산 버튼 민트색 바탕", all(c in _wide for c in ("#5eead4", "#2dd4bf", "#14b8a6")))
ok("정산 버튼 진한 글씨(#0f172a)", "color:#0f172a" in _wide and "color:#fff" not in _wide)
ok("네이비 그라데이션 제거", "#0f172a,#1e293b" not in _wide)
ok("관련 정보 이미지 정보 심볼", 'id="i-info"' in html)
ok("정산 표 그리드 5칸", "grid-template-columns:26% 18% 20% 20% 16%" in html)
ok("모달 스크롤 잠금 CSS", "html.lock,body.lock{overflow:hidden" in html)
ok("PWA 배너 CSS", ".pwap{" in html and ".pwaset{" in html)
ok("CDN 의존 없음(Tailwind·FontAwesome 없음)", "tailwindcss" not in html and "font-awesome" not in html)
ok("스크립트 순서 core → pwa → app",
   html.index('<script src="core.js') < html.index('<script src="pwa.js') < html.index('<script src="app.js'))
ok("관리자 암호 입력란", 'id="pwInput"' in html and 'type="password"' in html)
ok("관리자에게만 보이는 FAB", 'id="fabAdd"' in html)
ok("문서 lang=ko", '<html lang="ko">' in html)

# ---------------------------------------------------------------- 6. 버전 일치
section("6. 버전 일치")
v_html = re.search(r'DS_APP_VERSION = "([^"]+)"', html).group(1)
v_pwa = re.search(r'FALLBACK_VERSION = "([^"]+)"', read("pwa.js")).group(1)
v_sw = re.search(r'const VERSION = "([^"]+)"', read("sw.js")).group(1)
v_json = json.loads(read("version.json"))["version"]
mani = json.loads(read("manifest.json"))
eq("index.html = version.json", v_html, v_json)
eq("pwa.js = version.json", v_pwa, v_json)
eq("sw.js = version.json", v_sw, v_json)
ok("manifest 아이콘에 버전 쿼리", all(v_json in i["src"] for i in mani["icons"]))
ok("manifest 이름", mani["name"] == "도시락 관리" and mani["short_name"] == "도시락 관리")
ok("manifest standalone", mani["display"] == "standalone")
for f in ["icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png",
          "icons/apple-touch-icon-180.png", "icons/favicon-32.png", "icons/favicon-16.png"]:
    ok("아이콘 파일 " + f, os.path.exists(os.path.join(ROOT, f)))
ok("아이콘 512 실제 크기", open(os.path.join(ROOT, "icons/icon-512.png"), "rb").read(24)[16:24] ==
   (512).to_bytes(4, "big") + (512).to_bytes(4, "big"))

# ---------------------------------------------------------------- 7. 관리자 암호
section("7. 관리자 암호")
appjs = read("app.js")
m_hash = re.search(r'DEFAULT_PW_HASH = "([0-9a-f]{64})"', appjs)
ok("해시 상수 형식", bool(m_hash))
m_salt = re.search(r'ADMIN_PW_SALT = "([^"]+)"', appjs)
ok("salt 는 이 앱 전용", bool(m_salt) and m_salt.group(1) != "grandfirst-board|")
# 게시판 관리와 같은 암호를 쓰되 salt 가 달라 해시가 달라야 한다
board_hash = "36c3d0d67a8be4415b438ec9121fade6f2fdb8e5ea4d79df4560dadcf9458fdb"
ok("게시판 관리와 다른 해시", bool(m_hash) and m_hash.group(1) != board_hash)
# 평문은 저장소에 두지 않는다 — 확인이 필요할 때만 환경변수로 넘긴다(커밋되는 파일에는 남기지 않음)
pw_env = os.environ.get("DOSIRAK_PW")
if pw_env and m_hash:
    calc = hashlib.sha256((m_salt.group(1) + pw_env).encode()).hexdigest()
    eq("암호 해시 일치(환경변수로 확인)", calc, m_hash.group(1))
else:
    print("  ·암호 대조는 DOSIRAK_PW=… python3 test/run_tests.py 로 확인합니다(평문 미저장)")
ok("소스에 비밀번호 같은 리터럴 없음",
   not re.search(r'(password|passwd|pw)\s*[:=]\s*["\'][^"\']{4,}["\']', appjs, re.I))
saves = re.findall(r'localStorage\.setItem\(([^;]+);', appjs)
ok("입력값은 기기에 저장하지 않음(세션·확인 표시만)",
   bool(saves) and all(('"admin"' in s) or ("demoRecords" in s) or ("seenKey(" in s) for s in saves), saves)
ok("새 글 확인 표시는 기기 안에만(시각·지문)",
   'localStorage.setItem(seenKey(kind), JSON.stringify(mark))' in appjs)

# ---------------------------------------------------------------- 8. 앱 문법 · 동작
section("8. app.js · pwa.js 문법과 권한 흐름")
def syntax_ok(src, label):
    try:
        r = ctx.eval("(typeof (function(){\n" + src + "\n}))")
        return r == "function"
    except Exception as e:  # quickjs 는 문법 오류를 예외로 올린다
        print("   문법 오류(%s): %s" % (label, e))
        return False


ok("app.js 문법", syntax_ok(appjs, "app.js"))
ok("pwa.js 문법", syntax_ok(read("pwa.js"), "pwa.js"))
ok("관리자만 식수 추가", "function addMeal()" in appjs and 'if (!S.admin) { toast("관리자만 기록할 수 있습니다")' in appjs)
ok("관리자만 삭제", 'if (!S.admin) { toast("관리자만 삭제할 수 있습니다")' in appjs)
ok("관리자만 정산 저장", 'if (!S.admin) { toast("관리자만 저장할 수 있습니다")' in appjs)
ok("정산 표 헤더 5컬럼", all(('>' + h + '<') in appjs for h in ["년월", "거래명세서", "수신일", "대금송금일", "현금영수증"]))
ok("정산 표 옛 '조명수만' 클래스(st-mine) 제거",
   "st-mine" not in appjs and "st-mine" not in html)
_cell = re.search(r'/\* 년월[^\n]*\*/\n(.*?)"</button>";', appjs, re.S)
ok("정산 표 년월 칸 = 2줄(년월 + 총 식수·총액)만, 개인 금액 없음",
   bool(_cell) and _cell.group(1).count("st-ym") == 1 and _cell.group(1).count("st-meals") == 1
   and "김기춘" not in _cell.group(1) and "조명수" not in _cell.group(1)
   and "st-p" not in _cell.group(1),
   _cell.group(1) if _cell else "년월 칸 블록을 찾지 못함")
ok("'수금' 옛 표기가 화면에 남지 않음(수신일로 통일)",
   ("수금" not in appjs) and ("수금" not in html) and ("수금" not in read("core.js")))
ok("정산 시트 라벨도 수신일", '<label>수신일</label>' in appjs)
ok("상단 안내 문구 수신·송금일", "수신·송금일" in html)
ok("사진 업로드 input(거래명세서·현금영수증)", 'id="fileInvoice"' in appjs and 'id="fileReceipt"' in appjs)
ok("행별 월 목록(최신 먼저)", "C.monthList(S.records, S.settles)" in appjs and "months.forEach" in appjs)
ok("일반 사용자 사진 보기 허용", 'else if (act === "st-doc")' in appjs)
ok("일반 사용자 정산 수정은 안내만", 'if (S.admin) openSettleSheet(ym); else toast("관리자만 등록·수정할 수 있습니다")' in appjs)
ok("일반 사용자 날짜 탭은 조회", 'if (S.admin) openMealSheet(d); else openList(null, d);' in appjs)
ok("수신일 자동 기록", 'if (e.invoiceImg && !collect) collect = todayStr();' in appjs)
ok("사진 리사이즈(1200px, q0.72)", "readImage(file, 1200, 0.72)" in appjs)
ok("관련 정보 실시간 구독", 'ROOT + "/info"' in appjs and "C.infoList(s.val())" in appjs)
ok("관련 정보 저장 경로 /info/{id}", 'ROOT + "/info/" + id' in appjs)
ok("관리자만 관련 정보 등록", 'if (!S.admin) { toast("관리자만 등록할 수 있습니다")' in appjs)
ok("관리자만 관련 정보 삭제", 'if (!S.admin) { toast("관리자만 삭제할 수 있습니다")' in appjs)
ok("관련 정보 삭제 전 확인창", "관련 정보를 삭제할까요" in appjs and "confirm(" in appjs)
ok("관련 정보 화면 주소 #/info", '"#/info"' in appjs and 'h === "info"' in appjs)
ok("관련 정보 카드는 라이트박스를 재사용", 'function openInfo(id)' in appjs and 'openOv("lightbox")' in appjs)
ok("관련 정보 수정·삭제 버튼은 관리자만", "function infoCardHtml(it)" in appjs and "inf-tools" in appjs
   and "(S.admin" in appjs)
ok("관련 정보 시트도 스크롤 잠금·ESC 목록에 포함", appjs.count('"ovInfo"') >= 3 and appjs.count('"ovInfoView"') >= 3)
ok("관련 정보 사진 자동 압축(1200px, q0.72)", 'function pickInfo(file)' in appjs and "readImage(file, 1200, 0.72)" in appjs)
ok("관련 정보 새 항목은 맨 위(sort)", "C.infoTopSort(S.info)" in appjs)
ok("실시간 구독(records·settlements)", 'ROOT + "/records"' in appjs and 'ROOT + "/settlements"' in appjs)
ok("샌드박스 분리(?sandbox=1)", 'q.get("sandbox") === "1"' in appjs and 'ROOT = ROOT + "/sandbox"' in appjs)
ok("삭제 전 확인창", "confirm(" in appjs)

# ---------------------------------------------------------------- 9. PWA 정체성 · 설치 버튼
section("9. PWA 정체성(도시락 단독 저장소) · 설치 버튼 보장")

# 9-1. 매니페스트 정체성 — id · start_url · scope 를 /dosirak-board/ 로 못박는다
mani_d = json.loads(read("manifest.json"))
eq("도시락 manifest id", mani_d.get("id"), "/dosirak-board/")
eq("도시락 manifest start_url", mani_d.get("start_url"), "/dosirak-board/")
eq("도시락 manifest scope", mani_d.get("scope"), "/dosirak-board/")
ok("도시락 manifest 이름이 게시판과 다름", mani_d.get("name") == "도시락 관리")
ok("manifest 에 옛 경로(/grandfirst-board) 없음",
   "/grandfirst-board" not in read("manifest.json"))

# 9-2. 독립 저장소 — 매니페스트 경로와 README 의 서비스 주소가 같은 폴더를 가리킨다
m_url = re.search(r'https://[\w.-]+\.github\.io(/[^/\s]+/?)', read("README.md"))
mani_path = mani_d.get("scope") or ""
ok("매니페스트 경로가 한 단계 폴더(/…/)",
   bool(re.fullmatch(r"/[^/]+/", mani_path)) and mani_d.get("id") == mani_path
   and mani_d.get("start_url") == mani_path, mani_path)
ok("README 서비스 주소와 매니페스트 경로 일치",
   bool(m_url) and m_url.group(1) == mani_path, (m_url.group(1) if m_url else None, mani_path))
ok("게시판 앱 매니페스트를 참조하지 않음",
   "/grandfirst-board/" not in json.dumps(mani_d, ensure_ascii=False))

# 9-3. 서비스워커·스크립트 경로는 전부 상대 경로(주소가 바뀌어도 그대로 동작)
sw_src = read("sw.js")
ok("sw.js — 같은 출처 GET 만 처리", "url.origin !== self.location.origin" in sw_src)
ok("sw.js — 캐시 없는 패스스루", 'cache: "no-store"' in sw_src)
ok("index.html — 매니페스트·스크립트 상대 경로",
   'href="manifest.json"' in html and 'src="core.js' in html and 'src="pwa.js' in html and 'src="app.js' in html)
ok("index.html 에 옛 경로(/grandfirst-board) 없음", "/grandfirst-board" not in html)

# 9-4. 도시락 서비스워커 등록은 자기 폴더로 스코프 한정
pwa = read("pwa.js")
ok("pwa.js — 등록 스코프 명시(scope: scope)", "register(swUrl, { scope: scope" in pwa)
ok("pwa.js — 위치 기준 스코프 계산(new URL", 'new URL("./", W.location.href)' in pwa)
ok("pwa.js — 스코프 등록 실패 시 상대 등록 대체", 'register("sw.js", { scope: "./"' in pwa)
ok("pwa.js — 게시판 워커와 무관하게 자기 워커만", 'swUrl = scope + "sw.js"' in pwa)

# 9-5. 설치 버튼 보장 — 상단 칩 + 설치 시트 + 조기 포착
ok("index.html — 상단 [📲 설치] 칩", 'id="instChip"' in html and 'instchip' in html)
ok("index.html — 설치 시트", 'id="ovInstall"' in html and 'id="instGo"' in html and 'id="instGuide"' in html)
ok("index.html — 설치 시트 단계 안내 자리", 'id="instSteps"' in html and 'id="instNote"' in html)
ok("index.html — beforeinstallprompt 조기 포착", "__DS_BIP__" in html and html.find("__DS_BIP__") < html.find('<script src="pwa.js'))
ok("pwa.js — 조기 포착 이어받기", "W.__DS_BIP__" in pwa)
ok("pwa.js — 칩은 standalone 이면 숨김", "!state.standalone && !state.installedNow" in pwa)
ok("pwa.js — 설치 시트 열기", "function openInstallSheet()" in pwa and 'uiOpen("ovInstall")' in pwa)
ok("pwa.js — 설치 단계·설치 안내 노출", "installSteps" in pwa and "installNote" in pwa)
ok("app.js — 설치 시트도 스크롤 잠금 목록에 포함", 'ovInstall' in appjs)
ok("app.js — pwa.js 와 시트 열기 공유(window.DS_UI)", "window.DS_UI" in appjs)

# ---------------------------------------------------------------- 10. 스크롤 (2026-11-29 카일 제보)
section("10. 화면 높이·스크롤 — [데이터 새로고침] 뒤에도 밀기(스크롤)가 되게")

# 10-1. 본문을 100dvh + overflow:hidden 으로 고정하지 않는다
#       (폰이 실제로 보여 주는 높이보다 100dvh 가 커지면 하단 버튼이 잘린 채 스크롤이 막혔다)
ok("body 높이는 svh 기준(작은 화면에 맞춤)",
   "min-height:100vh;min-height:100svh" in html)
ok("실제 보이는 높이(visualViewport)를 우선 적용",
   "min-height:var(--vvh,100svh)" in html and
   "function fitHeight()" in appjs and 'root.style.setProperty("--vvh"' in appjs)
ok("높이 재계산은 resize·회전·visualViewport 에서",
   'window.addEventListener("resize", fitHeight)' in appjs and
   'window.visualViewport.addEventListener("resize", fitHeight)' in appjs)
ok("body 를 overflow:hidden 으로 가두지 않음",
   "height:100dvh;overflow:hidden" not in html and
   not re.search(r'body\{[^}]*overflow:hidden', html))
ok("html 은 가로 넘침만 막고 세로는 페이지가 스크롤",
   "html{min-height:100%;overflow-x:hidden" in html)
ok("main 은 안쪽 스크롤을 하지 않음(페이지 전체가 스크롤)",
   not re.search(r'main\{[^}]*overflow-y:auto', html) and
   not re.search(r'main\{[^}]*overflow:hidden', html))
ok("main 은 넘칠 때 줄지 않음(flex:1 0 auto)",
   re.search(r'main\{\s*flex:1 0 auto', html) is not None)
ok("달력은 남는 높이를 채우되 최소 높이 유지",
   ".cal{flex:1 1 auto;min-height:236px" in html)
ok("시트 최대 높이도 svh 기준(vh 예비)",
   "max-height:calc(100vh - 24px - var(--sat));max-height:calc(100svh - 24px - var(--sat))" in html)
ok("스크롤돼도 상단바는 붙어 있음(position:sticky)",
   re.search(r'\.top\{[^}]*position:sticky;top:0', html) is not None)
ok("Admin 일 때 + 버튼이 [관련 정보]를 덮지 않게 자리 비움",
   "body.admin .acts{padding-right:58px;}" in html)
ok("시트 스크롤 잠금 CSS 는 그대로(모달 뒤만 잠금)",
   "html.lock,body.lock{overflow:hidden" in html)

# 10-2. [데이터 새로고침] 은 페이지를 다시 열지 않고 데이터만 다시 받는다
ok("데이터 새로고침 = reloadData()", 'else if (act === "reload") { reloadData(); }' in appjs)
ok("데이터 새로고침이 location.reload() 를 부르지 않음",
   'if (act === "reload") { location.reload(); }' not in appjs)
ok("reloadData — Firebase 에서 다시 읽기(.once)",
   "function reloadData()" in appjs and 'S.db.ref(ROOT).once("value")' in appjs)
ok("reloadData — 기록·정산·관련 정보·설정 모두 갱신",
   all(k in appjs.split("function reloadData()")[1].split("function tCLosest")[0]
       for k in ["S.records = toRecordArray(v.records)", "S.settles = v.settlements",
                 "S.info = C.infoList(v.info)", "S.config = v.config"]))
ok("reloadData — 먼저 설정 시트를 닫는다(잠금 해제)",
   appjs.split("function reloadData()")[1].lstrip().startswith("{", 0) and
   'closeOv("setSheet")' in appjs.split("function reloadData()")[1].split("S.db.ref")[0])
ok("reloadData — 오프라인(데모)에서도 안전", "if (!S.db) { render(); toast(" in appjs)
ok("reloadData 테스트용 노출", "reloadData: reloadData" in appjs)

# 10-3. 스크롤 잠금이 남지 않게
ok("syncLock — 열린 시트가 없으면 무조건 해제",
   'var wasLocked = LOCK.on || document.body.classList.contains("lock")' in appjs and
   'document.documentElement.classList.remove("lock")' in appjs)
ok("pageshow(뒤로 가기·복귀) 때 잠금 재확인",
   'window.addEventListener("pageshow", function () { syncLock(); fitHeight(); })' in appjs)
ok("화면 전환 때 맨 위로", "try { window.scrollTo(0, 0); } catch (e) {}" in appjs)
ok("Admin 상태를 body.admin 클래스로", 'document.body.classList.toggle("admin", !!S.admin)' in appjs)

# ---------------------------------------------------------------- 11. 새 항목 빨간 점
section("11. 새 항목 빨간 점(unread) — 관련 정보 · 거래명세서/정산 결과")

# 11-1. 지문 만들기(core.js)
info_mark = [{"id": "a", "at": 1000, "updatedAt": 1500}, {"id": "b", "at": 2000, "updatedAt": 0}]
info_mark_js = json.dumps(info_mark, ensure_ascii=False)
eq("infoReadMark 항목 수", ctx.eval("C.infoReadMark(%s).n" % info_mark_js), 2)
eq("infoReadMark 가장 최근 시각(at·updatedAt 중 큰 값)", ctx.eval("C.infoReadMark(%s).ts" % info_mark_js), 2000)
eq("infoReadMark 지문(항목 id:시각)", ctx.eval("C.infoReadMark(%s).sig" % info_mark_js), "a:1500|b:2000")
eq("infoReadMark 순서가 달라도 같은 지문",
   ctx.eval("C.infoReadMark([%s, %s]).sig === C.infoReadMark([%s, %s]).sig"
            % (json.dumps(info_mark[0], ensure_ascii=False), json.dumps(info_mark[1], ensure_ascii=False),
               json.dumps(info_mark[1], ensure_ascii=False), json.dumps(info_mark[0], ensure_ascii=False))), True)
eq("infoReadMark 빈 목록", ctx.eval("C.infoReadMark([]).n + '|' + C.infoReadMark([]).ts + '|' + C.infoReadMark([]).sig"), "0|0|")
eq("infoReadMark 이상한 값 무시", ctx.eval("C.infoReadMark([null, 1, 'x']).n"), 0)

settles_mark = {
    "2026-11": {"updatedAt": 2000000000000, "collectDate": "2026-12-01",
                "invoice": {"img": "data:image/jpeg;base64,AA", "at": "2026-12-01T06:55:53.752Z"}, "memo": ""},
    "2026-10": {"remitDate": "2026-11-05", "memo": "완료",
                "invoice": {"img": "data:image/jpeg;base64,BB", "at": "2026-01-02T00:00:00Z"},
                "receipt": {"img": "data:image/jpeg;base64,CC", "at": "2026-01-03T00:00:00Z"}},
}
settles_js = json.dumps(settles_mark, ensure_ascii=False)
eq("settleReadMark 월 수", ctx.eval("C.settleReadMark(%s).n" % settles_js), 2)
eq("settleReadMark updatedAt 을 먼저 쓴다", ctx.eval("C.settleReadMark(%s).ts" % settles_js), 2000000000000)
eq("settleReadMark 지문에 년월·수신일·사진",
   ctx.eval("C.settleReadMark(%s).sig.indexOf('2026-11:2000000000000:2026-12-01') >= 0" % settles_js), True)
eq("settleReadMark updatedAt 이 없으면 사진 시각으로",
   ctx.eval("C.settleReadMark(%s).ts" % json.dumps({"2026-10": settles_mark["2026-10"]}, ensure_ascii=False)),
   int(datetime(2026, 1, 3, tzinfo=timezone.utc).timestamp() * 1000))
eq("settleReadMark 빈 노드", ctx.eval("C.settleReadMark({}).n + C.settleReadMark(null).n"), 0)
eq("settleReadMark 메모가 달라지면 지문도 달라진다",
   ctx.eval("C.settleReadMark({'2026-10':{memo:'A'}}).sig !== C.settleReadMark({'2026-10':{memo:'B'}}).sig"), True)

# 11-2. 보일지 판정
ok("처음 여는 기기 + 글이 있으면 점", ctx.eval("C.hasUnread(null, {n:1, ts:5, sig:'a:5'})") is True)
ok("처음 여는 기기라도 글이 없으면 점 없음", ctx.eval("C.hasUnread(null, {n:0, ts:0, sig:''})") is False)
ok("본 그대로면 점 없음",
   ctx.eval("C.hasUnread({n:1, ts:5, sig:'a:5'}, {n:1, ts:5, sig:'a:5'})") is False)
ok("새 글이 올라오면 점",
   ctx.eval("C.hasUnread({n:1, ts:5, sig:'a:5'}, {n:2, ts:9, sig:'a:5|b:9'})") is True)
ok("글이 고쳐지면 점",
   ctx.eval("C.hasUnread({n:1, ts:5, sig:'a:5'}, {n:1, ts:9, sig:'a:9'})") is True)
ok("지문이 같아도 더 최신이면 점",
   ctx.eval("C.hasUnread({n:1, ts:5, sig:'a:5'}, {n:1, ts:9, sig:'a:5'})") is True)
ok("깨진 저장 값은 처음처럼 본다",
   ctx.eval("C.hasUnread('x', {n:1, ts:5, sig:'a:5'})") is True
   and ctx.eval("C.hasUnread({n:1, ts:1}, {n:1, ts:5, sig:'a:5'})") is True)
ok("글이 다 지워지면 점 없음(보여 줄 것이 없다)",
   ctx.eval("C.hasUnread({n:2, ts:9, sig:'a:5|b:9'}, {n:0, ts:0, sig:''})") is False)

# 11-3. 화면 — 두 버튼 안에 빨간 점·같은 모양
ok("[관련 정보] 버튼 안에 빨간 점 자리",
   re.search(r'<button class="act info"[^>]*>.*?id="infoDot"', html) is not None)
ok("[거래명세서·정산 결과] 버튼 안에 빨간 점 자리",
   re.search(r'<button class="act wide"[^>]*>.*?id="settleDot"', html) is not None)
ok("빨간 점은 처음엔 숨김(hidden)",
   'id="infoDot" hidden' in html and 'id="settleDot" hidden' in html)
_dot = re.search(r'\.act \.dot\{([^}]*)\}', html)
ok("빨간 점 색 #ef4444", bool(_dot) and "background:#ef4444" in _dot.group(1))
ok("빨간 점 흰 테두리 2px", bool(_dot) and "border:2px solid #fff" in _dot.group(1))
ok("빨간 점 크기 8~10px(테두리 2px 뺀 빨간 원 8px)", bool(_dot) and "width:12px" in _dot.group(1)
   and "height:12px" in _dot.group(1))
ok("빨간 점은 버튼 오른쪽 위·둥근 모양",
   bool(_dot) and "top:" in _dot.group(1) and "right:" in _dot.group(1)
   and "border-radius:999px" in _dot.group(1))
ok("점이 눌림을 막지 않음(pointer-events:none)", bool(_dot) and "pointer-events:none" in _dot.group(1))
ok("두 버튼 모두 위치 기준(position:relative)",
   ".act.wide,.act.info{position:relative;}" in html)

# 11-4. app.js — 열어 보면 지워지고, 새 글이면 다시 뜬다
ok("확인 표시 함수(syncDots)", "function syncDots()" in appjs and "syncDots();" in appjs)
ok("화면을 그릴 때마다 점 상태 갱신", appjs.split("function render() {")[1].split("}")[0].strip()
   .endswith("syncDots();"), appjs.split("function render() {")[1].split("}")[0])
ok("관련 정보·정산 화면을 보고 있으면 확인으로 저장",
   'var here = S.view === "settle" ? "settle" : (S.view === "info" ? "info" : "");' in appjs
   and "if (here === kind && cur.n > 0) writeSeen(kind, cur);" in appjs)
ok("관련 정보 실시간 수신 때도 점 갱신", appjs.split("function renderInfo() {")[1]
   .split("function infoCardHtml")[0].count("syncDots()") >= 2)
ok("빨간 점 판정은 core.js(hasUnread)", "C.hasUnread(" in appjs and "C.infoReadMark(S.info)" in appjs
   and "C.settleReadMark(S.settles)" in appjs)
ok("확인 표시 키는 실제/테스트 데이터를 나눔(ROOT 포함)",
   'return LS + "seen." + kind + "." + String(ROOT).replace(/[^a-z0-9]+/gi, "_");' in appjs)
ok("정산 저장에 updatedAt 숫자", "updatedAt: Date.now()" in appjs)
ok("관련 정보 저장에 at·updatedAt 숫자",
   "at: isNew ? Date.now() : (e.at || Date.now())," in appjs and "updatedAt: Date.now()," in appjs)
ok("점이 있으면 버튼 이름에 알림 표시(aria-label)", "— 새 항목 있음" in appjs)

# ---------------------------------------------------------------- 12. 뒤로가기
section("12. 안드로이드 뒤로가기(<) — 앱을 나가지 않고 보던 화면으로 (2026-12-08 카일 제보)")

ok("히스토리 상태(보기 + 열린 시트 + 칸 번호)",
   'var NAV = { ovs: [], i: 0, quiet: false, applying: false };' in appjs and
   'function navState() { return { v: S.view, ovs: NAV.ovs.slice(), i: NAV.i }; }' in appjs)
ok("시트를 열면 히스토리 한 칸(pushState)",
   'if (push) history.pushState(navState(), "", navUrl());' in appjs and
   'navWrite(top !== id);' in appjs)
ok("시트를 앱 안에서 닫으면 history.back()",
   'if (!NAV.quiet && !NAV.applying && navBack()) { syncLock(); return; }' in appjs)
ok("history.back() 은 한 곳(navBack)에서만",
   appjs.count("history.back();") == 1 and "function navBack()" in appjs)
ok("popstate 수신 — 시스템 뒤로가기",
   'window.addEventListener("popstate", onPop);' in appjs and "function onPop(ev)" in appjs)
ok("뒤로가기 때 그 칸의 상태로 화면 맞춤",
   "function navApply(st)" in appjs and "OV_IDS.forEach(function (id) {" in appjs
   and "if (changed) { applyView(); render(); }" in appjs)
ok("보기 전환도 히스토리에 쌓임",
   "function go(view) {" in appjs and "navWrite(changed);" in appjs)
ok("헤더 < 는 히스토리를 되돌림",
   "function goBack()" in appjs and 'if (S.view !== "main" || NAV.ovs.length) { goBack(); return; }' in appjs)
ok("첫 칸에 기준 상태 기록",
   'history.replaceState({ v: "main", ovs: [], i: 0 }, "", navUrl());' in appjs)
ok("주소로 연 서브화면도 뒤로가기 한 번이면 달력",
   'var deepView = /^#\\/settle$/.test(deep)' in appjs and
   'history.replaceState({ v: "main", ovs: [], i: 0 }, "", location.pathname + location.search + "#/");' in appjs)
ok("설정 → 관리자 인증은 히스토리 한 칸만 씀(갈아 끼우기)",
   "NAV.quiet = true;" in appjs and "navWrite(false);" in appjs)
ok("열린 시트 9종 모두 히스토리 관리 대상",
   all(('"' + i + '"') in re.search(r'var OV_IDS = \[(.*?)\];', appjs, re.S).group(1)
       for i in ["ovList", "ovMeal", "ovSettle", "ovInfo", "ovInfoView", "ovAdmin", "setSheet", "ovInstall", "lightbox"]))
ok("버전 설명에 뒤로가기 수정 안내",
   "뒤로가기" in json.loads(read("version.json")).get("notes", ""))
ok("뒤로가기 검증 스크립트", os.path.exists(os.path.join(ROOT, "test/verify_back.py")))

# ---------------------------------------------------------------- 9. swift: 합계
print("\n" + "=" * 62)
print("통과 %d · 실패 %d" % (PASS, FAIL))
if FAIL:
    print("\n실패 목록:")
    for f in FAILED:
        print("  - " + f)
    sys.exit(1)
print("전체 통과 — 배포 가능")
