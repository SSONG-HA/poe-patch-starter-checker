"""v1.6.1 — 스타터 PoB ≠ 고점 PoB · 카드 겉면 요약 · 빌드업 단계(액트 → 맵핑).

사용자가 짚은 두 가지를 데이터로 고정한다.
  1. 어쌔신 CoC 금단의 의식은 **고점 목표**이고, 그 앞에 실제 Shadow 리그 스타터가 있다.
  2. 카드를 접은 상태에서도 코어템 거래소 배지·예상 자본·체크리스트 진행률이 보인다.
  3. 가이드 탭은 액트 1~3 / 액트 4~10 / 초반 맵핑 단계를 PoB 세트에서 그대로 끌어와 보여 준다.
"""
from __future__ import annotations

import json
import threading
import urllib.request

import pytest

from poe_checker import (
    ceiling,
    ceiling_pob,
    ceiling_report,
    datafiles,
    guide,
    library,
    recommend,
    trade,
    webapp,
)

DATA = datafiles.DATA_DIR
NEW_STARTER = "static-strike-assassin-sogl"
COC = "coc-forbidden-rite-assassin"


@pytest.fixture(autouse=True)
def offline_trade(monkeypatch):
    monkeypatch.setattr(trade, "_fetch_list", lambda game: None)
    ceiling_report.surface.cache_clear()


def _lib():
    return library.BuildLibrary.load(DATA / "starters.json", seed=False)


# ---------------------------------------------------------------------------
# 스타터 ↔ 고점
# ---------------------------------------------------------------------------

def test_coc_assassin_is_a_ceiling_target_not_a_starter():
    lib = _lib()
    coc = lib.get(COC)
    assert coc is not None and coc.kind == "ceiling"
    assert coc.kind_label == "고점 목표(전환 전용)"


def test_shadow_starter_has_its_own_pob_and_the_coc_ceiling():
    lib = _lib()
    starter = lib.get(NEW_STARTER)
    assert starter is not None and starter.kind == "starter"
    assert starter.source.startswith("https://pobb.in/")
    info = ceiling_pob.info(NEW_STARTER)
    assert info is not None and info.kind == "cross" and info.source == COC
    # 스타터 PoB 와 고점 PoB 는 서로 다른 파일이어야 한다
    starter_code = starter.payload().strip()
    ceiling_code = info.code()
    assert starter_code != ceiling_code
    assert len(starter_code) > 5000 and len(ceiling_code) > 5000
    made = guide.build_guide(starter)
    assert made.level and made.ascendancy == "Assassin"


def test_coc_comparison_lists_real_differences():
    """같은 파일을 양쪽에 넣지 않았으므로 비교에 실제 교체가 잡힌다."""
    result = ceiling_report.comparison(NEW_STARTER)
    assert result["available"] is True
    assert result["identical"] is False
    assert result["gems_in"] or result["gems_out"] or result["items"]


def test_plan_targets_the_coc_build_without_respec():
    plan = ceiling.plan_for(NEW_STARTER)
    assert plan is not None
    assert plan.mode == "swap"
    assert "CoC" in plan.target and "어쌔신" in plan.target
    assert plan.core and plan.budget and plan.diff


# ---------------------------------------------------------------------------
# 카드 겉면 요약
# ---------------------------------------------------------------------------

def test_surface_carries_trade_badges_budget_and_checklist():
    row = ceiling_report.surface(NEW_STARTER)
    assert row["core"], "코어템 배지가 비어 있다"
    for item in row["core"]:
        assert item["url"].startswith("https://poe.kakaogames.com/")
        assert item["name"] and "(" not in item["name"]      # 부위 표기를 뺀 이름으로 검색
        assert item["cost"].endswith("디바인")
    assert "디바인" in row["budget"] and "d" not in row["budget"].replace("디바인", "")
    assert row["checks_total"] >= 6
    assert row["target"] and row["mode_label"]


