"""v1.6.0 — 고점 PoB·전환 로드맵·비교·거래소 링크 검증.

내장 36개 빌드 전부에 대해
  · 고점 PoB 코드가 실제로 파싱되고(장비·젬·패시브) 활성 세트가 의도한 세트인지
  · 로드맵 3단계가 비어 있지 않고 자본·조건·함정이 붙어 있는지
  · 스타터↔고점 비교와 거래소 검색 URL 이 규칙대로 만들어지는지
를 확인한다. 네트워크는 쓰지 않는다(리그 이름은 monkeypatch 로 고정).
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.error
import re
import threading
import urllib.request
from pathlib import Path

import pytest

from conftest import make_pob_code
from poe_checker import (
    ceiling,
    ceiling_pob,
    ceiling_report,
    ceiling_roadmap,
    datafiles,
    library,
    trade,
    webapp,
)

DATA = datafiles.DATA_DIR
INDEX = json.loads((DATA / "ceiling.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def offline_trade(monkeypatch):
    """거래소 리그 조회는 네트워크를 타지 않는다(고정값 사용)."""
    monkeypatch.setattr(trade, "_fetch_list", lambda game: None)


def _lib():
    return library.BuildLibrary.load(DATA / "starters.json", seed=False)


# ---------------------------------------------------------------------------
# 고점 PoB 데이터
# ---------------------------------------------------------------------------

def test_every_bundled_build_has_a_ceiling_pob():
    ids = [row["id"] for row in json.loads((DATA / "starters.json").read_text(encoding="utf-8"))["builds"]]
    missing = [build_id for build_id in ids if ceiling_pob.info(build_id) is None]
    assert not missing, missing
    assert INDEX["count"] == len(ids) == 37


def test_ceiling_codes_parse_with_items_gems_and_tree():
    lib = _lib()
    for entry in lib.builds:
        info = ceiling_pob.info(entry.id)
        assert info is not None, entry.id
        code = info.code()
        assert len(code) > 200, entry.id
        made = ceiling_pob.guide_for(entry.id)
        assert made is not None, entry.id
        assert made.level and made.class_name, entry.id
        assert made.skill_sets and made.item_sets, entry.id
        assert any(set.active for set in made.item_sets), entry.id
        assert any(set.active for set in made.skill_sets), entry.id
        # 활성 세트에 장비가 실제로 들어 있다(빈 세트를 고점이라고 부르지 않는다)
        active = next(set for set in made.item_sets if set.active)
        assert active.items, entry.id


def test_ceiling_kind_and_stats_valid_flags():
    for build_id, row in INDEX["builds"].items():
        assert row["kind"] in ("internal", "cross", "same"), build_id
        assert row["label"] and row["note"], build_id
        if row["kind"] == "same":
            # 제작자 최종 구성 그대로 — 수치는 저장된 구성의 것이므로 유효하다
            assert row["stats_valid"] is True, build_id
        if row["kind"] == "cross":
            assert row["source"] != build_id, build_id


def test_internal_ceiling_activates_the_curated_set():
    """세트를 바꾼 고점 PoB 는 stats_valid=False 로 표시되고, 세트 제목이 남는다."""
    row = INDEX["builds"]["rf-chieftain-pohx"]
    assert row["kind"] == "internal"
    assert row["stats_valid"] is False
    assert "Cogwork" in row["set_title"]
    assert row["level"] == 100


def test_cross_ceiling_points_at_the_target_build():
    row = INDEX["builds"]["poison-concoction-pathfinder"]
    assert row["kind"] == "cross"
    assert row["source"] == "bladefall-impaling-pathfinder"
    assert row["stats_valid"] is True


# ---------------------------------------------------------------------------
# 로드맵
# ---------------------------------------------------------------------------

def test_roadmap_covers_every_build_with_three_stages():
    lib = _lib()
    for entry in lib.builds:
        roadmap = ceiling_roadmap.roadmap_for(entry.id)
        assert roadmap, entry.id
        stages = roadmap["stages"]
        assert [stage["no"] for stage in stages] == [1, 2, 3], entry.id
        assert all(stage["title"] and stage["goal"] and stage["expect"] for stage in stages), entry.id
        assert stages[0]["checks"], entry.id
        assert stages[1]["conditions"] and stages[1]["steps"], entry.id
        assert stages[1]["items"] and stages[2]["items"], entry.id
        assert roadmap["pitfalls"] and roadmap["farm"] and roadmap["avoid"], entry.id


def test_roadmap_costs_follow_the_plan_core_items():
    for build_id, plan in ceiling.PLANS.items():
        roadmap = ceiling_roadmap.roadmap_for(build_id)
        names = [item["name"] for item in roadmap["stages"][1]["items"]]
        assert names == list(plan.core), build_id


def test_roadmap_text_is_korean_and_mentions_divines():
    for build_id in ceiling_roadmap.ids():
        roadmap = ceiling_roadmap.roadmap_for(build_id)
        costs = [item["cost"] for stage in roadmap["stages"] for item in stage["items"] if item["cost"]]
        assert costs, build_id
        for cost in costs:
            assert "디바인" in cost or cost == "무자본", (build_id, cost)
        text = " ".join([roadmap["stages"][0]["title"], *roadmap["pitfalls"], *roadmap["avoid"]])
        # 제품명(PoB)·지도 등급(T16·T17) 같은 고유 표기는 영문 그대로 쓴다.
        stripped = re.sub(r"PoB|PoE|RF|CoC|ES|DPS|EHP|T1[0-9]", "", text)
        assert not re.search(r"[A-Za-z]", stripped), (build_id, text)


def test_roadmap_budget_follows_plan_budget():
    plan = ceiling.plan_for("rf-chieftain-pohx")
    roadmap = ceiling_roadmap.roadmap_for("rf-chieftain-pohx")
    assert len(plan.budget.split("→")) == len(roadmap["stages"])
    assert all("디바인" in stage["budget"] or stage["budget"] == "무자본" for stage in roadmap["stages"])


def test_roadmap_two_step_plan_extends_last_budget():
    roadmap = ceiling_roadmap.roadmap_for("poe2-lightning-spear-tactician")
    assert "이상" in roadmap["stages"][2]["budget"]


# ---------------------------------------------------------------------------
# 비교
# ---------------------------------------------------------------------------

def test_comparison_lists_item_and_gem_changes_for_internal_sets():
    result = ceiling_report.comparison("rf-chieftain-pohx")
    assert result["available"] is True
    assert result["items"], "장비 교체가 비어 있다"
    slots = {row["slot"] for row in result["items"]}
    assert "무기" in slots
    assert any("성운" in (row["to"] or "") for row in result["items"])
    assert result["identical"] is False
    # PoB 로 다시 계산한 수치가 있으면 숫자로 비교한다
    assert result["stats_source"] == "pob"
    dps = next(row for row in result["stats"] if row["label"] == "DPS")
    assert dps["ceiling"] > dps["starter"]
    assert result["resists"]["ceiling"] == "90/90/90"


def test_comparison_reports_numbers_for_cross_build():
    result = ceiling_report.comparison("poison-concoction-pathfinder")
    assert result["stats"], "수치 비교가 비어 있다"
    labels = {row["label"] for row in result["stats"]}
    assert "DPS" in labels
    dps = next(row for row in result["stats"] if row["label"] == "DPS")
    assert dps["ceiling"] > dps["starter"]


def test_internal_ceiling_with_only_tree_change_is_not_called_identical():
    result = ceiling_report.comparison("boneshatter-juggernaut")
    assert result["identical"] is False
    assert result["tree_note"]
    assert not result["items"]          # 장비는 그대로, 트리만 다르다


def test_comparison_marks_same_pob_as_identical():
    result = ceiling_report.comparison("poe2-chaos-flicker-chayula")
    assert result["identical"] is True


# ---------------------------------------------------------------------------
# 거래소 링크
# ---------------------------------------------------------------------------

def test_trade_url_uses_korean_trade_site_and_league():
    league = trade.League(datafiles.GAME_POE1, "Covens", "마녀단")
    url = trade.search_url(league, "성운", unique=True)
    assert url.startswith("https://poe.kakaogames.com/trade/search/Covens?q=")
    decoded = urllib.parse.unquote(url.split("?q=", 1)[1])
    payload = json.loads(decoded)
    assert payload["query"]["name"] == "성운"
    assert payload["query"]["status"]["option"] == "online"


def test_trade_url_for_poe2_uses_trade2_path():
    league = trade.League(datafiles.GAME_POE2, "Runes of Aldur", "알두르의 룬")
    url = trade.search_url(league, "태동하는 희망", unique=True)
    assert url.startswith("https://poe.kakaogames.com/trade2/search/poe2/Runes%20of%20Aldur?q=")


def test_trade_league_falls_back_offline(monkeypatch):
    monkeypatch.setattr(trade, "_read_cache", lambda: {})
    assert trade.league(datafiles.GAME_POE1).league_id == "Covens"
    assert trade.league(datafiles.GAME_POE2).league_id == "Runes of Aldur"


def test_trade_league_prefers_season_league_but_follows_rotation():
    rows = [("New League", "새 리그"), ("Runes of Aldur", "알두르의 룬")]
    assert trade._pick(datafiles.GAME_POE2, rows)[0] == "Runes of Aldur"
    # 시즌 리그가 목록에서 사라지면(새 리그 시작) 첫 리그를 쓴다
    rows2 = [("Next League", "다음 리그"), ("Standard", "스탠다드")]
    assert trade._pick(datafiles.GAME_POE2, rows2)[0] == "Next League"


def test_payload_carries_trade_badges_with_costs():
    payload = ceiling_report.payload("rf-chieftain-pohx")
    items = payload["trade"]["items"]
    assert items and all(row["url"].startswith("https://poe.kakaogames.com/") for row in items)
    assert items[0]["name"] == "성운"
    assert items[0]["cost"].endswith("디바인")


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

def _server():
    lib = library.BuildLibrary.load(DATA / "starters.json", seed=False)
    server = webapp.make_server(webapp.AppState(lib), port=0)
    thread = threading.Thread(target=server.httpd.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _get(server, path: str):
    req = urllib.request.Request(server.url.rstrip("/") + path, headers={"X-App-Token": server.token})
    with urllib.request.urlopen(req, timeout=120) as response:
        return json.loads(response.read())


def test_api_ceiling_payload():
    server, thread = _server()
    try:
        data = _get(server, "/api/ceiling?build_id=rf-chieftain-pohx")["ceiling"]
        assert data["ceiling"]["available"] is True
        assert data["roadmap"]["stages"][1]["items"]
        assert data["compare"]["available"] is True
        assert data["trade"]["league"]
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_api_builds_carry_ceiling_summary():
    server, thread = _server()
    try:
        rows = {row["id"]: row for row in _get(server, "/api/builds?game=poe1")["builds"]}
        assert rows["rf-chieftain-pohx"]["ceiling"]["available"] is True
        assert rows["rf-chieftain-pohx"]["ceiling"]["stats_valid"] is False
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_api_high_variant_guide_and_code():
    server, thread = _server()
    try:
        guide = _get(server, "/api/guide?build_id=rf-chieftain-pohx&variant=high")["guide"]
        assert guide["variant"] == "high"
        assert guide["level"] == 100
        assert guide["ceiling"]["label"]
        # PoB 로 다시 계산한 값이 있으면 그 수치를, 없으면 0 과 안내 문구를 준다
        assert guide["stats"]["dps"] > 0
        assert "PoB" in guide["stats_note"]
        active = [set for set in guide["item_sets"] if set.get("active")]
        assert active and "Cogwork" in (active[0]["title"] or "")
        code = _get(server, "/api/guide/code?build_id=rf-chieftain-pohx&variant=high")["code"]
        assert len(code) > 2000
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_api_ceiling_unknown_build_is_404():
    server, thread = _server()
    try:
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            _get(server, "/api/ceiling?build_id=nope")
        assert excinfo.value.code == 404
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_custom_build_without_ceiling_returns_404_shape(tmp_path):
    # 사용자 라이브러리에만 추가한다(동봉 starters.json 은 건드리지 않는다).
    lib = library.BuildLibrary.load(tmp_path / "library.json", seed=False)
    entry = lib.add(make_pob_code(main="Righteous Fire", ascendancy="Chieftain"), name="내 빌드")
    assert ceiling_pob.info(entry.id) is None
    assert ceiling_pob.guide_for(entry.id) is None
