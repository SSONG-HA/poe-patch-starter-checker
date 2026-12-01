"""「고점 · 전환」 카드의 전체 페이로드 — 로드맵 + 고점 PoB + 비교 + 거래소 링크.

`webapp` 의 `/api/ceiling` 이 이 모듈을 부른다. 화면은 이 한 번의 응답으로
  · 3단계 타임라인(체크리스트 포함)
  · 스타터 PoB ↔ 고점 PoB 비교(DPS·EHP·젬·장비 교체)
  · 코어템 거래소 검색 링크
  · 파밍 추천 / 피해야 할 지도 모드
를 모두 그린다.
"""
from __future__ import annotations

import re
from functools import lru_cache


from . import ceiling, ceiling_pob, ceiling_roadmap, datafiles, guide, library, trade

_SLOT_ORDER = {
    "무기": 0, "보조 장비": 1, "투구": 2, "갑옷": 3, "장갑": 4, "장화": 5,
    "목걸이": 6, "반지": 7, "허리띠": 8, "플라스크": 9, "부적": 10, "접목": 11,
}


def _starter(build_id: str) -> library.BuildEntry | None:
    lib = library.BuildLibrary.load(datafiles.DATA_DIR / "starters.json", seed=False)
    return lib.get(build_id)


@lru_cache(maxsize=64)
def _starter_guide(build_id: str) -> guide.Guide | None:
    entry = _starter(build_id)
    if entry is None:
        return None
    try:
        return guide.build_guide(entry)
    except guide.GuideError:
        return None


def _active(items: list):
    return next((row for row in items if getattr(row, "active", False)), items[0] if items else None)


def _main_gems(made: guide.Guide | None) -> list[dict]:
    if made is None:
        return []
    skill_set = _active(made.skill_sets)
    links = getattr(skill_set, "links", []) or []
    link = next((row for row in links if row.is_main), links[0] if links else None)
    if link is None:
        return []
    return [
        {
            "name": gem.korean or gem.name,
            "en": gem.name,
            "level": gem.level or 0,
            "quality": gem.quality or 0,
            "support": bool(gem.support),
        }
        for gem in link.gems
    ]


def _items_by_slot(made: guide.Guide | None) -> dict[str, dict]:
    if made is None:
        return {}
    item_set = _active(made.item_sets)
    out: dict[str, dict] = {}
    for item in getattr(item_set, "items", []) or []:
        row = item.to_dict()
        slot = row.get("slot_ko") or row.get("slot") or ""
        slot = re.sub(r"\s*[12]$", "", slot).strip()
        if not slot or slot in out:
            continue
        out[slot] = row
    return out


def _slot_rank(slot: str) -> tuple[int, str]:
    for key, rank in _SLOT_ORDER.items():
        if slot.startswith(key):
            return rank, slot
    return 99, slot


