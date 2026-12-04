"""내장 로컬 웹 대시보드 — HTTP 서버 + JSON API.

tkinter 대신 브라우저(또는 pywebview 창)에서 그리는 UI 를 위해,
127.0.0.1 의 임시 포트에 스레드 HTTP 서버를 띄우고 `poe_checker` 의
핵심 모듈(news·patchnotes·analysis·buffs·recommend·guide·library·catalog·
pob·report·datafiles)을 그대로 API 로 노출한다.

pywebview 는 여기서 import 하지 않는다(gui.py 가 담당). CLI·pytest 는
pywebview 없이 이 모듈만으로 동작한다.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import secrets
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import (
    APP_NAME,
    APP_TITLE,
    __version__,
    ai_guide,
    analysis,
    badges as badges_mod,
    catalog,
    ceiling,
    ceiling_pob,
    ceiling_report,
    ceiling_roadmap,
    datafiles,
    gdrive,
    guide as guide_mod,
    korean,
    library as library_mod,
    live_sync,
    news,
    patchnotes,
    pob,
    pob_stages,
    recommend,
    report,
    seasons as seasons_mod,
    skilldb,
    startup,
    wizard,
)
from .pob_stages import STAGE_HINTS as _STAGE_HINTS
from .pob_stages import STAGE_LABELS as _STAGE_LABELS
from .pob_stages import STAGE_ORDER as _STAGE_ORDER
from .pob_stages import stage_for

WEB_DIR = datafiles.DATA_DIR / "web"
_TOKEN_PLACEHOLDER = "__APP_TOKEN__"
_VERSION_PLACEHOLDER = "__APP_VERSION__"
STATIC_FILES = {
    "index.html": "text/html; charset=utf-8",
    "styles.css": "text/css; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
    "wizard.js": "text/javascript; charset=utf-8",
    "wizard.css": "text/css; charset=utf-8",
    "favicon.svg": "image/svg+xml",
}
MAX_BODY = 32 * 1024 * 1024
NEWS_TTL = 600.0
# 부팅 화면은 패치노트 목록을 네트워크에서 기다리지 않는다(디스크 캐시·백그라운드 갱신).
# 사용자가 직접 '새로고침'을 누른 경우에만 조금 더 기다린다.
NEWS_WAIT_BOOT = 2.0
NEWS_WAIT_REFRESH = 25.0

# 스킬 젬 소켓 도트 색
_SOCKET_COLORS = {"strength": "red", "dexterity": "green", "intelligence": "blue"}

# 가이드 스킬/장비/트리 세트 → 빌드업 단계 (v1.6.1: 액트 1~3 / 액트 4~10 / 캠페인 / 초반 맵핑 / 엔드게임)
# v2.1.0 부터 규칙은 `pob_stages` 에 있고, 여기서는 화면 페이로드용 이름만 가져다 쓴다.


class ApiError(RuntimeError):
    """API 400 응답으로 돌려줄 사용자 오류."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------------------
# 표시용 페이로드
# ---------------------------------------------------------------------------

def _korean(game: str, section: str, name: str) -> str:
    try:
        label = datafiles.korean_name(game, section, name)
    except Exception:  # pragma: no cover - 데이터 누락 방어
        label = ""
    if label and label != name:
        return label
    # poedb 색인에 없으면 kor-patch 사전에서 찾는다(직업·전직·젬·키스톤·유니크).
    try:
        label = korean.translate_name(game, name)
    except Exception:  # pragma: no cover
        label = ""
    return label if label and label != name else ""


_TAG_SECTIONS = (
    ("skill", "주력 스킬", "gems"),
    ("support", "서포트 젬", "gems"),
    ("unique", "유니크", "uniques"),
    ("ascendancy", "전직", "ascendancies"),
    ("keystone", "키스톤", "keystones"),
)


def _socket_color(tags) -> str:
    for key, color in _SOCKET_COLORS.items():
        if key in tags:
            return color
    return "white"


def _hit_score(hit) -> float:
    if hit.is_nerf:
        worst = hit.entry.signal.worst_delta
        return float(worst.benefit_pct) if worst else 0.0
    return float(hit.entry.signal.score or 0.0)


def _tag_section(entity_kind: str) -> str:
    return {
        "main_skill": "gems",
        "secondary_skill": "gems",
        "support": "gems",
        "unique": "uniques",
        "ascendancy": "ascendancies",
        "keystone": "keystones",
    }.get(entity_kind, "gems")


def _name_pairs(verdict) -> list[tuple[str, str]]:
    """판정 문구(영문 이름이 섞인 문장)를 한국어로 바꿀 (영문, 한국어) 목록."""
    profile = verdict.profile
    game = profile.game
    names: dict[str, str] = {}
    for hit in verdict.hits:
        ko = _korean(game, _tag_section(hit.entity_kind), hit.entity_name)
        if ko:
            names[hit.entity_name] = ko
        if hit.alias:
            ko_alias = _korean(game, "gems", hit.alias) or _korean(game, "uniques", hit.alias)
            if ko_alias:
                names[hit.alias] = ko_alias
    for gem_name in profile.main_skill_names + profile.support_names:
        ko = _korean(game, "gems", gem_name)
        if ko:
            names[gem_name] = ko
    for unique in profile.uniques:
        ko = _korean(game, "uniques", unique)
        if ko:
            names[unique] = ko
    for key in profile.keystones:
        ko = _korean(game, "keystones", key)
        if ko:
            names[key] = ko
    if profile.ascendancy:
        ko = _korean(game, "ascendancies", profile.ascendancy)
        if ko:
            names[profile.ascendancy] = ko
    return sorted(names.items(), key=lambda pair: -len(pair[0]))


def _localize(text: str, pairs: list[tuple[str, str]]) -> str:
    """이미 만들어진 안내 문장 안의 영문 고유명만 한국어로 바꾼다."""
    out = text or ""
    for english, korean in pairs:
        if english and english in out:
            out = out.replace(english, korean)
    return out


def _hit_payload(hit, game: str = datafiles.GAME_POE1) -> dict:
    section = {
        "main_skill": "gems",
        "secondary_skill": "gems",
        "support": "gems",
        "unique": "uniques",
        "ascendancy": "ascendancies",
        "keystone": "keystones",
    }.get(hit.entity_kind, "gems")
    direction_label = {
        "buff": "상향",
        "nerf": "너프",
        "mixed": "혼합 조정",
        "neutral": "변경",
    }.get(hit.direction, hit.direction)
    return {
        "kind": hit.kind_label,
        "entity_kind": hit.entity_kind,
        "name": hit.entity_name,
        "korean": _korean(game, section, hit.entity_name),
        "alias": hit.alias,
        "direction": hit.direction,
        "direction_label": direction_label,
        "severity": hit.severity,
        "core": hit.core,
        "weight": hit.weight,
        "score": round(_finite(_hit_score(hit)), 2),
        "entry": hit.entry.name,
        "entry_kind": hit.entry.kind,
        "describe": hit.describe(),
        "lines": hit.entry.display_lines(limit=10),
    }


def _verdict_tags(verdict) -> list[dict]:
    profile = verdict.profile
    game = profile.game
    affected: dict[str, str] = {}
    for hit in verdict.hits:
        for key in (hit.entity_name, hit.alias):
            if key:
                affected[key.strip().lower()] = hit.direction
    tags: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, label: str, name: str) -> None:
        if not name:
            return
        key = (kind, name.strip().lower())
        if key in seen:
            return
        seen.add(key)
        tags.append(
            {
                "type": kind,
                "label": label,
                "name": name,
                "korean": _korean(game, "gems" if kind in ("skill", "support") else
                                 "uniques" if kind == "unique" else
                                 "ascendancies" if kind == "ascendancy" else "keystones", name),
                "affected": affected.get(name.strip().lower(), ""),
            }
        )

    for name in profile.main_skill_names:
        add("skill", "주력 스킬", name)
    for name in profile.support_names:
        add("support", "서포트 젬", name)
    for name in profile.uniques:
        add("unique", "유니크", name)
    if profile.ascendancy:
        add("ascendancy", "전직", profile.ascendancy)
    for name in profile.keystones:
        add("keystone", "키스톤", name)
    return tags


def _source_label(verdict) -> str:
    bits = [x for x in (verdict.kind_label, verdict.origin) if x]
    if verdict.profile.tree_version:
        bits.append(f"트리 {verdict.profile.tree_version}")
    return " · ".join(bits)


def verdict_payload(verdict) -> dict:
    profile = verdict.profile
    pairs = _name_pairs(verdict)
    return {
        "id": verdict.build_id,
        "name": verdict.build_name,
        "verdict": verdict.verdict,
        "label": verdict.label,
        "headline": _localize(verdict.headline(), pairs),
        "kind": verdict.kind_label,
        "origin": verdict.origin,
        "source_label": _source_label(verdict),
        "class": profile.class_name,
        "class_ko": _korean(profile.game, "ascendancies", profile.class_name),
        "ascendancy": profile.ascendancy,
        "ascendancy_ko": _korean(profile.game, "ascendancies", profile.ascendancy),
        "level": profile.level,
        "tree": profile.tree_version,
        "game": profile.game,
        "error": verdict.error,
        "stats": {
            "dps": _rounded(profile.dps),
            "dot_dps": _rounded(profile.dot_dps),
            "ehp": _rounded(profile.ehp),
            "life": _rounded(profile.stats.get("Life", 0.0)),
            "es": _rounded(profile.stats.get("EnergyShield", 0.0)),
            "armour": _rounded(profile.stats.get("Armour", 0.0)),
        },
        "tags": _verdict_tags(verdict),
        "hits": [
            {**_hit_payload(hit, profile.game),
             "describe": _localize(hit.describe(), pairs)}
            for hit in verdict.hits
        ],
        "nerfs": len(verdict.nerf_hits),
        "buffs": len(verdict.buff_hits),
        "custom": False,
    }


