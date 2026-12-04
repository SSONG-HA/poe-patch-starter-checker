"""v3.1.2 — 액트 빌드업·전환 가이드 · 시세 주소 복구 · 방어구 베이스.

정우 님 피드백(2026-12-04)
  "금단의식 보고있는데 액트1에서 금단의식 잼 구할수 있나?"
  "세팅이 갖춰지기전에는 다른걸로 빌드업하라고 가이드를 해야지. 가령 신성한 유물의
   경우 면죄로 액트를 진행하고 전환하잔아."
  "rf 도 굳이 화염벽 할 필요있나? 산산조각이나 그런걸로 액트밀고 전환하면 되잔아."
  "액트 진행 쉬운게 여러개면 노드 변경 최소화되는쪽으로. 직업군이 같다고 다 똑같이 하지말고."
  "각 구간별 pob 와 설명은 들어가야 하는거 알지?"
  "시세 조회 실패하는건 어떻에 안고쳐져?"
  "장비는 방어/회피/에쉴 어떤걸로 맞춰야 하는지 알려주면 좋겠다."
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from poe_checker import defense, leveling, library, pob, pricing, skilldb, treegraph, wizard

FR = "Forbidden Rite"
FR_SOUL = "Forbidden Rite of Soul Sacrifice"
RELIC = "Summon Holy Relic of Conviction"
RF = "Righteous Fire"


# ---------------------------------------------------------------- 젬 요구 레벨·입수처
def test_gem_requirement_data_is_real():
    """poedb 에서 뽑은 값 — 금단의 의식은 16레벨 · 액트 2(예나)."""
    row = leveling.requirement(FR)
    assert row["level"] == 16
    vendors = [q for q in row["quest"] if q["kind"] == "vendor"]
    assert vendors and vendors[0]["act"] == 2 and vendors[0]["npc"] == "Yeena"
    assert leveling.requirement("Summon Holy Relic")["level"] == 4


def test_availability_line_names_act_and_vendor():
    text = leveling.availability(FR)["text"]
    assert "16레벨" in text and "액트 2" in text and "예나" in text


# ---------------------------------------------------------------- 빌드업 판정
def _links(name: str, stage: str = "acts13", ascendancy: str = ""):
    skill = skilldb.get_skill("poe1", name)
    asc = ascendancy or (skill.ascendancies[0].name if skill.ascendancies else "")
    return leveling.links_for(skill, stage, class_name=treegraph.class_of(asc, "poe1"))


def test_forbidden_rite_acts13_is_chaos_dot_not_forbidden_rite():
    links = _links(FR, ascendancy="Occultist")
    assert links["gems"][0]["name"] == "Essence Drain"
    buildup = links["buildup"]
    assert buildup["badge"].startswith("🛠️")
    assert buildup["target"] == FR
    assert "16레벨" in buildup["why"] and "액트 2" in buildup["why"]
    assert "카오스 저항" in buildup["swap_text"]
    ladders = [" ".join(g["name_ko"] for g in step["gems"]) for step in buildup["steps"]]
    assert any("전염" in row for row in ladders)
    assert any("정수 흡수" in row for row in ladders)


def test_forbidden_rite_soul_sacrifice_uses_same_ramp():
    links = _links(FR_SOUL, ascendancy="Assassin")
    assert links["gems"][0]["name"] == "Essence Drain"
    assert links["buildup"]["target"] == FR_SOUL


def test_holy_relic_levels_with_absolution():
    links = _links(RELIC, ascendancy="Necromancer")
    assert links["gems"][0]["name"] == "Absolution"
    buildup = links["buildup"]
    assert buildup["target"] == RELIC
    assert any("격노의 유령" in g["name_ko"] for step in buildup["steps"] for g in step["gems"])


def test_righteous_fire_uses_melee_ramp_not_fire_spells():
    links = _links(RF, ascendancy="Chieftain")
    assert links["gems"][0]["name"] == "Ground Slam"
    buildup = links["buildup"]
    assert buildup["source"] == "class"
    assert "산산조각" in buildup["source_label"]
    assert buildup["node_reason"].startswith("노드:")
    steps = [" ".join(g["name_ko"] for g in step["gems"]) for step in buildup["steps"]]
    assert any("대지 강타" in row for row in steps)
    assert any("정의의 화염" in row for row in steps)


def test_build_up_differs_by_class_and_archetype():
    """같은 직업이라도 아키타입이 다르면 다른 스킬로 민다(노드 변경 최소화)."""
    ranger_poison = _links("Poisonous Concoction", ascendancy="Pathfinder")
    ranger_bow = _links("Lightning Arrow", ascendancy="Deadeye")
    witch_minion = _links("Raise Spectre", ascendancy="Necromancer")
    witch_spell = _links("Vortex", ascendancy="Elementalist")
    assert ranger_poison["gems"][0]["name"] == "Caustic Arrow"
    assert ranger_bow["gems"][0]["name"] == "Caustic Arrow"
    assert witch_minion["gems"][0]["name"] == "Summon Raging Spirit"
    assert witch_spell["gems"][0]["name"] == "Rolling Magma"


def test_no_high_level_gem_as_first_link_in_acts13():
    """액트 1~3 첫 링크에는 요구 레벨 18 초과 젬이 오지 않는다(가드레일)."""
    for name in (FR, FR_SOUL, RELIC, RF, "Explosive Arrow", "Boneshatter of Complex Trauma",
                 "Raise Spectre", "Tornado of Elemental Turbulence"):
        skill = skilldb.get_skill("poe1", name)
        asc = skill.ascendancies[0].name if skill.ascendancies else ""
        links = leveling.links_for(skill, "acts13", class_name=treegraph.class_of(asc, "poe1"))
        main = links["gems"][0]
        level = main.get("req_level")
        assert (level is None) or level <= 18, (name, main["name"], level)


def test_acts410_shows_main_skill_again():
    links = _links(FR, "acts410", ascendancy="Occultist")
    assert links["gems"][0]["name"] == FR


# ---------------------------------------------------------------- PoB 레벨링 세트 우선
def _pob_with_leveling_set() -> str:
    return """<?xml version="1.0" encoding="UTF-8"?>
