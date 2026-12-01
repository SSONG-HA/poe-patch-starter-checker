"""v2.1.0 — 구간별 PoB 세트 지도 · 초보 눈높이 양식 · Google Drive(Docs) 업로드."""
from __future__ import annotations

import json
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from poe_checker import ai_guide, datafiles, gdrive, guide as guide_mod, library, pob_stages, webapp

STARTERS = datafiles.DATA_DIR / "starters.json"
MULTI = "dominating-blow-guardian"      # 액트별 + Midgame + Endgame 세트가 모두 있는 PoB
SINGLE = "poison-holy-relic-necro"       # 세트가 하나뿐인 PoB


def _lib() -> library.BuildLibrary:
    return library.BuildLibrary.load(STARTERS, seed=False)


def _state() -> webapp.AppState:
    return webapp.AppState(_lib())


# ---------------------------------------------------------------------------
# 구간별 PoB 세트 지도
# ---------------------------------------------------------------------------

def test_stage_map_splits_act_sets_and_names_them():
    lib = _lib()
    made = guide_mod.build_guide(lib.get(MULTI))
    stage_map = webapp.AppState(lib)._ai_stages(lib.get(MULTI))
    assert stage_map["single_set"] is False
    keys = [row["key"] for row in stage_map["stages"]]
    assert keys == ["act1", "act2", "mapping", "midgame", "endgame"]
    act1 = stage_map["stages"][0]
    assert "Level 1-12" in act1["names"]["tree"]
    assert act1["pob_label"] == "스타터 PoB"
    # PoB에 실제 있는 세트 제목만 쓴다
    titles = {spec.title for spec in made.specs}
    for row in stage_map["stages"]:
        for title in row["names"]["tree"]:
            assert title in titles or title == "기본 세트"


def test_stage_map_uses_ceiling_active_set_for_endgame():
    lib = _lib()
    stage_map = webapp.AppState(lib)._ai_stages(lib.get(MULTI))
    endgame = stage_map["stages"][-1]
    assert endgame["pob_label"] == "고점 PoB"
    assert endgame["pob_link"].startswith("https://pobb.in/")
    assert "Endgame 1h/Shield" in endgame["names"]["tree"]
    assert stage_map["ceiling"]["set_title"] == "Endgame 1h/Shield"
    assert "같은 PoB 안의" in endgame["note"]


def test_single_set_pob_tells_beginner_to_follow_priority_table():
    lib = _lib()
    stage_map = webapp.AppState(lib)._ai_stages(lib.get(SINGLE))
    assert stage_map["single_set"] is True
    notes = " ".join(row["note"] for row in stage_map["stages"][:4])
    assert "최종 단일 세트" in notes
    assert "패시브 1·2·3순위" in notes


def test_prompt_carries_stage_table_glossary_and_beginner_rules():
    lib = _lib()
    made = guide_mod.build_guide(lib.get(MULTI))
    stage_map = webapp.AppState(lib)._ai_stages(lib.get(MULTI))
    prompt = ai_guide.build_prompt(made, None, stage_map)
    assert "## 구간별 PoB 세트 지도" in prompt
    assert "| 액트 1~3 | 스타터 PoB" in prompt
    assert "| 고점 전환 | 고점 PoB" in prompt
    assert "트리 'Level 1-12'" in prompt
    assert "⚠️ 초보 주의사항 (여기서 많이 막힙니다)" in prompt
    assert "CDR: 재사용 대기시간 회복" in prompt
    assert "PoB(Path of Building)에서 세트 여는 법" in prompt
    # v2.1.0 7절 양식
    assert "## 0. 30초 전체 로드맵 요약" in prompt
    assert "## 6. 금지 맵 모드" in prompt


def test_prompt_adds_single_set_instruction():
    lib = _lib()
    made = guide_mod.build_guide(lib.get(SINGLE))
    stage_map = webapp.AppState(lib)._ai_stages(lib.get(SINGLE))
    prompt = ai_guide.build_prompt(made, None, stage_map)
    assert "세트가 1개뿐인 PoB입니다" in prompt


def test_stage_for_alias_still_available_on_webapp():
    assert webapp.stage_for("Act 4-5") == "act2"
    assert pob_stages.stage_for("Lvl 12") == "act1"


# ---------------------------------------------------------------------------
# 프롬프트 양식 버전 — 옛 캐시를 새 양식으로 보여 주지 않는다
# ---------------------------------------------------------------------------

def _write_cache(build_id: str, season: str, *, version: int | None) -> Path:
    path = ai_guide.cache_path(build_id, season)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "build_id": build_id,
        "season": season,
        "build_name": "테스트",
        "model": "gemini-test",
        "created_at": "2026-12-01T10:00:00",
        "content": "# 가이드",
    }
    if version is not None:
        payload["prompt_version"] = version
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def test_old_cache_is_ignored_and_new_cache_is_used():
    _write_cache("build-a", "3.30", version=None)
    assert ai_guide.load_cached("build-a", "3.30") is None
    _write_cache("build-a", "3.30", version=ai_guide.PROMPT_VERSION)
    cached = ai_guide.load_cached("build-a", "3.30")
    assert cached is not None and cached.content == "# 가이드"


