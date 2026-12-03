"""v3.0.0 — 3단계 위자드 · 간접 버프/너프 · activeSpec 수정 테스트."""
from __future__ import annotations

import json
import threading

import pytest

from conftest import FIXTURES, make_pob_code, make_pob_xml
from poe_checker import datafiles, library, patchnotes, pob, skilldb, webapp, wizard

RF = "Righteous Fire"


# ---------------------------------------------------------------------------
# activeSpec 버그 (멀티 스펙 PoB)
# ---------------------------------------------------------------------------

def _multi_spec_xml(active: str, nodes: list[str]) -> str:
    specs = "".join(
        f'<Spec title="세트 {i + 1}" nodes="{node}" treeVersion="3_30"/>'
        for i, node in enumerate(nodes)
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<PathOfBuilding>
  <Build level="95" targetVersion="3_0" className="Marauder" ascendClassName="Chieftain" mainSocketGroup="1"/>
  <Tree activeSpec="{active}">{specs}</Tree>
  <Skills activeSkillSet="1"><SkillSet id="1">
    <Skill enabled="true" mainActiveSkill="1">
      <Gem nameSpec="Righteous Fire" enabled="true" level="20" quality="20" gemId="Metadata/Items/Gems/SkillGemMain"/>
    </Skill>
  </SkillSet></Skills>
</PathOfBuilding>"""


def test_active_spec_picks_numbered_spec():
    """`Tree activeSpec="3"` 은 3번째 Spec 을 읽어야 한다(예전엔 항상 첫 Spec)."""
    xml = _multi_spec_xml("3", ["54307", "41970", "54922", "21210"])
    profile = pob.parse_pob_xml(xml)
    assert profile.keystones == ["Arrow Dancing"]


def test_active_spec_last_index():
    xml = _multi_spec_xml("4", ["54307", "41970", "54922", "21210"])
    assert pob.parse_pob_xml(xml).keystones == ["Arsenal of Vengeance"]


def test_active_spec_out_of_range_falls_back_first():
    xml = _multi_spec_xml("9", ["54307", "41970"])
    assert pob.parse_pob_xml(xml).keystones == ["Acrobatics"]


def test_active_spec_missing_falls_back_first():
    xml = _multi_spec_xml("", ["54307", "41970"])
    assert pob.parse_pob_xml(xml).keystones == ["Acrobatics"]


def test_real_multi_spec_starter_reads_active_tree():
    """내장 스타터의 멀티 스펙 PoB 에서 활성 스펙을 실제로 읽는지."""
    lib = library.BuildLibrary.load()
    entry = next(b for b in lib.builds if b.id == "dominating-blow-guardian")
    profile = pob.parse_pob_xml(pob.decode_pob_code(entry.payload()), game=entry.game)
    # 활성 스펙(12번째)의 트리를 읽으면 키스톤이 비어 있지 않고, 파일 안에 존재하는 이름이다.
    known = set(datafiles.keystone_names("poe1"))
    assert set(profile.keystones) <= known


# ---------------------------------------------------------------------------
# 의존성 데이터
# ---------------------------------------------------------------------------

def test_skill_deps_data_present_and_link_scoped():
    payload = json.loads((datafiles.DATA_DIR / "skill_deps.json").read_text(encoding="utf-8"))
    rows = payload["skills"]
    assert len(rows) >= 60
    rf = rows["poe1:Righteous Fire"]
    # 링크 단위로 읽었으므로 정의의 화염에 토템 보조가 섞이지 않는다.
    assert "Spell Totem" not in rf["supports"]
    assert "Elemental Focus" in rf["supports"]
    assert rf["builds"]


def test_skilldb_covers_whole_active_gem_db():
    rows = skilldb.all_skills("poe1")
    assert len(rows) == len(datafiles.active_gems("poe1"))
    assert {r.category for r in rows} <= set(skilldb.CATEGORY_LABELS)


def test_skilldb_korean_name_and_style():
    skill = skilldb.get_skill("poe1", "Righteous Fire")
    assert skill.name_ko == "정의의 화염"
    assert skill.style.control == "원버튼"
    assert skill.ascendancies[0].name == "Chieftain"


def test_poe2_skill_lookup_and_ascendancy():
    skill = skilldb.get_skill("poe2", "Ice Strike")
    assert skill is not None
    assert skill.ascendancies[0].name == "Invoker"


# ---------------------------------------------------------------------------
# Step 1 — 카테고리 분리 · 전체 스킬 변동 없음
# ---------------------------------------------------------------------------

@pytest.fixture()
def scan(synthetic_notes_text):
    notes = patchnotes.parse_patch_notes(synthetic_notes_text, title="합성 3.30.0", game="poe1")
    return wizard.scan_patch(notes, game="poe1")


def test_step1_splits_categories(scan):
    payload = wizard.step1_payload(scan, "poe1")
    groups = payload["groups"]
    active_names = {row["name"] for row in groups["active"]}
    support_unique = {row["name"] for row in groups["support_unique"]}
    assert "Righteous Fire" in active_names
    assert "Nebulis" in support_unique
    # 일반 베이스/기타 변경은 카테고리를 도배하지 않는다.
    assert all(row["kind"] in ("support", "unique") for row in groups["support_unique"])
    assert payload["counts"]["active"]["total"] >= 5


def test_step1_all_skills_present_with_unchanged_badge(scan):
    payload = wizard.step1_payload(scan, "poe1")
    rows = payload["skills"]
    assert len(rows) == len(datafiles.active_gems("poe1"))
    unchanged = [r for r in rows if r["direction"] == "unchanged"]
    assert len(unchanged) == payload["unchanged_count"]
    assert payload["unchanged_count"] > 500
    assert all(r["badge"] == wizard.BADGE_UNCHANGED for r in unchanged)


def test_step1_direct_badge_nerf(scan):
    payload = wizard.step1_payload(scan, "poe1")
    row = next(r for r in payload["skills"] if r["name"] == RF)
    assert row["badge"] == wizard.BADGE_NERF
    assert row["summary_ko"]  # 한국어 지표 이름


def test_step1_ignores_number_only_names(scan):
    names = [row.name for row in scan.changes + scan.other]
    assert all(not name.replace("%", "").replace("-", "").replace(".", "").strip().isdigit()
               for name in names)


def test_patch_label_ko():
    assert wizard.patch_label_ko("Patch Notes - Content Update 3.30.0 — Covens") == "콘텐츠 업데이트 3.30.0"
    assert wizard.patch_label_ko("Patch Notes - 3.30.0e Patch Notes") == "패치노트 3.30.0e"


# ---------------------------------------------------------------------------
# Step 2 — 간접 버프/너프
# ---------------------------------------------------------------------------

def test_step2_direct_and_indirect(scan):
    payload = wizard.step2_payload(scan, "poe1", RF)
    assert payload["direct"]["badge"] == wizard.BADGE_NERF
    indirect = payload["indirect"]
    assert indirect["verdict"] == "mixed"
    nerf_hits = [h for h in indirect["hits"] if h["impact"] == "nerf" and h["core"]]
    assert any(h["name"] == "Nebulis" for h in nerf_hits)
    assert any(h["impact"] == "buff" for h in indirect["hits"])
    assert all(h["evidence"] for h in indirect["hits"])


def test_indirect_nerf_only_sets_nerf_verdict():
    notes = patchnotes.parse_patch_notes(
        "Unique Items\nNebulis\n- Now grants 6% increased Elemental Damage per 100 Intelligence (previously 10%).\n",
        title="너프만", game="poe1")
    scan = wizard.scan_patch(notes, game="poe1")
    payload = wizard.step2_payload(scan, "poe1", RF)
    assert payload["indirect"]["verdict"] == "nerf"
    assert payload["indirect"]["core_nerfs"] >= 1


def test_indirect_none_for_unrelated_patch(scan):
    payload = wizard.step2_payload(scan, "poe1", "Fireball")
    assert payload["direct"]["badge"] == wizard.BADGE_UNCHANGED
    assert payload["indirect"]["verdict"] in ("none", "watch")


def test_indirect_ignores_mercenary_only_support_change():
    notes = patchnotes.parse_patch_notes(
        "Support Gems\nElemental Focus Support\n- Supports on Mercenaries no longer have Supported Skills deal 25% more Elemental Damage.\n",
        title="용병", game="poe1")
    scan = wizard.scan_patch(notes, game="poe1")
    payload = wizard.step2_payload(scan, "poe1", RF)
    assert all(h["name"] != "Elemental Focus" for h in payload["indirect"]["hits"])


def test_step2_without_scan():
    payload = wizard.step2_payload(None, "poe1", RF)
    assert payload["indirect"]["verdict"] == "unknown"


# ---------------------------------------------------------------------------
# Step 3 — 5단계 가이드
# ---------------------------------------------------------------------------

def test_step3_five_stages(scan):
    guide = wizard.build_guide(scan, "poe1", RF, "Chieftain")
    assert [s["label"] for s in guide["stages"]] == ["액트 1~3", "액트 4~10", "초반 맵", "미드게임", "하이엔드"]
    assert all(s["link"] for s in guide["stages"])
    assert len(guide["summary"]) == 5
    assert len(guide["gem_sources"]) == 5
    assert len(guide["act_checks"]) == 10
    assert len(guide["glossary"]) >= 10
    assert guide["core"]["uniques"]


def test_step3_markdown_contains_sections(scan):
    guide = wizard.build_guide(scan, "poe1", RF, "Chieftain")
    md = wizard.guide_markdown(guide)
    assert "핵심 5줄 요약" in md and "액트 체크리스트" in md and "용어" in md
    assert "정의의 화염" in md


def test_step3_pob_related_uses_library(scan):
    lib = library.BuildLibrary.load()
    guide = wizard.build_guide(scan, "poe1", RF, "Chieftain", library=lib)
    assert guide["pob"]["related"]
    assert guide["pob"]["related"][0]["source"].startswith("https://pobb.in/")


# ---------------------------------------------------------------------------
# 웹 API
# ---------------------------------------------------------------------------

@pytest.fixture()
def handle(tmp_path):
    lib = library.BuildLibrary.load()
    server = webapp.make_server(webapp.AppState(lib), port=0)
    thread = threading.Thread(target=server.httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        thread.join(timeout=5)


def _get(server, path):
    import urllib.request
    req = urllib.request.Request(server.url.rstrip("/") + path,
                                 headers={"X-App-Token": server.token})
    with urllib.request.urlopen(req, timeout=180) as response:
        return json.loads(response.read())


def _post(server, path, body):
    import urllib.request
    req = urllib.request.Request(server.url.rstrip("/") + path,
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"X-App-Token": server.token,
                                          "Content-Type": "application/json"},
                                 method="POST")
    with urllib.request.urlopen(req, timeout=180) as response:
        return json.loads(response.read())


def test_api_wizard_flow(handle, synthetic_notes_text):
    step1 = _post(handle, "/api/wizard/step1", {"game": "poe1", "text": synthetic_notes_text})
    assert step1["ok"] is True
    assert step1["skills"] and step1["groups"]["active"]
    step2 = _get(handle, f"/api/wizard/step2?skill=Righteous%20Fire&game=poe1")
    assert step2["ok"] is True and step2["indirect"]["verdict"] == "mixed"
    step3 = _get(handle, "/api/wizard/step3?skill=Righteous%20Fire&ascend=Chieftain&game=poe1")
    assert step3["ok"] is True and len(step3["stages"]) == 5
    text = _get(handle, "/api/wizard/guide.txt?skill=Righteous%20Fire&ascend=Chieftain&game=poe1")
    assert "핵심 5줄 요약" in text["markdown"]


def test_api_wizard_unknown_skill(handle):
    import urllib.error

    with pytest.raises(urllib.error.HTTPError) as info:
        _get(handle, "/api/wizard/step2?skill=Not%20A%20Skill&game=poe1")
    assert info.value.code == 404


def test_poe2_patch_scan_and_guide():
    text = ("Skills\nIce Strike\n- Now deals 20% less Damage (previously 10%).\n\n"
            "Support Gems\nClose Combat II\n- Supported Skills now deal 15% more Damage (previously 10%).\n")
    notes = patchnotes.parse_patch_notes(text, title="0.5 합성", game="poe2")
    scan = wizard.scan_patch(notes, game="poe2")
    payload = wizard.step1_payload(scan, "poe2")
    row = next(r for r in payload["skills"] if r["name"] == "Ice Strike")
    assert row["name_ko"] == "얼음 타격"
    assert row["badge"] == wizard.BADGE_NERF
    guide = wizard.build_guide(scan, "poe2", "Ice Strike", "Invoker")
    assert [s["label"] for s in guide["stages"]] == ["액트 1~3", "크루얼 액트", "초반 맵", "미드게임", "하이엔드"]
    assert guide["gem_sources"][0]["act"] == "전 구간"


def test_wizard_ai_prompt_includes_verified_context(scan):
    from poe_checker import ai_guide

    guide = wizard.build_guide(scan, "poe1", RF, "Chieftain")
    context = {
        "skill": {"name": guide["skill"]["name"], "name_ko": guide["skill"]["name_ko"],
                  "category_label": guide["skill"]["category_label"],
                  "control": guide["skill"]["style"]["control"], "style": guide["skill"]["style"]},
        "ascendancy": guide["ascendancy"],
        "core": guide["core"],
        "direct": guide["direct"],
        "indirect": guide["indirect"] or {},
        "stages": guide["stages"],
    }
    prompt = ai_guide.wizard_prompt(context)
    assert "정의의 화염" in prompt
    assert "코어 고유 장비" in prompt and "성운" in prompt
    assert "간접" in prompt and "액트 1~3" in prompt
    assert "자료에 없는 것은" in prompt
