# 🍱 도시락 관리 — 도시락 식수·대금 정산 웹앱

경비 근무 중 먹는 도시락(하솜푸드)의 **식수·금액 달력**과 **월별 대금 정산**을
두 사람(김기춘 · 조명수)이 같은 링크로 함께 보는 앱입니다.
`dosirak.html`(내 컴퓨터에만 저장되던 파일)을 **GitHub Pages + Firebase 실시간 DB + PWA(홈 화면 설치·버전 업데이트)** 로 옮긴 것입니다.

- 서비스: **https://kchkim7554-debug.github.io/dosirak-board/**
- 저장소: **https://github.com/kchkim7554-debug/dosirak-board** (이 저장소 하나가 앱 하나)
- 테스트용(관리자 자동, 실제 데이터와 분리): 같은 주소에 `?sandbox=1`

## 화면

| 화면 | 내용 |
|---|---|
| 달력(첫 화면) | 상단 `총 식수 / 총 금액` → 김기춘·조명수 각 식수·금액 → **월말 예상 표** → 달력(일~토, 날짜별 금액) → 하단 버튼 `김기춘 리스트` · `조명수 리스트` · `총 리스트` · **`거래명세서, 도시락대금 정산 결과`** · **`📋 관련 정보`** |
| 도시락 대금 정산 | **월별 행 목록(최신 월이 위)** — 컬럼 `년월 · 거래명세서 · 수신일 · 대금송금일 · 현금영수증`. 년월 칸에 그 달 `식수 · 금액 · 조명수 몫`을 함께 적어 송금 금액을 바로 알 수 있게 했습니다. 사진 칸을 누르면 **사진 팝업**(확대/맞추기), 관리자는 빈 칸(＋)을 눌러 등록·수정 |
| **관련 정보** | 용기·가격 안내, 업체 전단지·연락처, 월 결산표를 **사진 카드**로 모아 둡니다. 카드(사진)를 누르면 기존 **사진 팝업**으로 크게 보고, 관리자는 `+ 관련 정보 추가`로 제목·날짜·분류·설명·사진을 등록하고 카드의 `수정`·`삭제`로 고칩니다 |
| 정산 등록(관리자) | 년월 · 거래명세서 사진(촬영/앨범) · 수신일 · 대금송금일 · 현금영수증 사진 · 메모. 사진은 **긴 변 1200px·JPEG 0.72로 줄여** Firebase RTDB에 base64로 저장(별도 Storage 설정 불필요). 거래명세서를 올리면 **수신일이 오늘로 자동 기록** |
| 리스트 | 김기춘/조명수/총 리스트 — 관리자는 행마다 삭제, 조회자는 보기만 |
| 식수 추가(관리자) | 달력 칸이나 ＋ 버튼 → 날짜·이름·중식/석식·단가, 그날 등록 내역 확인·삭제 |

## 권한

| | 조회(조명수 님 등) | 관리자(김기춘) |
|---|---|---|
| 달력·리스트·월말 예상 | ✅ | ✅ |
| 정산 표·거래명세서/현금영수증 사진 팝업 | ✅ | ✅ |
| 관련 정보 보기·사진 크게 보기 | ✅ | ✅ |
| 식수 추가·삭제 | ✕ | ✅ |
| 정산 등록·수정·삭제 | ✕ | ✅ |
| 관련 정보 등록·수정·삭제 | ✕ | ✅ |

- 관리자 인증: 상단 오른쪽 `조회` 칩 → **관리자 인증** → 암호 입력. 인증은 **그 기기에만** 기억되고
  암호 자체는 저장하지 않습니다. (게시판 관리와 같은 암호, salt 는 이 앱 전용 `dosirak-board|`)
- 암호의 SHA-256 만 `app.js` 의 `DEFAULT_PW_HASH` 에 있고 **평문은 소스·커밋 어디에도 없습니다.**
  암호를 바꾸려면 새 salt+암호의 SHA-256 을 계산해 `DEFAULT_PW_HASH` 를 바꾸거나,
  DB `config/pinHash` 에 넣으면 그 값이 우선합니다.
- 일반 조회자는 달력 칸을 눌러도 그날 내역 **보기**만 됩니다(추가 시트가 열리지 않음).

## 데이터 (Firebase Realtime Database)

**앱은 따로 떼어 냈지만 데이터는 그대로입니다** — 게시판 관리와 같은 Firebase 프로젝트
(`grandfirst-board`)의 같은 경로를 씁니다. 그래서 주소를 옮겨도 지난 기록이 그대로 보입니다.
이 프로젝트의 접근 규칙이 `/board` 아래만 열어 두고 있어(다른 루트는 `Permission denied`)
도시락 데이터는 **`/board/dosirak`** 에 둡니다. 게시판 데이터(`/board/notices`, `config` …)와 섞이지 않습니다.

