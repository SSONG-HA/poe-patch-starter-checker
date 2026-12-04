"""v3.1.0 — 양방향 추천 · 변성 젬 분리 · 5단계 PoB 연결성 · 예상 비용 구조."""
from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from conftest import make_pob_xml
from poe_checker import (datafiles, leveling, library, patchnotes, pob, pricing,
                         skilldb, stagepob, treegraph, wizard)

RF = "Righteous Fire"


@pytest.fixture(scope="module")
def scan():
    text = (datafiles.DATA_DIR.parent.parent / "tests" / "fixtures" /
            "patch_notes_synthetic_full.txt").read_text(encoding="utf-8")
    notes = patchnotes.parse_patch_notes(text, title="Content Update 3.30.0", game="poe1")
    return wizard.scan_patch(notes)


# ---------------------------------------------------------------------------
# 1단계 — 전직 ↔ 스킬 양방향
# ---------------------------------------------------------------------------

def test_step1_has_all_ascendancies_with_start_class(scan):
    payload = wizard.step1_payload(scan, "poe1")
    rows = payload["ascendancies"]
    assert len(rows) == 21
    chieftain = next(row for row in rows if row["name"] == "Chieftain")
    assert chieftain["class"] == "Marauder"
    assert chieftain["label"] == "야만전사 → 치프틴"
    assert chieftain["skills"], "전직을 고르면 추천 스킬이 있어야 한다"


def test_step1_skill_lists_ascendancies_with_class(scan):
    payload = wizard.step1_payload(scan, "poe1")
    rf = next(row for row in payload["skills"] if row["name"] == RF)
    assert rf["ascendancies"], "스킬을 고르면 추천 전직이 있어야 한다"
    first = rf["ascendancies"][0]
    assert first["class"] in {"Marauder", "Witch", ""}
    assert first["class_line"].startswith(("야만전사", "마녀", "레인저", "그림자", "템플러", "결투사", "사이온"))


def test_bidirectional_consistency(scan):
    """전직 패널의 추천 스킬 ↔ 스킬 패널의 추천 전직이 서로 맞물린다."""
    payload = wizard.step1_payload(scan, "poe1")
    by_skill = {row["name"]: row for row in payload["skills"]}
    for asc in payload["ascendancies"]:
        for row in asc["skills"]:
            skill = by_skill[row["name"]]
            names = [a["name"] for a in skill["ascendancies"]]
            assert asc["name"] in names, f"{row['name']} 이 {asc['name']} 을(를) 추천하지 않는다"


def test_beginner_flag_is_one_button_cheap(scan):
    payload = wizard.step1_payload(scan, "poe1")
    rows = [row for row in payload["skills"] if row["beginner"]]
    assert rows, "입문 추천 스킬이 하나도 없다"
    for row in rows:
        assert row["control"] == "원버튼"
        assert row["difficulty"] == "쉬움"
        assert row["cost"] in ("저자본", "중자본")


# ---------------------------------------------------------------------------
# 변성 젬 · 고레벨 보조 분리
# ---------------------------------------------------------------------------

def test_variant_gem_detection():
    assert leveling.is_variant("Boneshatter of Complex Trauma")
    assert leveling.base_of("Boneshatter of Complex Trauma") == "Boneshatter"
    assert not leveling.is_variant("Vaal Fireball")
    assert not leveling.is_variant("Righteous Fire")


def test_acts13_and_410_have_no_variant_or_late_gems():
    for name in (RF, "Boneshatter of Complex Trauma", "Summon Holy Relic of Conviction",
                 "Scorching Ray of Immolation"):
        skill = skilldb.get_skill("poe1", name)
        for stage in ("acts13", "acts410"):
            links = leveling.links_for(skill, stage)
            for gem in links["gems"]:
                assert not leveling.is_variant(gem["name"]), (name, stage, gem["name"])
                assert not leveling.is_late_support(gem["name"]), (name, stage, gem["name"])
            assert links["gems"], f"{name} {stage} 링크가 비었다"