<PathOfBuilding>
  <Build level="95" targetVersion="3_0" className="Templar" ascendClassName="Hierophant" mainSocketGroup="1"/>
  <Tree activeSpec="1"><Spec nodes="11455,12345" treeVersion="3_30"/></Tree>
  <Skills activeSkillSet="1">
    <SkillSet id="1" title="Act 1 LEVELING [ HF TOTEM ]">
      <Skill enabled="true" label="">
        <Gem nameSpec="Holy Flame Totem" enabled="true" level="8" quality="0" gemId="Metadata/Items/Gems/SkillGemHolyFlameTotem"/>
        <Gem nameSpec="Added Fire Damage" enabled="true" level="8" quality="0" gemId="Metadata/Items/Gems/SkillGemSupportAddedFireDamage"/>
      </Skill>
    </SkillSet>
    <SkillSet id="2" title="ENDGAME SETUP">
      <Skill enabled="true" label="">
        <Gem nameSpec="Explosive Arrow" enabled="true" level="20" quality="20" gemId="Metadata/Items/Gems/SkillGemExplosiveArrow"/>
        <Gem nameSpec="Ballista Totem" enabled="true" level="20" quality="20" gemId="Metadata/Items/Gems/SkillGemSupportBallistaTotem"/>
      </Skill>
    </SkillSet>
  </Skills>
  <Items activeItemSet="1"/>
