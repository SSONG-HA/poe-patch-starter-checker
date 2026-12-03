# 검증 기록 — v3.0.0 (2026-12-03)

> **최신 기록(v3.0.0)**: `v3.0.0-korean-verification.json` — 실제 3.30.0 패치노트로
> Step 1/2/3 화면을 띄워 확인했다. 보이는 UI 텍스트 기준 영어 0건
> (Step 3 는 제품명 `Google Docs`·`pobb.in`·`poe.ninja`·제작자 이름만), 브라우저 콘솔 오류 0건.
> 합성 패치노트(tests/fixtures)를 「붙여넣기」로 넣어 정의의 화염 **간접 혼합 판정**(성운 너프 + 코어 버프)까지 확인.
> 캡처 11장은 `downloads/poe-patch-starter-checker-v3.0.0-검증/`. 전체 pytest 354개 통과.

# 검증 기록 — v1.1.0 (2026-11-27)

> **최신 기록(v2.0.0, 2026-12-01)**: `v2.0.0-korean-verification.txt`·`.json` —
> 현재 시즌 37종 25,418줄 **100.00%** 유지, 과거 시즌 아카이브 30종 97.86%(옛 PoE2 젬·고유 모드 원문 유지).
> 시즌 아카이브(5+5시즌)·제미나이 AI 가이드(실제 호출·캐시·내보내기) 화면 캡처는
> `downloads/poe-patch-starter-checker-v2.0.0-검증/` 8장. 전체 pytest 297개 통과.
> 이전 기록: `v1.6.1-korean-verification.txt`, `v1.6.0-ceiling-verification.txt`.

모든 결과는 실제 실행 출력이다. 요약본은 `v1.1.0-live-verification.txt` / `.json` 에 있다.

## 1. 공식 패치노트 자동 수집 (실제 네트워크)

```bash
python3 main.py --list-patch-notes --limit 12
```

* 출처 3곳 모두 성공, 실패 없음.
  * PoE1 패치노트 포럼 `view-forum/patch-notes` → 30건
  * PoE1 뉴스 RSS `news/rss` → 29건
  * PoE2 얼리 액세스 패치노트 포럼 `view-forum/2212` → 30건
* 중복 스레드 제거 후 **PoE1 59건 · PoE2 30건**.
* 최신 5건: `3.30.0d Hotfix 3`(2026-11-23) · `3.30.0d Hotfix 2` · `3.30.0d Hotfix` ·
  `3.30.0d Patch Notes`(2026-11-20) · `3.30.0c Patch Notes`(2026-11-19), 그 사이에
  `[PoE2] 0.5.5h Patch Notes`(2026-11-18)가 날짜순으로 섞여 나온다.
* 포럼 표기(UTC-8)를 KST 로 옮겨 날짜를 계산한다(`Nov 22, 2026, 3:44:19 PM` → `2026-11-23`).

## 2. 게임별 검사 (최신 패치노트)

```bash
python3 main.py --patch-latest --game poe1 --out verification/poe1-latest-report.txt
python3 main.py --patch-latest --game poe2 --out verification/poe2-latest-report.txt
```

| 게임 | 패치노트 | 항목 | 검사 빌드 | 판정 |
| --- | --- | --- | --- | --- |
| PoE1 | 3.30.0d Hotfix 3 | 0 (핫픽스 문장) | 24 | 🔴0 🟡0 🟢24 |
| PoE2 | 0.5.5h Patch Notes | 1 | 12 | 🔴0 🟡0 🟢12 |

* PoE1 검사에는 PoE1 스타터 24개만, PoE2 검사에는 PoE2 스타터 12개만 들어간다(게임 탭 분리 확인).
* 항목 0건 문서는 ⚠ 경고를 함께 표시한다.

## 3. 젬 변경 스레드 매칭 (view-thread/4013898)

```bash
python3 main.py --patch-url "https://www.pathofexile.com/forum/view-thread/4013898" --game poe1 \
  --out verification/live-gem-thread-report.txt --json verification/live-gem-thread.json
```

