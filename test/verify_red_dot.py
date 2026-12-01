#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""도시락 관리 — 하단 두 버튼의 '새 항목 빨간 점' 검증 (2026-12-01 카일 요청).

    python3 test/verify_red_dot.py sandbox [base_url]   # ?sandbox=1 데이터로 동작 검증(쓰기·원복)
    python3 test/verify_red_dot.py live [url]           # 실제 배포 주소 — 읽기만(데이터 무변경)

· sandbox 모드: 처음 여는 기기 → 점 표시 → 눌러서 확인 → 점 사라짐 →
  새 글/정산 수정을 DB 에 넣으면 다시 점 표시 → 원상 복구까지 확인한다.
· live 모드: 새 브라우저(저장 값 없음)로 열어 두 버튼의 점을 확인하고
  각각 눌렀을 때 사라지는지, 콘솔 오류가 없는지 본다.
"""
import json
import os
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

LAUNCH = {"executable_path": os.environ["PW_CHROME"]} if os.environ.get("PW_CHROME") else {}
DB = "https://grandfirst-board-default-rtdb.asia-southeast1.firebasedatabase.app/board/dosirak"
OUT = "/workspace/browser"
MODE = sys.argv[1] if len(sys.argv) > 1 else "sandbox"
BASE = sys.argv[2] if len(sys.argv) > 2 else (
    "http://127.0.0.1:8766/" if MODE == "sandbox" else "https://kchkim7554-debug.github.io/dosirak-board/")
problems = []


def check(name, cond, extra=""):
    print(("  ✓ " if cond else "  ✗ ") + name + (("  → " + str(extra)) if extra and not cond else ""))
    if not cond:
        problems.append(name)


def db(path, method="GET", data=None):
    url = DB + path + ".json"
    body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(url, data=body, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        txt = r.read().decode()
    return json.loads(txt) if txt and txt != "null" else None


def dot_state(page):
    return page.evaluate("""() => {
      const g = id => {
        const el = document.getElementById(id);
        if (!el) return null;
        const b = el.getBoundingClientRect(), btn = el.parentNode.getBoundingClientRect();
        const cs = getComputedStyle(el);
        return {hidden: el.hidden, w: Math.round(b.width), h: Math.round(b.height),
                color: cs.backgroundColor, border: cs.borderTopWidth + ' ' + cs.borderTopColor,
                radius: cs.borderTopLeftRadius,
                inside: b.top >= btn.top - 1 && b.right <= btn.right + 1 &&
                        b.bottom <= btn.bottom + 1 && b.left >= btn.left - 1,
                fromTop: Math.round(b.top - btn.top), fromRight: Math.round(btn.right - b.right)};
      };
      return {info: g('infoDot'), settle: g('settleDot')};
    }""")


def to_main(page):
    page.evaluate("location.hash = '#/'")
    page.wait_for_selector("#viewMain:not([hidden])")
    page.wait_for_timeout(300)


def main():
    with sync_playwright() as p:
        bro = p.chromium.launch(**LAUNCH)
        ctx = bro.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                              is_mobile=True, has_touch=True,
                              user_agent="Mozilla/5.0 (Linux; Android 14; SM-S911N) AppleWebKit/537.36 "
                                         "(KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36")
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)

        url = BASE + "?sandbox=1" if MODE == "sandbox" else BASE

        print("\n[1] 처음 여는 기기(저장 값 없음) — " + url)
        page.goto(url, wait_until="load")
        page.wait_for_function("document.querySelectorAll('#infoList .inf-card').length > 0", timeout=25000)
        page.wait_for_timeout(2500)   # 관련 정보·정산 실시간 수신까지
        d = dot_state(page)
        print("   ", json.dumps(d, ensure_ascii=False))
        check("관련 정보 버튼에 빨간 점", d["info"] and not d["info"]["hidden"], d["info"])
        check("정산 결과 버튼에 빨간 점", d["settle"] and not d["settle"]["hidden"], d["settle"])
        for k in ("info", "settle"):
            g = d[k] or {}
            check("%s 점 색 #ef4444" % k, g.get("color") == "rgb(239, 68, 68)", g.get("color"))
            check("%s 점 빨간 원 8~10px(전체 11~14px)" % k,
                  11 <= (g.get("w") or 0) <= 14 and g.get("w") == g.get("h"), g.get("w"))
            check("%s 점 흰 테두리 1.5~2px" % k, (g.get("border") or "").split(" ")[0] in ("1.5px", "2px") and
                  "255, 255, 255" in (g.get("border") or ""), g.get("border"))
            check("%s 점은 둥글고 버튼 안 오른쪽 위" % k,
                  g.get("radius", "").endswith("px") and float((g.get("radius") or "0px")[:-2]) >= 4
                  and g.get("inside") and g.get("fromTop", 99) <= 8, g)
        page.screenshot(path=os.path.join(OUT, "dosirak-dot-1-unread-390.png"))

        print("\n[2] 정산 결과 버튼 → 열어 보면 그 점만 사라짐")
        page.click('button[data-act="settle"]')
        page.wait_for_selector("#viewSettle:not([hidden])")
        to_main(page)
        d = dot_state(page)
        check("정산 점 사라짐", d["settle"] and d["settle"]["hidden"], d["settle"])
        check("관련 정보 점은 그대로", d["info"] and not d["info"]["hidden"], d["info"])
        page.screenshot(path=os.path.join(OUT, "dosirak-dot-2-settle-read-390.png"))

        print("\n[3] 관련 정보 버튼 → 열어 보면 사라짐")
        page.click('button[data-act="info"]')
        page.wait_for_selector("#viewInfo:not([hidden])")
        to_main(page)
        d = dot_state(page)
        check("관련 정보 점 사라짐", d["info"] and d["info"]["hidden"], d["info"])
        check("두 점 모두 없음", d["info"]["hidden"] and d["settle"]["hidden"], d)

        print("\n[4] 새로 고쳐도 다시 뜨지 않음(새로 열기)")
        page.reload(wait_until="load")
        page.wait_for_function("document.querySelectorAll('#infoList .inf-card').length > 0", timeout=25000)
        page.wait_for_timeout(2500)
        d = dot_state(page)
        check("새로 열어도 점 없음(이미 확인한 상태 유지)",
              d["info"]["hidden"] and d["settle"]["hidden"], d)

        if MODE == "sandbox":
            print("\n[5] 새 관련 정보가 올라오면 다시 점 (DB 실시간)")
            probe = {"title": "빨간점 테스트(자동 삭제)", "date": "2026-12-01", "cat": "테스트",
                     "desc": "자동 검증용", "sort": 0,
                     "at": int(time.time() * 1000), "updatedAt": int(time.time() * 1000), "by": "Admin"}
            db("/sandbox/info/zz-dot-test", "PUT", probe)
            try:
                page.wait_for_function("!document.getElementById('infoDot').hidden", timeout=15000)
                check("새 글이 올라오면 관련 정보 점이 다시 뜬다", True)
                page.screenshot(path=os.path.join(OUT, "dosirak-dot-3-new-info-390.png"))
                page.click('button[data-act="info"]')
                page.wait_for_selector("#viewInfo:not([hidden])")
                check("새 글 제목이 화면에 보인다", "빨간점 테스트" in page.inner_text("#infoList"))
                to_main(page)
                check("누르면 즉시 사라짐", dot_state(page)["info"]["hidden"])
            finally:
                db("/sandbox/info/zz-dot-test", "DELETE")
                page.wait_for_timeout(1200)

            print("\n[6] 정산(거래명세서)이 새로 올라오면 점 (DB 실시간)")
            orig = db("/sandbox/settlements/2026-11")
            print("    원래 값:", {k: v for k, v in (orig or {}).items() if k not in ("invoice", "receipt")})
            bumped = dict(orig or {})
            bumped["updatedAt"] = int(time.time() * 1000)
            bumped["memo"] = (orig or {}).get("memo", "")
            db("/sandbox/settlements/2026-11", "PUT", bumped)
            try:
                page.wait_for_function("!document.getElementById('settleDot').hidden", timeout=15000)
                check("정산이 고쳐지면 정산 결과 점이 다시 뜬다", True)
                page.screenshot(path=os.path.join(OUT, "dosirak-dot-4-new-settle-390.png"))
                page.click('button[data-act="settle"]')
                page.wait_for_selector("#viewSettle:not([hidden])")
                to_main(page)
                check("누르면 즉시 사라짐", dot_state(page)["settle"]["hidden"])
            finally:
                if orig is None:
                    db("/sandbox/settlements/2026-11", "DELETE")
                else:
                    db("/sandbox/settlements/2026-11", "PUT", orig)
                page.wait_for_timeout(1200)
            left = db("/sandbox/info/zz-dot-test")
            check("테스트 데이터 원상 복구", left is None, left)
            back = db("/sandbox/settlements/2026-11")
            check("정산 값 원상 복구", (back or {}).get("updatedAt") == (orig or {}).get("updatedAt"),
                  (back or {}).get("updatedAt"))

        print("\n[7] 오류 점검")
        ignore = ("favicon", "permissions policy violation: unload")
        real = [e for e in errs if not any(k in e.lower() for k in ignore)]
        check("콘솔·페이지 오류 없음", not real, real[:4])
        bro.close()

    print("\n" + "=" * 50)
    if problems:
        print("실패 %d건: %s" % (len(problems), ", ".join(problems)))
        sys.exit(1)
    print("빨간 점 검증 전체 통과")


if __name__ == "__main__":
    main()
