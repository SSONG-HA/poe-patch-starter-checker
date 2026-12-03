# PoE 패치노트 스타터 생존·버프 검증기 (PoE-Patch-Starter-Checker) v2.2.0

리그 시작일(Day 1)에는 `poe.ninja` 에 새 시즌 데이터가 없다. 이 도구는 **패치노트 원문만으로**

1. 내 스타터 빌드가 새 패치에서 살아남는지 (🟢 무사통과 / 🟡 일부 조정 / 🔴 핵심 너프 주의)
2. 이번 패치에서 **크게 상향된 스킬·서포트·유니크·전직**이 무엇인지 (순위 + 시드 빌드 + 바로가기 링크)
3. **PoB XML 로 자동 생성한 빌드 가이드 & 빌드업** — 모든 스킬 세트·장비 세트·전직·키스톤·제작자 메모,
   한 번에 복사하는 PoB 코드, 다크 테마 단일 HTML 문서
4. **이번 패치 추천 스타터** — 콘텐츠 적합도(맵핑·보스·탱킹·저자본·편한 조작)와 패치 버프/너프를 합쳐
   올라운더·맵핑·보스·저자본 목적별 추천
5. **스타터 최신화** — 프로그램을 다시 받지 않아도 원격 카탈로그에서 새 시즌 스타터와 PoB 코드를 받아
   내 라이브러리에 안전하게 병합 (직접 추가한 빌드는 보존)
6. **게임 용어 전면 한국어화(v1.5.1)** — 전직·스킬 젬·아이템 베이스·고유 이름·옵션 줄·슬롯·상태
   (`타락`)·방어도/에너지 보호막 같은 속성까지 게임 공식 한국어 표기로 표시
   (v1.5.1 에서 잔여 영문 149줄·76가지를 poedb·poe2db 대조로 마저 옮겨 **37개 빌드 25,418줄 100%**)
7. **뜨자마자 멈추던 문제 수정(v1.5.2)** — 창이 뜬 직후 응답 없음이 되던 원인(첫 화면에서
   빌드 37종을 다시 파싱 + 패치노트 목록을 네트워크에서 그대로 기다림)을 없애고,
   창이 대시보드를 못 띄우면 자동으로 기본 브라우저로 넘어간다(아래 13절)
8. **고점 · 전환 상세(v1.5.3)** — 「고점·전환 추천」 카드가 이제 **무엇으로 갈아타는지**를 말한다.
   스타터 → 고점 빌드 흐름, 고점 빌드 소개(플레이스타일·강점), 전환 시점·조건과 핵심 코어템,
   단계별 예상 자본과 도달 콘텐츠, 전직 유지/스킬 교체/전직 변경 구분까지 카드에서 펼쳐 본다(아래 14절)
9. **스타터부터 하이엔드까지(v1.6.0)** — 이제 **실제 고점 PoB**가 붙는다. 37개 빌드 전부에
   고점 구성 PoB 코드(제작자 PoB 안의 엔드게임 세트를 활성화한 코드 · 목표 빌드의 고점 PoB · 제작자 최종 구성)를
   내장하고, 카드에서 「고점 PoB 가이드 보기」·「고점 PoB 코드 복사」로 바로 연다.
   여기에 **3단계 전환 로드맵**(필수 하한선 → 전환 조건·구매 우선순위·작업 순서 → 최종 업그레이드),
   **스타터↔고점 비교**(DPS·EHP·저항·빠지는/들어오는 젬·부위별 장비 교체), **코어템 원클릭 한국 거래소 검색**,
   **로컬 저장 체크리스트 진행률**, **빌드별 파밍 추천·피해야 할 지도 모드**가 함께 들어간다(아래 15절)

10. **스타터 PoB 와 고점 PoB 를 실제로 갈라 놓음(v1.6.1)** — 「어쌔신 CoC 금단의 의식」처럼 **고점 PoB 하나만**
   있던 빌드는 이제 스타터가 따로 있다. 그림자 **정전기 타격 어쌔신(Zish SSoGL, 3.30)** 리그 스타터를 새로
   넣어 `스타터 PoB ≠ 고점 PoB` 로 만들고, CoC 금단의 의식(93레벨)은 **고점 목표(전환 전용)** 로만 남겼다.
   비교 표에 빠지는/들어오는 젬과 부위별 장비 교체가 실제로 잡힌다.
11. **카드 겉면에서 바로 보이는 v1.6.0 기능(v1.6.1)** — 「고점 상세」를 펼치지 않아도 카드에
   **코어템 원클릭 거래소 배지(가격 포함)**, **예상 자본**, **전환 준비 체크리스트 진행률**이 보이고,
   「고점 상세 보기」는 금색 버튼으로 바꿨다. 「고점·전환」 탭은 카드를 18개까지 보여 준다.
12. **빌드업 단계 한눈에(v1.6.1)** — PoB 세트 제목을 **액트 1~3 · 액트 4~10 · 캠페인 전체 · 초반 맵핑 ·
   엔드게임**으로 나눠, 가이드 탭 맨 위 「빌드업 단계」에 트리·스킬·장비 개수를 함께 보여 준다.
   액트별 세트가 없는 PoB 는 그렇다고 밝히고 「고점·전환」 로드맵으로 안내한다(없는 단계를 지어내지 않는다).
13. **최근 5시즌 스타터 아카이브(v2.0.0)** — 게임 탭 옆에 **시즌 선택 드롭다운**이 생겼다.
   PoE1 `3.30 · 3.29 · 3.28 · 3.27 · 3.26`, PoE2 `0.5 · 0.4 · 0.3 · 0.2 · 0.1` 을 오가며 그 시즌의
   대표 스타터와 **실제 PoB 코드**를 연다. 과거 시즌 빌드에는 패치 생존 판정을 붙이지 않고(현재 시즌 분석과 섞이지 않게)
   PoB 가이드·AI 가이드만 제공한다. 직접 추가한 PoB 는 **지금 고른 시즌에 저장**된다(아래 17절).
14. **제미나이 AI 가이드 문서 생성(v2.0.0)** — 빌드 카드·PoB 가이드 탭의 **「✨ AI 가이드 문서 생성」** 을 누르면
   PoB 파싱 정보(전직·젬 링크·장비·스탯)와 공식 한국어 명칭, 시즌 맥락을 묶어 제미나이에 보내고
   **개요·액트 1~10 레벨링·맵핑 전환·코어템/크래프팅·고점 로드맵·금지 맵 모드** 6개 절의 한국어 가이드를 받는다.
   다크 골드 내장 뷰어에서 읽고 `.html` / `.md` 로 내보내기, 클립보드 복사, **로컬 캐시**(다음에 API 재호출 없이 열람)를 지원한다.
   API 키는 `%APPDATA%\PoE-Patch-Starter-Checker\config.json` 에만 저장하며 소스·git·`.exe` 에 넣지 않는다(아래 18절).
15. **구간별 PoB · 초보 눈높이 가이드 · Google Docs(v2.1.0)** — 가이드 뷰어 맨 위에
   **「구간별 PoB — 어느 세트를 여는가」** 표가 붙는다. 액트 1~3 / 4~10 / 초반 맵핑 / 자본 수급·중반 / 고점 전환마다
   PoB 파일 안의 **트리·스킬·장비 세트 제목 그대로**와 pobb.in 링크·코드 복사 버튼을 보여 주고,
   세트가 하나뿐인 PoB는 「최종 단일 세트 — 패시브 우선순위·젬/장비 교체 표를 따르라」고 명시한다.
   AI 가이드는 **0. 30초 로드맵 요약 표**로 시작하는 7개 절로 바뀌고, 약어를 첫 등장에 풀어 쓰며
   모든 단계에 **「⚠️ 초보 주의사항」** 블록을 넣는다. 완성된 가이드는 **「구글 드라이브에 Docs로 추가」** 로
   Google Docs 문서가 되어 드라이브에 저장된다(아래 20절).
16. **초보 UX(v2.2.0)** — 처음 켜는 사람을 위한 다섯 가지:
   ① **함정 경고 배지** — 스타터 카드에 `원버튼·쉬움`(편한 조작 4+)·`조작 어려움`(2 이하)·`튼튼함`(탱킹 4+)·
   `스왑 필요`(전직 유지·스킬 교체형)·`전직 변경 필요`(재수행·새 캐릭터)·`필수 고유템 있음` 배지가 붙고,
   마우스를 얹으면 왜 그런지 설명이 나온다.
   ② **액트 실전 체크리스트** — 가이드 탭에 액트 1~10 체크박스(24항목, `localStorage` 저장·진행률 표시).
   액트 5·10 클리어 직후 저항 −30%/−60% 패널티 경고, 네사·이이나·클라리사/시조사·릴리 로스 젬 구매 체크,
   PoB 젬 색깔 기반 **장비 홈 색깔 미리보기**(R-R-G 등)가 함께 보인다.
   ③ **「초보 추천」 필터 + 3단계 안내 배너** — 추천 프리셋에 쉬움·튼튼·무자본 가중치 칩이 생기고,
   대시보드 상단의 `게임·시즌 선택 → 추천 스타터 클릭 → 가이드 탭에서 액트 따라하기` 배너는 닫으면 다시 뜨지 않는다.
   ④ **핵심 5줄 요약** — 가이드 상단에 주력 스킬·링크 / 핵심 방어 기제 / 필수 고유템·스탯 / 전환 시점 /
   한 줄 주의사항이 API 키·Google 연동 없이 PoB XML 만으로 표시된다.
   ⑤ **용어 툴팁 + 인쇄/PDF 저장** — 유효 체력(EHP)·방어도·회피·주문 피해 억제·점유 등 핵심 스탯 이름에
   마우스 오버 설명이 붙고, 「인쇄 / PDF 저장」 버튼으로 라이트 가독성 인쇄물(PDF)을 뽑는다(아래 21절).

