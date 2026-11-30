"""「고점 · 전환 상세」 (v1.5.3) — 큐레이션 플랜·페이로드·표기 검증."""
from __future__ import annotations

import json
import threading

from conftest import make_pob_code
from poe_checker import ceiling, datafiles, library, recommend, webapp

DATA = datafiles.DATA_DIR

# 예전에 화면에 섞여 있던, 게임 공식 표기와 다른 이름들 — 다시 들어오면 실패한다.
LEGACY_TERMS = ("성결의 수호자", "폭풍 파열", "스키온", "독조", "지배의 일격", "칼날 낙하", "오라봇")


def _bundled_ids() -> list[str]:
    starters = json.loads((DATA / "starters.json").read_text(encoding="utf-8"))
    return [row["id"] for row in starters["builds"]]


def _plan_texts(plan: ceiling.CeilingPlan) -> str:
    return " ".join(
        [
            plan.mode_label, plan.flow, plan.target, plan.starter, plan.summary,
            plan.when, " ".join(plan.core), plan.budget, plan.content, plan.diff,
        ]
    )


# ---------------------------------------------------------------------------
# 데이터
# ---------------------------------------------------------------------------

def test_every_bundled_starter_has_a_ceiling_plan():
    ids = _bundled_ids()
    assert len(ids) == 36
    missing = [build_id for build_id in ids if ceiling.plan_for(build_id) is None]
    assert not missing, missing


def test_ceiling_plan_is_complete_and_self_consistent():
    for build_id, plan in ceiling.PLANS.items():
        assert plan.mode in ceiling.MODE_LABELS, build_id
        assert 1 <= plan.ceiling <= 5, build_id
        assert 1 <= plan.transition <= 5, build_id
        for field in ("flow", "target", "starter", "summary", "when", "budget", "content", "diff"):
            value = getattr(plan, field)
            assert value and len(value) >= 5, (build_id, field, value)
        assert plan.core, build_id
        # 전환 전후 차이는 전환형에서 더 분명해야 한다
        if plan.mode in ("swap", "respec"):
            assert "전환" in plan.diff, build_id
        # 앱이 쓰는 짧은 경로(CEILING_BUILDS)와 플랜이 같은 점수를 쓴다
        assert recommend.CEILING_BUILDS[build_id][:2] == (plan.ceiling, plan.transition)


def test_plan_has_no_non_official_names():
    for build_id, plan in ceiling.PLANS.items():
        text = _plan_texts(plan)
        for bad in LEGACY_TERMS:
            assert bad not in text, (build_id, bad)


def test_bundled_data_has_no_non_official_names():
    for name in ("starters.json", "starter_catalog.json", "starter_profiles.json"):
        text = (DATA / name).read_text(encoding="utf-8")
        for bad in LEGACY_TERMS:
            assert bad not in text, (name, bad)
    # 화면 코드에도 남지 않는다
    for name in ("app.js", "index.html"):
        text = (DATA / "web" / name).read_text(encoding="utf-8")
        for bad in LEGACY_TERMS:
            assert bad not in text, (name, bad)


def test_plan_names_use_official_skill_terms():
    """전환 대상·코어템 이름은 사전(korean)의 공식 표기를 쓴다."""
    profiles = recommend.load_profiles()
    assert "꿰뚫기의 칼날비" in profiles["poison-concoction-pathfinder"].path
    assert "폭풍 점사" in profiles["stormburst-totem-hierophant"].path
    assert "멸망 폭발" in profiles["impending-doom-elementalist"].path
    assert "지배의 맹타" in profiles["dominating-blow-guardian"].path
    assert "신성한 유물" in profiles["poison-holy-relic-necro"].path


def test_plan_modes_cover_keep_swap_and_respec():
    modes = {plan.mode for plan in ceiling.PLANS.values()}
    assert {"keep", "swap", "respec"} <= modes
    # 재육성 없이 전직을 바꾸는 경로는 '전직 변경'으로 표시된다
    assert ceiling.PLANS["boneshatter-juggernaut"].mode == "respec"
    assert "치프틴" in ceiling.PLANS["boneshatter-juggernaut"].target
    assert ceiling.PLANS["rf-chieftain-pohx"].mode == "keep"


