"""한국 공식 거래소(poe.kakaogames.com) 검색 링크.

카드에 뜨는 코어템 배지를 누르면 그 아이템의 거래소 검색이 바로 열리도록 URL 을 만든다.

리그 이름은 고정하지 않는다(새 리그마다 바뀐다). 앱이 처음 링크를 만들 때
`/api/trade/data/leagues`(PoE1) · `/api/trade2/data/leagues`(PoE2) 에서 읽어
`POE_CHECKER_HOME/trade-leagues.json` 에 일주일간 저장하고, 네트워크가 없으면
마지막으로 확인한 리그(없으면 스탠다드)로 링크한다.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from . import datafiles

HOST = "https://poe.kakaogames.com"
_API = {
    datafiles.GAME_POE1: "/api/trade/data/leagues",
    datafiles.GAME_POE2: "/api/trade2/data/leagues",
}
_SEARCH = {
    datafiles.GAME_POE1: "/trade/search/",
    # PoE2 거래소는 경로에 게임 구분(poe2)이 한 번 더 들어간다:
    #   https://poe.kakaogames.com/trade2/search/poe2/<리그>
    datafiles.GAME_POE2: "/trade2/search/poe2/",
}
# 앱이 다루는 시즌의 리그(3.30 Covens of Umbra · 0.5 Runes of Aldur).
# 거래소 목록에 이 리그가 남아 있으면 그 리그를 쓰고, 목록에서 사라지면(새 리그 시작)
# 거래소가 알려 준 첫 리그로 넘어간다 — 오래된 리그로 보내지 않는다.
_PREFERRED = {
    datafiles.GAME_POE1: "covens",
    datafiles.GAME_POE2: "runes of aldur",
}
# 네트워크가 없을 때 쓰는 기본값(위 시즌 리그)
_FALLBACK = {
    datafiles.GAME_POE1: ("Covens", "마녀단"),
    datafiles.GAME_POE2: ("Runes of Aldur", "알두르의 룬"),
}
_CACHE_MAX_AGE = 7 * 24 * 3600


@dataclass(frozen=True)
class League:
    game: str
    league_id: str
    label: str

    @property
    def search_base(self) -> str:
        return HOST + _SEARCH.get(self.game, _SEARCH[datafiles.GAME_POE1])


def _cache_path() -> Path:
    base = os.environ.get("POE_CHECKER_HOME")
    root = Path(base) if base else Path.home() / ".poe-patch-starter-checker"
    return root / "trade-leagues.json"


def _read_cache() -> dict:
    path = _cache_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if time.time() - float(payload.get("_saved", 0)) > _CACHE_MAX_AGE:
        return {}
    return payload


def _write_cache(payload: dict) -> None:
    path = _cache_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**payload, "_saved": time.time()}, ensure_ascii=False),
                        encoding="utf-8")
    except OSError:
        pass


def _fetch_list(game: str) -> list[tuple[str, str]] | None:
    """거래소가 알려 준 리그 목록(현재 시즌이 맨 앞)."""
    key = datafiles.normalize_game(game)
    url = HOST + _API.get(key, _API[datafiles.GAME_POE1])
    request = urllib.request.Request(url, headers={"User-Agent": "PoE-Patch-Starter-Checker"})
    try:
        with urllib.request.urlopen(request, timeout=6) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 - 네트워크·형식 오류는 기본값으로 넘어간다
        return None
    realm = "poe2" if key == datafiles.GAME_POE2 else "pc"
    rows: list[tuple[str, str]] = []
    for row in payload.get("result") or []:
        if row.get("realm") and row.get("realm") != realm:
            continue
        league_id = (row.get("id") or "").strip()
        if not league_id or league_id.lower().startswith(("hardcore", "hc ", "ruthless")):
            continue
        rows.append((league_id, (row.get("text") or league_id)))
    return rows or None


def _pick(game: str, rows: list[tuple[str, str]]) -> tuple[str, str] | None:
    """앱이 다루는 시즌 리그가 목록에 남아 있으면 그것, 없으면 목록의 첫 리그."""
    wanted = _PREFERRED.get(datafiles.normalize_game(game), "")
    for league_id, label in rows:
        if wanted and league_id.casefold() == wanted:
            return league_id, label
    return rows[0] if rows else None


def league(game: str = datafiles.GAME_POE1) -> League:
    key = datafiles.normalize_game(game)
    cache = _read_cache()
    rows = [tuple(row) for row in (cache.get(key) or []) if row]
    picked = _pick(key, rows)
    if picked is None:
        fetched = _fetch_list(key)
        if fetched:
            rows = fetched
            cache[key] = [list(row) for row in fetched]
            _write_cache(cache)
            picked = _pick(key, rows)
    if picked:
        return League(key, picked[0], picked[1])
    league_id, label = _FALLBACK.get(key, _FALLBACK[datafiles.GAME_POE1])
    return League(key, league_id, label)


def league_cached(game: str = datafiles.GAME_POE1) -> League:
    """저장된 리그 목록만 보고 정한다 — 목록 응답을 네트워크로 늦추지 않는다(v1.6.1).

    카드 겉면의 거래소 배지는 목록 API 한 번에서 만들어야 해서, 캐시가 비었을 때
    거래소를 부르면 첫 화면이 그만큼 멈춘다. 캐시가 없으면 기본값(현재 시즌 리그)으로
    링크하고, 상세를 열 때 `league()` 가 목록을 받아 다음부터 정확해진다.
    """
    key = datafiles.normalize_game(game)
    cache = _read_cache()
    rows = [tuple(row) for row in (cache.get(key) or []) if row]
    picked = _pick(key, rows)
    if picked:
        return League(key, picked[0], picked[1])
    league_id, label = _FALLBACK.get(key, _FALLBACK[datafiles.GAME_POE1])
    return League(key, league_id, label)


def search_url(league: League, name: str, *, unique: bool = True) -> str:
    """아이템 이름 하나로 거래소 검색 URL 을 만든다.

    고유 아이템은 `name`(고유 이름), 일반 아이템은 `type`(베이스 이름)으로 찾는다.
    한국 거래소는 두 값 모두 게임 안의 한국어 표기를 쓴다.
    """
    name = (name or "").strip()
    if not name:
        return ""
    query = {
        "query": {
            "status": {"option": "online"},
            ("name" if unique else "type"): name,
            "stats": [{"type": "and", "filters": []}],
        },
        "sort": {"price": "asc"},
    }
    return f"{league.search_base}{quote(league.league_id)}?q={quote(json.dumps(query, ensure_ascii=False))}"