* 항목 8개 (Flame Link, Summon Flame/Stone/Lightning Golem, Dark Bargain, Pact of Beidat,
  Winter Orb, Transfusion Support)
* 판정: 🔴 0 · 🟡 9 · 🟢 15 · 상향 TOP 1 **Flame Link +29.6%**
* 🟡 예: 냉기 도트 엘리(Summon Flame Golem 너프 외 2건), 루미너리 2종(Flame Link 혼합),
  연쇄 번개 렐리퀘리안(Summon Lightning Golem), 중독 신성한 유물(Summon Stone Golem).

## 4. 동봉 스타터 36종

* PoE1 24종(내 빌드 2 · 리그 스타터 19 · 시드 3), PoE2 12종 — 전부 파싱 성공(`rows()` 오류 0).
* 구성 요소 이름 929개 중 917개(98.7%)가 게임 데이터의 젬 목록과 일치. 나머지 12개는 전직·패시브·
  아이템이 부여하는 스킬(`Summon Elemental Relic`, `Doom Blast`, `Approaching Flames` 등)이다.
* 한국어 이름표: PoE1 젬 852 · 유니크 1,242, PoE2 젬 786 · 유니크 432, 키스톤·전직 포함.

## 5. 테스트

```bash
python3 -m pytest -q   # 82 passed
```

* 목록 파싱 픽스처: `tests/fixtures/news_rss_poe1.xml`, `forum_patch_notes_poe1.html`,
  `forum_patch_notes_poe2.html`
* PoE2 본문 픽스처: `tests/fixtures/patch_notes_poe2_055h.txt`
* 게임 분리 테스트: `tests/test_games.py` (PoE2 XML 감지, 라이브러리 game 필터, 게임별 분석)
* `sys.stdout=None` 스모크: `tests/test_cli.py` 의 `test_cli_survives_missing_stdout`

## 6. 한국어화 실측 (v1.5.0 → v1.5.1)

```bash
python tools/verify_kr.py        # 결과: verification/v1.5.1-korean-verification.txt · .json
```

| 버전 | 표시 문자열 | 한국어 표기 | 영문 잔여 |
| --- | --- | --- | --- |
| v1.5.0 | 11,448줄 | 11,299줄 (98.70%) | 149줄 / 76가지 |
| v1.5.1 | 11,448줄 | 11,448줄 (**100.00%**) | **0줄** |

* v1.5.1 은 76가지를 `poe_checker/data/kr_verified_poe1.json`·`kr_verified_poe2.json` 에 넣었다.
  각 항목의 `sources` 에 근거 페이지(poedb.tw/kr · poe2db.tw/kr)와 원문 문장을 적었다.
* `shape()` 는 부호가 붙은 범위(`+(-15-15)%`)와 로캘 쉼표 소수(`0,96`)도 한 숫자 토큰으로 본다.
  표기 템플릿의 `+%1` 자리에 `+40` 이 들어와도 `++40` 이 되지 않는다.
* 사전에 없던 이름은 해당 게임 페이지에서 확인해 넣었다 — `Maelstrøm Staff`=`마엘스트롬 지팡이`,
  `Verisium Cuffs`=`베리시움 수갑`, `Oisin's Oath`=`오이신의 서약`, 망령 `Powered Zealot`=`강화된 맹신자`,
  Viscera `Greater/Lesser` = `상급/하급`(`poedb Lesser/Greater Eldritch Ember` 표기와 동일).
* 빌드 작성자 메모(게임 문자열 아님)는 뜻을 살려 옮겼다 — `SEE NOTES FOR HOW TO CRAFT`=`제작법은 메모 참조`,
  `Optional HH or Mageblood`=`선택: 헤드헌터 또는 마법사의 피`.
* 육안 검증: 6개 빌드의 가이드 HTML을 Chromium(Playwright)으로 다시 열어 장비 표를 촬영했고,
  v1.5.0 스크린샷에서 영문으로 남아 있던 `Hinders nearby Enemies …`, `Minions deal … against Abyssal
  Monsters` 줄이 한국어로 바뀐 것을 확인했다(촬영본은 `downloads/poe-patch-starter-checker-v1.5.1-검증/`).
