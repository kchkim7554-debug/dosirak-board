#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""도시락 관리 — '관련 정보' 초기 데이터 5건 올리기.

첨부 사진 5장을 앱과 같은 기준(긴 변 1200px, JPEG q0.72)으로 줄여 base64 로
/board/dosirak/info/{id} 에 넣는다.

  · records(식수) · settlements(정산) 는 건드리지 않는다 — info 노드만 쓴다.
  · 순서: 식수별 식대표 → 하솜푸드 전단지 → 26년 9월 결산 → 26.04 용기 변경 → 25.10 발열도시락

사용: python3 seed_info.py            실제로 올린다
      python3 seed_info.py --dry      올리지 않고 크기만 확인
      python3 seed_info.py --sandbox  /board/dosirak/sandbox/info 에 올린다
"""
import base64
import io
import json
import os
import sys
import urllib.request

from PIL import Image

DB = "https://grandfirst-board-default-rtdb.asia-southeast1.firebasedatabase.app"
HERE = os.path.dirname(os.path.abspath(__file__))
ATT = os.path.join(os.path.dirname(HERE), "attachments", "2026-11-29")
MAX_SIDE = 1200
QUALITY = 0.72

SEEDS = [
    {
        "id": "info-20261103-mealprice",
        "sort": 1,
        "title": "식수별 식대표 (@8,250원)",
        "date": "2026-11-03",
        "cat": "단가표",
        "desc": "8,250원/식 기준 식수별 식대표. 18식 148,500 · 20식 165,000 · 24식 198,000 · "
                "42식 346,500 · 46식 379,500 · 48식 396,000원 (10월 42식, 11월 46식).",
        "file": "AISelect_20261103_145517-6da4d468284448a1be940c414560e265.jpg",
    },
    {
        "id": "info-20260528-hasom-flyer",
        "sort": 2,
        "title": "하솜푸드 메뉴·가격 전단지",
        "date": "2026-05-28",
        "cat": "업체·주문",
        "desc": "발열도시락 7찬 7,500 · 5찬 6,500원, 일반도시락 8찬 7,500 · 7찬 7,000 · 6찬 6,500원, "
                "샐러드 7,000원(부가세 별도). 문의 1533-5702, 카톡·문자 010-7912-3283, "
                "주문은 전일 오전 8시 30분까지.",
        "file": "1790823635582-c4c162962b454d7c8c7d361155945ddd.jpg",
    },
    {
        "id": "info-20261001-settle-2609",
        "sort": 3,
        "title": "(주)하솜푸드 26년 9월 식수·식대 결산",
        "date": "2026-10-01",
        "cat": "결산",
        "desc": "26년 9월분 결산 — 산술 60식에서 휴일 12식(13·25·27일)을 뺀 실제 48식(김기춘 24·조명수 24), "
                "8,250원/식, 합계 396,000원. 26.10.1. 김기춘 작성, 하솜푸드 발행 거래명세서와 동일.",
        "file": "AISelect_20261001_171138-b9c552d48f674b5a846a33b2fc32d9ad.jpg",
    },
    {
        "id": "info-20260330-container-202604",
        "sort": 4,
        "title": "2026.04 도시락 용기 변경 안내",
        "date": "2026-03-30",
        "cat": "용기·가격",
        "desc": "형제도시락 안내 — 일반도시락 8찬 7,500 · 7찬 7,000 · 6찬 6,500원(8찬은 계란후라이 매일 제공), "
                "샐러드 7,000원(부가세 별도). 2026년 4월 1일부터 적용.",
        "file": "2026-03-31T10_12_43.902-9ed18733cf964bada357da647ab4b1fa.jpg",
    },
    {
        "id": "info-20251015-container-202510",
        "sort": 5,
        "title": "2025.10 발열도시락 용기·가격 안내",
        "date": "2025-10-15",
        "cat": "용기·가격",
        "desc": "형제도시락 안내 — 정기발열도시락 plus 7,500 · basic 6,500 · 정기샐러드 6,500원(부가세 별도). "
                "2025년 11월 3일부터 적용.",
        "file": "Notes_251128_021624_e2e-b7557fb15c924b2fa855526421c749a7.jpg",
    },
]


def shrink(path):
    """앱(readImage)과 같은 기준 — 긴 변 MAX_SIDE, JPEG QUALITY. data URL 로 돌려준다."""
    im = Image.open(path).convert("RGB")
    w, h = im.size
    if max(w, h) > MAX_SIDE:
        r = MAX_SIDE / float(max(w, h))
        im = im.resize((max(1, round(w * r)), max(1, round(h * r))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=int(QUALITY * 100), optimize=True, progressive=True)
    raw = buf.getvalue()
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode(), im.size, len(raw)


def build():
    out = {}
    total = 0
    for s in SEEDS:
        url, size, nbytes = shrink(os.path.join(ATT, s["file"]))
        print("  %-34s %4dx%-4d %6.1f KB" % (s["id"], size[0], size[1], nbytes / 1024.0))
        total += nbytes
        out[s["id"]] = {
            "title": s["title"],
            "date": s["date"],
            "cat": s["cat"],
            "desc": s["desc"],
            "img": url,
            "sort": s["sort"],
            "at": 1733000000000 + s["sort"] * 1000,
            "updatedAt": 1733000000000 + s["sort"] * 1000,
            "by": "Admin",
        }
    print("  합계 %.2f MB (base64 포함 시 약 %.2f MB)"
          % (total / 1048576.0, total * 4 / 3 / 1048576.0))
    return out


def get_json(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read().decode() or "null")


def main():
    root = "board/dosirak/sandbox" if "--sandbox" in sys.argv else "board/dosirak"
    print("관련 정보 5건 준비 — 저장 위치 /%s/info" % root)
    items = build()

    before_records = get_json("%s/%s/records.json?shallow=true" % (DB, root)) or {}
    before_settles = get_json("%s/%s/settlements.json?shallow=true" % (DB, root)) or {}

    if "--dry" in sys.argv:
        return

    for iid, obj in items.items():
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        url = "%s/%s/info/%s.json" % (DB, root, iid)
        req = urllib.request.Request(url, data=body, method="PUT",
                                     headers={"Content-Type": "application/json; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=90) as r:
            print("  PUT %-34s → %s" % (iid, r.status))

    back = get_json("%s/%s/info.json" % (DB, root)) or {}
    print("\n[읽어서 확인]")
    for iid in sorted(back, key=lambda k: back[k].get("sort", 99)):
        it = back[iid]
        print("  %-34s sort=%s %s  %-38s img %6.1f KB"
              % (iid, it.get("sort"), it.get("date"), it.get("title"),
                 len(it.get("img", "")) * 3 / 4 / 1024.0))
    print("  항목 수 %d (기대 5)" % len(back))

    after_records = get_json("%s/%s/records.json?shallow=true" % (DB, root)) or {}
    after_settles = get_json("%s/%s/settlements.json?shallow=true" % (DB, root)) or {}
    print("\n[실데이터 무변경 확인] records %d → %d / settlements %d → %d"
          % (len(before_records), len(after_records), len(before_settles), len(after_settles)))
    if len(before_records) != len(after_records) or len(before_settles) != len(after_settles):
        print("!! records/settlements 가 바뀌었습니다")
        sys.exit(1)


if __name__ == "__main__":
    main()