</PathOfBuilding>"""


def test_pob_leveling_set_wins_over_class_ladder():
    skill = skilldb.get_skill("poe1", "Explosive Arrow")
    links = leveling.links_for(skill, "acts13", pob_xml=_pob_with_leveling_set(),
                               class_name="Templar")
    buildup = links["buildup"]
    assert buildup["source"] == "pob"
    assert "Act 1" in buildup["source_label"]
    assert links["gems"][0]["name"] == "Holy Flame Totem"


def test_pob_leveling_set_not_used_for_other_stage():
    skill = skilldb.get_skill("poe1", "Explosive Arrow")
    links = leveling.links_for(skill, "acts410", pob_xml=_pob_with_leveling_set(),
                               class_name="Templar")
    assert links["gems"][0]["name"] == "Explosive Arrow"


# ---------------------------------------------------------------- 5단계 PoB
@pytest.fixture(scope="module")
def lib():
    return library.BuildLibrary.load(seed=True)


def test_stage_pob_codes_carry_build_up_skills(lib):
    guide = wizard.build_guide(None, "poe1", RF, "Chieftain", lib)
    assert len(guide["stages"]) == 5
    for stage in guide["stages"]:
        assert stage["pob"]["code"], f"{stage['key']} PoB 코드가 비었다"
    acts13 = guide["stages"][0]
    xml = pob.decode_pob_code(acts13["pob"]["code"])
    names = [e.get("nameSpec") for e in ET.fromstring(xml).iter("Gem")]
    assert "Ground Slam" in names, names
    assert "Righteous Fire" not in names, names
    assert "빌드업" in acts13["pob"]["note"]


def test_stage_pob_keeps_main_skill_in_later_stages(lib):
    guide = wizard.build_guide(None, "poe1", FR, "Occultist", lib)
    acts13 = guide["stages"][0]
    acts410 = guide["stages"][1]
    xml13 = [e.get("nameSpec") for e in ET.fromstring(
        pob.decode_pob_code(acts13["pob"]["code"])).iter("Gem")]
    xml410 = [e.get("nameSpec") for e in ET.fromstring(
        pob.decode_pob_code(acts410["pob"]["code"])).iter("Gem")]
    assert "Essence Drain" in xml13
    assert any("Forbidden Rite" in name for name in xml410), xml410


def test_guide_markdown_mentions_build_up_and_defense(lib):
    guide = wizard.build_guide(None, "poe1", RELIC, "Necromancer", lib)
    text = wizard.guide_markdown(guide)
    assert "## 방어구 베이스" in text
    assert "초반 빌드업" in text
    assert "전환 조건" in text


# ---------------------------------------------------------------- 방어구 베이스
def test_defense_from_pob_items(lib):
    rf = skilldb.get_skill("poe1", RF)
    entry, xml = wizard._stage_build(rf, lib, "poe1")
    row = defense.guide("Chieftain", "Marauder", xml)
    assert row["label"] == "방어도"
    assert "힘" in row["bases"] and "🔴" in row["bases"]
    assert row["source"] == "PoB 장비"


def test_defense_hybrid_and_es_from_ascendancy():
    assert defense.guide("Occultist", "Witch")["label"] == "에너지 보호막"
    assert defense.guide("Necromancer", "Witch")["label"] == "방어도 + 에너지 보호막"
    assert defense.guide("Deadeye", "Ranger")["label"] == "회피"
    assert defense.guide("Trickster", "Shadow")["label"] == "회피 + 에너지 보호막"


# ---------------------------------------------------------------- 시세 (poe.ninja 새 주소)
def test_pricing_uses_new_poeninja_endpoints(monkeypatch):
    calls: list[str] = []

    def fake_get(url, timeout=6.0):
        calls.append(url)
        if url.endswith("/api/data/index-state"):
            return {"economyLeagues": [{"name": "Covens", "isPrivate": False},
                                       {"name": "Hardcore Covens", "hardcore": True}]}
        if "item/overview" in url:
            return {"lines": [{"name": "Nebulis", "chaosValue": 26.0}]}
        if "currency/overview" in url:
            return {"lines": [{"currencyTypeName": "Divine Orb", "chaosEquivalent": 90.0}]}
        return None

    monkeypatch.setattr(pricing, "_get_json", fake_get)
    monkeypatch.setattr(pricing, "_read_cache", lambda: {})
    monkeypatch.setattr(pricing, "_write_cache", lambda payload: None)

    assert pricing.api_league("poe1", refresh=True) == "Covens"
    result = pricing.estimate(["Nebulis"], "poe1", refresh=True)
    assert result["status"] == "priced"
    assert result["total_chaos"] == 26.0
    assert any("/poe1/api/economy/stash/current/item/overview" in url for url in calls)
    assert any("/poe1/api/economy/stash/current/currency/overview" in url for url in calls)
    assert not any(url.endswith("/api/data/itemoverview?league=Covens&type=UniqueArmour")
                   for url in calls)


def test_pricing_failure_is_honest(monkeypatch):
    monkeypatch.setattr(pricing, "_get_json", lambda url, timeout=6.0: None)
    monkeypatch.setattr(pricing, "_read_cache", lambda: {})
    monkeypatch.setattr(pricing, "_write_cache", lambda payload: None)
    result = pricing.estimate(["Nebulis"], "poe1", refresh=True)
    assert result["status"] == "unknown"
    assert result["total_chaos"] is None
    assert "시세 미조회" in result["note"] or "불러오지 못" in result["note"]


# ---------------------------------------------------------------- 전직 강제 (긴급 버그)
import glob as _glob
import re as _re


def test_every_stage_pob_uses_chosen_ascendancy(lib):
    """금단의 의식 + 오컬티스트 → 1~5단계 PoB 전부 Witch / Occultist."""
    guide = wizard.build_guide(None, "poe1", FR, "Occultist", lib)
    for stage in guide["stages"]:
        assert stage["pob"]["code"], stage["key"]
        root = ET.fromstring(pob.decode_pob_code(stage["pob"]["code"]))
        build = root.find("Build")
        assert build.get("className") == "Witch", (stage["key"], build.get("className"))
        assert build.get("ascendClassName") == "Occultist", (stage["key"], build.get("ascendClassName"))
        spec = root.find("Tree").find("Spec")
        assert spec.get("classId") == "3", (stage["key"], spec.get("classId"))
        assert spec.get("ascendClassId") == "1", (stage["key"], spec.get("ascendClassId"))


def test_own_ascendancy_build_is_not_replaced(lib):
    """내 전직의 검증 PoB 가 있으면 그대로 쓴다(금단의 의식 + 어쌔신)."""
    guide = wizard.build_guide(None, "poe1", FR, "Assassin", lib)
    for stage in guide["stages"]:
        build = ET.fromstring(pob.decode_pob_code(stage["pob"]["code"])).find("Build")
        assert build.get("className") == "Shadow"
        assert build.get("ascendClassName") == "Assassin"


def test_verified_starter_keeps_build_file_class(lib):
    """검증 스타터가 있는 빌드는 선택 전직이 PoB 파일과 같아 트리도 그대로 쓴다."""
    guide = wizard.build_guide(None, "poe1", RF, "Chieftain", lib)
    assert guide["pob_plan"]["kind"] == "verified"
    endgame = guide["stages"][-1]
    build = ET.fromstring(pob.decode_pob_code(endgame["pob"]["code"])).find("Build")
    assert build.get("className") == "Marauder"
    assert build.get("ascendClassName") == "Chieftain"