def buff_payload(cand) -> dict:
    game = datafiles.GAME_POE1
    try:
        game = datafiles.normalize_game(getattr(cand.entry, "game", "") or datafiles.GAME_POE1)
    except Exception:
        game = datafiles.GAME_POE1
    return {
        "name": cand.name,
        "korean": _korean(game, "gems", cand.name) or _korean(game, "uniques", cand.name),
        "kind": cand.kind_label,
        "direction": cand.entry.direction,
        "direction_label": cand.direction_label,
        "score": round(_finite(cand.score), 2),
        "total": round(_finite(cand.total), 2),
        "occurrences": cand.occurrences,
        "seeds": list(cand.seeds),
        "qualitative": cand.qualitative,
        "poedb": cand.poedb_url(),
        "ninja": cand.ninja_url(),
        "evidence": cand.evidence(limit=6),
        "lines": cand.entry.display_lines(limit=12),
        "mixed": cand.entry.direction == "mixed",
        "describe": _localize(cand.describe(), [
            pair for pair in (
                (cand.name, _korean(game, "gems", cand.name) or _korean(game, "uniques", cand.name)),
            ) if pair[1]
        ]),
    }


def _stage_sets(sets) -> list[dict]:
    out = []
    total = len(sets)
    for index, item in enumerate(sets):
        data = item.to_dict()
        data["stage"] = stage_for(getattr(item, "title", ""), index=index, total=total)
        data["linked_ids"] = list(getattr(item, "linked_ids", []))
        out.append(data)
    return out