def test_plan_scores_are_wired_into_profiles():
    profiles = recommend.load_profiles()
    for build_id, plan in ceiling.PLANS.items():
        fit = profiles[build_id]
        assert fit.ceiling == plan.ceiling, build_id
        assert fit.transition == plan.transition, build_id
        assert fit.path == plan.flow, build_id
        assert fit.plan.get("target") == plan.target, build_id
        assert fit.plan.get("core"), build_id


# ---------------------------------------------------------------------------
# API 페이로드
# ---------------------------------------------------------------------------

def _server(tmp_path):
    lib = library.BuildLibrary.load(DATA / "starters.json", seed=False)
    server = webapp.make_server(webapp.AppState(lib), port=0)
    thread = threading.Thread(target=server.httpd.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _get(server, path: str):
    import urllib.request

    req = urllib.request.Request(
        server.url.rstrip("/") + path, headers={"X-App-Token": server.token}
    )
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.loads(response.read())


def test_builds_payload_carries_plan(tmp_path):
    server, thread = _server(tmp_path)
    try:
        data = _get(server, "/api/builds?game=poe1")
        rows = {row["id"]: row for row in data["builds"]}
        plan = rows["rf-chieftain-pohx"]["plan"]
        assert plan["target"] and plan["mode_label"] == "전직 유지 투자형"
        assert plan["core"] and plan["budget"] and plan["content"]
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_recommend_payload_includes_plan(tmp_path):
    lib = library.BuildLibrary.load(DATA / "starters.json", seed=False)
    state = webapp.AppState(lib)
    import urllib.request

    server = webapp.make_server(state, port=0)
    thread = threading.Thread(target=server.httpd.serve_forever, daemon=True)
    thread.start()
    try:
        req = urllib.request.Request(
            server.url.rstrip("/") + "/api/analyze",
            data=json.dumps({"game": "poe1", "text": "Skills\nRighteous Fire\n- Now deals 10% more Damage (previously 5%).\n"}).encode(),
            headers={"X-App-Token": server.token, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=120) as response:
            payload = json.loads(response.read())
        rows = payload["result"]["recommend"]["categories"]["ceiling"]["rows"]
        assert rows
        top = rows[0]
        assert top["plan"]["target"]
        assert top["fit"]["plan"]["mode_label"]
    finally:
        server.shutdown()
        thread.join(timeout=5)


# ---------------------------------------------------------------------------
# 직접 추가 빌드 — 자동 추정 플랜
# ---------------------------------------------------------------------------

def test_custom_build_gets_generic_plan(tmp_path):
    lib = library.BuildLibrary.load(tmp_path / "library.json", seed=False)
    lib.add(make_pob_code(main="Righteous Fire", ascendancy="Chieftain"), name="내 빌드")
    entry = lib.builds[0]
    fit = recommend.fit_for(entry.id, lib.profile(entry))
    assert fit.auto
    assert fit.plan["mode"] == "estimate"
    assert fit.plan["target"]
    assert "고점" in fit.plan["summary"] or "상한" in fit.plan["summary"]
    assert fit.plan["content"]


def test_custom_plan_uses_class_target():
    plan = ceiling.generic_plan(class_name="Witch", ascendancy="Necromancer", ceiling=4)
    assert "신성한 유물" in plan.target
    assert plan.ceiling == 4
    low = ceiling.generic_plan(class_name="Witch", ascendancy="Necromancer", ceiling=1)
    assert low.content != plan.content


def test_plan_dict_shape():
    plan = ceiling.plan_for("tornado-inquisitor")
    data = plan.as_dict()
    assert data["mode"] == "keep"
    assert data["mode_label"] == "전직 유지 투자형"
    assert isinstance(data["core"], list) and data["core"]
    assert set(data) == {
        "mode", "mode_label", "target", "flow", "starter", "summary",
        "when", "core", "budget", "content", "diff",
    }