를 한 화면에서 보여준다. **PoE1 3.30(Covens of Umbra)과 PoE2 0.5(Runes of Aldur)를 게임 탭으로 나눠**
각 게임의 패치노트를 그 게임의 스타터로만 검증한다.

v1.3.0 부터 화면은 **흑요석·브러시드 골드 다크 대시보드**다. 앱 안에 로컬 HTTP 서버를 띄우고
`pywebview` 전용 창(1360×880)으로 띄우며, WebView2 런타임이 없으면 크래시 없이 기본 브라우저로
폴백한다. HTML/CSS/JS 는 `poe_checker/data/web/` 에 들어 있어 PyInstaller `.exe` 에 그대로 포함되고,
외부 CDN·폰트에 의존하지 않으므로 오프라인에서도 100% 동작한다.

---

## 1. 실행

```bash
# GUI (Windows: 콘솔 없이 실행하려면 pythonw main.py)
python main.py

# 화면 문제 진단·우회 (v1.5.2)
python main.py --browser        # 전용 창 없이 기본 브라우저로 바로 열기
python main.py --window         # 전용 창 강제(브라우저 폴백 기록을 무시)
python main.py --smoke          # 창 없이 서버·데이터만 점검하고 종료(CI 스모크)
python main.py --smoke-gui      # 전용 창을 실제로 띄워 대시보드가 뜨는지 확인

# 최신 패치노트 목록 보기 (PoE1 + PoE2)
python main.py --list-patch-notes --limit 20
python main.py --list-patch-notes --game poe2 --only-patch

# 최신 패치노트를 자동으로 찾아 검사
python main.py --patch-latest --game poe1 --out report.txt --json report.json --md report.md

# 주소·파일·붙여넣기 (기존 방식 그대로)
python main.py --patch-url "https://www.pathofexile.com/forum/view-thread/4019056" --game poe1
python main.py --patch-file patch_notes.txt --game poe2

# 빌드 라이브러리 관리
python main.py --list-builds --game poe2
python main.py --add-build "https://pobb.in/xxxxxxxx" --name "내 새 빌드" --game poe1
python main.py --remove-build rf-chieftain-330

# 빌드 가이드 & 빌드업 (PoB XML 자동 파싱)
python main.py --guide rf-chieftain-pohx                 # 텍스트로 출력
python main.py --export-guide rf-chieftain-pohx --out guide.html --open

# 스타터 최신화 (원격 카탈로그 → 라이브러리 병합)
python main.py --sync-starters
python main.py --sync-starters --dry-run                 # 미리보기
python main.py --sync-starters --catalog-url ./starter_catalog.json
```

* Python 3.10+. 실행에 필요한 외부 패키지는 `pywebview` 하나뿐이다(나머지는 표준 라이브러리).
  CLI·pytest 는 `pywebview` 없이도 동작한다(지연 import).
* 라이브러리 파일은 기본적으로 `%APPDATA%\PoE-Patch-Starter-Checker\library.json`
  (macOS/Linux 는 `~/.poe-patch-starter-checker/library.json`)에 있고, 처음 실행할 때 동봉된
  37개 빌드로 자동 생성된다. `--library` 로 다른 파일을 쓰면 동봉분 자동 병합은 하지 않는다
  (테스트·별도 라이브러리용). `POE_CHECKER_HOME` 로 위치를 바꿀 수 있다.
* 앱을 새 버전으로 덮어쓰면 **동봉 스타터 갱신분이 기존 라이브러리에 자동 반영**된다
  (`starters.json` 의 `updated`/`schema` 가 바뀐 경우). 사용자가 직접 추가한 빌드는 그대로 남는다.

### exe 빌드

```bash
pip install -r requirements-dev.txt
pyinstaller --noconfirm --clean --onefile --windowed --name PoE-Patch-Starter-Checker \
  --add-data "poe_checker/data;poe_checker/data" main.py
```

`.github/workflows/build.yml` 이 Windows 러너에서 pytest → PyInstaller 빌드 → `--version` 스모크 테스트
→ 아티팩트 업로드(태그 푸시 시 릴리스)를 수행한다. (이 워크플로는 앱 권한상 수정하지 않는다.)

---

## 2. 대시보드 UI — 다크 골드 (v1.3.0 신규)

v1.2.0 의 tkinter 화면을 **내장 로컬 HTTP 서버 + pywebview 전용 창** 구조로 바꿨다.

| 구성 | 파일 | 설명 |
| --- | --- | --- |
| 서버·API | `poe_checker/webapp.py` | `127.0.0.1:0` 임시 포트의 스레드 HTTP 서버. `/api/*` JSON API 로 기존 핵심 모듈(news·patchnotes·analysis·buffs·recommend·guide·library·catalog·pob·report·datafiles)을 그대로 노출 |
| 화면 | `poe_checker/data/web/index.html` · `styles.css` · `app.js` | 외부 CDN·아이콘 폰트 없이 동작하는 순수 HTML/CSS/JS |
| 창 | `poe_checker/gui.py` | `webview.create_window(... width=1360, height=880, min_size=(1060,700), background_color="#0b0a09")` |
| 폴백 | 위와 같음 | `pywebview`/WebView2 가 없으면 기본 브라우저로 열고 서버는 유지(작은 「종료」 창 표시) |

* 4개 뷰
  1. **대시보드** — 신호등 KPI 카드(🟢/🟡/🔴/⬆), 콘텐츠 적합도 프리셋(올라운더·맵핑·보스·저자본·편의성),
     추천 스타터 TOP 카드(점수 게이지·별점·핵심 태그, 클릭 시 가이드로 이동), 위험 신호·대폭 상향 요약.
  2. **스타터 생존 검증** — 검색 + `전체/🟢/🟡/🔴/내 빌드` 필터, 좌측 리스트 + 우측 인스펙터
     (적용된 패치 항목 원문, 한국어 명칭 병기, 영향받은 스킬·서포트·유니크·전직·키스톤 태그, PoB 수치).
  3. **PoB 가이드 & 빌드업** — 내장 37종 + 직접 추가 빌드, **단계 탭(액트·초반 → 맵핑 → 엔드게임)**,
     색상별 소켓 도트가 붙은 스킬 젬 링크, 장비 슬롯 카드, 전직·키스톤, 제작자 메모, 패치 주의사항,
     **PoB 코드 원클릭 복사**, **브라우저로 크게 보기**, pobb.in 원본 열기.
  4. **상향 탐지 & 내 스타터 관리** — 최소 상향률·유형·표시 개수 필터가 있는 버프 TOP 과 근거 문장,
     `pobb.in` 주소/PoB 코드 붙여넣기로 추가, 내 빌드 삭제.
* 상단바: 앱 타이틀+v1.5.1, **PoE 1 / PoE 2 세그먼트 토글**, **공식 패치노트 드롭다운 + 새로고침 + 분석 실행**,
  **스타터 최신화(원격 카탈로그 갱신 배지)**, 로컬 파일 열기, 결과 저장(Markdown/JSON/TXT).
* 파일 열기·저장은 pywebview 네이티브 대화상자를 쓰고, 브라우저 폴백에서는 `<input type=file>` 과
  다운로드로 동작한다. PoB 코드 복사는 `navigator.clipboard` → `execCommand('copy')` →
  백엔드 클립보드(`clip.exe`/`pbcopy`/`xclip`) 순서로 폴백한다.
* 분석 중에는 상단 진행 막대·버튼 스피너·상태 토스트로 진행 상황을 보여준다.
* **접근 토큰**: 서버가 실행마다 무작위 토큰을 만들어 `/` 응답에 심고, 모든 `/api/*` 요청에
  `X-App-Token` 을 요구한다(다른 로컬 페이지·스크립트의 무단 호출 차단). 정적 파일은 화이트리스트로만 서빙한다.

### API 요약

```
GET  /api/state /api/builds /api/news /api/result /api/verdicts
     /api/buffs /api/recommend /api/guide /api/guide/code /api/health
POST /api/game /api/analyze /api/patch/text /api/patch/file
     /api/library/add /api/library/remove /api/sync /api/export
     /api/guide/open /api/clipboard
```

## 3. 게임 탭 — PoE1 / PoE2 분리 (v1.1.0 신규)

* 헤더의 **게임** 라디오 버튼으로 `PoE1 3.30` / `PoE2 0.5` 를 고른다.
* 선택한 게임의 **스타터만** 라이브러리·검사 결과에 나오고, 패치노트 목록도 그 게임 것만 표시된다.
* 패치노트 목록에서 PoE2 글을 불러오면 게임 탭도 자동으로 PoE2 로 바뀐다.
* 게임별 데이터: `gems_3_30.json` / `gems_poe2.json`, `keystones_3_30.json` / `keystones_poe2.json`,
  `ascendancies_3_30.json` / `ascendancies_poe2.json` (PoE2 는 PoB-PoE2 `0_5` 트리·`Gems.lua` 에서 추출).

## 4. 최신 패치노트 자동 수집 (v1.1.0 신규)

GUI 의 **최신 패치노트** 드롭다운에서 `[PoE1] 3.30.0d Patch Notes (2026-11-20)` 같은 항목을 고르고
**선택 불러오기** 를 누르면 본문을 바로 가져온다. 기존의 주소 입력·본문 붙여넣기·파일 열기도 그대로다.

| 게임 | 출처 | 엔드포인트 |
| --- | --- | --- |
| PoE1 | 패치노트 포럼 | `https://www.pathofexile.com/forum/view-forum/patch-notes` |
| PoE1 | 뉴스 RSS | `https://www.pathofexile.com/news/rss` |
| PoE2 | 얼리 액세스 패치노트 포럼 | `https://www.pathofexile.com/forum/view-forum/2212` |

* 포럼 목록 HTML 은 서버에서 렌더링되어 오므로 `제목 · 날짜 · 게임 · URL` 을 그대로 파싱한다.
  같은 스레드가 RSS 와 포럼에 모두 있으면 한 번만 남기고, 한 출처가 막혀도 나머지 결과를 돌려준다.