def test_docs_html_keeps_tables_and_headings():
    generation = ai_guide.Generation(
        content="# 1. 개요\n\n| 항목 | 값 |\n| --- | --- |\n| 화력 | 1,000 |\n\n**굵게**",
        model="gemini-test", created_at="2026-12-01T10:00:00", build_id="b", season="3.30",
        build_name="중독 신성한 유물",
    )
    html = ai_guide.render_docs_html(generation)
    assert "<h1>" in html and "<table>" in html and "<strong>굵게</strong>" in html
    assert "중독 신성한 유물" in ai_guide.docs_title(generation)


# ---------------------------------------------------------------------------
# Google Drive — 클라이언트 · OAuth · 업로드(모두 mock 기반)
# ---------------------------------------------------------------------------

CLIENT_ID = "1234567890-abcdefg.apps.googleusercontent.com"
CLIENT_SECRET = "GOCSPX-test-secret-value"


def test_save_client_from_json_and_validation():
    text = json.dumps({"installed": {"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
                                     "project_id": "test-project"}})
    saved = gdrive.save_client(text=text)
    assert saved["configured"] is True
    assert CLIENT_SECRET not in json.dumps(saved)  # 화면·API 로 시크릿을 돌려주지 않는다
    assert gdrive.load_client()["project_id"] == "test-project"
    assert "…" in saved["client_hint"]

    with pytest.raises(gdrive.DriveError):
        gdrive.save_client(client_id="not-a-google-client", client_secret=CLIENT_SECRET)
    with pytest.raises(gdrive.DriveError):
        gdrive.save_client(text="not json")


def test_authorize_url_has_pkce_and_offline_scope():
    url = gdrive.authorize_url(CLIENT_ID, "http://127.0.0.1:8080/oauth2callback",
                              state="st", challenge="ch")
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
    assert query["client_id"] == CLIENT_ID
    assert query["code_challenge_method"] == "S256"
    assert query["access_type"] == "offline"
    assert "drive.file" in query["scope"]


def test_connect_loopback_stores_token(monkeypatch):
    gdrive.save_client(client_id=CLIENT_ID, client_secret=CLIENT_SECRET)

    def fake_request(url, *, data=None, headers=None, method=None, timeout=60):
        if url.startswith(gdrive.TOKEN_ENDPOINT):
            body = json.dumps({"access_token": "at-1", "refresh_token": "rt-1",
                               "expires_in": 3600, "scope": "scope"}).encode()
            return 200, body
        if url.startswith(gdrive.USERINFO_ENDPOINT):
            return 200, json.dumps({"email": "me@example.com"}).encode()
        return 404, b"{}"

    monkeypatch.setattr(gdrive, "_request", fake_request)
    seen: dict = {}

    def opener(url: str) -> bool:
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        seen.update(query)
        callback = f"{query['redirect_uri']}?code=auth-code&state={query['state']}"
        urllib.request.urlopen(callback, timeout=5).read()
        return True

    status = gdrive.connect(timeout=10, open_browser=opener)
    assert status["connected"] is True
    assert status["email"] == "me@example.com"
    assert seen["code_challenge_method"] == "S256"
    token = gdrive.load_token()
    assert token["refresh_token"] == "rt-1"
    assert token["access_token"] == "at-1"


def test_connect_rejects_wrong_state(monkeypatch):
    gdrive.save_client(client_id=CLIENT_ID, client_secret=CLIENT_SECRET)
    monkeypatch.setattr(gdrive, "_request", lambda *a, **k: (500, b"{}"))

    def opener(url: str) -> bool:
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        callback = f"{query['redirect_uri']}?code=abc&state=forged"
        urllib.request.urlopen(callback, timeout=5).read()
        return True

    with pytest.raises(gdrive.DriveError) as excinfo:
        gdrive.connect(timeout=10, open_browser=opener)
    assert "보안 값" in str(excinfo.value)


def _fresh_token() -> dict:
    token = {
        "access_token": "at-upload",
        "refresh_token": "rt-upload",
        "expiry": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(timespec="seconds"),
        "email": "me@example.com",
    }
    gdrive.save_token(token)
    return token


def test_upload_html_uses_multipart_and_docs_mime(monkeypatch):
    _fresh_token()
    captured: dict = {}

    def fake_request(url, *, data=None, headers=None, method=None, timeout=60):
        captured["url"] = url
        captured["data"] = data
        captured["headers"] = headers
        body = json.dumps({"id": "doc-1", "name": "문서",
                           "webViewLink": "https://docs.google.com/document/d/doc-1/edit"}).encode()
        return 200, body

    monkeypatch.setattr(gdrive, "_request", fake_request)
    result = gdrive.upload_html("제목", "<html><body><h1>가이드</h1></body></html>")
    assert result["link"] == "https://docs.google.com/document/d/doc-1/edit"
    assert "uploadType=multipart" in captured["url"]
    assert "multipart/related; boundary=" in captured["headers"]["Content-Type"]
    body = captured["data"].decode("utf-8")
    assert '"mimeType": "application/vnd.google-apps.document"' in body
    assert "text/html" in body
    assert "가이드" in body


