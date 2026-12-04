"""시작 직후 멈춤(v1.5.1) 회귀 방지 테스트.

- 젬 태그 조회가 O(1) 인지(예전에는 젬마다 활성 젬 전체를 훑었다)
- 첫 화면이 패치노트 네트워크를 기다리지 않는지
- 패치노트 캐시·백그라운드 갱신
- 시작 진단 로그·전직 창 실패 기억
"""
from __future__ import annotations

import json
import time

import pytest

from conftest import make_pob_code
from poe_checker import datafiles, gui, naming, news, pob, startup, webapp


# ---------------------------------------------------------------------------
# 젬 태그 조회
# ---------------------------------------------------------------------------

def _brute_force_tags(name: str, game: str = datafiles.GAME_POE1):
    for key, tags in datafiles.active_gems(game).items():
        if naming.norm(key) == naming.norm(name):
            return tuple(tags)
    return ()


def test_gem_tag_map_matches_bruteforce():
    """색인 조회 결과가 예전 전체 순회 결과와 같아야 한다."""
    for game in datafiles.GAMES:
        for name in list(datafiles.active_gems(game))[:80]:
            assert pob._gem_tags(name, game) == _brute_force_tags(name, game)
    assert pob._gem_tags("Righteous Fire") == (
        "intelligence", "grants_active_skill", "spell", "area", "fire")


def test_gem_tag_map_is_cached():
    cache = pob._gem_tag_map
    cache.cache_clear()
    first = pob._gem_tags("Arc")
    assert cache.cache_info().hits == 0
    second = pob._gem_tags("ARC")
    assert second == first
    assert cache.cache_info().hits >= 1


def test_library_profiles_parse_once_per_build():
    """빌드 목록을 두 번 불러도 PoB XML 을 다시 파싱하지 않는다."""
    lib = webapp.AppState().library
    started = time.monotonic()
    rows = lib.rows("poe1")
    first = time.monotonic() - started
    started = time.monotonic()
    lib.rows("poe1")
    again = time.monotonic() - started
    assert rows and again <= max(0.05, first)


# ---------------------------------------------------------------------------
# 패치노트 — 첫 화면은 기다리지 않는다
# ---------------------------------------------------------------------------

def test_news_boot_returns_without_waiting_for_network(monkeypatch):
    state = webapp.AppState()
    started = time.monotonic()

    def slow_fetch(*args, **kwargs):
        time.sleep(3.0)
        return news.NewsFeed(refs=[])

    monkeypatch.setattr(news, "fetch_news", slow_fetch)
    payload = state.news(game="poe1", wait=0.2)
    elapsed = time.monotonic() - started
    assert elapsed < 1.5
    assert payload["loading"] is True
    assert payload["refs"] == []