* 포럼 시각은 사이트 표기(UTC-8)를 KST 로 옮겨 날짜를 표시한다. 패치노트로 보이는 제목
  (`N.N.N`, Patch Notes, Hotfix, Restart, New and Changed Gems …)은 `--only-patch` 로 걸러진다.
* PoE2 공식 사이트(`pathofexile2.com`)는 자바스크립트 앱이라 RSS·목록 HTML 을 주지 않는다(2026-11-27 확인).
  그래서 PoE2 는 같은 사이트의 **얼리 액세스 패치노트 포럼**을 쓴다.
* 오프라인·CI 테스트용 실제 캡처 픽스처: `tests/fixtures/news_rss_poe1.xml`,
  `forum_patch_notes_poe1.html`, `forum_patch_notes_poe2.html`.

## 5. 탭 1 — 스타터 생존 검증

* **빌드 라이브러리**: PoB 코드(pobb.in 코드)와 XML 을 그대로 읽어 `base64 + zlib` 로 풀고, 활성 스킬
  세트의 `mainSocketGroup`·서포트 수·젬 레벨을 기준으로 **주력 스킬 / 보조 스킬 / 서포트**를 나눈다.
  전직, 키스톤(트리 노드 ID), 유니크 아이템도 함께 뽑는다. PoB XML 루트가 `PathOfBuilding2` 면 PoE2 로 읽는다.
* **패치노트 입력**: 최신 목록에서 고르거나, 주소(`pathofexile.com/forum/view-thread/...`)를 불러오거나,
  본문을 붙여넣거나 `.txt` 파일을 열 수 있다. 포럼 HTML 은 본문(`box-content` / `content-container`)만
  골라 텍스트로 바꾸고 `script/style`·`Show Differences` 같은 UI 문자열은 버린다.
* **매칭**: 각 빌드의 스킬·서포트·전직·키스톤·유니크 이름을 패치노트 항목과 비교한다. 변형 젬은 기본 젬
  이름으로도 매칭하고(`Dominating Blow of Inspiring` ↔ `Dominating Blow`), PoE2 등급 보조 젬은 등급을 뗀
  이름으로도 매칭한다(`Rapid Casting II` ↔ `Rapid Casting`).
* **판정**

  | 판정 | 조건 |
  | --- | --- |
  | 🔴 핵심 너프 주의 | 주력 스킬·전직·핵심 유니크·키스톤에 너프/혼합 조정/삭제 |
  | 🟡 일부 조정 | 서포트·보조 스킬 너프, 수치 없는 문장 변경 |
  | 🟢 무사통과 | 너프성 변경 없음 (상향만 있으면 🟢 + "상향 N건") |

* 결과 표에는 **출처/버전**(예: `리그 스타터 · Pohx · 3.30`, `내 캐릭터 · 내 빌드 · 2026-11-27`,
  `PoE2 스타터 · Chem · PoE2 0.5`, `트리 3_29`)이 함께 나온다. 상세 창은 주력 스킬·유니크·키스톤의
  한국어 명칭을 병기한다(예: `Righteous Fire(정의의 화염)`).

## 6. 탭 2 — 대폭 상향(버프) 탐지

* 패치노트 전체에서 `New:`/`Old:` 쌍, `(previously ...)`, `from X to Y`, `X% less ...` 같은 수치 변화를 뽑아
  **사용자 이득 기준 상대 변화율** `(새 값 − 옛 값) / 옛 값` 을 계산한다.
  * 비용·마나·재사용 대기시간처럼 **낮을수록 좋은 지표**는 부호를 뒤집는다.
  * `35% less Damage` 처럼 **감소폭 자체**를 비교하는 문장은 실효값이 반대로 움직이므로 따로 처리한다.
  * `gem level 1`, `per 100 Intelligence` 처럼 비교 대상이 아닌 수치는 제외한다.
* 숫자 없이 `now also`, `Added` 블록만 있는 **정성 상향**도 목록에 넣는다(표기: `정성 상향`).
* 각 항목은 유형(스킬/서포트/유니크/전직/키스톤)과 **연결된 시드 빌드**를 보여주고, `poedb.tw/kr` ·
  `poe.ninja` 바로가기를 만든다. (더블클릭 = poedb 열기)

---

## 7. 탭 4 — 빌드 가이드 & 빌드업 (v1.2.0 신규)

빌드를 고르면 **PoB XML 전체를 파싱해** 가이드를 자동으로 만든다. 시즌 번호에 묶이지 않으므로
다음 시즌 새 PoB(`pobb.in` 주소·PoB 코드·XML 파일)를 넣어도 같은 코드가 그대로 돈다.

| 항목 | 내용 |
| --- | --- |
| PoB 코드 | 원클릭 복사(내장 XML·XML 파일 빌드는 base64+zlib 코드로 복원), `pobb.in` 원본 링크 열기 |
| 스킬 세트 | PoB 의 **모든** `SkillSet` 을 순서대로 — 메인 링크/보조 링크, 슬롯, 젬 레벨·퀄리티, 한국어 병기 |
| 장비 세트 | **모든** `ItemSet` — 슬롯별 고유/레어(핵심 옵션 요약)/플라스크/주얼·클러스터 주얼 |
| 패시브·전직 | 전직·직업, 키스톤, 여러 `Spec`(트리 단계) 목록과 `{n}` 연결 세트 |
| 제작자 메모 | `<Notes>` 의 색상 코드를 걷어내고 소제목·문단으로 정리 |
| 패치 영향 | 패치 검사를 먼저 했으면 이 빌드의 버프/너프/주의 항목과 **보완 포인트**를 가이드 맨 위에 표시 |

* **가이드 크게 보기 (HTML)**: 다크/모던 톤 단일 HTML(표·배지·`<details>` 접기·PoB 코드 복사 버튼·인쇄)
  을 기본 폴더(`%APPDATA%\PoE-Patch-Starter-Checker\guides`)에 만들고 브라우저로 바로 연다.
  외부 리소스가 없어 오프라인에서도 열린다. CLI 는 `--export-guide <id> --out <path>`.
* `names_kr.json` 에 없는 신규 젬·유니크는 **영문 그대로** 안전하게 표시한다(하드코딩 없음).

### 게임 용어 한국어화 (v1.5.0 → v1.5.1)

화면·텍스트·HTML 어디에서든 **게임 공식 한국어 표기**를 앞세운다(영문은 작은 글씨·툴팁).

| 대상 | 표기 |
| --- | --- |
| 전직·직업 | `치프틴`, `네크로맨서`, `패스파인더` … (목록·상세·추천 전부) |
| 스킬 젬·서포트 | `제물의 작열 광선`, `생명력 흡수 보조`, `비전 쇄도 보조` … |
| 아이템 | 이름 `디알라의 악행` · 베이스 `현자의 로브` · 매직 플라스크 `신성한 생명력 플라스크` |
| 옵션 | `+125 to maximum Life` → `생명력 최대치 +125`, 범위·소수·음수까지 |
| 속성·상태 | `에너지 보호막: 107` · `방어도: 296` · `홈: B-B-G` · `타락` · `심연 홈 1개 보유` |
| 슬롯 | `갑옷` · `허리띠 심연 소켓 1` · `무기 1(교체)` |
| 패시브·키스톤 | `완고한 신봉자 할당`, `고통의 조율` … |

사전은 세 층으로 빌드된다(앱에 JSON 으로 동봉, 외부 통신 없음).

1. `kor-patch v2.0.3`(SSONG-HA/kor-patch) 릴리스의 표시 문자열 사전 — `python tools/build_kr_data.py`
   → `poe_checker/data/kr_poe1.json`·`kr_poe2.json` (정확 일치 + 숫자 템플릿).
2. poedb/poe2db 영문·한국어 페이지를 **줄 단위로 대조**해 모은 보충 사전 — `python tools/fetch_poedb_kr.py`
   → `kr_extra_poe1.json`·`kr_extra_poe2.json` (플라스크·장비·주얼 옵션 줄, 베이스 이름, 젬 이름, 고유 옵션).
3. **v1.5.1 보충 사전** — 1·2 로도 남던 76가지를 poedb.tw/kr · poe2db.tw/kr 의 아이템·모드 페이지와
   줄 단위로 대조해 채운 표기 `kr_verified_poe1.json`·`kr_verified_poe2.json`. 항목마다 `sources` 에
   근거(페이지와 문장)를 적었고, 확인한 표기 조각을 조합한 줄은 `조합` 이라고 밝혀 두었다.
   공식 페이지가 아직 새 문구를 반영하지 않은 줄은 최신 표기(예: `Nearby` → `6미터 내`)로 옮겼다.

번역률은 실제 빌드 37종을 파싱·렌더링해 잰다: `python tools/verify_kr.py`
(결과 `verification/v1.5.1-korean-verification.txt` — 11,448줄 **100%**). 사전에 없는 이름은 **영문 그대로**
두고 집계에 남긴다.

## 8. 탭 3 — 이번 패치 추천 스타터 (v1.2.0 신규)

패치 검사를 실행하면 **콘텐츠 적합도 + 패치 생존/버프·너프**를 합친 추천이 만들어진다.

* 적합도 5축(1~5): `mapping` 맵핑 · `bossing` 보스 · `tankiness` 탱킹 · `budget` 저자본(5=저렴) · `ease` 편한 조작.
  내장 37종은 `data/starter_profiles.json` 의 큐레이션 값과 대표 특화 태그를 쓴다.
* **직접 추가한 PoB** 는 PoB 스탯으로 자동 추정한다 — `TotalDPS`/`CombinedDPS`/`TotalDotDPS`(보스),
  `TotalEHP`(탱킹), 주력 스킬 태그(광역·소환수·토템·근접·채널링…), 유니크 수·레벨(저자본), 자동 운용 태그(편의).
  자동 추정값은 화면·HTML 에서 `(자동 추정)` 으로 구분한다.
