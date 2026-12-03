"""v2.2.0 — 초보 함정 경고 배지 · 액트 체크리스트 데이터 · 핵심 5줄 요약 · 초보 추천 필터."""
from __future__ import annotations

import re

from poe_checker import badges, datafiles, guide as guide_mod, library, recommend, webapp

STARTERS = datafiles.DATA_DIR / "starters.json"
MULTI = "dominating-blow-guardian"      # 액트별 세트가 모두 있는 PoB
RF = "rf-chieftain-current"             # 편함·튼튼 + 필수 고유템 (전직 유지형)

ALLOWED_ABBREVIATIONS = {"PoB", "EHP", "DPS", "PDF", "AI", "TOP", "R", "G", "B", "W", "Notes"}


def _lib() -> library.BuildLibrary:
    return library.BuildLibrary.load(STARTERS, seed=False)


def _state() -> webapp.AppState:
    return webapp.AppState(_lib())


def _english_slips(text: str) -> list[str]:
    """한국어 전수 원칙 — 허용 약어를 제외한 영어 단어가 남으면 실패로 본다."""
    words = re.findall(r"[A-Za-z]{2,}", text)
    return [w for w in words if w not in ALLOWED_ABBREVIATIONS]


# ---------------------------------------------------------------------------
# 초보 함정 경고 배지
# ---------------------------------------------------------------------------

def test_easy_tanky_build_gets_easy_tank_and_core_badges():
    rows = badges.badges_for_build(RF)
    keys = [row["key"] for row in rows]
    assert "easy" in keys          # 편한 조작 4
    assert "tank" in keys          # 탱킹 5
    assert "core" in keys          # 필수 고유템(성운·전멸의 접근 등)
    assert "hard" not in keys
    assert "swap" not in keys      # 전직 유지형
    for row in rows:
        assert row["label"] and row["tip"]  # 배지에는 설명(툴팁)이 반드시 붙는다


def test_swap_and_respec_plans_get_transition_badges():
    swap = badges.badges_for(ease=3, tankiness=3, plan={"mode": "swap", "core": []})
    assert [row["key"] for row in swap] == ["swap"]
    respec = badges.badges_for(ease=3, tankiness=3, plan={"mode": "reroll", "core": ["성운 (무기)"]})
    keys = [row["key"] for row in respec]
    assert "change" in keys and "core" in keys
    keep = badges.badges_for(ease=3, tankiness=3, plan={"mode": "keep", "core": []})
    assert [row["key"] for row in keep] == []


def test_hard_control_build_gets_hard_badge():
    rows = badges.badges_for(ease=2, tankiness=3, plan={})
    assert [row["key"] for row in rows] == ["hard"]


def test_recommendation_entries_carry_badges():
    fit = recommend.ContentFit(ease=4, tankiness=5, plan={"mode": "swap", "core": ["성운 (무기)"]})
    entry = recommend.Recommendation(
        build_id="x", build_name="빌드", game="poe1", kind_label="", origin="",
        verdict="green", verdict_label="무사통과", headline="", fit=fit,
        patch_delta=0.0,
    )
    data = entry.to_dict()
    keys = [row["key"] for row in data["badges"]]
    assert "easy" in keys and "tank" in keys and "swap" in keys and "core" in keys


def test_builds_rows_carry_badges():
    payload = _state().builds("poe1")
    by_id = {row["id"]: row for row in payload["builds"]}
    assert RF in by_id
    keys = [row["key"] for row in by_id[RF]["badges"]]
    assert "easy" in keys and "tank" in keys and "core" in keys
    # 배지 문장은 한국어 — 영어 단어가 남지 않는다
    for row in by_id.values():
        for badge in row.get("badges", []):
            assert not _english_slips(badge["label"])


# ---------------------------------------------------------------------------
# 핵심 5줄 요약 (PoB XML 만으로 만든다 — API 키·Google 연동 불필요)
# ---------------------------------------------------------------------------

def _quick(build_id: str):
    made = guide_mod.build_guide(_lib().get(build_id))
    payload = webapp.guide_payload(made)
    return payload["quick_summary"]


def test_quick_summary_has_five_labeled_lines():
    qs = _quick(MULTI)
    labels = [row["label"] for row in qs]
    assert labels == ["주력 스킬·링크", "핵심 방어 기제", "필수 고유템·스탯", "전환 시점", "한 줄 주의사항"]
    # 근거가 없는 줄은 「–」로 남는다(지어내지 않음)
    assert all(row["text"].strip() for row in qs)


def test_quick_summary_reads_main_skill_and_transition_from_pob():
    qs = _quick(MULTI)
    assert qs[0]["text"] != "–"            # 주력 스킬·링크
    assert "링크" in qs[0]["text"]
    assert qs[3]["text"] != "–"            # 전환 시점은 고점 플랜에서


def test_quick_summary_stays_korean():
    for build_id in (MULTI, RF):
        for row in _quick(build_id):
            slips = _english_slips(row["label"] + " " + row["text"])
            assert slips == [], f"{build_id} {row['label']}: {slips}"


def test_api_guide_response_includes_quick_summary():
    import json
    import threading
    import urllib.request

    from poe_checker import webapp as webapp_mod

    server = webapp_mod.make_server(_state(), port=0)
    thread = threading.Thread(target=server.httpd.serve_forever, daemon=True)
    thread.start()
    try:
        req = urllib.request.Request(
            server.url.rstrip("/") + f"/api/guide?build_id={MULTI}",
            headers={"X-App-Token": server.token},
        )
        with urllib.request.urlopen(req, timeout=60) as response:
            data = json.loads(response.read())
        assert len(data["guide"]["quick_summary"]) == 5
        assert data["guide"]["quick_summary"][0]["label"] == "주력 스킬·링크"
    finally:
        server.shutdown()
        thread.join(timeout=5)


# ---------------------------------------------------------------------------
# 버전 · 초보 추천 데이터 근거
# ---------------------------------------------------------------------------

def test_version_is_at_least_220():
    import poe_checker

    assert tuple(int(x) for x in poe_checker.__version__.split(".")) >= (2, 2, 0)
    assert poe_checker.APP_NAME == "PoE-Patch-Starter-Checker"


def test_beginner_badge_source_data_exists():
    """배지의 근거 데이터(프로필 점수·고점 플랜)가 실제로 있는지."""
    import json

    from poe_checker import ceiling as ceiling_mod

    profiles = json.loads((datafiles.DATA_DIR / "starter_profiles.json").read_text(encoding="utf-8"))
    assert RF in profiles["builds"]
    row = profiles["builds"][RF]
    assert 1 <= row["ease"] <= 5 and 1 <= row["tankiness"] <= 5
    plan = ceiling_mod.plan_for(RF)
    assert plan is not None
    assert plan.mode in ("keep", "swap", "respec", "reroll", "estimate")
