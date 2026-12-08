#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""도시락 관리 — 안드로이드 시스템 뒤로가기(<) 검증.

    python3 test/verify_back.py [base_url]

· 기본값은 저장소 폴더를 127.0.0.1:8766 으로 직접 서비스한다(배포 전 점검).
· ?sandbox=1 로 열어 실제 데이터(/board/dosirak)는 건드리지 않는다 — 읽기·화면 이동만 한다.
· playwright 의 page.go_back() 이 안드로이드 시스템 < 와 같은 히스토리 이동을 만든다.

크롬 실행 파일은 PW_CHROME 환경변수로 지정할 수 있고, 없으면 playwright 기본 크로미움을 쓴다.
라이브러리가 모자란 환경에서는 LD_LIBRARY_PATH 를 함께 지정한다.
"""
import os
import sys
import threading
import functools
import http.server
import socketserver

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LAUNCH = {"executable_path": os.environ["PW_CHROME"]} if os.environ.get("PW_CHROME") else {}
PORT = int(os.environ.get("DS_PORT", "8766"))
LOCAL = len(sys.argv) <= 1
BASE = ("http://127.0.0.1:%d/" % PORT) if LOCAL else sys.argv[1]
OUT = "/workspace/browser"
UA = ("Mozilla/5.0 (Linux; Android 14; SM-S911N) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36")
problems = []


def check(name, cond, extra=""):
    print(("  ✓ " if cond else "  ✗ ") + name + (("  → " + str(extra)) if not cond else ""))
    if not cond:
        problems.append(name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    handler = functools.partial(Quiet, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def wait_ok(page, js, timeout=15000):
    """조건이 참이 될 때까지 기다린다 — 안 되면 False(데이터가 없는 환경이면 건너뛴다)."""
    try:
        page.wait_for_function(js, timeout=timeout)
        return True
    except Exception:
        return False


def new_page(bro):
    ctx = bro.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                          is_mobile=True, has_touch=True, user_agent=UA)
    page = ctx.new_page()
    return ctx, page


def main():
    httpd = serve() if LOCAL else None
    with sync_playwright() as p:
        bro = p.chromium.launch(**LAUNCH)
        ctx, page = new_page(bro)
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: errs.append("console:" + m.text)
                if m.type == "error" and "Permissions policy violation" not in m.text else None)

        url = BASE + "?sandbox=1"
        print("\n[0] 시작", url)
        # 히스토리에 '이전 페이지'를 하나 심어 둔다 — 뒤로가기가 앱을 나가는지 보려고
        page.goto(BASE + "?seed=1", wait_until="load")
        page.goto(url, wait_until="load")
        page.wait_for_function("document.querySelectorAll('#calGrid .day').length > 20", timeout=20000)
        check("앱 화면 뜸", page.is_visible("#viewMain"))
        check("기준 칸 번호 0", page.evaluate("history.state && history.state.i") == 0,
              page.evaluate("history.state"))

        # ---- 1. 리스트 시트 3종 ----
        for label, mode in [("김기춘 리스트", "kim"), ("조명수 리스트", "cho"), ("총 리스트", "total")]:
            print("\n[1] %s → 시스템 <" % label)
            page.click('button[data-act="list"][data-mode="%s"]' % mode)
            page.wait_for_selector("#ovList:not([hidden])")
            check("%s 시트 열림" % label, page.is_visible("#ovList"))
            check("시트를 열면 히스토리 한 칸 늘어남",
                  page.evaluate("history.state.i") == 1, page.evaluate("history.state"))
            page.go_back()
            page.wait_for_selector("#ovList", state="hidden", timeout=5000)
            check("뒤로가기 → 시트가 닫힘", page.is_hidden("#ovList"))
            check("앱을 나가지 않고 달력 화면", page.url.startswith(BASE) and page.is_visible("#viewMain"), page.url)
            check("스크롤 잠금 해제", not page.evaluate("document.body.classList.contains('lock')"))
            check("히스토리 기준 칸으로 복귀", page.evaluate("history.state.i") == 0, page.evaluate("history.state"))

        # ---- 2. 정산 화면 ----
        print("\n[2] 거래명세서·정산 결과 → 시스템 <")
        page.click('button[data-act="settle"]')
        page.wait_for_selector("#viewSettle:not([hidden])")
        check("정산 화면 + 해시 #/settle", page.evaluate("location.hash") == "#/settle", page.evaluate("location.hash"))
        page.go_back()
        page.wait_for_selector("#viewSettle", state="hidden", timeout=5000)
        check("뒤로가기 → 달력 화면", page.is_visible("#viewMain") and page.url.startswith(BASE), page.url)
        check("해시도 달력으로", page.evaluate("location.hash") in ("", "#/"), page.evaluate("location.hash"))

        # ---- 3. 정산 화면 안의 시트(월 칸) ----
        print("\n[3] 정산 → 월 칸(등록 시트) → <")
        page.click('button[data-act="settle"]')
        page.wait_for_selector("#viewSettle:not([hidden])")
        page.click(".st-row[data-ym] .st-c")
        page.wait_for_selector("#ovSettle:not([hidden])")
        check("정산 시트 열림", page.is_visible("#ovSettle"))
        page.go_back()
        page.wait_for_selector("#ovSettle", state="hidden", timeout=5000)
        check("뒤로가기 → 시트만 닫히고 정산 화면 유지",
              page.is_visible("#viewSettle") and page.url.endswith("#/settle"), page.url)
        page.screenshot(path=os.path.join(OUT, "dosirak-back-settle.png"))
        page.go_back()
        page.wait_for_selector("#viewSettle", state="hidden", timeout=5000)
        check("한 번 더 뒤로가기 → 달력", page.is_visible("#viewMain"), page.url)

        # ---- 3b. ＋(관리자) · 날짜 칸 ----
        print("\n[3b] ＋ 추가 시트 · 날짜 칸 시트 → <")
        page.click("#fabAdd")
        page.wait_for_selector("#ovMeal:not([hidden])")
        page.go_back()
        page.wait_for_selector("#ovMeal", state="hidden", timeout=5000)
        check("＋ 시트 → 뒤로가기로 닫힘", page.is_hidden("#ovMeal") and page.is_visible("#viewMain"))
        page.click("#calGrid .day[data-date]")
        page.wait_for_selector("#ovMeal:not([hidden])")
        page.go_back()
        page.wait_for_selector("#ovMeal", state="hidden", timeout=5000)
        check("날짜 칸 시트 → 뒤로가기로 닫힘", page.is_hidden("#ovMeal") and page.is_visible("#viewMain"))

        # ---- 4. 앱 안의 ✕ 로 닫기 ----
        print("\n[4] ✕ 로 닫기 → 히스토리도 함께 정리")
        page.click('button[data-act="list"][data-mode="total"]')
        page.wait_for_selector("#ovList:not([hidden])")
        page.click("#ovList .sh-x")
        page.wait_for_selector("#ovList", state="hidden", timeout=5000)
        check("✕ 닫힘", page.is_hidden("#ovList"))
        page.wait_for_timeout(400)
        check("✕ 로 닫으면 히스토리 칸도 되돌아감", page.evaluate("history.state.i") == 0,
              page.evaluate("history.state"))
        page.go_back()
        page.wait_for_timeout(800)
        check("닫은 뒤 뒤로가기는 앱을 나간다(한 번 더 눌러야 나가는 일 없음)",
              not page.url.startswith(BASE + "?sandbox"), page.url)

        # ---- 5. 관련 정보 화면 + 카드(사진·글) ----
        print("\n[5] 관련 정보 → 카드 → <")
        page.goto(url, wait_until="load")
        page.wait_for_function("document.querySelectorAll('#calGrid .day').length > 20", timeout=20000)
        page.click('button[data-act="info"]')
        page.wait_for_selector("#viewInfo:not([hidden])")
        check("관련 정보 화면", page.evaluate("location.hash") == "#/info", page.evaluate("location.hash"))
        cards = page.eval_on_selector_all("#infoList .inf-open", "els => els.length")
        if cards:
            page.click("#infoList .inf-open")
            page.wait_for_timeout(600)
            check("카드 누르면 사진·글 창이 열림", page.evaluate(
                "!document.getElementById('lightbox').hidden || !document.getElementById('ovInfoView').hidden"))
            page.go_back()
            page.wait_for_timeout(600)
            check("뒤로가기 → 창만 닫히고 관련 정보 화면 유지",
                  page.is_visible("#viewInfo")
                  and page.is_hidden("#lightbox") and page.is_hidden("#ovInfoView"), page.url)
        else:
            print("   (샌드박스에 관련 정보 카드가 없어 건너뜀)")
        page.go_back()
        page.wait_for_selector("#viewInfo", state="hidden", timeout=5000)
        check("뒤로가기 → 달력", page.is_visible("#viewMain"), page.url)

        # ---- 6. 헤더 < (앱 안의 뒤로) ----
        print("\n[6] 헤더 < 로 정산 화면에서 나오기")
        page.click('button[data-act="settle"]')
        page.wait_for_selector("#viewSettle:not([hidden])")
        page.click("#navPrev")
        page.wait_for_selector("#viewSettle", state="hidden", timeout=5000)
        check("헤더 < → 달력", page.is_visible("#viewMain"), page.url)
        check("헤더 < 뒤 히스토리 칸 0", page.evaluate("history.state.i") == 0, page.evaluate("history.state"))
        page.go_back()
        page.wait_for_timeout(700)
        check("그 뒤 뒤로가기는 앱을 나간다", not page.url.startswith(BASE + "?sandbox"), page.url)

        # ---- 7. 조회 상태에서 설정 → 관리자 인증(시트 교체) ----
        print("\n[7] 조회 상태 — 설정 → 관리자 인증 → <")
        ctx2, page2 = new_page(bro)
        page2.on("pageerror", lambda e: errs.append(str(e)))
        page2.goto(BASE, wait_until="load")
        page2.wait_for_function("document.querySelectorAll('#calGrid .day').length > 20", timeout=20000)
        check("조회 칩", page2.inner_text("#admChipText") == "조회", page2.inner_text("#admChipText"))
        page2.click("#admChip")
        page2.wait_for_selector("#setSheet:not([hidden])")
        page2.click("#setAdminBtn")
        page2.wait_for_selector("#ovAdmin:not([hidden])")
        check("설정 → 인증 시트로 갈아 끼워짐", page2.is_hidden("#setSheet") and page2.is_visible("#ovAdmin"))
        page2.go_back()
        page2.wait_for_selector("#ovAdmin", state="hidden", timeout=5000)
        check("뒤로가기 → 달력(설정 시트가 되살아나지 않음)",
              page2.is_visible("#viewMain") and page2.is_hidden("#setSheet"), page2.url)

        # ---- 8. 실제 데이터(읽기 전용) — 사진 팝업 · 관련 정보 카드 ----
        print("\n[8] 사진 팝업 · 관련 정보 카드 → <")
        page2.click('button[data-act="settle"]')
        page2.wait_for_selector("#viewSettle:not([hidden])")
        wait_ok(page2, "document.querySelectorAll('[data-act=st-doc]').length > 0")
        shots = page2.eval_on_selector_all('button[data-act="st-doc"]', "els => els.length")
        if shots:
            page2.click('button[data-act="st-doc"]')
            page2.wait_for_selector("#lightbox:not([hidden])")
            check("거래명세서 사진 팝업", page2.is_visible("#lightbox"))
            page2.go_back()
            page2.wait_for_selector("#lightbox", state="hidden", timeout=5000)
            check("뒤로가기 → 사진만 닫히고 정산 화면 유지",
                  page2.is_visible("#viewSettle") and page2.url.endswith("#/settle"), page2.url)
        else:
            print("   (사진이 없어 건너뜀)")
        page2.go_back()
        page2.wait_for_selector("#viewSettle", state="hidden", timeout=5000)
        page2.click('button[data-act="info"]')
        page2.wait_for_selector("#viewInfo:not([hidden])")
        wait_ok(page2, "document.querySelectorAll('#infoList .inf-open').length > 0")
        if page2.eval_on_selector_all("#infoList .inf-open", "els => els.length"):
            page2.click("#infoList .inf-open")
            page2.wait_for_timeout(700)
            check("관련 정보 카드 → 창이 열림", page2.evaluate(
                "!document.getElementById('lightbox').hidden || !document.getElementById('ovInfoView').hidden"))
            page2.go_back()
            page2.wait_for_timeout(700)
            check("뒤로가기 → 창만 닫히고 관련 정보 화면 유지",
                  page2.is_visible("#viewInfo")
                  and page2.is_hidden("#lightbox") and page2.is_hidden("#ovInfoView"), page2.url)
        else:
            print("   (관련 정보 카드가 없어 건너뜀)")
        page2.go_back()
        page2.wait_for_selector("#viewInfo", state="hidden", timeout=5000)
        check("뒤로가기 → 달력", page2.is_visible("#viewMain"), page2.url)

        # ---- 8b. 주소 해시로 옮긴 칸(앱이 만든 칸이 아님) 위에서 창 열기 ----
        print("\n[8b] 주소 해시로 옮긴 화면에서 창 → <")
        page2.goto(BASE + "#/settle")
        page2.wait_for_selector("#viewSettle:not([hidden])")
        page2.click('[data-act="st-doc"]')
        page2.wait_for_selector("#lightbox:not([hidden])")
        page2.go_back()
        page2.wait_for_timeout(600)
        check("앱이 만든 칸이 아닌 기록 위에서도 < → 창만 닫힘",
              page2.is_hidden("#lightbox") and page2.is_visible("#viewSettle"), page2.url)

        # ---- 9. 주소로 서브화면을 바로 연 경우 ----
        print("\n[9] #/settle 주소로 바로 열기 → <")
        ctx3, page3 = new_page(bro)
        page3.on("pageerror", lambda e: errs.append(str(e)))
        page3.goto(BASE + "?sandbox=1#/settle", wait_until="load")
        page3.wait_for_function("document.querySelectorAll('#calGrid .day').length > 20", timeout=20000)
        check("주소로 연 정산 화면", page3.is_visible("#viewSettle"))
        page3.go_back()
        page3.wait_for_selector("#viewSettle", state="hidden", timeout=5000)
        check("뒤로가기 한 번 → 달력", page3.is_visible("#viewMain") and page3.url.startswith(BASE), page3.url)

        print("\n[10] 자바스크립트 오류")
        check("페이지 오류 없음", not errs, errs[:3])

        bro.close()
    if httpd:
        httpd.shutdown()

    print("\n" + "=" * 60)
    if problems:
        print("실패 %d건:" % len(problems))
        for x in problems:
            print("  - " + x)
        sys.exit(1)
    print("뒤로가기 검증 전체 통과")


if __name__ == "__main__":
    main()