* 점수 = 목적별 적합도 조합 + 패치 보정(🟢 +1.2 / 🟡 0 / 🔴 -2.5, 상향·너프 크기와 핵심 요소 가중치 반영).
* 목적별 **올라운더 / 맵핑 특화 / 보스 특화 / 저자본·편한 손맛** TOP 을 보여주고, 더블클릭하면 그 빌드의
  가이드 & 빌드업 탭으로 이동한다. 같은 추천이 텍스트·Markdown·JSON 리포트와 HTML 가이드에도 들어간다.

## 9. 스타터 최신화 — 원격 카탈로그 (v1.2.0 신규)

GUI 탭 1 의 **스타터 최신화** 버튼(또는 `--sync-starters`)이
`poe_checker/data/starter_catalog.json` 의 raw URL 에서 최신 목록을 받아 라이브러리에 병합한다.

* 카탈로그 항목은 `pob_code`(Base64) / `pob_xml` / `pob_code_url`(상대·절대 경로, URL) / `pobb_in` 중
  하나로 빌드 본문을 준다. 받은 본문은 **파싱에 성공해야만** 반영한다.
* `sha256` 이 같으면 다시 내려받지 않는다(두 번째 최신화부터 빠름).
* **사용자가 직접 추가한 빌드(kind=custom)는 절대 덮어쓰거나 지우지 않는다.** 카탈로그에서 빠진 로컬
  빌드도 보존하고 결과에 표시한다. 오프라인·사내망에서는 `--catalog-url` 로 파일 경로를 줄 수 있다.
* 새 스타터를 배포할 때: `python tools/gen_catalog.py` 로 카탈로그를 다시 만들고 `builds/` 와 함께 커밋.

## 10. 동봉 스타터 37종

### PoE1 3.30 — 내 빌드 2 + 리그 스타터 19 + 시드/엔드게임 3

| ID | 빌드 | 종류 · 출처 | 코드 |
| --- | --- | --- | --- |
| rf-chieftain-current | 작열 광선 RF 치프틴 (내 캐릭터 · 최신) | 내 캐릭터 · 2026-11-27 | `OWo-55L1tWbA` |
| rf-chieftain-330 | 작열 광선 RF 치프틴 (내 캐릭터 · 11-24) | 내 캐릭터 · 2026-11-24 | `5VPv477qQmkr` |
| rf-chieftain-pohx | RF 치프틴 (Pohx SRI) | Pohx · 3.30 | `Y6jHZomP3qPi` |
| poison-holy-relic-necro | 중독 신성한 유물 네크로맨서 | Bula · 3.30 | `Na035hGPLxLx` |
| dominating-blow-guardian | 지배의 맹타 가디언 | ArminYou · 3.30 | `1oDia2RSD4ku` |
| tornado-inquisitor | 회오리 인퀴지터 | BalorMage · 3.30 | `GtWMZtty-7o2` |
| eviscerate-elementalist | 내장 적출 점화 엘리멘탈리스트 | Desmo Saze · 3.30 | `EaARfgbK7QYl` |
| static-strike-guardian | 정전기 타격 가디언 | Alohaa · 3.30 | `0rKXrao_8pGM` |
| poison-concoction-pathfinder | 독성 혼합물 패스파인더 | DapperDD · 3.30 | `Pb1QziUGW5SQ` |
| bladefall-impaling-pathfinder | 꿰뚫기의 칼날비 패스파인더 | DapperDD · 3.30 | `Vt2dSIJuurwn` |
| cold-dot-spellslinger-elementalist | 냉기 도트 스펠슬링어 엘리멘탈리스트 | Jungroan · 3.30 | `AadCGMhml9fa` |
| stormburst-totem-hierophant | 폭풍 점사 토템 하이로펀트 | aer0 / Palsteron · 3.30 | `4SpZG4IzZogq` |
| incinerate-venting-elementalist | 소각 분출 엘리멘탈리스트 | smokie_777 · 3.30 | `WBamNpUW03yL` |
| animate-weapon-ranged-necromancer | 무기 소환 원거리 네크로맨서 | 3.30 인기 스타터 | `rtTLjTEh1ky0` |
| generals-cry-lacerate-champion | 장군의 함성 절단 챔피언 | 3.30 검증 스타터 | `1TONbRrNbM-w` |
| static-strike-slayer | 정전기 타격 슬레이어 | 3.30 가이드 | `OJJy1ScEuDhH` |
| smite-armor-stacker-luminary | 강타 방어구 중첩 루미너리 | 3.30 검증 스타터 | `dx239avt6A-O` |
| arc-crab-totems-reliquarian | 연쇄 번개 게 토템 렐리쿼리언 | 3.30 신 전직 | `ZBb8nQQsiT7O` |
| explosive-arrow-ballista-hierophant | 폭발 화살 발리스타 하이로펀트 | POEGuy · 3.30 | `zY5__MKcIUfb` |
| boneshatter-juggernaut | 뼈 분쇄 저거넛 | Zizaran · 3.30 | `qRFk_VlQJyRx` |
| luminary-merc-aurabit | 오라 지원형 루미너리 | 3.30 검증 스타터 | `ebkcWV8iQUgW` |
| coc-forbidden-rite-assassin | CoC 금단의 의식 어쌔신 (저예산) | MrJim · 3.30 | `ijdNRePRfWU8` |
| impending-doom-elementalist | 멸망 폭발 엘리멘탈리스트 (Doom Blast) | 직접 제작 PoB | — |
| dual-strike-gladiator | 쌍수 타격 글래디에이터 (Ephemeral Edge) | 직접 제작 PoB | — |

### PoE2 0.5 — 스타터 12

| ID | 빌드 | 전직 | 출처 |
| --- | --- | --- | --- |
| poe2-spark-stormweaver | 전기불꽃 스톰위버 | Stormweaver | animeprincess · `lvfQVOByE12P` |
| poe2-permafrost-witchhunter | 영구 결빙 볼트 위치헌터 | Witchhunter | Chem · `0jY6QStgCiF7` |
| poe2-explosive-grenade-witchhunter | 폭발 유탄 위치헌터 | Witchhunter | Hayura · `_ZU_HFdera9X` |
| poe2-martial-artist-monk | 마셜 아티스트 몽크 레벨링 | Martial Artist | Ghost Activity · `ttCJAV3WX9bn` |
| poe2-falling-thunder-monk | 떨어지는 천둥 마셜 아티스트 몽크 | Martial Artist | Spraahz · `pKT6y4260FdA` |
| poe2-ice-strike-amazon | 얼음 타격 아마존 | Amazon | Taaki · `OKQOruaZYWcX` |
| poe2-chaos-flicker-chayula | 점멸 타격 애컬라이트 오브 차율라 | Acolyte of Chayula | `atwLUF9Q_GEo` |
| poe2-pathfinder-spark | 전기불꽃 패스파인더 | Pathfinder | `k1_vEjHL-zZO` |
| poe2-twister-gemling | 돌개바람 젬링 리저네어 | Gemling Legionnaire | snoobae85 · `e-WNTOnCq5EC` |
| poe2-gemling-twister | 돌개바람 젬링 리저네어 | Gemling Legionnaire | mwExile · `rPuAWBzQfEgX` |
| poe2-minion-infernalist | 소환수 인퍼널리스트 (SSF) | Infernalist | Thyworm · `_hUlac12nFNX` |
| poe2-lightning-spear-tactician | 번개 창 택티션 | Tactician | Snap · `PbvuVbm_kQdL` |

* "트리"는 코드에 저장된 `treeVersion` 값 그대로다. 3.30 가이드로 공개된 빌드라도 PoB 저장 시점이
  3.29/3.28 트리면 그대로 표기했다(수치를 꾸미지 않는다). PoE2 도 `0_4`/`0_5` 를 그대로 쓴다.
* 동봉 빌드의 젬·키스톤·전직 이름은 게임 데이터와 자동 대조한다(`tests/test_games.py`).
  전직·패시브·아이템이 부여하는 스킬(예: `Summon Elemental Relic`, `Doom Blast`)은 젬 목록에 없어 예외로 둔다.
* 한국어 이름: `names_kr.json` 은 `poedb.tw/kr`(PoE1)·`poe2db.tw/kr`(PoE2) 색인에서 영문↔한국어를
  맞춘 표다(젬 850+/786+, 유니크 1,242/432, 키스톤, 전직). 한국어 표기가 없는 이름은 영문 그대로 보인다.
* 스타터 카탈로그: `data/starter_catalog.json` (「스타터 최신화」가 받는 목록, `tools/gen_catalog.py` 로 생성).
* 콘텐츠 적합도: `data/starter_profiles.json` (내장 37종의 맵핑·보스·탱킹·저자본·편한 조작 1~5점 + 특화 태그).
* 고점·전환 플랜: `poe_checker/ceiling.py` (스타터 37종의 고점 빌드·전환 시점·코어템·자본·도달 콘텐츠·
  전직 유지/스킬 교체/전직 변경 구분). `recommend.py` 는 이 플랜에서 고점·전환 점수와 짧은 경로를 만든다.

## 11. 검증

```bash
python -m pytest -q      # 258 tests
```

* `tests/test_startup.py` — 실행 직후 멈춤(v1.5.1 제보) 회귀 방지: 젬 태그 O(1) 색인 일치· 캐시,
  빌드 목록 재파싱 없음, 패치노트 첫 화면이 네트워크를 기다리지 않음, 디스크 캐시·백그라운드 갱신,
  시작 로그·전직 창 실패 기억, `--smoke`·`--browser`/`--window` 경로.
* `verification/v1.5.2-startup-verification.txt` — 첫 화면이 하던 작업을 단계별로 재기 전·후 비교
  (빌드 목록 1.76s → 0.24s, 사전 준비 포함 전체 스모크 0.79s).