def test_surface_is_cached_and_offline_safe(monkeypatch):
    monkeypatch.setattr(trade, "_read_cache", lambda: {})
    first = ceiling_report.surface("rf-chieftain-pohx")
    second = ceiling_report.surface("rf-chieftain-pohx")
    assert first == second
    assert first["core"] and first["league"] == "마녀단"
    assert ceiling_report.surface.cache_info().hits >= 1


def test_recommend_board_skips_ceiling_only_builds():
    from poe_checker import analysis, patchnotes

    lib = _lib()
    notes = patchnotes.parse_patch_notes(
        "Skills\nRighteous Fire\n- Now deals 10% more Damage (previously 5%).\n", title="v1.6.1 테스트"
    )
    result = analysis.analyze(lib, notes, top=5, min_buff=1.0)
    board = result.recommendations
    assert board.find(COC) is None
    assert board.find(NEW_STARTER) is not None
    surface = board.find(NEW_STARTER).to_dict()["surface"]
    assert surface["core"] and surface["checks_total"]


def test_surface_follows_plan_costs():
    plan = ceiling.plan_for("poison-holy-relic-necro")
    row = ceiling_report.surface("poison-holy-relic-necro")
    assert [item["detail"] for item in row["core"]] == list(plan.core)
    assert all(item["cost"] for item in row["core"])


# ---------------------------------------------------------------------------
# 빌드업 단계 (액트 1~3 → 액트 4~10 → 초반 맵핑)
# ---------------------------------------------------------------------------

def _payload(build_id: str) -> dict:
    lib = _lib()
    return webapp.guide_payload(guide.build_guide(lib.get(build_id)))


def test_shadow_starter_exposes_act_by_act_stages():
    data = _payload(NEW_STARTER)
    keys = [row["key"] for row in data["build_stages"]]
    assert "act1" in keys and "act2" in keys
    assert "mapping" in keys
    coverage = data["stage_coverage"]
    assert coverage["split"] is True and coverage["has_early_maps"] is True
    act1 = next(row for row in data["build_stages"] if row["key"] == "act1")
    titles = [row["title"] for row in act1["trees"]]
    assert "Act1" in titles and "Act3" in titles
    mapping = next(row for row in data["build_stages"] if row["key"] == "mapping")
    assert any("Day 1" in row["title"] for row in mapping["items"])


def test_single_set_pob_reports_no_act_split():
    data = _payload("poison-holy-relic-necro")
    assert data["stage_coverage"]["split"] is False
    assert [row["key"] for row in data["build_stages"]] == ["basic"]


def test_stage_for_act_ranges():
    assert webapp.stage_for("Act 1") == "act1"
    assert webapp.stage_for("Acts 4-5") == "act2"
    assert webapp.stage_for("Act 10 Kitava") == "act2"
    assert webapp.stage_for("A6") == "act2"
    assert webapp.stage_for("Campaign") == "campaign"
    assert webapp.stage_for("Level 31-38") == "act2"
    assert webapp.stage_for("lvl 12") == "act1"
    assert webapp.stage_for("Day 1 Level 85") == "mapping"
    assert webapp.stage_for("Endgame Level 100") == "endgame"


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

def test_api_builds_and_guide_carry_v161_fields():
    lib = _lib()
    server = webapp.make_server(webapp.AppState(lib), port=0)
    thread = threading.Thread(target=server.httpd.serve_forever, daemon=True)
    thread.start()

    def get(path: str) -> dict:
        req = urllib.request.Request(server.url.rstrip("/") + path, headers={"X-App-Token": server.token})
        with urllib.request.urlopen(req, timeout=120) as response:
            return json.loads(response.read())

    try:
        rows = {row["id"]: row for row in get("/api/builds?game=poe1")["builds"]}
        surface = rows[NEW_STARTER]["surface"]
        assert surface["core"] and surface["checks_total"]
        assert rows[COC]["kind"].startswith("고점 목표")
        data = get(f"/api/guide?build_id={NEW_STARTER}")["guide"]
        assert data["build_stages"] and data["stage_coverage"]["split"] is True
    finally:
        server.shutdown()
        thread.join(timeout=5)