def test_variant_main_gem_swaps_to_base_in_early_acts():
    """변성 젬 → 기본 젬 치환은 그대로 (v3.1.2 부터는 빌드업이 먼저다 — test_v312 참고)."""
    chip = leveling.main_chip("Boneshatter of Complex Trauma", "acts13")
    assert chip.name == "Boneshatter"
    assert chip.original == "Boneshatter of Complex Trauma"
    # 28레벨 젬은 액트 1~3 주력으로 놓지 않는다 — 빌드업 스킬이 앞에 온다.
    skill = skilldb.get_skill("poe1", "Boneshatter of Complex Trauma")
    links = leveling.links_for(skill, "acts13", class_name="Marauder")
    assert links["gems"][0]["name"] == "Ground Slam"
    assert links["buildup"]["target"] == "Boneshatter of Complex Trauma"


def test_late_variant_is_flagged_in_endgame():
    skill = skilldb.get_skill("poe1", "Boneshatter of Complex Trauma")
    links = leveling.links_for(skill, "endgame")
    main = links["gems"][0]
    assert main["name"] == "Boneshatter of Complex Trauma"
    assert "변성" in main["badge"]


def test_socket_colors_present():
    colors = leveling.colors_of("Righteous Fire")
    assert colors == ["int"]           # 지능 = 파랑
    assert leveling.colors_of("Lifetap") == ["str"]
    assert leveling.colors_of("Swift Affliction") == ["dex"]


# ---------------------------------------------------------------------------
# 5단계 PoB — 실제 XML · 연결성
# ---------------------------------------------------------------------------

def _codes(guide: dict) -> dict[str, str]:
    return {stage["key"]: stage["pob"]["code"] for stage in guide["stages"]}


def test_tree_graph_available_and_classes_linked():
    graph = treegraph.graph()
    assert graph is not None, "data/tree_3_30.json 이 없다"
    starts = graph.starts
    assert set(starts) >= {"Scion", "Marauder", "Ranger", "Witch", "Duelist", "Templar", "Shadow"}
    assert graph.start_node("Marauder")


def test_progressive_nodes_are_connected_and_within_budget():
    graph = treegraph.graph()
    start = graph.start_node("Marauder")
    entry = library.BuildLibrary.load().get("rf-chieftain-current")
    nodes = _spec_nodes(entry)
    for budget in (35, 80, 100):
        picked = treegraph.progressive_nodes(nodes, start, budget)
        assert len(picked) - 1 <= budget
        assert treegraph.is_connected(picked, start)


def _spec_nodes(entry) -> list[str]:
    xml = pob.resolve_source(entry.payload())
    root = ET.fromstring(xml)
    spec = root.find("Tree").findall("Spec")[0]
    return [n for n in spec.get("nodes").split(",") if n]


def test_single_spec_build_generates_five_stage_codes(scan):
    lib = library.BuildLibrary.load()
    guide = wizard.build_guide(scan, "poe1", RF, "Chieftain", library=lib)
    codes = _codes(guide)
    assert set(codes) == {"acts13", "acts410", "early", "mid", "endgame"}
    graph = treegraph.graph()
    start = graph.start_node("Marauder")
    for key, code in codes.items():
        assert code, key
        root = ET.fromstring(pob.decode_pob_code(code))
        specs = root.find("Tree").findall("Spec")
        assert len(specs) == 1, key
        assert root.find("Tree").get("activeSpec") == "1"
        nodes = [n for n in specs[0].get("nodes").split(",") if n]
        assert len(nodes) > 10
        if key != "endgame":
            assert treegraph.is_connected(nodes, start), key


def test_multi_spec_build_matches_author_sets(scan):
    lib = library.BuildLibrary.load()
    guide = wizard.build_guide(scan, "poe1", "Boneshatter of Complex Trauma", "Juggernaut",
                               library=lib)
    kinds = [stage["pob"]["label"] for stage in guide["stages"]]
    assert kinds.count("제작자 세트") >= 3
    # 액트 1~3 은 35~45포인트 근처의 제작자 세트를 골라야 한다
    assert 30 <= guide["stages"][0]["pob"]["points"] <= 50


