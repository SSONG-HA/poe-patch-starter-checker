"""v2.0.0 — 5시즌 아카이브와 제미나이 AI 가이드."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from poe_checker import ai_guide, datafiles, guide as guide_mod, library, pob, seasons, webapp

DATA = datafiles.DATA_DIR
ROOT = Path(__file__).resolve().parents[1]
TEST_KEY = "AIzaSyTestKeyForUnitTests0123456789abcdef"


# ---------------------------------------------------------------------------
# 시즌 · 아카이브 데이터
# ---------------------------------------------------------------------------

def test_seasons_cover_five_leagues_per_game():
    for game, expected in (("poe1", 5), ("poe2", 5)):
        rows = seasons.seasons(game)
        assert len(rows) == expected
        assert rows[0].id == seasons.current_id(game)
        assert all(row.league_ko for row in rows), "리그 한국어 이름이 비어 있다"
    assert seasons.current("poe1").league_ko == "움브라의 마녀단"
    assert seasons.find("poe1", "3.28").league_ko == "허상"
    assert seasons.find("poe2", "0.2").league_ko == "사냥의 서막"


def test_archive_builds_have_real_codes_and_sources():
    archive = seasons.Archive()
    total = 0
    ids = set()
    for game in datafiles.GAMES:
        for season_id in [s.id for s in seasons.seasons(game) if not s.current]:
            rows = archive.builds(game, season_id)
            assert len(rows) >= 3, f"{game} {season_id} 아카이브가 너무 적다"
            for entry in rows:
                assert entry.source.startswith("https://pobb.in/")
                assert entry.code_file and (DATA / entry.code_file).exists()
                code = entry.payload()
                xml = pob.decode_pob_code(code)
                assert xml.lstrip().startswith("<?xml")
                profile = pob.parse_pob_xml(xml, name=entry.name, game=entry.game)
                assert profile.class_name, f"{entry.id} 클래스 파싱 실패"
                assert entry.id not in ids, "아카이브 빌드 id 중복"
                ids.add(entry.id)
                total += 1
    assert total >= 28


def test_archive_rows_carry_kind_season_and_note():
    archive = seasons.Archive()
    row = archive.rows("poe1", "3.29")[0]
    assert row["archived"] is True
    assert row["season"] == "3.29"
    assert row["kind"] and row["note"] and row["source"]
    assert row["ceiling"] == {"available": False}
    assert row["class_ko"] and row["main_ko"]


def test_bundled_builds_are_tagged_with_current_season():
    data = json.loads((DATA / "starters.json").read_text(encoding="utf-8"))
    assert len(data["builds"]) == 37
    for row in data["builds"]:
        want = "0.5" if datafiles.normalize_game(row.get("game")) == "poe2" else "3.30"
        assert row.get("season") == want


# ---------------------------------------------------------------------------
# 설정 · 프롬프트
# ---------------------------------------------------------------------------

def test_config_masks_key_and_never_returns_it(tmp_path):
    saved = ai_guide.save_config(api_key=TEST_KEY, model=ai_guide.DEFAULT_MODEL)
    assert saved["api_key"] == TEST_KEY
    public = ai_guide.public_settings()
    assert public["has_key"] is True
    assert TEST_KEY not in json.dumps(public, ensure_ascii=False)
    assert public["key_hint"].endswith(TEST_KEY[-4:])
    cfg = ai_guide.config_path()
    assert cfg.exists()
    assert json.loads(cfg.read_text(encoding="utf-8"))["gemini_api_key"] == TEST_KEY
    if hasattr(cfg.stat(), "st_mode"):
        assert cfg.stat().st_mode & 0o077 == 0


def test_config_rejects_unknown_model_and_short_key():
    with pytest.raises(ai_guide.AIError):
        ai_guide.save_config(model="not-a-model")
    with pytest.raises(ai_guide.AIError):
        ai_guide.save_config(api_key="short")


def _sample_guide():
    lib = library.BuildLibrary.load(DATA / "starters.json", seed=False)
    entry = lib.get("holy-flame-totem-hiero-329") or lib.get("rf-chieftain-pohx") or lib.builds[0]
    return guide_mod.build_guide(entry)


def test_prompt_has_six_sections_and_season_context():
    made = _sample_guide()
    season = seasons.find("poe1", "3.30")
    text = ai_guide.build_prompt(made, season)
    for title in ("빌드 개요", "액트 1~10", "초반 맵핑", "코어템 우선순위", "고점", "금지 맵 모드"):
        assert title in text
    assert "움브라의 마녀단" in text
    assert made.name in text


def test_markdown_to_html_escapes_and_renders():
    md = "# 제목\n\n<script>alert(1)</script>\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n- [x] 완료\n- [ ] 남음\n\n**굵게**"
    html = ai_guide.markdown_to_html(md)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "<table>" in html and "<th>a</th>" in html
    assert "☑" in html and "☐" in html
    assert "<strong>굵게</strong>" in html


def test_generation_cache_roundtrip_and_html_export(tmp_path, monkeypatch):
    made = _sample_guide()
    season = seasons.current("poe1")
    calls = []

    def fake(model, key, prompt, system):
        calls.append(model)
        return "## 1. 빌드 개요\n\n- 예산: 3~5d\n"

    monkeypatch.setattr(ai_guide, "_call_model", fake)
    ai_guide.save_config(api_key=TEST_KEY, model=ai_guide.DEFAULT_MODEL)
    first = ai_guide.generate(made, season, regenerate=True)
    assert first.model == ai_guide.DEFAULT_MODEL
    assert first.content.startswith("## 1.")
    again = ai_guide.generate(made, season)
    assert again.cached is True
    assert calls == [ai_guide.DEFAULT_MODEL], "캐시가 있으면 API 를 다시 부르지 않는다"

    html_path = ai_guide.export_html(again, tmp_path)
    md_path = ai_guide.export_markdown(again, tmp_path)
    assert html_path.suffix == ".html" and "빌드 개요" in html_path.read_text(encoding="utf-8")
    assert md_path.suffix == ".md" and "빌드 개요" in md_path.read_text(encoding="utf-8")


def test_generation_falls_back_on_503_and_quota(monkeypatch):
    made = _sample_guide()
    season = seasons.current("poe1")
    ai_guide.save_config(api_key=TEST_KEY, model=ai_guide.DEFAULT_MODEL)
    seen = []

    def fake(model, key, prompt, system):
        seen.append(model)
        if model == ai_guide.DEFAULT_MODEL:
            raise ai_guide.AIError("혼잡", status=503)
        if model == "gemini-flash-latest":
            raise ai_guide.AIError("한도", status=429)
        return "## 1. 빌드 개요\n폴백 성공"

    monkeypatch.setattr(ai_guide, "_call_model", fake)
    made_out = ai_guide.generate(made, season, regenerate=True)
    assert made_out.model == "gemini-3-flash-preview"
    assert seen == [ai_guide.DEFAULT_MODEL, "gemini-flash-latest", "gemini-3-flash-preview"]
    assert "대신" in made_out.warning


def test_generation_without_key_fails_politely(monkeypatch):
    made = _sample_guide()
    with pytest.raises(ai_guide.AIAuthError) as info:
        ai_guide.generate(made, seasons.current("poe1"), regenerate=True)
    assert "API 키" in str(info.value)


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

def _server():
    server = webapp.make_server(webapp.AppState(library.BuildLibrary.load()))
    import threading

    threading.Thread(target=server.httpd.serve_forever, daemon=True).start()
    return server


def _get(server, path):
    req = urllib.request.Request(server.url.rstrip("/") + path, headers={"X-App-Token": server.token})
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.loads(response.read())


def _post(server, path, body):
    req = urllib.request.Request(
        server.url.rstrip("/") + path, data=json.dumps(body).encode(),
        headers={"X-App-Token": server.token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.loads(response.read())


def test_api_seasons_and_archive_switch():
    server = _server()
    try:
        state = _get(server, "/api/seasons?game=poe1")
        assert state["current"] == "3.30"
        assert [s["id"] for s in state["seasons"]] == ["3.30", "3.29", "3.28", "3.27", "3.26"]
        assert state["seasons"][0]["builds"] == 25
        assert all(s["builds"] >= 3 for s in state["seasons"][1:])

        switched = _post(server, "/api/season", {"game": "poe1", "season": "3.28"})
        assert switched["season"] == "3.28"
        assert switched["builds"]["archived"] is True
        assert switched["builds"]["count"] == 4
        assert switched["builds"]["builds"][0]["source"].startswith("https://pobb.in/")

        guide = _get(server, "/api/guide?build_id=rf-chieftain-328")
        assert guide["guide"]["season_label"].startswith("3.28")
        assert guide["guide"]["patch"] is None, "과거 시즌에 현재 패치 판정을 붙이면 안 된다"
        assert guide["guide"]["skill_sets"]
    finally:
        server.shutdown()


def test_api_settings_masks_key_and_error_redacts(monkeypatch):
    server = _server()
    try:
        _post(server, "/api/settings", {"api_key": TEST_KEY, "model": ai_guide.DEFAULT_MODEL})
        payload = _get(server, "/api/settings")
        blob = json.dumps(payload, ensure_ascii=False)
        assert TEST_KEY not in blob
        assert payload["settings"]["has_key"] is True

        # 연결 테스트에서 네트워크가 키가 들어간 URL 을 그대로 올려도 응답에는 키가 없어야 한다.
        def boom(*args, **kwargs):
            raise RuntimeError(f"request failed: https://example.test/x?key={TEST_KEY}")

        monkeypatch.setattr(ai_guide, "_call_model", boom)
        with pytest.raises(urllib.error.HTTPError) as info:
            _post(server, "/api/settings/test", {})
        body = info.value.read().decode("utf-8")
        assert TEST_KEY not in body
        assert "key=***" in body or "처리 중 오류" in body
    finally:
        server.shutdown()


def test_api_ai_generate_uses_cache_and_serves_html(monkeypatch):
    server = _server()
    try:
        _post(server, "/api/settings", {"api_key": TEST_KEY, "model": ai_guide.DEFAULT_MODEL})
        monkeypatch.setattr(ai_guide, "_call_model", lambda *a, **k: "## 1. 빌드 개요\n본문")

        made = _post(server, "/api/ai-guide/generate", {"build_id": "rf-chieftain-pohx"})
        assert made["guide"]["content"].startswith("## 1.")
        assert made["season"] == "3.30"

        cached = _get(server, "/api/ai-guide?build_id=rf-chieftain-pohx")
        assert cached["guide"]["cached"] is True
        assert cached["guide"]["content"] == made["guide"]["content"]

        html = _get(server, "/api/ai-guide/html?build_id=rf-chieftain-pohx")
        assert "<!DOCTYPE html>" in html["html"] and "빌드 개요" in html["html"]
    finally:
        server.shutdown()


def test_no_secret_in_repository_sources():
    secret_file = ROOT.parents[1] / ".secrets" / "gemini_api_key"
    if not secret_file.exists():
        pytest.skip("검증용 키 파일 없음")
    key = secret_file.read_text(encoding="utf-8").strip()
    if not key:
        pytest.skip("빈 키 파일")
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts or path.parts[-1].endswith((".pyc", ".exe")):
            continue
        if path.resolve() == secret_file.resolve():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        assert key not in text, f"소스에 API 키가 들어 있다: {path}"


def test_user_build_is_saved_in_selected_season(tmp_path, make_pob):
    lib_path = tmp_path / "library.json"
    lib = library.BuildLibrary.load(lib_path, seed=False)
    entry = lib.add(pob.encode_pob_code(make_pob()), name="3.28 테스트 빌드", game="poe1", season="3.28")
    assert entry.season == "3.28"
    again = library.BuildLibrary.load(lib_path, seed=False)
    saved = again.get(entry.id)
    assert saved is not None and saved.season == "3.28"
    assert saved.kind == "custom"


def test_api_add_build_keeps_selected_season(make_pob):
    server = _server()
    try:
        _post(server, "/api/season", {"game": "poe1", "season": "3.27"})
        code = pob.encode_pob_code(make_pob())
        made = _post(server, "/api/library/add", {"source": code, "name": "시즌 저장 테스트", "game": "poe1"})
        assert made["season"] == "3.27"
        rows = _get(server, "/api/builds?game=poe1&season=3.27")
        assert any(row["id"] == made["id"] for row in rows["builds"])
    finally:
        server.shutdown()