def _stage_groups(stage_sets: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for row in stage_sets:
        groups.setdefault(row["stage"], []).append(row)
    # 고점 PoB 에서 활성 세트(제작자가 지정한 엔드게임 구성)가 먼저 보이게 한다.
    for rows in groups.values():
        rows.sort(key=lambda row: not row.get("active"))
    out = []
    for key in _STAGE_ORDER:
        if key not in groups:
            continue
        out.append({"key": key, "label": _STAGE_LABELS[key], "sets": groups.pop(key)})
    for key, rows in groups.items():
        out.append({"key": key, "label": _STAGE_LABELS.get(key, key), "sets": rows})
    return out


def _build_stages(skill_sets: list[dict], item_sets: list[dict], specs: list[dict]) -> list[dict]:
    """액트 → 초반 맵핑까지 한눈에 보는 단계판(v1.6.1).

    PoB가 액트별로 세트를 나눠 두었으면 그 구간을, 한 가지 구성만 있으면 `basic` 하나를
    돌려준다. 없는 단계를 지어내지 않는다 — 각 단계에는 그 제목에 실제로 묶인 세트만 담긴다.
    """
    buckets: dict[str, dict] = {}
    for key in _STAGE_ORDER:
        buckets[key] = {
            "key": key,
            "label": _STAGE_LABELS[key],
            "hint": _STAGE_HINTS[key],
            "skills": [],
            "items": [],
            "trees": [],
        }
    for row in skill_sets:
        buckets[row["stage"]]["skills"].append({"id": row["id"], "title": row.get("title") or row.get("name") or "",
                                                 "active": bool(row.get("active"))})
    for row in item_sets:
        buckets[row["stage"]]["items"].append({"id": row["id"], "title": row.get("title") or row.get("name") or "",
                                                "active": bool(row.get("active"))})
    for row in specs:
        buckets[row["stage"]]["trees"].append({"index": row["index"], "title": row.get("title") or "",
                                                "nodes": row.get("nodes") or 0})
    out = [row for row in buckets.values() if row["skills"] or row["items"] or row["trees"]]
    for row in out:
        row["count"] = len(row["skills"]) + len(row["items"]) + len(row["trees"])
    return out


def _act_coverage(stage_rows: list[dict]) -> dict:
    """액트 1~3 · 액트 4~10 단계가 PoB 에 실제로 나뉘어 있는지."""
    keys = {row["key"] for row in stage_rows}
    has_act1 = "act1" in keys
    has_act2 = "act2" in keys or "campaign" in keys
    return {
        "has_act1": has_act1,
        "has_act2": has_act2,
        "has_early_maps": any(key in keys for key in ("mapping", "endgame")),
        "split": has_act1 and has_act2,
    }


def _quick_summary(made: guide_mod.Guide) -> list[dict]:
    """핵심 5줄 요약(v2.2.0) — API 키·Google 연동 없이 PoB XML 만으로 만든 초보 요약.

    주력 스킬·링크 / 핵심 방어 기제 / 필수 고유템·스탯 / 전환 시점 / 한 줄 주의사항.
    근거가 없는 줄은 지어내지 않고 「–」로 남긴다.
    """
    def _num(value) -> float:
        try:
            number = float(value or 0.0)
        except (TypeError, ValueError):
            return 0.0
        return number if number == number and abs(number) != float("inf") else 0.0

    # 1. 주력 스킬·링크 — 활성 스킬 세트의 메인 링크
    skill_set = next((s for s in made.skill_sets if s.active), made.skill_sets[0] if made.skill_sets else None)
    link = None
    if skill_set is not None:
        links = list(getattr(skill_set, "links", []) or [])
        link = next((row for row in links if row.is_main), links[0] if links else None)
    if link is not None and link.gems:
        actives = [g for g in link.gems if not g.support]
        main_names = ", ".join((g.korean or g.name) for g in actives[:2]) or "–"
        skill_line = f"{main_names} — {len(link.gems)}링크"
    else:
        skill_line = "–"

    # 2. 핵심 방어 기제 — 키스톤 + 수치 기준 방어 방식
    bits = [k for k in made.keystones_ko if k]
    keystone_text = ", ".join(bits[:3])
    defence_line = f"키스톤 {keystone_text}" if bits else ""
    armour = _num(made.stats.get("Armour"))
    evasion = _num(made.stats.get("Evasion"))
    es = _num(made.stats.get("EnergyShield"))
    if not defence_line:
        top = max(armour, es, evasion)
        picked = {armour: "방어도", es: "에너지 보호막", evasion: "회피"}.get(top, "") if top else ""
        defence_line = f"{picked} {_num(top):,.0f} 기반" if picked else ""
    elif armour or es or evasion:
        top = max((armour, es, evasion))
        label = {armour: "방어도", es: "에너지 보호막", evasion: "회피"}.get(top, "")
        if label:
            defence_line += f" · {label} {_num(top):,.0f}"

    # 3. 필수 고유템·스탯 — 활성 장비 세트의 고유 아이템
    item_set = next((s for s in made.item_sets if s.active), made.item_sets[0] if made.item_sets else None)
    uniques = []
    for item in getattr(item_set, "items", []) or []:
        if getattr(item, "kind", "") in ("unique", "relic"):
            name = getattr(item, "name_ko", "") or getattr(item, "korean", "") or getattr(item, "name", "") or getattr(item, "title", "")
            if name and name not in uniques:
                uniques.append(name)
    gear_line = ", ".join(uniques[:4]) if uniques else "필수 고유템 없음 — 일반 아이템으로도 시작 가능"

    # 4. 전환 시점 — 고점 플랜의 전환 조건
    plan = ceiling.plan_for(made.build_id)
    plan_line = (plan.when if plan and plan.when else "") or (plan.target if plan else "") or "–"

    # 5. 한 줄 주의사항 — 제작자 경고(한국어 문장), 없으면 패치 조언 한 줄
    caution_line = ""
    korean_warnings = [w for w in made.warnings if re.search(r"[가-힣]", w or "")]
    if korean_warnings:
        caution_line = korean_warnings[0]
    elif made.patch is not None and getattr(made.patch, "advice", None):
        caution_line = made.patch.advice[0]
    return [
        {"label": "주력 스킬·링크", "text": skill_line},
        {"label": "핵심 방어 기제", "text": defence_line or "–"},
        {"label": "필수 고유템·스탯", "text": gear_line},
        {"label": "전환 시점", "text": plan_line},
        {"label": "한 줄 주의사항", "text": caution_line or "–"},
    ]


def guide_payload(made: guide_mod.Guide) -> dict:
    data = made.to_dict()
    data["code"] = made.code
    data["code_length"] = len(made.code)
    data["headline"] = made.headline()
    data["notes"] = made.notes[:8000]
    data["notes_blocks"] = [{"kind": kind, "text": text} for kind, text in made.notes_blocks]
    skill_sets = _stage_sets(made.skill_sets)
    item_sets = _stage_sets(made.item_sets)
    item_by_id = {row["id"]: row for row in item_sets}
    for row in skill_sets:
        # 색상별 소켓 도트 + 한국어 병기
        for link in row.get("links", []):
            for gem in link.get("gems", []):
                gem["color"] = _socket_color(gem.get("tags") or ())
        source = next((item_by_id[sid] for sid in row.get("linked_ids", []) if sid in item_by_id), None)
        row["linked_items"] = source["id"] if source else (item_sets[0]["id"] if len(item_sets) == 1 and item_sets else "")
    data["skill_sets"] = skill_sets
    data["item_sets"] = item_sets
    specs = [dict(row) for row in (data.get("specs") or [])]
    total_specs = len(specs)
    for index, row in enumerate(specs):
        row["stage"] = stage_for(row.get("title") or "", index=index, total=total_specs)
    data["specs"] = specs
    data["stages"] = _stage_groups(skill_sets)
    data["build_stages"] = _build_stages(skill_sets, item_sets, specs)
    data["stage_coverage"] = _act_coverage(data["build_stages"])
    data["quick_summary"] = _quick_summary(made)
    data["stats"] = {
        "dps": _rounded(made.stats.get("FullDPS") or made.stats.get("CombinedDPS") or made.stats.get("TotalDPS", 0.0)),
        "dot_dps": _rounded(made.stats.get("TotalDotDPS", 0.0)),
        "ehp": _rounded(made.stats.get("TotalEHP", 0.0)),
        "life": _rounded(made.stats.get("Life", 0.0)),
        "armour": _rounded(made.stats.get("Armour", 0.0)),
    }
    return data


# ---------------------------------------------------------------------------
# 앱 상태
# ---------------------------------------------------------------------------

def _load_library_safely() -> library_mod.BuildLibrary:
    """라이브러리 JSON 이 깨졌어도 앱이 죽지 않게 한다(원본은 .bak 로 보존)."""
    try:
        return library_mod.BuildLibrary.load()
    except library_mod.LibraryError:
        path = library_mod.default_library_path()
        try:
            if path.exists():
                path.replace(path.with_suffix(".json.corrupt"))
        except OSError:
            pass
        return library_mod.BuildLibrary.load()


@dataclass
class ServerHandle:
    httpd: ThreadingHTTPServer
    url: str
    state: "AppState"
    token: str
    thread: threading.Thread | None = None

    def shutdown(self) -> None:
        try:
            self.httpd.shutdown()
        finally:
            self.httpd.server_close()


class AppState:
    """UI 가 쓰는 단일 상태(라이브러리·현재 결과·패치노트 피드)."""

    def __init__(self, library: library_mod.BuildLibrary | None = None,
                 archive: seasons_mod.Archive | None = None):
        self.library = library if library is not None else _load_library_safely()
        self.archive = archive if archive is not None else seasons_mod.Archive()
        self.season_choice: dict[str, str] = {
            game: seasons_mod.current_id(game) for game in datafiles.GAMES
        }
        self.game = datafiles.GAME_POE1
        self.result: analysis.AnalysisResult | None = None
        self.feed: news.NewsFeed | None = None
        self.feed_at: float = 0.0
        self.feed_error = ""
        self.sync_info: dict = {
            "catalog": catalog.CATALOG_URL,
            "updated": (getattr(self.library, "_sync_meta", None) or {}).get("bundled_updated")
            or (getattr(self.library, "_sync_meta", None) or {}).get("updated", ""),
            "last_sync": "",
            "saved": False,
            "live": {},
        }
        self.lock = threading.RLock()
        # 패치노트는 백그라운드에서 받아 두고, 화면은 있는 것부터 그린다.
        self.news_event = threading.Event()
        self.news_loading = False
        self.news_cache_file = startup.user_dir() / "news-cache.json"
        # 창이 대시보드를 실제로 받아갔는지(시작 감시용)
        self.page_event = threading.Event()
        self.warm_event = threading.Event()
        self.warm_error = ""
        # v3.0.0 3단계 위자드 상태 — 같은 패치노트는 다시 파싱하지 않는다.
        self.scans: dict[str, wizard.PatchScan] = {}
        self.scan_key = ""
        self.wizard_ai_cache: dict[str, dict] = {}

    # -- 공통 -------------------------------------------------------------
    def set_game(self, game: str) -> str:
        self.game = datafiles.normalize_game(game)
        return self.game

    # -- 시즌 -------------------------------------------------------------
    def selected_season(self, game: str | None = None) -> str:
        target = datafiles.normalize_game(game or self.game)
        season_id = self.season_choice.get(target) or seasons_mod.current_id(target)
        if seasons_mod.find(target, season_id) is None:
            season_id = seasons_mod.current_id(target)
            self.season_choice[target] = season_id
        return season_id

    def set_season(self, season_id: str, game: str | None = None) -> str:
        target = datafiles.normalize_game(game or self.game)
        if seasons_mod.find(target, season_id) is None:
            raise ApiError("이 게임에 없는 시즌입니다.")
        self.season_choice[target] = season_id
        return season_id

    def season_counts(self, game: str) -> dict[str, int]:
        target = datafiles.normalize_game(game)
        current = seasons_mod.current_id(target)
        counts: dict[str, int] = {}
        for season in seasons_mod.seasons(target):
            if season.id == current:
                counts[season.id] = len(self._library_for_season(target, current))
            else:
                counts[season.id] = self.archive.count(target, season.id)
        return counts

    def seasons_payload(self, game: str | None = None) -> dict:
        target = datafiles.normalize_game(game or self.game)
        counts = self.season_counts(target)
        rows = [season.as_dict(builds=counts.get(season.id, 0))
                for season in seasons_mod.seasons(target)]
        return {
            "game": target,
            "current": seasons_mod.current_id(target),
            "selected": self.selected_season(target),
            "seasons": rows,
        }

    def _library_for_season(self, game: str, season_id: str) -> list[library_mod.BuildEntry]:
        current = seasons_mod.current_id(game)
        rows = [b for b in self.library.builds_for(game)
                if (b.season or current) == season_id]
        return rows

    def _library_counts(self) -> dict:
        rows = self.library.builds
        return {
            "total": len(rows),
            "poe1": len(self.library.builds_for(datafiles.GAME_POE1)),
            "poe2": len(self.library.builds_for(datafiles.GAME_POE2)),
            "custom": len([b for b in rows if b.kind == "custom"]),
        }

    def _result_summary(self) -> dict | None:
        result = self.result
        if result is None:
            return None
        return {
            "game": result.game,
            "game_label": result.game_label,
            "title": result.notes.title,
            "source": result.source_label,
            "version_hint": result.version_hint,
            "generated_at": result.generated_at.isoformat(timespec="seconds"),
            "entry_count": result.entry_count,
            "warnings": list(result.warnings),
            "kpi": {
                "green": len(result.green),
                "yellow": len(result.yellow),
                "red": len(result.red),
                "buffs": len(result.filtered_buffs(top=999, min_buff=0.0)),
                "total": len(result.verdicts),
            },
        }

    def state(self) -> dict:
        with self.lock:
            return {
                "app": {
                    "name": APP_NAME,
                    "title": APP_TITLE,
                    "version": __version__,
                },
                "games": [
                    {
                        "key": game,
                        "label": datafiles.GAME_VERSION_LABELS[game],
                        "short": "PoE 1" if game == datafiles.GAME_POE1 else "PoE 2",
                        "name": datafiles.GAME_LABELS[game],
                    }
                    for game in datafiles.GAMES
                ],
                "game": self.game,
                "season": self.selected_season(),
                "seasons": self.seasons_payload(),
                "ai": ai_guide.public_settings(),
                "library": {
                    "path": str(self.library.path),
                    "counts": self._library_counts(),
                },
                "sync": dict(self.sync_info),
                "result": self._result_summary(),
            }

    # -- 빌드 -------------------------------------------------------------
    def builds(self, game: str | None = None, season_id: str | None = None) -> dict:
        target = datafiles.normalize_game(game) if game else self.game
        season = seasons_mod.resolve(target, season_id or self.selected_season(target))
        season_key = season.id if season else ""
        current = seasons_mod.current_id(target)
        archived = bool(season_key and season_key != current)
        custom_ids = {b.id for b in self.library.builds if b.kind == "custom"}
        mine_ids = {b.id for b in self.library.builds if b.kind in ("custom", "character")}
        if archived:
            rows = self.archive.rows(target, season_key)
            season_builds = self._library_for_season(target, season_key)
            lib_rows = ({row["id"]: dict(row) for row in self.library.rows(target)}
                        if season_builds else {})
            for entry in season_builds:
                row = lib_rows.get(entry.id)
                if row is None:
                    continue
                row["custom"] = row["id"] in custom_ids
                row["mine"] = row["id"] in mine_ids
                row["archived"] = False
                row["origin"] = entry.origin
                row["note"] = entry.note
                row["source"] = entry.source
                row["has_code"] = bool(entry.code)
                row["badges"] = badges_mod.badges_for_build(row["id"])
                row["class_ko"] = korean.translate_name(target, row.get("class") or "")
                row["main_ko"] = ", ".join(
                    korean.translate_name(target, name)
                    for name in (row.get("main") or "").split(", ")
                    if name
                )
                rows.append(row)
        else:
            rows = []
            for row in self.library.rows(target):
                row = dict(row)
                if (row.get("season") or current) != current:
                    continue
                row["season"] = current
                row["archived"] = False
                row["custom"] = row["id"] in custom_ids
                row["mine"] = row["id"] in mine_ids
                entry = self.library.get(row["id"])
                row["origin"] = entry.origin if entry else ""
                row["note"] = entry.note if entry else ""
                row["source"] = entry.source if entry else ""
                row["has_code"] = bool(entry and entry.code)
                game_key = datafiles.normalize_game(row.get("game_key") or target)
                row["class_ko"] = korean.translate_name(game_key, row.get("class") or "")
                row["main_ko"] = ", ".join(
                    korean.translate_name(game_key, name)
                    for name in (row.get("main") or "").split(", ")
                    if name
                )
                plan = ceiling.plan_for(row["id"])
                row["plan"] = plan.as_dict() if plan else {}
                # 카드 겉면(v1.6.1): 코어템 거래소 배지·예상 자본·체크리스트 총수
                row["surface"] = ceiling_report.surface(row["id"])
                # 초보 함정 경고 배지(v2.2.0): 카드 겉면에 바로 보이는 표시
                row["badges"] = badges_mod.badges_for_build(row["id"], plan=row.get("plan") or {})
                high = ceiling_pob.info(row["id"])
                row["ceiling"] = (
                    {
                        "available": True,
                        "label": high.label,
                        "kind": high.kind,
                        "kind_label": high.kind_label,
                        "stats_valid": high.stats_valid,
                        "level": high.level,
                    }
                    if high
                    else {"available": False}
                )
                rows.append(row)
        builtin = 0
        bundled = self.library._read_bundled() if hasattr(self.library, "_read_bundled") else None
        if bundled:
            builtin = len([b for b in bundled.get("builds", [])
                           if datafiles.normalize_game(b.get("game")) == target
                           and (b.get("season") or current) == current])
        return {
            "game": target,
            "season": season.as_dict() if season else None,
            "season_id": season_key,
            "archived": archived,
            "builds": rows,
            "count": len(rows),
            "builtin": builtin,
            "custom": len([r for r in rows if r.get("custom")]),
            "library_path": str(self.library.path),
        }

    def add_build(self, source: str, *, name: str = "", game: str | None = None,
                  kind: str = "custom", season_id: str | None = None) -> dict:
        source = (source or "").strip()
        if not source:
            raise ApiError("PoB 코드나 pobb.in 주소를 입력해 주세요.")
        with self.lock:
            target_game = datafiles.normalize_game(game or self.game)
            season_key = seasons_mod.resolve(target_game, season_id or self.selected_season(target_game))
            try:
                entry = self.library.add(source, name=name, kind=kind, game=game,
                                         season=season_key.id if season_key else "")
            except (pob.PobError, library_mod.LibraryError) as exc:
                raise ApiError(str(exc)) from exc
            except Exception as exc:  # noqa: BLE001 - 네트워크·디코딩 오류
                raise ApiError(f"빌드를 추가하지 못했습니다: {exc}") from exc
            self.game = datafiles.normalize_game(entry.game)
            # 추가한 빌드가 바로 분석 결과에 반영되도록 캐시를 비운다.
            self.result = None
        return {
            "id": entry.id,
            "name": entry.name,
            "game": entry.game,
            "kind": entry.kind_label,
            "season": entry.season,
        }

    def remove_build(self, build_id: str) -> dict:
        build_id = (build_id or "").strip()
        if not build_id:
            raise ApiError("삭제할 빌드를 지정해 주세요.")
        with self.lock:
            build = self.library.get(build_id)
            if build is None:
                raise ApiError("라이브러리에 없는 빌드입니다.", status=404)
            name = build.name
            self.library.remove(build_id)
            if self.result is not None:
                self.result.verdicts = [v for v in self.result.verdicts if v.build_id != build_id]
                if self.result.recommendations is not None:
                    self.result.recommendations = recommend.build_board(self.result, self.library)
        return {"id": build_id, "name": name, "removed": True}

    # -- 패치노트 ----------------------------------------------------------
    def news(self, *, game: str | None = None, refresh: bool = False,
             wait: float | None = None) -> dict:
        """패치노트 목록. 네트워크는 백그라운드에서 받고 화면은 바로 답한다.

        예전에는 창이 뜬 직후의 첫 요청이 `pathofexile.com` 응답을 그대로
        기다렸다(출처 3곳 × 20초, 회사망·Cloudflare 지연이면 더 길다).
        """
        target = datafiles.normalize_game(game) if game else self.game
        if wait is None:
            wait = NEWS_WAIT_REFRESH if refresh else NEWS_WAIT_BOOT
        self.refresh_news(force=refresh)
        if wait > 0:
            self.news_event.wait(wait)
        with self.lock:
            feed = self.feed
            error = self.feed_error
            loading = self.news_loading
        if feed is None:
            feed = self._read_news_cache()
            if feed is not None:
                with self.lock:
                    self.feed = feed
                    self.feed_at = time.time()
        if feed is None:
            if refresh and error:
                raise ApiError(f"패치노트 목록을 가져오지 못했습니다: {error}", status=502)
            return {
                "game": target,
                "refs": [],
                "counts": {news.GAME_POE1: 0, news.GAME_POE2: 0},
                "errors": [error] if error else [],
                "error": error,
                "loading": loading,
                "stale": True,
            }
        refs = feed.filtered(game=target)
        with self.lock:
            stale = (time.time() - self.feed_at) > NEWS_TTL
        return {
            "game": target,
            "refs": [
                {
                    "title": ref.title,
                    "url": ref.url,
                    "game": ref.game,
                    "game_label": ref.game_label,
                    "date": ref.date,
                    "display": ref.display(),
                    "is_patch": ref.is_patch,
                    "source": ref.source,
                }
                for ref in refs
            ],
            "counts": feed.counts(),
            "errors": list(feed.errors),
            "error": self.feed_error,
            "loading": loading,
            "stale": stale,
        }

    def refresh_news(self, *, force: bool = False) -> bool:
        """패치노트 갱신을 백그라운드 스레드로 시작한다(이미 돌고 있으면 무시)."""
        with self.lock:
            if self.news_loading:
                return False
            fresh = self.feed is not None and (time.time() - self.feed_at) <= NEWS_TTL
            if fresh and not force:
                return False
            if self.feed is None:
                cached = self._read_news_cache()
                if cached is not None:
                    self.feed = cached
                    self.feed_at = time.time()
            self.news_loading = True
            self.news_event.clear()
        thread = threading.Thread(target=self._news_worker, name="poe-news", daemon=True)
        thread.start()
        return True

    def _news_worker(self) -> None:
        try:
            feed = news.fetch_news()
        except Exception as exc:  # noqa: BLE001 - 목록이 없어도 앱은 뜬다
            with self.lock:
                self.feed_error = str(exc)
        else:
            with self.lock:
                self.feed = feed
                self.feed_at = time.time()
                self.feed_error = ""
            self._write_news_cache(feed)
        finally:
            with self.lock:
                self.news_loading = False
            self.news_event.set()

    def _read_news_cache(self) -> news.NewsFeed | None:
        try:
            payload = json.loads(self.news_cache_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        rows = []
        for item in (payload.get("refs") or [])[:400]:
            if not isinstance(item, dict) or not item.get("title"):
                continue
            rows.append(news.PatchNoteRef(
                title=str(item.get("title", "")),
                url=str(item.get("url", "")),
                game=str(item.get("game", datafiles.GAME_POE1)),
                date=str(item.get("date", "")),
                date_text=str(item.get("date_text", "")),
                source=str(item.get("source", "")),
                is_patch=bool(item.get("is_patch", True)),
            ))
        if not rows:
            return None
        return news.NewsFeed(refs=rows, errors=list(payload.get("errors") or []))

    def _write_news_cache(self, feed: news.NewsFeed) -> None:
        payload = {
            "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "refs": [
                {
                    "title": ref.title,
                    "url": ref.url,
                    "game": ref.game,
                    "date": ref.date,
                    "date_text": ref.date_text,
                    "source": ref.source,
                    "is_patch": ref.is_patch,
                }
                for ref in feed.refs[:400]
            ],
            "errors": list(feed.errors),
        }
        try:
            self.news_cache_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.news_cache_file.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.news_cache_file)
        except OSError:
            pass

    # -- 시작 준비 ---------------------------------------------------------
    def note_page_served(self) -> None:
        """브라우저/전용 창이 대시보드를 실제로 받아갔다."""
        if not self.page_event.is_set():
            self.page_event.set()
            startup.LOG.write("대시보드 페이지 전송", builds=len(self.library.builds))

    def warm_up(self) -> None:
        """첫 화면이 기다릴 일을 미리 데워 둔다(백그라운드 스레드)."""
        try:
            started = time.monotonic()
            korean.bundle(datafiles.GAME_POE1)
            korean.bundle(datafiles.GAME_POE2)
            for build in self.library.builds:
                try:
                    self.library.profile(build)
                except Exception:  # noqa: BLE001 - 깨진 빌드는 화면에서 오류로 보인다
                    continue
            startup.LOG.write("사전 준비 완료", seconds=f"{time.monotonic() - started:.2f}",
                              builds=len(self.library.builds))
        except Exception as exc:  # noqa: BLE001
            self.warm_error = str(exc)
            startup.LOG.exception("사전 준비 실패", exc)
        finally:
            self.warm_event.set()

    def warm_up_async(self) -> threading.Thread:
        thread = threading.Thread(target=self.warm_up, name="poe-warm", daemon=True)
        thread.start()
        # 패치노트도 미리 받아 두면 첫 화면이 바로 채워진다.
        self.refresh_news(force=False)
        return thread

    def load_patch_text(self, url: str) -> dict:
        url = (url or "").strip()
        if not url:
            raise ApiError("패치노트 주소를 입력해 주세요.")
        try:
            text, title = patchnotes.fetch_patch_text(url)
        except Exception as exc:  # noqa: BLE001
            raise ApiError(f"패치노트를 불러오지 못했습니다: {exc}", status=502) from exc
        return {"url": url, "title": title, "text": text, "chars": len(text)}

    def load_patch_file(self, path: str) -> dict:
        raw = (path or "").strip()
        if not raw:
            raise ApiError("패치노트 파일 경로가 없습니다.")
        try:
            text = patchnotes.load_patch_file(raw)
        except OSError as exc:
            raise ApiError(f"파일을 읽지 못했습니다: {exc}") from exc
        return {"path": raw, "title": Path(raw).name, "text": text, "chars": len(text)}

    # -- 분석 -------------------------------------------------------------
    def analyze(self, payload: dict) -> dict:
        game = datafiles.normalize_game(payload.get("game") or self.game)
        text = (payload.get("text") or "").strip()
        url = (payload.get("url") or "").strip()
        try:
            top = max(1, min(100, int(payload.get("top") or 15)))
            min_buff = max(0.0, min(100.0, float(payload.get("min_buff") or 3.0)))
        except (TypeError, ValueError) as exc:
            raise ApiError("표시 개수·최소 상향률 값이 올바르지 않습니다.") from exc
        if not text and not url:
            raise ApiError("패치노트를 선택하거나 본문을 붙여넣어 주세요.")
        # 내려받기·파싱은 락 밖에서(분석 중 다른 API 응답이 막히지 않게).
        try:
            if text:
                notes = patchnotes.parse_patch_notes(text, source="붙여넣은 텍스트", game=game)
            else:
                body, title = patchnotes.fetch_patch_text(url)
                notes = patchnotes.parse_patch_notes(body, title=title, source=url, game=game)
        except Exception as exc:  # noqa: BLE001
            raise ApiError(f"패치노트를 읽지 못했습니다: {exc}", status=502) from exc
        with self.lock:
            try:
                result = analysis.analyze(
                    self.library, notes, top=top, min_buff=min_buff, game=game
                )
            except Exception as exc:  # noqa: BLE001
                raise ApiError(f"검사 중 오류: {exc}", status=500) from exc
            self.result = result
            self.game = game
            # 분석 결과가 바뀌었으니 위자드는 이 결과 기준으로 다시 스캔한다.
            self.scan_key = ""
            return self.result_payload()

    def result_payload(self) -> dict:
        with self.lock:
            result = self.result
            if result is None:
                return {"result": None, "summary": None}
            custom_ids = {b.id for b in self.library.builds if b.kind == "custom"}
            mine_ids = {b.id for b in self.library.builds if b.kind in ("custom", "character")}
            verdicts = [verdict_payload(v) for v in result.verdicts]
            for row in verdicts:
                row["custom"] = row["id"] in custom_ids
                row["mine"] = row["id"] in mine_ids
            buffs = [buff_payload(c) for c in result.filtered_buffs(top=999, min_buff=0.0)]
            board = result.recommendations
            rec_entries = [entry.to_dict() for entry in board.entries] if board else []
            categories = {}
            if board is not None:
                for key in recommend.CATEGORY_ORDER:
                    categories[key] = {
                        "label": recommend.CATEGORY_LABELS[key],
                        # 「고점·전환」 은 스타터→고점 경로를 훑는 탭이라 한 번에 더 많이 준다(v1.6.1).
                        "rows": [entry.to_dict() for entry in board.top(key, 18 if key == "ceiling" else 12)],
                    }
            return {
                "result": {
                    "game": result.game,
                    "game_label": result.game_label,
                    "title": result.notes.title,
                    "source": result.source_label,
                    "version_hint": result.version_hint,
                    "generated_at": result.generated_at.isoformat(timespec="seconds"),
                    "entry_count": result.entry_count,
                    "warnings": list(result.warnings),
                    "top": result.top,
                    "min_buff": result.min_buff,
                    "kpi": self._result_summary()["kpi"],  # type: ignore[index]
                    "verdicts": verdicts,
                    "buffs": buffs,
                    "recommend": {"categories": categories, "entries": rec_entries},
                },
                "summary": self._result_summary(),
            }

    def verdicts(self, *, game: str | None = None, filter_: str = "all", q: str = "") -> dict:
        with self.lock:
            result = self.result
            if result is None:
                return {"verdicts": [], "game": None, "updated": ""}
            game = result.game
            rows = [verdict_payload(v) for v in result.verdicts]
        custom = {b.id for b in self.library.builds if b.kind == "custom"}
        mine = {b.id for b in self.library.builds if b.kind in ("custom", "character")}
        for row in rows:
            row["custom"] = row["id"] in custom
            row["mine"] = row["id"] in mine
        needle = (q or "").strip().lower()
        if needle:
            rows = [
                row
                for row in rows
                if needle in row["name"].lower()
                or needle in (row["class"] or "").lower()
                or needle in (row["ascendancy"] or "").lower()
                or any(needle in tag["name"].lower() for tag in row["tags"])
                or any(needle in (tag.get("korean") or "").lower() for tag in row["tags"])
                or any(needle in (hit.get("korean") or "").lower() for hit in row["hits"])
            ]
        if filter_ in ("green", "yellow", "red"):
            rows = [row for row in rows if row["verdict"] == filter_]
        elif filter_ == "custom":
            rows = [row for row in rows if row.get("mine")]
        return {"verdicts": rows, "game": game, "updated": result.generated_at.isoformat(timespec="seconds")}

    # -- 3단계 위자드 (v3.0.0) ------------------------------------------
    def _scan_from_result(self) -> wizard.PatchScan | None:
        with self.lock:
            result = self.result
        if result is None:
            return None
        return wizard.scan_patch(
            result.notes, game=result.game,
            analyzed_at=result.generated_at.isoformat(timespec="seconds"),
        )

    def current_scan(self) -> wizard.PatchScan | None:
        with self.lock:
            scan = self.scans.get(self.scan_key) if self.scan_key else None
        return scan or self._scan_from_result()

    def wizard_step1(self, payload: dict) -> dict:
        url = (payload.get("url") or "").strip()
        text = (payload.get("text") or "").strip()
        game = datafiles.normalize_game(payload.get("game") or self.game)
        if url or text:
            key = url or f"text:{hashlib.sha1(text.encode('utf-8')).hexdigest()}"
            with self.lock:
                cached = self.scans.get(key)
            if cached is not None and not payload.get("refresh"):
                return wizard.step1_payload(cached, game)
            # 기존 분석 파이프라인을 그대로 써서 생존 검증·추천 탭도 함께 갱신한다.
            self.analyze({"text": text, "url": url, "game": game,
                          "top": payload.get("top"), "min_buff": payload.get("min_buff")})
            scan = self._scan_from_result()
            if scan is None:
                raise ApiError("패치노트를 분석하지 못했습니다.", status=500)
            with self.lock:
                self.scans[key] = scan
                if len(self.scans) > 8:
                    self.scans.pop(next(iter(self.scans)))
                self.scan_key = key
            return wizard.step1_payload(scan, game)
        scan = self.current_scan()
        if scan is None:
            raise ApiError("패치노트를 선택하거나 본문을 붙여넣어 주세요.", status=409)
        return wizard.step1_payload(scan, game)

    def wizard_step2(self, name: str, game: str | None = None) -> dict:
        if not (name or "").strip():
            raise ApiError("스킬을 선택해 주세요.")
        try:
            return wizard.step2_payload(self.current_scan(), game or self.game, name,
                                        library=self.library)
        except KeyError as exc:
            raise ApiError(f"'{name}' 스킬을 찾지 못했습니다.", status=404) from exc

    def wizard_step3(self, name: str, ascendancy: str = "", game: str | None = None) -> dict:
        if not (name or "").strip():
            raise ApiError("스킬을 선택해 주세요.")
        try:
            return wizard.build_guide(self.current_scan(), game or self.game, name,
                                      ascendancy, library=self.library)
        except KeyError as exc:
            raise ApiError(f"'{name}' 스킬을 찾지 못했습니다.", status=404) from exc

    def wizard_markdown(self, name: str, ascendancy: str = "", game: str | None = None) -> dict:
        guide = self.wizard_step3(name, ascendancy, game)
        return {"skill": guide["skill"]["name"], "name_ko": guide["skill"]["name_ko"],
                "markdown": wizard.guide_markdown(guide)}

    def wizard_price(self, name: str, game: str | None = None, *, refresh: bool = False) -> dict:
        """코어템 시세만 다시 조회한다(Step 2 「실시간 시세 조회」)."""
        if not (name or "").strip():
            raise ApiError("스킬을 선택해 주세요.")
        key_game = datafiles.normalize_game(game or self.game)
        skill = skilldb.get_skill(key_game, name)
        if skill is None:
            raise ApiError(f"'{name}' 스킬을 찾지 못했습니다.", status=404)
        return {"skill": skill.name, "core": wizard.core_preview(skill, key_game,
                                                                refresh_price=refresh)}

    def wizard_ai(self, name: str, ascendancy: str = "", game: str | None = None,
                  regenerate: bool = False) -> dict:
        guide = self.wizard_step3(name, ascendancy, game)
        cache_key = f"{datafiles.normalize_game(game or self.game)}:{guide['skill']['name']}:{guide['ascendancy']['name']}"
        with self.lock:
            cached = self.wizard_ai_cache.get(cache_key)
        if cached and not regenerate:
            return {"ai": cached, "cached": True, "guide": guide}
        context = {
            "skill": {
                "name": guide["skill"]["name"], "name_ko": guide["skill"]["name_ko"],
                "category_label": guide["skill"]["category_label"],
                "control": guide["skill"]["style"]["control"],
                "style": guide["skill"]["style"],
            },
            "ascendancy": guide["ascendancy"],
            "core": guide["core"],
            "direct": guide["direct"],
            "indirect": guide["indirect"] or {},
            "stages": guide["stages"],
        }
        try:
            generation = ai_guide.generate_wizard(context)
        except ai_guide.AIError as exc:
            raise ApiError(str(exc), status=getattr(exc, "status", 400)) from exc
        payload = generation.as_dict()
        payload["html"] = ai_guide.markdown_to_html(generation.content)
        with self.lock:
            self.wizard_ai_cache[cache_key] = payload
        return {"ai": payload, "cached": False, "guide": guide}

    def wizard_drive(self, name: str, ascendancy: str = "", game: str | None = None,
                     folder_name: str = "") -> dict:
        guide = self.wizard_step3(name, ascendancy, game)
        title = f"[{guide['ascendancy']['name_ko']}] {guide['skill']['name_ko']} 스타터 가이드"
        try:
            made = gdrive.upload_html(title, ai_guide.markdown_to_html(wizard.guide_markdown(guide)),
                                      folder_name=str(folder_name or "").strip())
        except gdrive.DriveError as exc:
            raise ApiError(str(exc), status=exc.status) from exc
        return {"title": title, **made, "google": gdrive.status()}

    def buffs(self, *, top: int = 15, min_buff: float = 3.0, kind: str = "") -> dict:
        with self.lock:
            result = self.result
            if result is None:
                return {"buffs": [], "kinds": []}
            kinds = {kind} if kind and kind != "전체" else None
            rows = [buff_payload(c) for c in result.filtered_buffs(top=top, min_buff=min_buff, kinds=kinds)]
            all_kinds = sorted({c.kind_label for c in result.buffs})
        return {"buffs": rows, "kinds": all_kinds}

    def recommend(self, category: str, limit: int = 10) -> dict:
        with self.lock:
            board = self.result.recommendations if self.result else None
            if board is None:
                return {"categories": {}, "rows": []}
            if category not in recommend.CATEGORY_ORDER:
                category = "allrounder"
            rows = [entry.to_dict() for entry in board.top(category, limit)]
            return {
                "category": category,
                "label": recommend.CATEGORY_LABELS[category],
                "rows": rows,
                "categories": {
                    key: {"label": recommend.CATEGORY_LABELS[key],
                          "rows": [entry.to_dict() for entry in board.top(key, limit)]}
                    for key in recommend.CATEGORY_ORDER
                },
            }

    # -- 가이드 -----------------------------------------------------------
    def _guide(self, build_id: str, variant: str = "") -> guide_mod.Guide:
        build_id = (build_id or "").strip()
        if not build_id:
            raise ApiError("빌드를 골라 주세요.")
        build = self.library.get(build_id)
        if build is None:
            build = self.archive.get(build_id)
        if build is None:
            raise ApiError("라이브러리에 없는 빌드입니다.", status=404)
        if str(variant).lower() in ("high", "ceiling"):
            made = ceiling_pob.guide_for(build_id)
            if made is None:
                raise ApiError("이 빌드에는 고점 PoB가 없습니다.", status=404)
            return made
        try:
            made = guide_mod.build_guide(build, result=self.result)
        except Exception as exc:  # noqa: BLE001
            raise ApiError(f"가이드를 만들지 못했습니다: {exc}", status=500) from exc
        if str(build.season or "") and str(build.season) != seasons_mod.current_id(build.game):
            # 과거 시즌 빌드에 현재 시즌 패치 판정을 붙이면 오해를 준다(아카이브에는 패치 배너 없음).
            made.patch = None
            made.fit_reason = ""
        return made

    def guide(self, build_id: str, variant: str = "") -> dict:
        with self.lock:
            made = self._guide(build_id, variant)
            data = guide_payload(made)
            build = self.library.get(build_id) or self.archive.get(build_id)
            season = seasons_mod.resolve(made.game, build.season if build else "")
            if season is not None:
                if season.id != seasons_mod.current_id(made.game):
                    # 과거 시즌 빌드에 현재 버전 라벨("PoE1 3.30")을 붙이지 않는다.
                    data["game_label"] = datafiles.GAME_LABELS.get(made.game, made.game)
                data["season"] = season.id
                data["season_label"] = season.label
                data["season_summary"] = season.summary
                data["archived"] = season.id != seasons_mod.current_id(made.game)
            if str(variant).lower() in ("high", "ceiling"):
                info = ceiling_pob.info(build_id)
                data["variant"] = "high"
                data["ceiling"] = info.as_dict() if info else {}
                computed = ceiling_pob.stats_for(build_id)
                if computed:
                    high = computed.get("high") or {}
                    data["stats"] = {
                        "dps": _rounded(ceiling_pob.dps_of(high)),
                        "dot_dps": _rounded(high.get("dot")),
                        "ehp": _rounded(high.get("ehp")),
                        "life": _rounded(high.get("life")),
                        "armour": _rounded(high.get("armour")),
                    }
                    data["stats_note"] = (
                        "PoB로 이 고점 구성을 다시 계산한 수치입니다(스타터 구성은 제작자 저장값과 대조)."
                    )
                elif info is not None and not info.stats_valid:
                    # 세트를 바꾼 코드 — 저장된 수치는 다른 구성 기준이라 숫자로 쓰지 않는다.
                    data["stats"] = {"dps": 0, "dot_dps": 0, "ehp": 0, "life": 0, "armour": 0}
                    data["stats_note"] = (
                        "이 고점 코드는 PoB 안의 다른 세트를 활성화한 것입니다. "
                        "수치는 PoB에서 열어 계산하세요."
                    )
            return data

    def ceiling(self, build_id: str) -> dict:
        with self.lock:
            if self.library.get((build_id or "").strip()) is None:
                raise ApiError("라이브러리에 없는 빌드입니다.", status=404)
            try:
                return ceiling_report.payload((build_id or "").strip())
            except KeyError as exc:
                raise ApiError("이 빌드에는 고점 정보가 없습니다.", status=404) from exc

    def guide_code(self, build_id: str, variant: str = "") -> str:
        with self.lock:
            made = self._guide(build_id, variant)
        if not made.code:
            raise ApiError("이 빌드에는 PoB 코드가 없습니다.", status=404)
        return made.code

    def guide_source(self, build_id: str) -> str:
        build = self.library.get((build_id or "").strip())
        if build is None:
            build = self.archive.get((build_id or "").strip())
        if build is None:
            raise ApiError("라이브러리에 없는 빌드입니다.", status=404)
        return build.source or ""

    # -- AI 가이드 (제미나이) ---------------------------------------------
    def _ai_build(self, build_id: str) -> tuple[library_mod.BuildEntry, seasons_mod.Season | None]:
        build_id = (build_id or "").strip()
        if not build_id:
            raise ApiError("빌드를 골라 주세요.")
        build = self.library.get(build_id) or self.archive.get(build_id)
        if build is None:
            raise ApiError("라이브러리에 없는 빌드입니다.", status=404)
        season = seasons_mod.resolve(build.game, build.season or self.selected_season(build.game))
        return build, season

    def ai_settings(self) -> dict:
        return ai_guide.public_settings()

    def save_ai_settings(self, payload: dict) -> dict:
        api_key = payload.get("api_key")
        model = payload.get("model")
        try:
            ai_guide.save_config(
                api_key=None if api_key is None else str(api_key).strip(),
                model=None if model is None else str(model).strip(),
            )
        except ai_guide.AIError as exc:
            raise ApiError(str(exc)) from exc
        return ai_guide.public_settings()

    def test_ai(self, payload: dict) -> dict:
        api_key = payload.get("api_key")
        model = payload.get("model")
        try:
            result = ai_guide.test_connection(
                api_key=None if api_key is None else str(api_key).strip(),
                model=None if model is None else str(model).strip(),
            )
        except ai_guide.AIError as exc:
            raise ApiError(str(exc), status=exc.status) from exc
        return result

    def ai_guide_get(self, build_id: str, season_id: str = "") -> dict:
        build, season = self._ai_build(build_id)
        season_key = str(season.id if season else (season_id or ""))
        cached = ai_guide.load_cached(build.id, season_key)
        return {
            "build_id": build.id,
            "build_name": build.name,
            "season": season_key,
            "season_label": season.label if season else "",
            "guide": cached.as_dict() if cached else None,
            "stages": self._ai_stages(build),
            "google": gdrive.status(),
            "settings": ai_guide.public_settings(),
        }

    # -- 구간별 PoB 지도 (v2.1.0) -----------------------------------------
    def _ceiling_link(self, build: library_mod.BuildEntry, info) -> str:
        """고점 PoB 를 PoB 프로그램에서 열 수 있는 주소(없으면 빈 문자열)."""
        if info is None:
            return ""
        if str(getattr(info, "kind", "")) in ("internal", "same"):
            return build.source if str(build.source or "").startswith("http") else ""
        target = self.library.get(str(getattr(info, "source", "") or ""))
        if target is not None and str(target.source or "").startswith("http"):
            return target.source
        return ""

    def _ai_stages(self, build: library_mod.BuildEntry) -> dict:
        """가이드(스타터) + 고점 PoB → 구간별 세트 지도. 실패해도 가이드 화면은 열린다."""
        try:
            made = guide_mod.build_guide(build)
        except Exception:  # noqa: BLE001 - PoB 를 못 읽으면 지도 없이 진행
            return {}
        info = ceiling_pob.info(build.id)
        ceiling = None
        if info is not None:
            try:
                ceiling = ceiling_pob.guide_for(build.id)
            except Exception:  # noqa: BLE001
                ceiling = None
        try:
            return pob_stages.build(
                made,
                source_url=build.source,
                ceiling=ceiling,
                ceiling_link=self._ceiling_link(build, info),
                ceiling_kind=str(getattr(info, "kind", "") or ""),
                ceiling_label=str(getattr(info, "kind_label", "") or ""),
                ceiling_note=str(getattr(info, "note", "") or ""),
                ceiling_set_title=str(getattr(info, "set_title", "") or ""),
            )
        except Exception:  # noqa: BLE001
            return {}

    def ai_guide_generate(self, build_id: str, *, regenerate: bool = False) -> dict:
        build, season = self._ai_build(build_id)
        try:
            made = self._guide(build.id)
        except ApiError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ApiError(f"PoB를 읽지 못해 AI 가이드를 만들 수 없습니다: {exc}", status=500) from exc
        try:
            generation = ai_guide.generate(made, season, regenerate=regenerate,
                                          stages=self._ai_stages(build))
        except ai_guide.AIError as exc:
            raise ApiError(str(exc), status=exc.status) from exc
        return {
            "build_id": build.id,
            "build_name": build.name,
            "season": str(season.id if season else build.season),
            "season_label": season.label if season else "",
            "guide": generation.as_dict(),
            "stages": self._ai_stages(build),
            "google": gdrive.status(),
            "settings": ai_guide.public_settings(),
        }

    def ai_guide_export(self, build_id: str, fmt: str = "html", *, open_it: bool = False) -> dict:
        build, season = self._ai_build(build_id)
        season_key = str(season.id if season else build.season)
        generation = ai_guide.load_cached(build.id, season_key)
        if generation is None:
            raise ApiError("먼저 AI 가이드를 생성해 주세요.", status=409)
        generation.build_name = build.name
        fmt = (fmt or "html").lower()
        if fmt in ("md", "markdown", "txt"):
            path = ai_guide.export_markdown(generation)
            kind = "markdown"
        else:
            path = ai_guide.export_html(generation)
            kind = "html"
        opened = False
        if open_it:
            try:
                import webbrowser

                opened = webbrowser.open(path.resolve().as_uri())
            except Exception:  # noqa: BLE001
                opened = False
        return {"path": str(path), "format": kind, "opened": bool(opened), "build_id": build.id}

    def ai_guide_clear(self, build_id: str) -> dict:
        build, season = self._ai_build(build_id)
        season_key = str(season.id if season else build.season)
        return {"build_id": build.id, "cleared": ai_guide.clear_cached(build.id, season_key)}

    # -- Google Drive (v2.1.0) -------------------------------------------
    def google_status(self) -> dict:
        return gdrive.status()

    def save_google_client(self, payload: dict) -> dict:
        try:
            gdrive.save_client(
                text=str(payload.get("client_json") or ""),
                client_id=str(payload.get("client_id") or ""),
                client_secret=str(payload.get("client_secret") or ""),
            )
        except gdrive.DriveError as exc:
            raise ApiError(str(exc), status=exc.status) from exc
        return gdrive.status()

    def google_connect(self) -> dict:
        try:
            gdrive.connect()
        except gdrive.DriveError as exc:
            raise ApiError(str(exc), status=exc.status) from exc
        return gdrive.status()

    def google_disconnect(self) -> dict:
        try:
            gdrive.clear_token(revoke=True)
        except gdrive.DriveError:
            pass
        return gdrive.status()

    def ai_guide_upload_drive(self, build_id: str, folder_name: str = "") -> dict:
        """캐시된 AI 가이드를 Google Docs 로 만든다."""
        build, season = self._ai_build(build_id)
        season_key = str(season.id if season else build.season)
        generation = ai_guide.load_cached(build.id, season_key)
        if generation is None:
            raise ApiError("먼저 AI 가이드를 생성해 주세요.", status=409)
        generation.build_name = build.name
        if not generation.season:
            generation.season = season_key
        title = ai_guide.docs_title(generation)
        try:
            made = gdrive.upload_html(title, ai_guide.render_docs_html(generation),
                                      folder_name=str(folder_name or "").strip())
        except gdrive.DriveError as exc:
            raise ApiError(str(exc), status=exc.status) from exc
        return {"build_id": build.id, "title": title, **made, "google": gdrive.status()}

    def export_guide_html(self, build_id: str, variant: str = "") -> Path:
        with self.lock:
            made = self._guide(build_id, variant)
        return guide_mod.export_html(made)

    # -- 내보내기 ----------------------------------------------------------
    def export_text(self, fmt: str = "md") -> tuple[str, str]:
        with self.lock:
            result = self.result
            if result is None:
                raise ApiError("먼저 검사를 실행해 주세요.", status=409)
            fmt = (fmt or "md").lower()
            if fmt in ("json",):
                body = report.render_json(result)
                ext = "json"
            elif fmt in ("txt", "text"):
                body = report.render_text(result)
                ext = "txt"
            else:
                body = report.render_markdown(result)
                ext = "md"
            stamp = result.generated_at.strftime("%Y%m%d-%H%M")
        name = f"poe-starter-report-{stamp}.{ext}"
        return body, name

    def write_export(self, fmt: str, path: str) -> Path:
        body, _ = self.export_text(fmt)
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
        return target

    # -- 카탈로그 ----------------------------------------------------------
    def sync_catalog(self, *, dry_run: bool = False) -> dict:
        with self.lock:
            try:
                rep = catalog.sync_library(self.library, dry_run=dry_run)
            except Exception as exc:  # noqa: BLE001
                raise ApiError(f"스타터 최신화 실패: {exc}", status=502) from exc
            if rep.changed and not dry_run:
                self.result = None  # 새 스타터가 다음 검사에 반영되도록
            self.sync_info = {
                "catalog": rep.location or catalog.CATALOG_URL,
                "updated": rep.updated_label,
                "last_sync": time.strftime("%Y-%m-%d %H:%M:%S"),
                "saved": rep.saved,
                "live": self.sync_info.get("live", {}),
            }
            data = rep.to_dict()
            data["summary"] = rep.summary()
            data["lines"] = rep.lines()
            data["changed"] = rep.changed
            data["counts"] = self._library_counts()
            return data

    def sync_live(self, *, dry_run: bool = False, games: list[str] | None = None) -> dict:
        """실시간(EXILEFILTER·유튜브) 빌드 수집 — ① 원격 카탈로그 뒤에 이어서 실행한다."""
        target = [
            datafiles.normalize_game(game) for game in (games or list(datafiles.GAMES))
        ]
        with self.lock:
            try:
                rep = live_sync.sync_live(self.library, games=target, dry_run=dry_run)
            except Exception as exc:  # noqa: BLE001 - 수집기는 원칙적으로 예외를 올리지 않는다
                raise ApiError(f"실시간 빌드 수집 실패: {exc}", status=502) from exc
            if rep.changed and not dry_run:
                self.result = None  # 새 스타터가 다음 검사·추천에 반영되도록
            live = rep.to_dict()
            live["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            self.sync_info["live"] = live
            live["counts_all"] = self._library_counts()
            return live

    # -- 로컬 파일 도우미 ---------------------------------------------------
    def default_export_dir(self) -> Path:
        home = Path.home()
        downloads = home / "Downloads"
        return downloads if downloads.exists() else home


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def _finite(value, default: float = 0.0) -> float:
    """NaN·무한대는 JSON/JS 로 넘기면 깨지므로 유한값으로 바꾼다."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _rounded(value) -> int:
    return int(round(min(abs(_finite(value)), 1e15)))


def _clean_numbers(value):
    if isinstance(value, float):
        return value if math.isfinite(value) else 0.0
    if isinstance(value, dict):
        return {key: _clean_numbers(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean_numbers(item) for item in value]
    return value


def _json_bytes(data) -> bytes:
    return json.dumps(_clean_numbers(data), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _redact_secret(text: str) -> str:
    """오류 문구에 API 키·키가 들어간 URL 이 남지 않게 한다."""
    text = str(text or "")
    text = re.sub(r"([?&]key=)[^&\s\"']+", r"\1***", text)
    try:
        key = ai_guide.load_config().get("api_key") or ""
    except Exception:  # noqa: BLE001
        key = ""
    if key and len(key) >= 8:
        text = text.replace(key, "***")
    try:
        secret = gdrive.load_client().get("client_secret") or ""
    except Exception:  # noqa: BLE001
        secret = ""
    if secret and len(secret) >= 8:
        text = text.replace(secret, "***")
    try:
        token = gdrive.load_token().get("access_token") or ""
    except Exception:  # noqa: BLE001
        token = ""
    if token and len(token) >= 16:
        text = text.replace(token, "***")
    return text


class Handler(BaseHTTPRequestHandler):
    server_version = f"PoE-Starter-Checker/{__version__}"
    protocol_version = "HTTP/1.1"

    # -- 응답 ------------------------------------------------------------
    def log_message(self, fmt, *args):  # pragma: no cover - 조용히
        return

    def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):  # pragma: no cover
            pass

    def _error(self, message: str, status: int = 400) -> None:
        self._json({"ok": False, "error": _redact_secret(message)}, status)

    def _json(self, data, status: int = 200) -> None:
        self._send(status, _json_bytes(data), "application/json; charset=utf-8")

    # -- 공통 ------------------------------------------------------------
    @property
    def state_obj(self) -> AppState:
        return self.server.app_state  # type: ignore[attr-defined]

    @property
    def token(self) -> str:
        return self.server.token  # type: ignore[attr-defined]

    def _check_token(self) -> bool:
        supplied = self.headers.get("X-App-Token") or ""
        if not supplied:
            supplied = parse_qs(urlparse(self.path).query).get("token", [""])[0]
        return secrets.compare_digest(supplied, self.token)

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise ApiError("요청 본문이 너무 큽니다.", status=413)
        raw = self.rfile.read(length)
        if not raw.strip():
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(f"JSON 본문을 읽지 못했습니다: {exc}") from exc
        if not isinstance(data, dict):
            raise ApiError("JSON 객체를 보내 주세요.")
        return data

    # -- GET -------------------------------------------------------------
    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
        if path.startswith("/api/"):
            if not self._check_token():
                return self._error("접근 토큰이 없습니다.", 403)
            try:
                return self._api_get(path, query)
            except ApiError as exc:
                return self._error(str(exc), exc.status)
            except Exception as exc:  # noqa: BLE001
                return self._error(f"처리 중 오류: {exc}", 500)
        return self._static(path)

    def _api_get(self, path: str, query: dict) -> None:
        state = self.state_obj
        if path == "/api/state":
            return self._json({"ok": True, **state.state()})
        if path == "/api/builds":
            return self._json({"ok": True, **state.builds(query.get("game"), query.get("season"))})
        if path == "/api/seasons":
            return self._json({"ok": True, **state.seasons_payload(query.get("game"))})
        if path == "/api/settings":
            return self._json({"ok": True, "settings": state.ai_settings(), "version": __version__})
        if path == "/api/google":
            return self._json({"ok": True, "google": state.google_status()})
        if path == "/api/ai-guide":
            return self._json({"ok": True, **state.ai_guide_get(query.get("build_id", ""), query.get("season", ""))})
        if path == "/api/ai-guide/html":
            payload = state.ai_guide_get(query.get("build_id", ""), query.get("season", ""))
            guide = payload.get("guide")
            if not guide:
                raise ApiError("먼저 AI 가이드를 생성해 주세요.", status=409)
            generation = ai_guide.Generation(
                content=guide.get("content", ""), model=guide.get("model", ""),
                created_at=guide.get("created_at", ""), build_id=payload["build_id"],
                season=payload.get("season", ""), build_name=payload.get("build_name", ""),
            )
            return self._json({"ok": True, "html": ai_guide.render_html(generation)})
        if path == "/api/news":
            refresh = str(query.get("refresh", "")).lower() in ("1", "true", "yes")
            return self._json({"ok": True, **state.news(game=query.get("game"), refresh=refresh)})
        if path == "/api/result":
            return self._json({"ok": True, **state.result_payload()})
        if path == "/api/verdicts":
            return self._json(
                {"ok": True, **state.verdicts(
                    filter_=query.get("filter", "all"), q=query.get("q", ""))}
            )
        if path == "/api/buffs":
            try:
                top = int(query.get("top", 15))
                min_buff = float(query.get("min", 3))
            except ValueError:
                raise ApiError("표시 개수·최소 상향률 값이 올바르지 않습니다.")
            return self._json({"ok": True, **state.buffs(top=top, min_buff=min_buff,
                                                        kind=query.get("kind", ""))})
        if path == "/api/recommend":
            try:
                limit = int(query.get("limit", 10))
            except ValueError:
                raise ApiError("표시 개수가 올바르지 않습니다.")
            return self._json({"ok": True, **state.recommend(query.get("category", "allrounder"), limit)})
        if path == "/api/guide":
            return self._json({"ok": True, "guide": state.guide(query.get("build_id", ""),
                                                                query.get("variant", ""))})
        if path == "/api/guide/code":
            return self._json({"ok": True, "code": state.guide_code(query.get("build_id", ""),
                                                                    query.get("variant", ""))})
        if path == "/api/ceiling":
            return self._json({"ok": True, "ceiling": state.ceiling(query.get("build_id", ""))})
        if path == "/api/guide/html":
            made = state.guide(query.get("build_id", ""))
            return self._json({"ok": True, "html": made})
        if path == "/api/health":
            return self._json({"ok": True, "version": __version__, "pid": __import__("os").getpid()})
        if path == "/api/wizard/step1":
            return self._json({"ok": True, **state.wizard_step1(query)})
        if path == "/api/wizard/step2":
            return self._json({"ok": True, **state.wizard_step2(
                query.get("skill", ""), query.get("game"))})
        if path == "/api/wizard/step3":
            return self._json({"ok": True, **state.wizard_step3(
                query.get("skill", ""), query.get("ascend", query.get("ascendancy", "")),
                query.get("game"))})
        if path == "/api/wizard/guide.txt":
            return self._json({"ok": True, **state.wizard_markdown(
                query.get("skill", ""), query.get("ascend", query.get("ascendancy", "")),
                query.get("game"))})
        if path == "/api/wizard/ai":
            return self._json({"ok": True, **state.wizard_ai(
                query.get("skill", ""), query.get("ascend", query.get("ascendancy", "")),
                query.get("game"))})
        if path == "/api/wizard/price":
            return self._json({"ok": True, **state.wizard_price(
                query.get("skill", ""), query.get("game"),
                refresh=query.get("refresh") in ("1", "true", "yes"))})
        raise ApiError("없는 API 주소입니다.", status=404)

    def _static(self, path: str) -> None:
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        if name not in STATIC_FILES:
            return self._send(404, b"Not found", "text/plain; charset=utf-8")
        target = WEB_DIR / name
        if not target.is_file():
            return self._send(404, b"Not found", "text/plain; charset=utf-8")
        try:
            body = target.read_bytes()
        except OSError:
            return self._send(500, b"Cannot read asset", "text/plain; charset=utf-8")
        if name == "index.html":
            body = body.replace(_TOKEN_PLACEHOLDER.encode(), self.token.encode())
            body = body.replace(_VERSION_PLACEHOLDER.encode(), __version__.encode())
            try:
                self.state_obj.note_page_served()
            except Exception:  # pragma: no cover - 진단용 신호는 실패해도 무시
                pass
        self._send(200, body, STATIC_FILES[name])

    # -- POST ------------------------------------------------------------
    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if not path.startswith("/api/"):
            return self._error("없는 주소입니다.", 404)
        if not self._check_token():
            return self._error("접근 토큰이 없습니다.", 403)
        try:
            payload = self._read_json()
        except ApiError as exc:
            return self._error(str(exc), exc.status)
        try:
            return self._api_post(path, payload)
        except ApiError as exc:
            return self._error(str(exc), exc.status)
        except Exception as exc:  # noqa: BLE001
            return self._error(f"처리 중 오류: {exc}", 500)

    def _api_post(self, path: str, payload: dict) -> None:
        state = self.state_obj
        if path == "/api/game":
            game = state.set_game(payload.get("game") or datafiles.GAME_POE1)
            return self._json({"ok": True, "game": game, "state": state.state()})
        if path == "/api/season":
            game = datafiles.normalize_game(payload.get("game") or state.game)
            season_id = state.set_season(payload.get("season") or payload.get("id") or "", game)
            return self._json({"ok": True, "game": game, "season": season_id,
                               "seasons": state.seasons_payload(game),
                               "builds": state.builds(game, season_id)})
        if path == "/api/settings":
            return self._json({"ok": True, "settings": state.save_ai_settings(payload)})
        if path == "/api/settings/test":
            return self._json({"ok": True, **state.test_ai(payload), "settings": state.ai_settings()})
        if path == "/api/ai-guide/generate":
            return self._json({"ok": True, **state.ai_guide_generate(
                payload.get("build_id", ""), regenerate=bool(payload.get("regenerate")))})
        if path == "/api/ai-guide/export":
            return self._json({"ok": True, **state.ai_guide_export(
                payload.get("build_id", ""), payload.get("format", "html"),
                open_it=bool(payload.get("open")))})
        if path == "/api/ai-guide/clear":
            return self._json({"ok": True, **state.ai_guide_clear(payload.get("build_id", ""))})
        if path == "/api/google/client":
            return self._json({"ok": True, "google": state.save_google_client(payload)})
        if path == "/api/google/connect":
            return self._json({"ok": True, "google": state.google_connect()})
        if path == "/api/google/disconnect":
            return self._json({"ok": True, "google": state.google_disconnect()})
        if path == "/api/ai-guide/drive":
            return self._json({"ok": True, **state.ai_guide_upload_drive(
                payload.get("build_id", ""), str(payload.get("folder") or ""))})
        if path == "/api/analyze":
            return self._json({"ok": True, **state.analyze(payload)})
        if path == "/api/patch/text":
            return self._json({"ok": True, **state.load_patch_text(payload.get("url", ""))})
        if path == "/api/patch/file":
            return self._json({"ok": True, **state.load_patch_file(payload.get("path", ""))})
        if path == "/api/library/add":
            return self._json({"ok": True, **state.add_build(
                payload.get("source", ""),
                name=payload.get("name", ""),
                game=payload.get("game") or None,
                kind=payload.get("kind") or "custom",
                season_id=payload.get("season") or None,
            )})
        if path == "/api/library/remove":
            return self._json({"ok": True, **state.remove_build(payload.get("id", ""))})
        if path == "/api/sync":
            return self._json({"ok": True, **state.sync_catalog(dry_run=bool(payload.get("dry_run")))})
        if path == "/api/sync/live":
            games = payload.get("games") or None
            if isinstance(games, str):
                games = [games]
            return self._json({"ok": True, **state.sync_live(
                dry_run=bool(payload.get("dry_run")), games=games)})
        if path == "/api/export":
            fmt = payload.get("format", "md")
            body, name = state.export_text(fmt)
            out = {"format": fmt, "filename": name, "content": body, "bytes": len(body.encode())}
            if payload.get("save"):
                target = state.write_export(fmt, payload.get("path") or (state.default_export_dir() / name))
                out["path"] = str(target)
            return self._json({"ok": True, **out})
        if path == "/api/guide/open":
            made = state.export_guide_html(payload.get("build_id", ""), payload.get("variant", ""))
            opened = False
            try:
                import webbrowser

                opened = webbrowser.open(made.resolve().as_uri())
            except Exception:  # noqa: BLE001
                opened = False
            return self._json({"ok": True, "path": str(made), "opened": bool(opened)})
        if path == "/api/wizard/step1":
            return self._json({"ok": True, **state.wizard_step1(payload)})
        if path == "/api/wizard/ai":
            return self._json({"ok": True, **state.wizard_ai(
                payload.get("skill", ""), payload.get("ascend", payload.get("ascendancy", "")),
                payload.get("game"), regenerate=bool(payload.get("regenerate")))})
        if path == "/api/wizard/drive":
            return self._json({"ok": True, **state.wizard_drive(
                payload.get("skill", ""), payload.get("ascend", payload.get("ascendancy", "")),
                payload.get("game"), str(payload.get("folder") or ""))})
        if path == "/api/clipboard":
            text = payload.get("text", "")
            return self._json({"ok": True, "copied": copy_to_clipboard(text)})
        raise ApiError("없는 API 주소입니다.", status=404)


def copy_to_clipboard(text: str) -> bool:
    """백엔드 폴백 클립보드 복사(프론트 navigator.clipboard 실패 시)."""
    if not text:
        return False
    import subprocess
    import sys

    try:
        if sys.platform == "win32":
            proc = subprocess.run(["clip"], input=text.encode("utf-16le"), timeout=10)
            return proc.returncode == 0
        if sys.platform == "darwin":
            proc = subprocess.run(["pbcopy"], input=text.encode("utf-8"), timeout=10)
            return proc.returncode == 0
        for cmd in (["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
            try:
                proc = subprocess.run(cmd, input=text.encode("utf-8"), timeout=10)
                if proc.returncode == 0:
                    return True
            except FileNotFoundError:
                continue
    except Exception:  # noqa: BLE001
        return False
    return False


def make_server(state: AppState | None = None, *, host: str = "127.0.0.1", port: int = 0,
                web_dir: Path | None = None) -> ServerHandle:
    state = state or AppState()
    token = secrets.token_urlsafe(18)
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    httpd.app_state = state  # type: ignore[attr-defined]
    httpd.token = token  # type: ignore[attr-defined]
    url = f"http://{host}:{httpd.server_address[1]}/"
    return ServerHandle(httpd=httpd, url=url, state=state, token=token)


def start_server(state: AppState | None = None, *, host: str = "127.0.0.1",
                 port: int = 0) -> ServerHandle:
    handle = make_server(state, host=host, port=port)
    thread = threading.Thread(target=handle.httpd.serve_forever, name="poe-web", daemon=True)
    thread.start()
    handle.thread = thread
    return handle