def comparison(build_id: str) -> dict:
    info = ceiling_pob.info(build_id)
    starter_guide = _starter_guide(build_id)
    high_guide = ceiling_pob.guide_for(build_id)
    out: dict = {"available": False}

    if starter_guide is not None and high_guide is not None:
        gem_a = _main_gems(starter_guide)
        gem_b = _main_gems(high_guide)
        names_a = {gem["name"] for gem in gem_a}
        names_b = {gem["name"] for gem in gem_b}
        slots_a = _items_by_slot(starter_guide)
        slots_b = _items_by_slot(high_guide)
        changes = []
        for slot in sorted(set(slots_a) | set(slots_b), key=_slot_rank):
            row_a = slots_a.get(slot) or {}
            row_b = slots_b.get(slot) or {}
            title_a = row_a.get("title") or ""
            title_b = row_b.get("title") or ""
            if title_a == title_b:
                continue
            if slot.startswith("플라스크"):
                # 플라스크는 개수가 같으면 순서만 다른 경우가 많다 — 교체로 보지 않는다.
                flasks_a = {row["title"] for key, row in slots_a.items() if key.startswith("플라스크")}
                flasks_b = {row["title"] for key, row in slots_b.items() if key.startswith("플라스크")}
                if flasks_a == flasks_b:
                    continue
            changes.append(
                {
                    "slot": slot,
                    "from": title_a,
                    "to": title_b,
                    "from_kind": row_a.get("kind", ""),
                    "to_kind": row_b.get("kind", ""),
                    "to_base": row_b.get("subtitle", ""),
                }
            )
        out = {
            "available": True,
            "gems_out": [gem for gem in gem_a if gem["name"] not in names_b],
            "gems_in": [gem for gem in gem_b if gem["name"] not in names_a],
            "items": changes,
            "keystones_out": [k for k in starter_guide.keystones_ko if k not in high_guide.keystones_ko],
            "keystones_in": [k for k in high_guide.keystones_ko if k not in starter_guide.keystones_ko],
        }

    # 수치 비교 — ① PoB로 다시 계산한 값이 있으면 그것을, ② 없으면
    # PoB에 저장된 값이 지금 구성의 것일 때만 숫자로 보여 준다.
    computed = ceiling_pob.stats_for(build_id)
    if computed:
        start = computed.get("starter") or {}
        high = computed.get("high") or {}
        rows = []
        for label, key in (
            ("DPS", "dps_total"),
            ("유효 생명력", "ehp"),
            ("생명력", "life"),
            ("에너지 보호막", "es"),
            ("방어도", "armour"),
        ):
            val_a = (ceiling_pob.dps_of(start) if key == "dps_total" else float(start.get(key) or 0))
            val_b = (ceiling_pob.dps_of(high) if key == "dps_total" else float(high.get(key) or 0))
            if not val_a or not val_b:
                continue
            rows.append({
                "label": label,
                "starter": int(round(val_a)),
                "ceiling": int(round(val_b)),
                "ratio": round(val_b / val_a, 3) if val_a else None,
            })
        res_a = "/".join(str(int(round(float(start.get(k) or 0)))) for k in ("fire", "cold", "light"))
        res_b = "/".join(str(int(round(float(high.get(k) or 0)))) for k in ("fire", "cold", "light"))
        out["resists"] = {"starter": res_a, "ceiling": res_b}
        out["stats"] = rows
        out["stats_source"] = "pob"
        out["stats_note"] = "PoB로 두 구성을 다시 계산한 값입니다(제작자 저장 수치와 대조 통과)."
        out["kind"] = info.kind if info else ""
        out["identical"] = False
        if info is not None:
            out["ceiling_stats"] = dict(info.stats)
        return out

    rows = []
    stats_a = (starter_guide.stats if starter_guide else {}) or {}
    stats_b = (info.stats if info else {}) or {}
    valid_b = bool(info and info.stats_valid)
    valid_a = bool(starter_guide)

    def _num(value) -> float:
        try:
            number = float(value or 0.0)
        except (TypeError, ValueError):
            return 0.0
        return number if number == number and abs(number) != float("inf") else 0.0

    # (표시 이름, 스타터 PoB 키들, 고점 색인 키)
    spec = (
        ("DPS", ("FullDPS", "CombinedDPS", "TotalDPS"), "dps"),
        ("유효 생명력", ("TotalEHP",), "ehp"),
        ("생명력", ("Life",), "life"),
        ("에너지 보호막", ("EnergyShield",), "es"),
        ("방어도", ("Armour",), "armour"),
    )
    for label, keys, ceil_key in spec:
        val_a = _num(next((stats_a.get(key, 0.0) for key in keys if _num(stats_a.get(key))), 0.0))
        val_b = _num(stats_b.get(ceil_key))
        if not valid_a or not valid_b or not val_a or not val_b:
            continue
        rows.append(
            {
                "label": label,
                "starter": int(round(val_a)),
                "ceiling": int(round(val_b)),
                "ratio": round(val_b / val_a, 3) if val_a else None,
            }
        )
    out["stats"] = rows
    out["kind"] = info.kind if info else ""
    different = any(
        out.get(key) for key in ("gems_out", "gems_in", "items", "keystones_out", "keystones_in")
    )
    out["identical"] = (info.kind == "same" if info else False) or (
        not different and bool(info and info.stats_valid)
    )
    if not out["identical"] and not different and info is not None and info.kind == "internal":
        # 장비·젬은 그대로 두고 트리(패시브 스펙)만 바꾸는 고점 구성
        out["tree_note"] = (
            "장비·젬은 스타터와 같고 트리(패시브 스펙)만 다른 고점 구성입니다. "
            "「고점 PoB 가이드 보기」에서 패시브와 세트를 확인하세요."
        )
    out["stats_note"] = (
        ""
        if valid_b
        else "고점 구성은 PoB에서 세트를 바꾼 코드라 저장된 수치가 다른 구성 기준입니다. "
             "숫자는 PoB에서 「고점 PoB 코드 복사」로 열어 계산하세요."
    )
    if info is not None:
        out["ceiling_stats"] = dict(info.stats)
    return out