* `tests/test_korean.py` — 게임 용어 한국어화(사전 일치·숫자 템플릿·속성 라벨·슬롯·매직 아이템 베이스·
  이름 대체·모르는 이름의 영문 폴백).
* `tests/test_ceiling.py` — 「고점 · 전환」 플랜 12개: 내장 37종 전부 플랜 보유, 필드·점수 일치,
  **옛 오표기(성결의 수호자·폭풍 파열·스키온·독조·지배의 일격·칼날 낙하·오라봇) 재유입 금지**,
  `/api/builds`·`/api/analyze` 페이로드의 `plan`, 직접 추가 빌드의 자동 추정 플랜.
* `verification/v1.5.3-korean-verification.txt`·`.json` — 빌드 이름을 공식 표기로 다듬은 뒤 다시 잰
  한국어 표기율(**100.00%**, 11,448줄).
* `verification/v1.5.1-korean-verification.txt`·`.json` — 내장 빌드 37종을 실제로 파싱·렌더링해 잰
  한국어 표기율(현재 **100.00%**, 11,448줄 중 영문 잔여 0줄). v1.5.0 실측(98.70%, 149줄・76가지)은
  `verification/v1.5.0-korean-verification.txt`·`.json` 에 남아 있다.
* `poe_checker/data/kr_verified_poe1.json`·`kr_verified_poe2.json` — kor-patch 사전에 없던 줄을
  poedb.tw/kr · poe2db.tw/kr 페이지와 줄 단위로 대조해 채운 보충 사전(항목마다 `sources` 에 근거 URL·문장).
* `tests/fixtures/patch_notes_synthetic_full.txt` — GGG 문체를 따른 합성 패치노트.
* `tests/fixtures/patch_notes_330_new_gems.txt` — 실제 GGG 스레드(`view-thread/4013898`) 본문 픽스처.
* `tests/fixtures/patch_notes_poe2_055h.txt` — 실제 PoE2 `0.5.5h Patch Notes` 본문 픽스처.
* `tests/fixtures/news_rss_poe1.xml`, `forum_patch_notes_poe1.html`, `forum_patch_notes_poe2.html` —
  실제 응답을 3건으로 줄인 목록 픽스처(오프라인/CI 테스트).
* `pyproject.toml`·`__version__` = **1.6.1**, `pytest -q` **280 tests** (50개는 웹 API 테스트, 13개는 한국어화 테스트, 12개는 「고점·전환」 플랜, 24개는 고점 PoB·로드맵·거래소, 12개는 v1.6.1 스타터↔고점·겉면·빌드업 단계, 17개는 시작 경로), `sys.stdout=None` 스모크 통과.
* 실제 네트워크 실행 결과는 `verification/v1.1.0-live-verification.txt`(와 `.json`)에 있다.
  * 2026-11-27 16:45 KST 기준 목록: **PoE1 59건 · PoE2 30건**, 실패한 출처 없음.
  * PoE1 최신 `3.30.0d Hotfix 3`: 항목 0개(핫픽스 문장) → ⚠ 경고와 함께 빌드 24개 전부 🟢.
  * PoE2 최신 `0.5.5h Patch Notes`: 빌드 12개 검사, 전부 🟢.
  * `New and Changed Gems`(4013898): 항목 8개 · 🟡 9 / 🟢 15 · 상향 TOP 1 `Flame Link +29.6%`.
* `sys.stdout=None`(windowed exe) 상태에서도 `--version`·`--list-patch-notes`·`--list-builds` 가
  종료코드 0 으로 동작한다(`_ensure_streams()`).

## 12. 한계
* 판정은 어디까지나 **문장 매칭 + 수치 비교**다. "젬이 재작업되어 문장만 바뀐" 경우는 🟡 로만 표시된다.
* 패치노트가 전직 노티컬 이름만 언급하면(예: `Master Surgeon`) 전직명(`Pathfinder`)만으로는 잡지 못할 수 있다.
* 수치는 젬 20레벨/20% 품질 기준이 아닐 수 있고, 실제 체감은 장비·플레이 방식에 따라 다르다.
* Cloudflare 가 막으면 주소 불러오기가 403 으로 실패한다 → 본문을 복사해 붙여넣으면 된다.
  (패치노트 목록 HTML/RSS 는 현재 차단 없이 열린다.)
* **한국어 번역 패치노트**는 젬·유니크 이름이 영어로 남아 있을 때만 매칭된다(이름 기반 매칭이므로).
* 항목을 하나도 분해하지 못한 문서는 결과 맨 위에 ⚠ 경고를 띄운다 — 🟢 이 "안전"이 아니라
  "판단 불가"일 수 있다. 특히 PoE2 핫픽스는 `Fixed a bug ...` 문장뿐이라 항목 0개가 흔하다.
* PoE2 데이터는 PoB-PoE2 `0_5` 트리 기준이다. 0.6 등 새 시즌이 나오면 그 트리 파일로 다시 뽑아야 한다
  (`tools/gen_game_data.py` 참고, 배포물에는 포함되지 않는 개발 스크립트).

## 13. 실행 직후 응답 없음 수정 (v1.5.2)

v1.5.1 `.exe` 를 실행하면 창이 뜨자마자 "응답 없음" 이 되던 제보로 원인을 다시 쟀다.

### 원인

1. **첫 화면이 빌드 37종을 그 자리에서 파싱**했다. `pob._gem_tags` 가 젬 하나마다
   활성 젬 전체를 훑어 정규화 이름을 비교했기 때문에(젬 568 × 765 = **43만 회**),
   `/api/builds` 한 번에 1.7초 이상이 들었다. 창이 떠 있는 동안 파이썬이 CPU 를
   붙잡고 있으면 pywebview 의 UI 스레드(500ms 타이머·스크립트 주입 콜백)가 밀려
   창이 응답 없음으로 바뀐다.
2. **패치노트 목록을 부팅 경로에서 네트워크로 기다렸다.** 첫 `/api/news` 요청이
   `pathofexile.com` 출처 3곳(각 20초 타임아웃)을 그대로 기다렸고, 그동안
   `AppState.lock` 을 쥐고 있었다. 회사망·Cloudflare 지연이면 수십 초가 된다.

### 수정

* 젬 태그를 **정규화 이름 → 태그 색인**으로 미리 만들어 O(N×M) → **O(1)** 조회로 바꿨다
  (`_gem_tag_map`). `naming.norm` 도 캐시했다.
* 첫 화면 전에 **사전 준비 스레드**(`AppState.warm_up_async`)가 사전·빌드 프로필을 미리 파싱한다.
* 패치노트는 **디스크 캐시 + 백그라운드 갱신**으로 바꿨다. 부팅 경로는 최대 2초만 기다리고
  (`wait=0` 이면 즉시), 사용자가 「새로고침」을 누를 때만 네트워크를 기다린다(최대 25초).
  갱신되는 동안 화면은 "패치노트 목록을 받아오는 중…" 으로 표시하고 몇 초 뒤 다시 확인한다.
* **전용 창 시작 감시**: 창을 띄운 뒤 30초 안에 대시보드 요청이 오지 않으면(WebView2 초기화
  실패·멈춤) 모든 스레드 스택을 로그에 남기고, **창을 버리고 기본 브라우저로 연다**.
  한 번 이렇게 넘어간 사실을 기억해 두었다가 다음 실행은 처음부터 브라우저로 연다
  (전용 창을 다시 쓰려면 `--window`).
* WebView2 프로필은 **실행마다 새 임시 폴더**(`private_mode=True`)를 쓴다. 예전에는
  `%APPDATA%\pywebview` 를 여러 프로그램이 함께 써서, 앞선 실행이 남긴 잠금이 있으면
  초기화가 막힐 수 있었다.
* pywebview 에 노출하는 객체에서 무거운 참조(`state`·`window` → `_state`·`_window`)를 숨겨,
  페이지 로드 때 js_api 노출용 재귀 탐색이 앱 상태·창 객체까지 훑지 않게 했다.
* `main.py --browser` / `--window` / `--smoke` / `--smoke-gui` 추가.

### 그래도 멈추면

`%APPDATA%\PoE-Patch-Starter-Checker\logs\startup.log` 에 단계별 시각(`+0.42s` 형식)과,
멈춘 경우 모든 스레드의 호출 스택이 남는다. 이 파일을 보내 주면 바로 원인을 짚을 수 있다.

## 14. 「고점 · 전환」 상세 (v1.5.3)

`v1.4.0` 의 「고점·전환 추천 (무재육성)」 탭은 카드마다 **짧은 경로 한 줄**(`야만전사 → RF 치프틴 → …`)만
보여 줘서, 고점이 어떤 빌드이고 그걸로 무엇을 하면 되는지가 남지 않았다. v1.5.3 은 스타터마다
**고점 플랜**(`poe_checker/ceiling.py`)을 붙여 카드에서 바로 펼쳐 보게 했다.

### 카드에 나오는 것

| 항목 | 내용 |
| --- | --- |
| 스타터 → 고점 흐름 | 지금 이 빌드(스타터)와 갈아타거나 완성할 고점 빌드를 두 줄로 보여 준다 |
| 고점 빌드 | 플레이스타일·공격 방식·강점 (예: 토템이 쏘는 동안 본체는 도망만 다니는 안전형) |
| 스타터 구간 | 액트~초반에 실제로 무엇을 하며 파밍하는지 |
| 전환 시점 · 조건 | 레벨·저항·막기 같은 문턱과, 무엇을 갖추면 넘어가는지 |
| 핵심 코어템 | 그 빌드의 실제 PoB 에 들어 있는 유니크·주얼·젬 (공식 한국어 표기) |
| 예상 자본 | 무자본 → 중자본 → 고자본 단계별 디바인 범위 |
| 도달 콘텐츠 | 어느 자본에서 T16/T17/우버 보스까지 미는지 |
| 전환 전 → 후 | 전직 유지·스킬 교체·전직 변경에서 무엇이 달라지는지 비교 |