```
/board/dosirak/records/{id}       { date, person, mealType, price, at, by }
/board/dosirak/settlements/{ym}   { collectDate, remitDate, memo,
                                    invoice: { img(사진 dataURL), at, by },
                                    receipt: { img, at, by }, updatedAt }
/board/dosirak/info/{id}          { title, date, cat, desc, img(사진 dataURL),
                                    sort(작을수록 위), at, updatedAt, by }
/board/dosirak/config             { pinHash }   ← 없으면 소스의 기본 해시 사용
/board/dosirak/sandbox/…          테스트용(같은 구조, 실제 데이터와 분리)
```

- 처음 화면은 `seed_dosirak.py` 로 10월·11월 식수를 올려 두었습니다.
  10월 **42식 346,500원**(김 20 · 조 22), 11월 **46식 379,500원**(각 23식 189,750원).
- 관련 정보 5건은 `seed_info.py` 로 올렸습니다(2026-11-29) — 첨부 사진을 앱과 같은 기준
  (**긴 변 1200px · JPEG 0.72**)으로 줄여 base64 로 저장, 5건 합계 약 0.5MB.
- 한 사람이 식수를 추가하면 다른 사람 화면에 **즉시** 반영됩니다(RTDB `on("value")`).
- Firebase 를 못 쓰는 환경(파일로 열기·비행기 모드)에서는 **오프라인 보기 모드**로 뜨고
  기록은 그 기기에만 저장됩니다.

### 화면 높이·스크롤 (2026-11-29)

카일 제보 **"어드민의 데이터 새로고침 했더니 밀기(끌기) 안 돼"** 로 고친 부분입니다.

- **원인**: 본문이 `height:100dvh; overflow:hidden` 으로 화면 높이에 못박혀 있고, 세로 스크롤은
  `main` 안쪽에서만 돌았습니다. 폰이 실제로 보여 주는 높이보다 `100dvh` 가 커지는 순간
  (주소창 상태·인앱 브라우저·독립 실행 앱) 하단 버튼이 화면 밖으로 잘리는데, `main` 내용은
  그 (너무 큰) 높이에 꼭 맞춰져 있어 스크롤할 것도 없고 `overflow:hidden` 이 브라우저의 페이지
  스크롤까지 막았습니다. [데이터 새로고침] 은 `location.reload()` 라 화면을 다시 그리며 이 상태가 됐습니다.
- **수정**: ① 높이 기준을 `100svh`(툴바까지 보이는 가장 작은 화면) + `visualViewport.height`(지금 실제로
  보이는 높이, `--vvh`)로 바꾸고 ② 본문을 `overflow:hidden` 으로 가두지 않아 **넘치면 페이지가 스크롤**되며
  ③ [데이터 새로고침] 은 페이지를 다시 열지 않고 지금 달·화면·스크롤 위치 그대로 Firebase 에서
  데이터만 다시 받아 옵니다(`reloadData`). 스크롤 잠금은 시트가 닫히면 반드시 풀리도록(`syncLock`) 손봤고
  `pageshow` 에서도 한 번 더 확인합니다. Admin 일 때 ＋ 버튼이 `[관련 정보]` 를 덮지 않도록 오른쪽을 비웁니다.

## PWA — 홈 화면 설치 · 새 버전 업데이트

- `manifest.json`(이름 `도시락 관리`, 아이콘 `icons/`) + `sw.js`(캐시 없는 패스스루: 항상 최신 파일)
- `pwa.js` — 크롬의 설치 창을 잡아 두었다가 **`📲 앱 설치`** 배너 한 번으로 설치.
  새 배포를 감지하면 자동 새로고침하지 않고 **`🆕 새 버전이 준비됐습니다 · 지금 업데이트`** 배너를 띄웁니다.
  (앱 실행 시 · 화면 복귀 시 · 5분마다 `version.json` 확인)
- 아이폰 사파리·카톡 인앱브라우저처럼 설치 창을 못 띄우는 곳에서는 설정 시트에 한 줄 안내가 나옵니다.
- 시트·팝업이 열리면 뒤 화면 스크롤을 잠급니다(`html.lock/body.lock`).

### 상단 `📲 설치` 칩 — 설치 창이 안 뜰 때도 (2026-11-28)

사용자 제보 **"설치 안보이던데?"** 로 설치 입구를 화면 상단에 상시 노출했습니다.

- 상단바 오른쪽(관리자 칩 왼쪽)의 **`📲 설치`** 칩을 누르면 **앱 설치 시트**가 열립니다 —
  설치 가능하면 `[📲 앱 설치]` 한 번으로 크롬 설치 창, 아니면 기기별 단계 안내(아이폰/안드로이드/인앱브라우저).
