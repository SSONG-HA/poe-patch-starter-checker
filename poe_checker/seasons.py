"""시즌(리그) 메타데이터와 과거 시즌 스타터 아카이브.

- `data/seasons.json`  : 게임별 시즌 목록(리그명·기간·리그 요약·대표 메타)
- `data/archive/*.json`: 과거 시즌 대표 빌드(PoB 코드는 `data/archive/builds/`)

현재 시즌 빌드는 라이브러리(`starters.json`/사용자 library.json)가 담당하고,
과거 시즌은 이 아카이브가 읽기 전용으로 제공한다. 아카이브에는 실제로 확인한
pobb.in 링크만 넣는다(없는 빌드·가짜 코드 금지).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import datafiles, korean, library

SEASONS_FILE = datafiles.DATA_DIR / "seasons.json"
ARCHIVE_DIR = datafiles.DATA_DIR / "archive"


class SeasonError(RuntimeError):
    pass


@dataclass(frozen=True)
class Season:
    id: str
    game: str
    version: str
    league: str
    league_ko: str = ""
    expansion: str = ""
    start: str = ""
    end: str = ""
    current: bool = False
    summary: str = ""
    meta: tuple[str, ...] = ()

    @property
    def label(self) -> str:
        title = self.league_ko or self.league
        return f"{self.version} · {title}" if title else self.version

    @property
    def period(self) -> str:
        if self.start and self.end:
            return f"{self.start} ~ {self.end}"
        return self.start or ""

    def as_dict(self, *, builds: int | None = None) -> dict:
        out = {
            "id": self.id,
            "version": self.version,
            "game": self.game,
            "league": self.league,
            "league_ko": self.league_ko,
            "title": self.league_ko or self.league,
            "label": self.label,
            "expansion": self.expansion,
            "start": self.start,
            "end": self.end,
            "period": self.period,
            "current": self.current,
            "summary": self.summary,
            "meta": list(self.meta),
        }
        if builds is not None:
            out["builds"] = builds
        return out


def _load_raw() -> dict:
    try:
        return json.loads(SEASONS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SeasonError(f"시즌 데이터를 읽지 못했습니다: {exc}") from exc


def _season_from_dict(game: str, row: dict) -> Season:
    return Season(
        id=str(row.get("id") or row.get("version") or ""),
        game=datafiles.normalize_game(row.get("game") or game),
        version=str(row.get("version") or row.get("id") or ""),
        league=str(row.get("league") or ""),
        league_ko=str(row.get("league_ko") or ""),
        expansion=str(row.get("expansion") or ""),
        start=str(row.get("start") or ""),
        end=str(row.get("end") or ""),
        current=bool(row.get("current")),
        summary=str(row.get("summary") or ""),
        meta=tuple(str(x) for x in (row.get("meta") or [])),
    )


def seasons(game: str) -> list[Season]:
    """게임의 시즌 목록(최신 시즌이 먼저)."""
    target = datafiles.normalize_game(game)
    raw = _load_raw().get("games", {}).get(target, {})
    rows = [_season_from_dict(target, row) for row in raw.get("seasons", [])]
    return sorted(rows, key=lambda s: _version_key(s.version), reverse=True)


def _version_key(version: str) -> tuple:
    parts = []
    for piece in version.replace("-", ".").split("."):
        try:
            parts.append(int(piece))
        except ValueError:
            parts.append(0)
    return tuple(parts)


def current_id(game: str) -> str:
    target = datafiles.normalize_game(game)
    raw = _load_raw().get("games", {}).get(target, {})
    declared = str(raw.get("current") or "")
    if declared:
        return declared
    rows = seasons(target)
    return rows[0].id if rows else ""


def current(game: str) -> Season | None:
    target = datafiles.normalize_game(game)
    want = current_id(target)
    for season in seasons(target):
        if season.id == want:
            return season
    return None


def find(game: str, season_id: str) -> Season | None:
    target = datafiles.normalize_game(game)
    for season in seasons(target):
        if season.id == str(season_id):
            return season
    return None


def resolve(game: str, season_id: str | None) -> Season | None:
    """시즌 id 가 없거나 모르는 값이면 현재 시즌으로 맞춘다."""
    target = datafiles.normalize_game(game)
    if season_id:
        found = find(target, season_id)
        if found is not None:
            return found
    return current(target)


class Archive:
    """과거 시즌 대표 빌드(읽기 전용)."""

    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else ARCHIVE_DIR
        self._cache: dict[tuple[str, str], list[library.BuildEntry]] = {}
        self._meta: dict[str, dict] = {}

    def _path(self, game: str, season_id: str) -> Path:
        return self.root / f"{datafiles.normalize_game(game)}-{season_id}.json"

    def payload(self, game: str, season_id: str) -> dict | None:
        key = f"{datafiles.normalize_game(game)}-{season_id}"
        if key in self._meta:
            return self._meta[key]
        path = self._path(game, season_id)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        self._meta[key] = data
        return data

    def builds(self, game: str, season_id: str) -> list[library.BuildEntry]:
        target = datafiles.normalize_game(game)
        key = (target, str(season_id))
        if key in self._cache:
            return list(self._cache[key])
        data = self.payload(target, season_id)
        rows: list[library.BuildEntry] = []
        for item in (data or {}).get("builds", []):
            try:
                entry = library.BuildEntry(
                    id=str(item["id"]),
                    name=str(item.get("name") or item["id"]),
                    kind=str(item.get("kind") or "archive"),
                    game=target,
                    origin=str(item.get("origin") or ""),
                    source=str(item.get("source") or ""),
                    note=str(item.get("note") or ""),
                    code_file=str(item.get("code_file") or ""),
                    season=str(season_id),
                )
            except (KeyError, TypeError):
                continue
            rows.append(entry)
        self._cache[key] = rows
        return list(rows)

    def get(self, build_id: str) -> library.BuildEntry | None:
        build_id = (build_id or "").strip()
        if not build_id:
            return None
        for game in datafiles.GAMES:
            for season in seasons(game):
                for entry in self.builds(game, season.id):
                    if entry.id == build_id:
                        return entry
        return None

    def rows(self, game: str, season_id: str) -> list[dict]:
        """UI 카드용 행(라이브러리 rows 와 같은 모양 + 아카이브 표시)."""
        data = self.payload(game, season_id) or {}
        meta = {row.get("id"): row for row in data.get("builds", [])}
        out = []
        for entry in self.builds(game, season_id):
            extra = meta.get(entry.id, {})
            class_en = extra.get("ascendancy") or extra.get("class") or ""
            main_en = ", ".join(extra.get("main") or [])
            out.append({
                "id": entry.id,
                "name": entry.name,
                "kind": entry.kind_label,
                "game": entry.game_label,
                "game_key": entry.game,
                "class": class_en,
                "class_ko": korean.translate_name(game, class_en),
                "level": extra.get("level") or "",
                "main": main_en,
                "main_ko": ", ".join(korean.translate_name(game, name)
                                     for name in (extra.get("main") or []) if name),
                "tree": extra.get("tree") or "",
                "error": "",
                "season": season_id,
                "archived": True,
                "origin": entry.origin,
                "source": entry.source,
                "note": entry.note,
                "has_code": bool(entry.code_file),
                "custom": False,
                "mine": False,
                "plan": {},
                "surface": [],
                "ceiling": {"available": False},
            })
        return out

    def count(self, game: str, season_id: str) -> int:
        return len(self.builds(game, season_id))