### 전환 유형 구분

| 모드 | 뜻 | 예 |
| --- | --- | --- |
| `전직 유지 투자형` | 같은 전직·같은 주력기에 투자만 | RF 치프틴 → 제물의 작열 광선 토템 보강 |
| `같은 전직 · 스킬 교체형` | 전직은 그대로, 주력 스킬·장비를 갈아탐 | 독성 혼합물 → 꿰뚫기의 칼날비 |
| `전직 변경 (같은 캐릭터)` | 같은 직업의 다른 전직으로 (랩 재수행) | 뼈 분쇄 저거넛 → 치프틴 RF, 중독 신성한 유물 → CoC 금단의 의식 |
| `PoB 자동 추정` | 직접 추가한 빌드 — 직업 계열로 방향만 안내 | — |

### 함께 다듬은 이름

`CEILING_BUILDS`·빌드 제목·프로필 메모에 게임 공식 표기와 다른 이름이 섞여 있어, 화면과 같은
사전(`korean.py`, poedb.tw/kr·poe2db.tw/kr 대조) 기준으로 맞췄다.

| 옛 표기 | 공식 표기 | 근거 |
| --- | --- | --- |
| 성결의 수호자 | 신성한 유물 | 젬 `Summon Holy Relic` |
| 폭풍 파열 | 폭풍 점사 | poedb.tw/kr/Storm_Burst |
| 독조 | 멸망 폭발 | 젬 `Doom Blast` |
| 지배의 일격 | 지배의 맹타 | poedb.tw/kr/Dominating_Blow |
| 칼날 낙하 | 꿰뚫기의 칼날비 / 칼날비 | poedb.tw/kr/Bladefall |
| 절개 | 내장 적출 | 젬 `Eviscerate` |
| 스키온 | 사이온 | 클래스 `Scion` |
| 히에로판트·저거너트 | 하이로펀트·저거넛 | 앱 전직 표기 |
| 오라봇 | 오라 지원형 | 슬랭 제거 |
| 보석병·갬블러 | 젬링 리저네어 | poe2db.tw/kr/Gemling_Legionnaire |

빌드 제목이 바뀌었으므로 `starters.json` 의 `bundled_updated` 를 새로 찍었다 — 앱을 다시 켜면
동봉 스타터가 한 번 갱신되고(직접 추가한 빌드는 그대로), 사용자 라이브러리의 이름도 함께 다듬어진다.

### 화면 검증

`downloads/poe-patch-starter-checker-v1.5.3-검증/` 에 실제 Chromium(Playwright) 캡처를 남겼다 —
고점·전환 탭 전체, 범례, 상세 펼침, 전직 변경 카드, 다른 탭의 고점 힌트, PoB 가이드의 고점 플랜,
PoE2 탭.

## 15. 고점 PoB · 전환 로드맵 (v1.6.0)

v1.5.3 이 「무엇으로 갈아타는지」를 말했다면, v1.6.0 은 **그 고점 구성으로 실제로 열리는 PoB**와
**거기까지 가는 실전 순서**를 붙였다. 목표는 하나다 — **이 프로그램만 보고 스타터부터 하이엔드까지
자급자족으로 키우는 것.**

### 15.1 고점 PoB — 37개 빌드 전부

`poe_checker/data/ceiling/` 에 빌드별 PoB 코드를, `ceiling.json` 에 그 색인을 둔다.
[`tools/gen_ceiling.py`](tools/gen_ceiling.py) 가 만들고, 세 가지 방식만 쓴다(없는 빌드를 지어내지 않는다).

| 방식 | 개수 | 뜻 | 예 |
| --- | --- | --- | --- |
| `internal` | 15 | 제작자가 PoB 안에 넣어 둔 **엔드게임 장비·스킬·트리 세트를 활성화**한 코드 | Pohx `Lvl 100 Cogwork Ring`, ArminYou `Endgame 1h/Shield`, aer0 `Day 4 (bossing)` |
| `cross` | 6 | 같은 목표 빌드가 라이브러리에 따로 있을 때 **그 빌드의 고점 PoB** | 독성 혼합물 → 꿰뚫기의 칼날비, 내 캐릭터(95) → Pohx 100레벨 |
| `same` | 15 | 제작자 PoB 자체가 최종 구성(별도 상위 세트 없음) | 98레벨 점멸 타격, 100레벨 장군의 함성 |

* 각 코드는 `pob.parse_pob_xml` 로 다시 파싱해 **장비·젬·패시브·레벨**이 읽히는지 확인하고,
  활성 장비 세트에 아이템이 실제로 들어 있는지까지 검증한다(`tests/test_ceiling_v160.py`).
* 카드의 **「고점 PoB 가이드 보기」** 는 앱 안의 「PoB 빌드 가이드 & 빌드업」 탭을 그 고점 세트로 열고
  (활성 장비 세트·엔드게임 스킬 세트가 먼저 보인다), **「고점 PoB 코드 복사」** 는 PoB 에 바로 붙일 코드를 준다.
* 내부 세트를 활성화한 코드는 PoB 에 저장된 수치가 **다른 구성 기준**이라, 그 수치를 고점 DPS 로 쓰지 않는다.
  대신 아래 15.2 의 다시 계산한 값이 있으면 그것을 쓰고, 없으면 「PoB에서 계산」이라고 적는다.

### 15.2 PoB로 다시 계산한 수치 (저장값 대조 통과분)

PoB(3.30 트리 데이터)에 스타터 XML 과 고점 XML 을 그대로 넣어 계산한 값을
`poe_checker/data/ceiling_stats.json` 에 담았다. 앱은 실행 중에 계산하지 않고 이 파일을 읽는다.

| 빌드 | DPS(스타터 → 고점) | 유효 생명력 | 비고 |
| --- | --- | --- | --- |
| 작열 광선 RF 치프틴(Pohx) | 2.89M → **21.76M** | 82.2K → 183.0K | 제작자 저장값과 0.0% 차이로 일치 |
| 작열 광선 RF 치프틴(내 캐릭터 · 최신) | 243K → **21.76M** | 122.5K → 183.0K | 같은 전직 100레벨 완성형 기준 |
| 지배의 맹타 가디언 | 7.85M → **10.88M** | 202.2K → 369.3K | 엔드게임 세트는 Chaos Inoculation |
| 꿰뚫기의 칼날비(전환 목표) | 246 → **15.69M** | 1.6K → 46.8K | 독성 혼합물 70레벨 스타터 PoB 기준 |

* 비율이 크게 보이는 것은 스타터 PoB 가 **레벨링/저자본 상태로 저장된 코드**이기 때문이다(제작자가 그렇게 저장했다).
* PoB 계산이 저장값과 5% 넘게 어긋나는 빌드는 수치를 싣지 않고, 비교 표에 「PoB에서 계산」 안내를 남긴다.

### 15.3 3단계 전환 로드맵 (`poe_checker/ceiling_roadmap.py`)

카드에서 「고점 상세」를 펼치면 타임라인으로 나온다.

| 단계 | 내용 |
| --- | --- |
| 1단계 · 스타터 | 이 빌드로 액트~T16을 도는 동안 지켜야 할 **필수 하한선**(저항·생명력·링크·재생 등)과 목표 |
| 2단계 · 전환 준비 | **전환 전 조건**(레벨·저항·후회 오브·전직), **구매 우선순위 + 부위별 예상 자본(디바인)**, **작업 순서**(전직 재수행 → 젬 교체 → 패시브 → 판테온/도적) |
| 3단계 · 하이엔드 | 최종 업그레이드 순서와 기대 스펙·도달 콘텐츠 |
| 전환 주의사항 | 실제로 밟는 함정 — "전직 바꾸기 전에 후회의 오브 40개부터", "합리적인 교리는 힘=지능이 맞아야 작동", "회복 불가 모드는 RF에게 즉사 모드" 등 |

### 15.4 카드에서 바로 쓰는 네 가지

1. **스타터 ↔ 고점 비교** — DPS·유효 생명력·생명력·에너지 보호막·방어도·저항(화염/냉기/번개),
   **빠지는 젬 / 들어오는 젬**, **부위별 장비 교체**(무기·투구·장화·반지…), 키스톤 변화.
2. **코어템 원클릭 거래소** — 배지를 누르면 한국 공식 거래소가 그 아이템 검색으로 열린다
   (`https://poe.kakaogames.com/trade/search/<리그>?q=…`, PoE2 는 `/trade2/search/poe2/<리그>`).
   리그 이름은 거래소 API 에서 읽어 일주일 캐시하고, 네트워크가 없으면 앱이 다루는 시즌 리그
   (3.30 `Covens` · 0.5 `Runes of Aldur`)로 링크한다. 시즌이 바뀌어 그 리그가 목록에서 사라지면
   거래소가 알려 준 첫 리그로 넘어간다.
3. **전환 준비 체크리스트 + 진행률** — 조건·코어템·업그레이드 옆 체크박스를 누르면
   브라우저 `localStorage`(`pobStarterChecker.ceilingCheck`)에 저장되고, 카드 상단 진행률 바와
   단계별 진행률이 함께 차오른다.
4. **파밍 추천 · 금지 지도 모드** — 빌드별로 잘 맞는 파밍(역병·수확·탐험·성소·T17·핀나클 보스 등)과
   반드시 피해야 할 모드(회복 불가·원소 반사·저주 면역·오라 효과 감소·플라스크 충전 감소 등)를 배지로 보여 준다.

### 15.5 검증