def test_news_refresh_fills_feed_and_caches(monkeypatch, tmp_path):
    state = webapp.AppState()
    state.news_cache_file = tmp_path / "news-cache.json"
    ref = news.PatchNoteRef("3.30.0d 패치노트", "https://example.test/view-thread/1", "poe1",
                            "2026-11-29")
    monkeypatch.setattr(news, "fetch_news", lambda *a, **k: news.NewsFeed(refs=[ref, ]))
    payload = state.news(game="poe1", refresh=True)
    assert payload["refs"][0]["title"] == "3.30.0d 패치노트"
    assert payload["loading"] is False
    assert state.news_cache_file.exists()
    cached = json.loads(state.news_cache_file.read_text(encoding="utf-8"))
    assert cached["refs"][0]["url"] == "https://example.test/view-thread/1"

    # 새 상태(앱 재시작)에서도 디스크 캐시로 바로 보인다(네트워크 없이).
    other = webapp.AppState()
    other.news_cache_file = state.news_cache_file
    monkeypatch.setattr(news, "fetch_news", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    payload = other.news(game="poe1", wait=0.0)
    assert payload["refs"][0]["title"] == "3.30.0d 패치노트"


def test_news_raises_only_on_explicit_refresh(monkeypatch):
    state = webapp.AppState()
    monkeypatch.setattr(news, "fetch_news",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    with pytest.raises(webapp.ApiError):
        state.news(game="poe1", refresh=True)
    payload = state.news(game="poe1", wait=0.2)
    assert payload["refs"] == []
    assert payload["error"]


def test_warm_up_primes_library_profiles():
    state = webapp.AppState()
    state.warm_up()
    assert state.warm_event.is_set()
    assert len(state.library._profiles) >= len(state.library.builds) - 1


# ---------------------------------------------------------------------------
# 시작 진단
# ---------------------------------------------------------------------------

def test_startup_log_writes_lines(tmp_path):
    log = startup.StartupLog(tmp_path / "logs" / "startup.log")
    log.write("실행 시작", version="9.9.9")
    log.exception("테스트 예외", RuntimeError("boom"))
    body = (tmp_path / "logs" / "startup.log").read_text(encoding="utf-8")
    assert "실행 시작" in body and "version=9.9.9" in body
    assert "RuntimeError: boom" in body
    assert log.dump_threads("테스트") is not None
    assert "thread dump" in (tmp_path / "logs" / "startup.log").read_text(encoding="utf-8")


def test_native_failure_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(startup, "ui_state_path", lambda: tmp_path / "ui-state.json")
    assert startup.native_failed_recently() is False
    startup.note_native_failure("page-not-loaded")
    assert startup.native_failed_recently() is True
    startup.clear_native_failure()
    assert startup.native_failed_recently() is False


# ---------------------------------------------------------------------------
# 스모크(창 없이 서버·데이터 경로)
# ---------------------------------------------------------------------------

def test_smoke_passes(monkeypatch, tmp_path):
    monkeypatch.setenv("POE_CHECKER_HOME", str(tmp_path))
    monkeypatch.setattr(news, "fetch_news", lambda *a, **k: news.NewsFeed(refs=[]))
    assert gui.smoke() == 0
    report = json.loads((tmp_path / "logs" / "smoke.json").read_text(encoding="utf-8"))
    assert report["ok"] is True
    assert report["builds"] >= 30
    assert report["api"]["/api/builds?game=poe1"] < 2.0


def test_gui_flags_are_handled_before_cli(monkeypatch):
    """--browser/--window 은 CLI 파서로 넘어가지 않는다."""
    import main as entry

    called = {}

    def fake_launch(**kwargs):
        called.update(kwargs)
        return 0

    monkeypatch.setattr(gui, "launch", fake_launch)
    monkeypatch.setattr("sys.argv", ["exe", "--browser"])
    assert entry.main() == 0
    assert called == {"prefer_browser": True, "force_window": False}
    called.clear()
    monkeypatch.setattr("sys.argv", ["exe", "--window"])
    assert entry.main() == 0
    assert called == {"prefer_browser": False, "force_window": True}


def test_synthetic_build_parses_after_gem_lookup_change():
    profile = webapp.pob.load_build(make_pob_code(main="Righteous Fire"))
    assert profile.main_skill_names[0] == "Righteous Fire"


# ---------------------------------------------------------------------------
# 실행 경로(창·브라우저 선택)
# ---------------------------------------------------------------------------

class _FakeHandle:
    url = "http://127.0.0.1:1/"
    token = "t"

    def shutdown(self):
        pass


def _patch_launch(monkeypatch, tmp_path):
    monkeypatch.setattr(startup, "ui_state_path", lambda: tmp_path / "ui-state.json")
    monkeypatch.setattr(startup.LOG, "enabled", False, raising=False)
    monkeypatch.setattr(webapp, "start_server", lambda state=None: _FakeHandle())
    calls = {"native": 0, "browser": 0, "mini": 0}

    def native(url, state, **kwargs):
        calls["native"] += 1
        return True

    monkeypatch.setattr(gui, "_run_native_window", native)
    monkeypatch.setattr(gui.webbrowser, "open", lambda url: calls.__setitem__("browser", calls["browser"] + 1))
    monkeypatch.setattr(gui, "_mini_window", lambda url: calls.__setitem__("mini", calls["mini"] + 1) or True)
    return calls


def test_launch_skips_native_window_after_recent_failure(monkeypatch, tmp_path):
    calls = _patch_launch(monkeypatch, tmp_path)
    startup.note_native_failure("page-not-loaded")
    assert gui.launch() == 0
    assert calls == {"native": 0, "browser": 1, "mini": 1}


def test_launch_window_flag_forces_native_window(monkeypatch, tmp_path):
    calls = _patch_launch(monkeypatch, tmp_path)
    startup.note_native_failure("page-not-loaded")
    assert gui.launch(force_window=True) == 0
    assert calls["native"] == 1
    assert calls["browser"] == 0


def test_launch_browser_flag_skips_native_window(monkeypatch, tmp_path):
    calls = _patch_launch(monkeypatch, tmp_path)
    assert gui.launch(prefer_browser=True) == 0
    assert calls == {"native": 0, "browser": 1, "mini": 1}


def test_native_window_watchdog_switches_to_browser(monkeypatch, tmp_path):
    """대시보드가 안 뜨면(창 멈춤) 창을 닫고 브라우저로 넘어간다."""
    import sys
    import types

    from poe_checker import webapp as webapp_mod

    class FakeWindow:
        def __init__(self):
            self.destroyed = False

        def destroy(self):
            self.destroyed = True

    window = FakeWindow()
    fake = types.ModuleType("webview")
    fake.create_window = lambda *a, **k: window

    def fake_start(**_kwargs):
        # 감시 스레드가 창을 닫을 때까지 UI 루프처럼 붙잡고 있는다
        deadline = time.monotonic() + 5
        while not window.destroyed and time.monotonic() < deadline:
            time.sleep(0.01)

    fake.start = fake_start
    monkeypatch.setitem(sys.modules, "webview", fake)
    monkeypatch.setattr(startup, "LOG", startup.StartupLog(tmp_path / "startup.log"))
    monkeypatch.setattr(startup, "ui_state_path", lambda: tmp_path / "ui-state.json")
    opened = {}
    monkeypatch.setattr(gui.webbrowser, "open", lambda url: opened.__setitem__("url", url))

    state = webapp_mod.AppState()
    ok = gui._run_native_window("http://127.0.0.1:9/", state, ready_timeout=0.2,
                               browser_opened=opened)
    assert ok is False
    assert window.destroyed is True
    assert opened.get("url") == "http://127.0.0.1:9/"
    assert startup.native_failed_recently() is True
    # 감시 스레드가 덤프를 쓰기 전에 창 루프가 끝날 수 있다 — 잠깐 기다린다(CI 타이밍 완화).
    deadline = time.monotonic() + 3
    log = ""
    while time.monotonic() < deadline:
        log = (tmp_path / "startup.log").read_text(encoding="utf-8")
        if "thread dump" in log:
            break
        time.sleep(0.02)
    assert "thread dump" in log


def test_launch_opens_browser_when_native_falls_back(monkeypatch, tmp_path):
    calls = _patch_launch(monkeypatch, tmp_path)

    def native(url, state, **kwargs):
        calls["native"] += 1
        origin = kwargs.get("browser_opened")
        if isinstance(origin, dict):
            origin["done"] = True   # 감시 스레드가 이미 브라우저를 열었다
        return False

    monkeypatch.setattr(gui, "_run_native_window", native)
    assert gui.launch() == 0
    assert calls["native"] == 1
    assert calls["browser"] == 0   # 탭을 두 번 열지 않는다
    assert calls["mini"] == 1