def test_stage_codes_are_valid_pob_for_every_embedded_build():
    """내장 스타터 전부: 5단계 코드가 PoB XML 로 풀리고 activeSpec=1."""
    lib = library.BuildLibrary.load()
    checked = 0
    for entry in lib.builds:
        if entry.game != "poe1":
            continue
        try:
            xml = pob.resolve_source(entry.payload())
        except Exception:  # noqa: BLE001
            continue
        plan = stagepob.plan(xml, ascendancy="", game="poe1")
        assert plan["ok"], entry.id
        for row in plan["stages"]:
            if not row["code"]:
                continue
            root = ET.fromstring(pob.decode_pob_code(row["code"]))
            assert root.find("Tree").get("activeSpec") == "1"
            assert len(root.find("Tree").findall("Spec")) == 1
        checked += 1
    assert checked >= 20


def test_skeleton_label_for_unverified_skill(scan):
    lib = library.BuildLibrary.load()
    skill = next(s for s in skilldb.all_skills("poe1") if not s.has_verified_build
                 and s.category == "spell")
    guide = wizard.build_guide(scan, "poe1", skill.name, "", library=lib)
    if guide["pob_plan"]["kind"] == "skeleton":
        assert guide["pob_plan"]["skeleton"] is True
        assert "뼈대" in guide["pob_plan"]["note"]


# ---------------------------------------------------------------------------
# 2단계 — 코어템 · 예상 비용
# ---------------------------------------------------------------------------

def test_core_preview_structure(scan):
    payload = wizard.step2_payload(scan, "poe1", RF)
    core = payload["core"]
    assert core["uniques"], "코어 고유 장비가 있어야 한다"
    names = [row["name"] for row in core["uniques"]]
    assert any(row["core"] for row in core["uniques"])
    for row in core["uniques"]:
        assert row["price_label"]
        assert row["search_url"].startswith("https://poe.kakaogames.com/trade/search/")
    assert core["cost"]["status"] in {"priced", "partial", "unknown"}
    assert core["band"]
    assert "Watcher's Eye" in names


def test_cost_estimate_is_honest_without_prices(monkeypatch):
    monkeypatch.setattr(pricing, "_table", lambda game, refresh=False: {"prices": {}, "divine_rate": None})
    result = pricing.estimate(["Watcher's Eye", "Mageblood"])
    assert result["status"] == "unknown"
    assert result["total_chaos"] is None
    assert all(row["label"] == "시세 미조회" for row in result["items"])
    assert "지어내지 않습니다" in result["note"]


def test_cost_estimate_sums_real_prices(monkeypatch):
    monkeypatch.setattr(pricing, "_table", lambda game, refresh=False: {
        "prices": {"watcher's eye": [120.0, "Watcher's Eye"],
                   "mageblood": [2400.0, "Mageblood"]},
        "divine_rate": 200.0,
    })
    result = pricing.estimate(["Watcher's Eye", "Mageblood"])
    assert result["status"] == "priced"
    assert result["total_chaos"] == 2520.0
    assert result["total_divine"] == 12.6


def test_price_api_route(synthetic_notes_text):
    import json
    import threading
    import urllib.request

    from poe_checker import library as lib_mod, webapp

    server = webapp.make_server(webapp.AppState(lib_mod.BuildLibrary.load()), port=0)
    thread = threading.Thread(target=server.httpd.serve_forever, daemon=True)
    thread.start()
    try:
        def call(path, body=None):
            data = json.dumps(body).encode("utf-8") if body is not None else None
            req = urllib.request.Request(server.url.rstrip("/") + path, data=data,
                                         headers={"X-App-Token": server.token,
                                                  "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as response:
                return json.loads(response.read())

        assert call("/api/wizard/step1", {"text": synthetic_notes_text, "game": "poe1"})["ok"]
        body = call("/api/wizard/price?skill=Righteous%20Fire&game=poe1")
        assert body["core"]["cost"]["status"] in {"priced", "partial", "unknown"}
    finally:
        server.shutdown()
        thread.join(timeout=5)
