"""코어템 예상 비용 — 실제 시세가 없으면 지어내지 않는다 (v3.1.0).

시세는 poe.ninja 공개 API 에서 읽는다.

    GET https://poe.ninja/api/data/itemoverview?league=<리그>&type=UniqueArmour
    GET https://poe.ninja/api/data/currencyoverview?league=<리그>&type=Currency

한 번 받아 `POE_CHECKER_HOME/prices.json` 에 6시간 저장하고, 리그·아이템 이름으로
다시 쓴다. 네트워크가 없거나 API 가 응답하지 않으면 **숫자를 만들지 않고**

    「시세 미조회 (거래소 확인 필요)」

로 표시한다. 아이템마다 한국 거래소 검색 링크를 함께 주므로 사용자가 바로 확인할 수 있다.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import datafiles, korean, naming, trade

_NINJA = "https://poe.ninja/api/data"
_TYPES = ("UniqueArmour", "UniqueWeapon", "UniqueAccessory", "UniqueJewel", "UniqueFlask")
_TTL = 6 * 3600
UA = "PoE-Patch-Starter-Checker/3.1"


@dataclass
class Price:
    chaos: float | None = None
    divine: float | None = None

    @property
    def known(self) -> bool:
        return self.chaos is not None


def _cache_path() -> Path:
    base = os.environ.get("POE_CHECKER_HOME")
    root = Path(base) if base else Path.home() / ".poe-patch-starter-checker"
    return root / "prices.json"


def _read_cache() -> dict:
    try:
        return json.loads(_cache_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _write_cache(payload: dict) -> None:
    path = _cache_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _get_json(url: str, timeout: float = 3.0) -> dict | None:
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 - 네트워크·형식 오류는 '미조회'로
        return None


def _fetch(league_id: str) -> dict:
    """리그의 고유 아이템 시세 + 신성한 오브 환율. 실패하면 빈 표."""
    prices: dict[str, list] = {}
    failed = 0
    for kind in _TYPES:
        payload = _get_json(f"{_NINJA}/itemoverview?league={league_id}&type={kind}")
        if payload is None:
            failed += 1
            if failed >= 1:
                break  # 네트워크가 없으면 나머지도 같다 — 화면을 기다리게 하지 않는다
            continue
        for line in payload.get("lines") or []:
            name = (line.get("name") or "").strip()
            chaos = line.get("chaosValue")
            if not name or chaos is None:
                continue
            entry = prices.setdefault(naming.norm(name), [float(chaos), name])
            if float(chaos) < entry[0]:
                entry[0] = float(chaos)
    divine_rate = None
    if prices:
        payload = _get_json(f"{_NINJA}/currencyoverview?league={league_id}&type=Currency")
        for line in (payload or {}).get("lines") or []:
            if (line.get("currencyTypeName") or "").lower() == "divine orb":
                value = line.get("chaosEquivalent")
                if value:
                    divine_rate = float(value)
                    break
    return {"prices": prices, "divine_rate": divine_rate, "saved": time.time()}


def _table(game: str, *, refresh: bool = False) -> dict:
    league = trade.league_cached(game)
    cache = _read_cache()
    row = cache.get(league.league_id) or {}
    ttl = _TTL if (row.get("prices") or {}) else 600  # 빈 결과는 10분만 기억한다
    fresh = row and (time.time() - float(row.get("saved", 0)) < ttl)
    if fresh and not refresh:
        return row
    fetched = _fetch(league.league_id)
    cache[league.league_id] = fetched
    _write_cache(cache)
    return fetched


def estimate(names: list[str], game: str = datafiles.GAME_POE1, *, refresh: bool = False) -> dict:
    """고유 장비 이름들 → 아이템별 시세 + 합계(모르면 미조회)."""
    key_game = datafiles.normalize_game(game)
    league = trade.league_cached(key_game)
    if key_game != datafiles.GAME_POE1:
        return {
            "status": "unknown",
            "league": {"id": league.league_id, "label": league.label},
            "items": [],
            "total_chaos": None,
            "total_divine": None,
            "divine_rate": None,
            "note": "PoE2 시세는 아직 연결하지 않았습니다 — 거래소에서 직접 확인해 주세요.",
        }
    table = _table(key_game, refresh=refresh)
    prices: dict = table.get("prices") or {}
    divine_rate = table.get("divine_rate")

    rows: list[dict] = []
    total = 0.0
    known = 0
    for name in dict.fromkeys(names):
        hit = prices.get(naming.norm(name))
        chaos = hit[0] if hit else None
        if chaos is not None:
            known += 1
            total += chaos
        rows.append({
            "name": name,
            "name_ko": korean.translate_name(key_game, name) or name,
            "chaos": round(chaos, 1) if chaos is not None else None,
            "divine": round(chaos / divine_rate, 2) if (chaos is not None and divine_rate) else None,
            "known": chaos is not None,
            "label": (f"{chaos:,.0f} 카오스" if chaos is not None else "시세 미조회"),
            "search_url": trade.search_url(league, korean.translate_name(key_game, name) or name),
        })
    if known == 0:
        status = "unknown"
        note = ("poe.ninja 시세를 지금 불러오지 못했습니다 — 아이템별 「거래소」 링크에서 "
                "직접 확인해 주세요(숫자를 지어내지 않습니다).")
    elif known < len(rows):
        status = "partial"
        note = "일부 아이템만 시세를 확인했습니다 — 나머지는 거래소에서 확인해 주세요."
    else:
        status = "priced"
        note = "poe.ninja 시세 합계입니다(리그 시작 직후에는 값이 비쌀 수 있습니다)."
    return {
        "status": status,
        "league": {"id": league.league_id, "label": league.label},
        "items": rows,
        "total_chaos": round(total, 1) if known else None,
        "total_divine": round(total / divine_rate, 2) if (known and divine_rate) else None,
        "divine_rate": divine_rate,
        "known": known,
        "total_items": len(rows),
        "note": note,
    }