* `pytest -q` **280 tests** (v1.6.1 스타터↔고점·카드 겉면·빌드업 단계 12개, 고점 PoB·로드맵·거래소 링크 24개 포함)
* `python tools/verify_kr.py` — 고점 PoB 텍스트·로드맵 문구까지 포함해 **25,418줄 100.00%**(영문 잔여 0줄, 37개 빌드)
* `python main.py --smoke` 통과
* `verification/v1.6.1-ceiling-verification.txt` — 37개 빌드의 스타터/고점 파일 동일 여부·활성 세트·장비/젬/트리 수·수치 출처
* `verification/v1.6.1-korean-verification.txt`·`.json` — 한국어화 실측(37개 빌드 25,418줄 100.00%)
* `downloads/poe-patch-starter-checker-v1.6.1-검증/` — Chromium(Playwright) 캡처:
  고점·전환 탭(접힌 카드 겉면), 카드 표면 확대, 고점 상세 로드맵, 스타터 가이드의 빌드업 단계(액트 1~3·초반 맵핑),
  액트별 패시브 트리, CoC 금단의 의식 고점 가이드, 빌드 목록의 「고점 목표」

## 16. v1.6.1 — 스타터 PoB 와 고점 PoB 를 갈라 놓기

### 16.1 무엇이 문제였나

`v1.6.0` 은 고점 PoB 를 36개 빌드 전부에 붙였지만, **`coc-forbidden-rite-assassin`(어쌔신 CoC 금단의 의식)** 은
`builds/` 와 `ceiling/` 에 **같은 93레벨 PoB 하나**가 들어 있었다. 카드에는 "고점"만 있고 액트~맵핑을
굴릴 스타터 구성이 없으니, 자본을 모으는 구간이 비어 있었다.

### 16.2 어떻게 고쳤나