def test_upload_creates_folder_when_missing(monkeypatch):
    _fresh_token()
    calls: list[dict] = []

    def fake_request(url, *, data=None, headers=None, method=None, timeout=60):
        calls.append({"url": url, "method": method, "data": data})
        if "/upload/drive/v3/files" in url:
            return 200, json.dumps({"id": "doc-2", "webViewLink": "https://docs.google.com/document/d/doc-2/edit"}).encode()
        if method == "POST":
            return 200, json.dumps({"id": "folder-1", "name": "PoE 가이드"}).encode()
        return 200, json.dumps({"files": []}).encode()

    monkeypatch.setattr(gdrive, "_request", fake_request)
    result = gdrive.upload_html("제목", "<html></html>", folder_name="PoE 가이드")
    assert result["folder"] == "PoE 가이드"
    assert any("/upload/drive/v3/files" in row["url"] for row in calls)
    body = [row for row in calls if row["url"].startswith(gdrive.UPLOAD_FILES)][0]["data"].decode()
    assert '"parents": ["folder-1"]' in body


def test_upload_refreshes_expired_token(monkeypatch):
    gdrive.save_client(client_id=CLIENT_ID, client_secret=CLIENT_SECRET)
    gdrive.save_token({"access_token": "old", "refresh_token": "rt-old",
                       "expiry": "2020-01-01T00:00:00+00:00"})
    seen_headers: list[dict] = []

    def fake_request(url, *, data=None, headers=None, method=None, timeout=60):
        if url.startswith(gdrive.TOKEN_ENDPOINT):
            return 200, json.dumps({"access_token": "fresh", "expires_in": 3600}).encode()
        seen_headers.append(dict(headers or {}))
        return 200, json.dumps({"id": "doc-3", "webViewLink": "https://docs.google.com/document/d/doc-3/edit"}).encode()

    monkeypatch.setattr(gdrive, "_request", fake_request)
    gdrive.upload_html("제목", "<html></html>")
    assert seen_headers[0]["Authorization"] == "Bearer fresh"


def test_status_and_disconnect():
    assert gdrive.status()["connected"] is False
    gdrive.save_client(client_id=CLIENT_ID, client_secret=CLIENT_SECRET)
    _fresh_token()
    status = gdrive.status()
    assert status["configured"] is True and status["connected"] is True
    assert CLIENT_SECRET not in json.dumps(status)
    gdrive.clear_token(revoke=False)
    assert gdrive.status()["connected"] is False


# ---------------------------------------------------------------------------
# 웹 API
# ---------------------------------------------------------------------------

@pytest.fixture
def handle():
    server = webapp.make_server(webapp.AppState(_lib()), port=0)
    thread = threading.Thread(target=server.httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        thread.join(timeout=5)


def _call(server, path: str, body: dict | None = None) -> tuple[int, dict]:
    headers = {"X-App-Token": server.token, "Content-Type": "application/json"}
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(server.url.rstrip("/") + path, data=data, headers=headers,
                                 method="GET" if body is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_api_google_status_and_client(handle):
    status, data = _call(handle, "/api/google")
    assert status == 200 and data["google"]["connected"] is False
    status, data = _call(handle, "/api/google/client", {"client_id": "bad"})
    assert status == 400 and "googleusercontent" in data["error"]
    text = json.dumps({"installed": {"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET}})
    status, data = _call(handle, "/api/google/client", {"client_json": text})
    assert status == 200 and data["google"]["configured"] is True


def test_api_ai_guide_carries_stage_map(handle):
    status, data = _call(handle, f"/api/ai-guide?build_id={MULTI}")
    assert status == 200
    stages = data["stages"]
    assert [row["key"] for row in stages["stages"]] == ["act1", "act2", "mapping", "midgame", "endgame"]
    assert stages["stages"][-1]["pob_label"] == "고점 PoB"


def test_api_drive_upload_requires_guide(handle):
    status, data = _call(handle, "/api/ai-guide/drive", {"build_id": MULTI})
    assert status == 409
    assert "AI 가이드" in data["error"]


def test_api_drive_upload_creates_doc(handle, monkeypatch):
    build = handle.state.library.get(MULTI)
    season = "3.30"
    _write_cache(build.id, season, version=ai_guide.PROMPT_VERSION)
    captured: dict = {}

    def fake_upload(title, html_text, *, folder_name="", folder_id="", access=None):
        captured.update({"title": title, "html": html_text, "folder": folder_name})
        return {"id": "doc-9", "name": title, "link": "https://docs.google.com/document/d/doc-9/edit",
                "folder": folder_name}

    monkeypatch.setattr(gdrive, "upload_html", fake_upload)
    status, data = _call(handle, "/api/ai-guide/drive", {"build_id": MULTI, "folder": "PoE 가이드"})
    assert status == 200
    assert data["link"].endswith("/edit")
    assert "지배의 맹타" in captured["title"]
    assert "<html" in captured["html"].lower()
    assert captured["folder"] == "PoE 가이드"