def _name_only(text: str) -> str:
    """`성운 (무기)` → `성운`."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", text or "").strip()


def trade_items(build_id: str, *, game: str | None = None) -> dict:
    plan = ceiling.plan_for(build_id)
    info = ceiling_pob.info(build_id)
    starter_guide = _starter_guide(build_id)
    high_guide = ceiling_pob.guide_for(build_id)
    pool: dict[str, dict] = {}
    for made in (starter_guide, high_guide):
        if made is None:
            continue
        item_set = _active(made.item_sets)
        for item in getattr(item_set, "items", []) or []:
            row = item.to_dict()
            for key in (row.get("name_ko"), row.get("title")):
                if key:
                    pool.setdefault(key, row)

    resolved_game = datafiles.normalize_game(game or (starter_guide.game if starter_guide else datafiles.GAME_POE1))
    league = trade.league(resolved_game)
    items = []
    if plan is None:
        return {"league": league.label, "league_id": league.league_id, "items": []}
    for core in plan.core:
        name = _name_only(core)
        hit = pool.get(name) or {}
        unique = (hit.get("kind") in ("unique", "relic")) if hit else True
        items.append(
            {
                "name": name,
                "detail": core,
                "cost": "",
                "kind": hit.get("kind", "unique"),
                "url": trade.search_url(league, name, unique=unique),
            }
        )
    # 코어템 외에 고점 PoB의 고유 아이템도 한 번에 볼 수 있게 붙인다.
    extras = []
    if high_guide is not None:
        item_set = _active(high_guide.item_sets)
        seen = {item["name"] for item in items}
        for item in getattr(item_set, "items", []) or []:
            row = item.to_dict()
            if row.get("kind") not in ("unique", "relic"):
                continue
            name = row.get("title") or row.get("name")
            if not name or name in seen:
                continue
            seen.add(name)
            extras.append(
                {
                    "name": name,
                    "detail": row.get("slot_ko") or row.get("slot") or "",
                    "kind": row.get("kind"),
                    "url": trade.search_url(league, name, unique=True),
                }
            )
    return {
        "league": league.label,
        "league_id": league.league_id,
        "items": items,
        "extras": extras,
        "ceiling_label": info.label if info else "",
    }


@lru_cache(maxsize=512)
def surface(build_id: str) -> dict:
    """카드 **겉면**(접힌 상태)에 바로 보일 요약 — v1.6.1.

    「고점 상세」를 펼치지 않아도 코어템 거래소 배지·예상 자본·전환 방향·
    체크리스트 총 개수를 카드에서 누를 수 있어야 한다는 지적을 반영한다.
    가이드(장비·젬)를 만들지 않고 큐레이션(plan·roadmap)만 읽으므로 목록 응답이
    느려지지 않는다.
    """
    plan = ceiling.plan_for(build_id)
    info = ceiling_pob.info(build_id)
    roadmap = ceiling_roadmap.roadmap_for(build_id)
    starter = _starter(build_id)
    game = datafiles.normalize_game(starter.game if starter else datafiles.GAME_POE1)
    league = trade.league_cached(game)
    costs: dict[str, str] = {}
    total = 0
    for stage in roadmap.get("stages", []) or []:
        total += sum(len(stage.get(key) or ()) for key in ("checks", "conditions", "items"))
        for item in stage.get("items") or []:
            if item.get("name") and item.get("cost"):
                costs.setdefault(item["name"], item["cost"])
    core = []
    for text in (plan.core if plan else ()):
        name = _name_only(text)
        core.append(
            {
                "name": name,
                "detail": text,
                "cost": costs.get(text, ""),
                "url": trade.search_url(league, name, unique=True),
            }
        )
    return {
        "core": core,
        "budget": ceiling_roadmap.pretty_cost(plan.budget) if plan else "",
        "target": plan.target if plan else "",
        "mode": plan.mode if plan else "",
        "mode_label": plan.mode_label if plan else "",
        "diff": plan.diff if plan else "",
        "checks_total": total,
        "league": league.label,
        "ceiling_kind": info.kind if info else "",
        "ceiling_label": info.label if info else "",
    }


def payload(build_id: str) -> dict:
    """카드 하나의 전체 정보."""
    plan = ceiling.plan_for(build_id)
    roadmap = ceiling_roadmap.roadmap_for(build_id)
    info = ceiling_pob.info(build_id)
    starter_guide = _starter_guide(build_id)
    if plan is None and info is None:
        raise KeyError(build_id)

    costs = {item["name"]: item.get("cost", "") for stage in roadmap.get("stages", []) for item in stage.get("items", [])}
    trade_block = trade_items(build_id)
    for item in trade_block.get("items", []):
        item["cost"] = costs.get(item["detail"], "") or items_cost(roadmap, item["name"])

    return {
        "build_id": build_id,
        "plan": plan.as_dict() if plan else {},
        "roadmap": roadmap,
        "ceiling": {
            "available": info is not None,
            **(info.as_dict() if info else {}),
            "guide_url": f"/api/guide?build_id={build_id}&variant=high" if info else "",
        },
        "starter": {
            "name": starter_guide.name if starter_guide else "",
            "level": starter_guide.level if starter_guide else None,
            "ascendancy": starter_guide.ascendancy_ko if starter_guide else "",
            "stats": {
                key: round(starter_guide.stats.get(key, 0.0))
                for key in ("FullDPS", "CombinedDPS", "TotalDPS", "TotalEHP", "Life", "EnergyShield", "Armour")
            } if starter_guide else {},
        },
        "compare": comparison(build_id),
        "trade": trade_block,
    }


def items_cost(roadmap: dict, name: str) -> str:
    for stage in roadmap.get("stages", []):
        for item in stage.get("items", []):
            if item.get("name") == name and item.get("cost"):
                return item["cost"]
    return ""