* **그림자 정전기 타격 어쌔신 리그 스타터**(Zish, 3.30 SSoGL · https://pobb.in/K_mS_CBHgnGn)를 새로 내장했다.
  PoB 안에 **액트1~10 패시브 트리**와 **캠페인 · 1일차 85 · 1주차 95 · 엔드게임 100** 장비/스킬 세트가
  따로 들어 있어, 가이드 탭에서 액트 1부터 맵핑까지 따라갈 수 있다.
* `coc-forbidden-rite-assassin` 은 **`kind: ceiling`(고점 목표 · 전환 전용)** 로 바꿔 스타터 추천에서 뺐다.
  카드·가이드에서는 「고점 PoB 가이드」로만 열린다. 중독 신성한 유물(Bula)과 새 스타터가 둘 다 이 구성으로 넘어간다.
* 새 스타터의 고점은 `cross`(목표 빌드의 고점 PoB)로 연결해 **스타터 PoB ≠ 고점 PoB** 가 되었고,
  비교 표에 금단의 의식·사이클론·치명타 시전 보조가 들어오고 정전기 타격·서리 칼날이 빠지는 것이 실제로 잡힌다.

### 16.3 나머지 빌드 점검 결과

`same`(스타터 PoB = 고점 PoB)으로 남은 빌드는 **PoB 안에 구성이 하나뿐**인 경우다. 없는 상위 세트를
지어내지 않고, 카드에는 「제작자 최종 구성」으로 표시하고 **3단계 투자 로드맵**으로 자본 계획을 대신한다.
`internal` 9종은 제작자가 넣어 둔 **다른** 엔드게임 세트를 활성화한 코드라 「고점 PoB 가이드」를 열면
엔드게임 장비·스킬·트리가 스타터와 구분되어 열린다(활성 세트 제목이 카드에 표시된다).
나머지 6종(내장 적출 · 환기의 소각 · 루미너리 오라봇 · 영구 결빙 · 얼음 타격 아마존 · 소환수 인퍼널리스트)은
제작자가 **마지막 세트를 이미 활성 상태로 저장**해 상위 세트가 따로 없으므로 v1.6.1에서 `same`(제작자 최종 구성)으로
바로잡았다 — 「고점 PoB 가이드」가 스타터와 같다는 사실이 카드에 그대로 표시된다.

---

## 17. 최근 5시즌 스타터 아카이브 (v2.0.0)

상단 게임 탭 옆 **시즌 드롭다운**으로 그 게임의 최근 5개 시즌을 고른다.

| 게임 | 시즌 | 리그 | 수록 빌드 |
| --- | --- | --- | --- |
| PoE1 | 3.30 | 움브라의 마녀단 (Covens of Umbra) | 25 (현재 라이브러리) |
| PoE1 | 3.29 | 올플레임의 저주 (Curse of the Allflame) | 4 |
| PoE1 | 3.28 | 허상 (Mirage) | 4 |
| PoE1 | 3.27 | 불길의 수호자들 (Keepers of the Flame) | 4 |
| PoE1 | 3.26 | 아틀라스의 비밀 (Secrets of the Atlas) | 4 |
| PoE2 | 0.5 | 알두르의 룬 (Runes of Aldur) | 12 (현재 라이브러리) |
| PoE2 | 0.4 | 바알의 운명 (Fate of the Vaal) | 4 |
| PoE2 | 0.3 | 떠오르는 심연 (Rise of the Abyssal) | 3 |
| PoE2 | 0.2 | 사냥의 서막 (Dawn of the Hunt) | 4 |
| PoE2 | 0.1 | 얼리 액세스 | 3 |

- 시즌 정보(리그명·기간·리그 메커니즘 요약·당시 대표 메타)는 `poe_checker/data/seasons.json`,
  과거 시즌 빌드는 `poe_checker/data/archive/<게임>-<시즌>.json` 과 `archive/builds/` 에 있다.
- **없는 빌드나 가짜 PoB 코드를 지어내지 않는다.** 모든 아카이브 항목은 실제 `pobb.in` 링크에서 받은 PoB 코드이고,
  출처·제작자·리그를 함께 적는다. 빌드를 고르면 그대로 PoB 가이드와 AI 가이드를 연다.
- 과거 시즌 화면은 **패치 생존 검증을 하지 않는다**(현재 시즌 분석 결과와 섞이지 않도록). 대시보드는 아카이브 카드,
  가이드 탭은 그 시즌 빌드 목록을 보여 준다. 새 시즌으로 돌아오면 기존 검증 화면 그대로다.
- PoB 추가 입력은 **지금 선택한 시즌**에 저장된다. 과거 시즌을 보다가 추가하면 그 시즌의 내 빌드로 남는다.

## 18. 제미나이 AI 가이드 (v2.0.0 → v2.1.0)

1. 오른쪽 위 **⚙ 설정** → Gemini API 키 입력 → **저장** → **연결 테스트**.
2. 빌드 카드나 「PoB 가이드」 탭의 **「✨ AI 가이드 문서 생성」** 클릭.
3. v2.1.0 가이드는 **7개 절** — `0. 30초 전체 로드맵 요약 표` / `1. 빌드 개요·장단점·핵심 메커니즘` /
   `2. 액트 1~10 구간별 레벨링` / `3. 초반 맵핑 & 자본 수급` / `4. 코어템·크래프팅·거래소` /
   `5. 고점 전환 로드맵 & 최종 스펙` / `6. 금지 맵·자주 하는 실수`. `.html`·`.md` 내보내기, 복사,
   **다시 생성**, **📁 구글 드라이브에 Docs로 추가**가 가능하다.

- 기본 모델 `gemini-3.5-flash`. 404·429(모델별 무료 한도)·503 이면 `gemini-flash-latest` →
  `gemini-3-flash-preview` 로 **자동 폴백**하고, 쓴 모델을 화면에 표시한다.
- API 키는 `%APPDATA%\PoE-Patch-Starter-Checker\config.json`(리눅스 `~/.poe-patch-starter-checker/config.json`)에만
  저장한다. 화면에는 끝 4자리만 보여 주고, 오류 문구에서도 키·키가 들어간 URL 을 지운다(`webapp._redact_secret`).
  소스·git·릴리스 `.exe` 에는 키를 넣지 않는다.
- 생성 결과는 `ai-guides/` 에 캐시된다. 다음에 열 때 API 를 다시 부르지 않고, 「다시 생성」을 눌러야 새로 만든다.
  프롬프트 양식이 바뀐 버전(v2.1.0 = 양식 2)의 캐시만 쓰므로, v2.0.0 양식 캐시는 자동으로 무시하고 새로 만든다.
- PoB 파싱 정보·시즌 요약이 제미나이로 전송된다. 결과의 수치·가격은 리그 초 시세 기준 추정이며,
  프로그램은 확인되지 않은 PoB 링크나 없는 아이템을 만들지 않도록 프롬프트에서 제한한다.

## 19. v2.0.0 검증

- `pytest`: 297개 통과.
- 한국어화: **현재 시즌 37종 25,418줄 100.00%** 유지. 과거 시즌 아카이브 30종은 97.74%
  (옛 PoE2 젬·고유 모드 중 공식 한국어 표기를 확인하지 못한 줄은 영문 원문 유지 — 지어내지 않음).
- 실제 제미나이 호출로 3.29 아카이브 빌드 가이드 생성·캐시·`.html`/`.md` 내보내기 확인.
- Playwright 스크린샷: 시즌 드롭다운(현재/과거 전환), 아카이브 카드, 과거 시즌 PoB 가이드,
  설정 모달(키 저장 상태), 실제 AI 가이드 뷰어, 캐시 없는 빌드의 생성 안내 화면.

## 20. v2.1.0 — 구간별 PoB 세트 지도 · 초보 눈높이 가이드 · Google Drive(Docs)

### 20.1 구간별 PoB — 「이 구간에서는 어느 세트를 여는가」

PoB 파일 하나에는 트리(`<Spec>`)·스킬(`<SkillSet>`)·장비(`<ItemSet>`) 세트가 여러 개 들어 있고,
제작자는 제목으로 구간을 나눈다(`Level 1-12`, `Early Maps`, `Midgame`, `Endgame` …).
`poe_checker/pob_stages.py` 가 그 제목을 **실제 값으로 읽어** 다섯 구간에 묶는다.

| 구간 | 기준 |
| --- | --- |
| 액트 1~3 | `Act 1~3`, `Level 1-12`, `Level 22-31` … |
| 액트 4~10 | `Act 4~10`, `Level 31-38`~`Level 58-65` … |
| 초반 맵핑 | `Early Maps`, `Day 1 Level 85` … |
| 자본 수급·중반 | `Midgame`, `중반`, `자본` … |
| 고점 전환 | 고점 PoB에서 제작자가 마지막으로 저장한 세트(활성 세트) |

- 가이드 뷰어 맨 위에 **「구간별 PoB — 어느 세트를 여는가」** 표가 뜬다. 구간 / 열어 볼 PoB /
  트리·스킬·장비 세트 이름(제작자 PoB 제목 그대로) / PoB 코드 복사 버튼 / pobb.in 링크.
- 세트가 하나뿐인 PoB는 **「최종 단일 세트」** 로 표시하고, 「다른 세트를 열지 말고 패시브 1·2·3순위와
  젬/장비 교체 표를 따르라」고 명시한다.
- 구간 전용 세트가 없으면 **어느 세트를 대신 쓰는지**를 표에 적는다(없는 세트를 지어내지 않는다).
- 같은 표가 그대로 제미나이 프롬프트에 들어가고, 프롬프트 규칙이 각 구간 첫 줄에
  `> 이 구간에서 열 PoB: …` 인용문을 넣도록 강제한다.

### 20.2 초보 눈높이 양식

- `0. 30초 전체 로드맵 요약` — 단계 / 빌드·전직 / 누적 예산 / 실전 화력(PoB) / 핵심 방어선 / 주요 목표 / 참고 PoB.
- 약어·은어는 **첫 등장 시 괄호로 뜻을 풀어 쓴다**(`CDR(재사용 대기시간 회복 — …)`). 프롬프트에 20개 용어 사전을 넣었다.
- 모든 단계에 **「⚠️ 초보 주의사항 (여기서 많이 막힙니다)」** 블록(최소 3항목)을 필수로 넣는다.
- 액트 1~3 / 4~10을 나눠 레벨 구간 표(레벨 | 주력기+보조젬 | 바꾸는 것 | 상점·무기)와 전직 순서를 적는다.
- PoB에서 세트를 여는 순서(Import → 트리 드롭다운 → Skills/Items 드롭다운)를 매 가이드에 한 번 더 적는다.

### 20.3 Google Drive — AI 가이드를 Google Docs 로

1. **⚙ 설정 → Google Drive** 에서 `client_secret.json` 을 불러온다(또는 Client ID/Secret 직접 입력).
   설정 화면에 Cloud Console → Drive API 사용 설정 → OAuth 동의 화면 → 데스크톱 앱 클라이언트 → JSON 다운로드
   5단계 안내가 접혀 있다.
2. **「Google 계정 연결」** → 기본 브라우저가 열리고, 승인하면 `127.0.0.1` 임의 포트로 돌아온다
   (loopback OAuth 2.0 + PKCE S256). 토큰은 `%APPDATA%\PoE-Patch-Starter-Checker\google_token.json`
   (리눅스 `~/.poe-patch-starter-checker/google_token.json`)에만 저장한다.
3. 가이드 뷰어의 **「구글 드라이브에 Docs로 추가」** → 폴더 이름(비우면 내 드라이브 최상위) → **업로드**.
   Drive API v3 multipart 업로드에 `mimeType: application/vnd.google-apps.document` 로 보내 **Google Docs 문서**가
   만들어지고, 완료되면 `webViewLink` 를 버튼으로 띄운다.
4. 연결 전에 누르면 설정의 연동 안내로 자연스럽게 이어진다. 「연결 해제」는 토큰을 폐기(`revoke`)하고 파일을 지운다.

- 권한은 **`drive.file`**(이 앱이 만든 파일만) + `userinfo.email` 만 요청한다. 받은 드라이브 전체를 읽지 않는다.
- OAuth 클라이언트·토큰·Gemini 키는 **소스·git·`.exe` 에 넣지 않는다.** 사용자 폴더에만 0600 으로 저장하고,
  화면·오류 문구에는 클라이언트 ID 끝자리만 보여 준다(`gdrive.mask_client`, `webapp._redact_secret`).
- 외부 라이브러리 없이 표준 라이브러리(`urllib`, `http.server`, `hashlib`)만 쓴다 — `.exe` 빌드에 의존성을 늘리지 않는다.

### 20.4 v2.1.0 검증

- `pytest`: **317개 통과** (기존 297개 + v2.1.0 20개). 구간 지도·프롬프트 양식·캐시 버전·OAuth(mock)·업로드(mock)·API.
- 한국어화: 현재 시즌 37종 **25,418줄 100.00%** 유지, 전체 99.52% (v2.0.0 과 동일).
- 프롬프트 길이: 내장 37종 전부 생성 가능(최대 19,866자), PoB 수치가 `inf` 인 빌드 2종도 가이드 생성 가능하도록 보정.
- Playwright 스크린샷: `downloads/poe-patch-starter-checker-v2.1.0-검증/`
  01 설정(Google Drive 연동) · 02 드라이브 저장 연결 안내 · 03/04 AI 가이드 구간별 PoB 표 ·
  05/06 가이드 본문(용어 표·레벨링 표·⚠️ 주의사항) · 07 Docs 업로드 결과.
  화면 검증은 대표 본문을 캐시에 넣어 진행했고, **업로드 결과 화면만 `gdrive.upload_html` 을 모의로 바꿔** UI 를 확인했다
  (실제 Google 호출·실제 문서 생성은 하지 않았다. 사용자 OAuth 클라이언트가 있어야 한다).

## 21. v2.2.0 — 초보 UX (함정 경고 배지 · 액트 체크리스트 · 핵심 5줄 요약)

### 21.1 바뀐 것

- **초보 함정 경고 배지** — `poe_checker/badges.py` 가 `starter_profiles.json` 의
  `ease`(편한 조작)·`tankiness`(탱킹)와 `ceiling.json` 의 전환 형태(`swap`/`respec`/`reroll`)·
  필수 고유템(`plan.core`)을 읽어 카드 겉면 배지를 만든다. 대시보드 추천 카드·시즌 아카이브 카드·
  가이드 목록에 붙고, 배지에 마우스를 얹으면 근거 설명이 나온다.
- **액트 실전 체크리스트** — 가이드 탭 본문에 액트 1~10 체크박스 24항목. 체크는
  `localStorage`(빌드별)에 저장되고 상단 진행률에 합산된다. 액트 5·10 클리어 직후
  저항 −30%/−60% 패널티 경고 항목, 주요 젬 상인(1막 네사·2막 이이나·3막 클라리사/시조사·
  6막/에필로그 릴리 로스) 구매 체크, 주력 링크의 젬 색깔에서 계산한 **장비 홈 색깔 미리보기**
  (예: 메인 5링크 R-W-W-W-W)를 함께 보여 준다.
- **「초보 추천」 필터** — 추천 프리셋에 `편한 조작 0.45 · 탱킹 0.35 · 저자본 0.20` 가중치 칩을 추가했다.
- **3단계 안내 배너** — 대시보드 상단에 `1. 게임·시즌 선택 → 2. 추천 스타터 클릭 →
  3. 가이드 탭에서 액트 따라하기` 배너. 닫으면 `localStorage` 에 기억되어 다시 뜨지 않는다.
- **핵심 5줄 요약** — `webapp._quick_summary()` 가 PoB XML(스킬 세트·장비 세트·키스톤·메모·경고)과
  고점 플랜만 읽어 가이드 상단에 5줄을 채운다. API 키·Google 연동이 없어도 나온다.
  근거가 없는 줄은 지어내지 않고 「–」로 남긴다.
- **용어 툴팁** — 유효 체력(EHP)·방어도·회피·에너지 보호막·주문 피해 억제·점유·막기·DPS·도트 DPS 에
  마우스 오버 한 줄 설명. 가이드 히어로의 용어 띠와 생존 검증·고점 비교 표의 수치 이름에 붙는다.
- **인쇄 / PDF 저장** — 가이드 히어로의 버튼으로 `window.print()`. `@media print` 스타일이
  상단바·사이드바·다크 배경을 걷어내고 라이트 가독성 인쇄물(소켓 색깔은 유지)로 바꾸며,
  인쇄 시 접힌 액트 체크리스트를 모두 펼친다. `pobb.in 열기`·`브라우저로 크게 보기` 버튼은
  기존 것이 있어 중복 추가하지 않았다.

### 21.2 v2.2.0 검증

- `pytest`: **328개 통과** (기존 317개 + v2.2.0 11개). 배지 판정(편함·튼튼·스왑·전직 변경·고유템)·
  추천 항목·빌드 목록 페이로드·핵심 5줄 요약(5줄 라벨·한국어 전수)·버전·API 응답.
- 한국어 전수: 새 UI 요소(안내 배너·배지·핵심 5줄 요약·용어 띠·액트 체크리스트·가이드 버튼)를
  Playwright 로 실제 렌더링해 스캔 — 허용 약어(PoB·EHP 등)와 홈 색깔 코드(R-G-B-W) 외 영어 0건.
  `downloads/poe-patch-starter-checker-v2.2.0-검증/v2.2.0-korean-verification.json`
- Playwright 스크린샷: `downloads/poe-patch-starter-checker-v2.2.0-검증/`
  01 대시보드(안내 배너·배지) · 02 초보 추천 필터 · 03 배지 마우스 오버 ·
  04 가이드(핵심 5줄 요약·용어 띠·인쇄 버튼) · 05/06 액트 체크리스트(체크·진행률 저장 확인) ·
  07 용어 툴팁 · 08 인쇄 미리보기(PDF 저장용 라이트 스타일).
  체크 저장·배너 닫기 후 재표출 방지는 localStorage 값으로 확인했다.