- 앱으로 설치돼 **standalone** 으로 실행 중이면 칩은 보이지 않습니다(`state.standalone`). 방금 설치를 마친 경우(`appinstalled`)에도 숨깁니다.
- `index.html` `<head>` 가 `beforeinstallprompt` 를 **가장 먼저** 잡아 `window.__DS_BIP__` 에 두고, `pwa.js` 가 이어받습니다 — 스크립트가 늦게 떠도 설치 창을 놓치지 않습니다.
- 설치 시트는 `#ovInstall`(마크업은 `index.html`, 상태·안내는 `pwa.js`). 시트 열기·닫기는 `app.js` 의 `window.DS_UI` 를 그대로 써서 뒤 화면 스크롤 잠금이 한 곳에서 돕니다.

### 전용 저장소로 분리 (2026-11-28)

처음에는 게시판 저장소 안 폴더(`/grandfirst-board/dosirak/`)에 올렸는데, 두 앱의 설치 범위가
겹쳐(게시판 앱이 설치돼 있으면 도시락 설치 창이 안 뜸) **독립 저장소로 옮겼습니다.**

- 주소: `https://kchkim7554-debug.github.io/grandfirst-board/dosirak/` → **`https://kchkim7554-debug.github.io/dosirak-board/`**
- `manifest.json` — `"id"` · `"start_url"` · `"scope"` 모두 **`/dosirak-board/`**. 게시판(`/grandfirst-board/`)과 범위가 겹치지 않아 설치 창이 그대로 뜹니다.
- `sw.js` — `pwa.js` 가 `navigator.serviceWorker.register("<이 폴더>/sw.js", { scope: "<이 폴더>/" })` 로 **자기 폴더 안에만** 스코프를 잡습니다(페이지 위치 기준 계산이라 로컬 미리보기에서도 동작, 실패하면 상대 경로 등록으로 대체).
- 예전 주소로 설치해 둔 앱이 홈 화면에 남아 있으면 **별개 앱**으로 설치됩니다 — 새 아이콘(`dosirak-board`)으로 열면 되고, 예전 아이콘은 지워도 됩니다.
- 옛 주소(`/grandfirst-board/dosirak/`)는 지우지 않고 그대로 두었습니다(같은 데이터를 보므로 열어도 최신 기록이 보입니다).

## 배포하기 (버전 올리기)

1. `index.html` 의 `DS_APP_VERSION` 과 `?v=`, `pwa.js` 의 `FALLBACK_VERSION`, `sw.js` 의 `VERSION`,
   `version.json` 의 `version`, `manifest.json` 아이콘 `?v=` 를 **같은 값**으로 올립니다(예: `20261128e`).
2. `python3 test/run_tests.py` → 238개 항목 통과 확인.
3. `git add -A && git commit -m "…" && git push`
4. GitHub Pages(`main` 브랜치 `/root`, Actions 빌드)가 자동 배포 → 폰에서 앱을 다시 열면 `지금 업데이트` 배너.

## 검사

```bash
python3 test/run_tests.py        # 단위 테스트(QuickJS, Node 불필요) — 215개
DOSIRAK_PW='…' python3 test/run_tests.py    # 암호 해시 대조까지(평문은 저장하지 않음)
python3 seed_dosirak.py --dry    # 초기 데이터 미리보기
python3 seed_info.py --dry       # 관련 정보 5건 사진 압축 크기 미리보기
python3 seed_info.py --sandbox   # 관련 정보를 sandbox 경로로만 올리기
python3 icons/gen_icons.py       # 아이콘 다시 그리기
```

실제 화면 검증은 `test/verify_ui.py`(Playwright, 390×844 모바일 뷰포트)로 했습니다 —
한 화면에 들어오는지, 정산 목록·등록·사진 팝업, 관리자 잠금/해제, 설치·업데이트 배너까지 확인합니다.
배포 주소 자체는 `test/verify_live.py` 로 확인합니다(실데이터 11월 46식 379,500원, 저장은 하지 않음).
폰 폭 확인용 틀은 `test/preview-390.html` — 배포 주소 뒤에 `/test/preview-390.html` 로 열면 앱을 390×844 로 띄웁니다.

## 파일

| 파일 | 역할 |
|---|---|
| `index.html` | 화면 껍데기 + CSS(CDN 없음 — Tailwind·FontAwesome 미사용) |
| `core.js` | 순수 계산(집계·월말 예상·정산 행) — 테스트가 이 파일만 돌린다 |
| `app.js` | 화면 렌더 · Firebase 실시간 동기화 · 관리자 인증 · 사진 압축 |
| `pwa.js` / `sw.js` / `manifest.json` / `version.json` | 설치·업데이트 |
| `icons/` | 앱 아이콘 — 게시판 관리와 같은 어두운 네이비 톤 + 도시락 통 심볼 + '도시락 / 관리' 글씨, `gen_icons.py` 로 생성 |
| `seed_dosirak.py` | 10·11월 식수 초기 데이터 |
| `seed_info.py` | 관련 정보 5건(용기·가격·전단지·결산) 사진 압축 + 업로드 |
| `test/` | 단위 테스트 · 화면 검증 · 배포 주소 검증 |
