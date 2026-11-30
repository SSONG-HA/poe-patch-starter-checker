"""고점(엔드게임) PoB — 스타터 카드에서 바로 여는 「고점 구성」.

`poe_checker/data/ceiling.json` 은 [tools/gen_ceiling.py](../tools/gen_ceiling.py) 가 만든 색인이고,
본문은 `data/ceiling/<build_id>.txt` 의 PoB 코드다. 세 가지 방식만 쓴다.

    internal  같은 PoB 안에 제작자가 넣어 둔 엔드게임 장비·스킬·트리 세트를 활성화한 코드
    cross     같은 목표 빌드가 라이브러리에 따로 있을 때 그 빌드의 고점 코드
    same      제작자 PoB 자체가 최종 구성(별도 상위 세트 없음)

`stats_valid` 는 **PoB 에 저장된 수치가 지금 활성화된 구성의 것인지**를 뜻한다. 내부 세트를
바꿔 활성화한 코드는 PoB 안의 PlayerStat 이 다른 구성 기준이라, 그 수치를 고점의 DPS 로
쓰지 않는다(앱은 「PoB에서 계산」으로 표시한다). 없는 수치를 지어내지 않는다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import datafiles, guide, library, pob

INDEX_FILE = datafiles.DATA_DIR / "ceiling.json"
STATS_FILE = datafiles.DATA_DIR / "ceiling_stats.json"

KIND_LABELS = {
    "internal": "제작자 PoB 내 엔드게임 세트",
    "cross": "목표 빌드의 고점 PoB",
    "same": "제작자 최종 구성",
}


@dataclass
class CeilingInfo:
    build_id: str
    kind: str
    label: str
    note: str
    source: str
    set_title: str
    code_file: str
    level: int | None
    ascendancy: str
    stats_valid: bool
    stats: dict = field(default_factory=dict)
    main_skills: list = field(default_factory=list)
    keystones: list = field(default_factory=list)
    code_length: int = 0

    @property
    def kind_label(self) -> str:
        return KIND_LABELS.get(self.kind, self.kind)

    def as_dict(self) -> dict:
        return {
            "build_id": self.build_id,
            "kind": self.kind,
            "kind_label": self.kind_label,
            "label": self.label,
            "note": self.note,
            "set_title": self.set_title,
            "level": self.level,
            "stats_valid": self.stats_valid,
            "stats": dict(self.stats),
            "main_skills": list(self.main_skills),
            "needs_pob_calc": not self.stats_valid and stats_for(self.build_id) is None,
            "computed": stats_for(self.build_id) is not None,
        }

    def code(self) -> str:
        path = datafiles.DATA_DIR / self.code_file
        if not path.exists():
            raise guide.GuideError(f"고점 PoB 코드가 없습니다: {self.code_file}")
        return path.read_text(encoding="utf-8", errors="replace").strip()


class CeilingEntry:
    """`guide.build_guide` 가 받는 빌드 항목과 같은 모양의 고점 PoB 항목."""

    def __init__(self, info: CeilingInfo, starter: library.BuildEntry) -> None:
        self.info = info
        self.id = info.build_id
        self.name = f"{starter.name} · 고점({info.label})"
        self.kind = starter.kind
        self.kind_label = "고점 PoB"
        self.game = starter.game
        self.origin = f"고점 · {info.kind_label}"
        self.source = starter.source
        self.note = info.note
        self.code_file = ""
        self._code = ""

    def payload(self) -> str:
        if not self._code:
            self._code = self.info.code()
        return self._code


@lru_cache(maxsize=1)
def _index() -> dict[str, CeilingInfo]:
    if not INDEX_FILE.exists():
        return {}
    payload = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    out: dict[str, CeilingInfo] = {}
    for build_id, row in (payload.get("builds") or {}).items():
        out[build_id] = CeilingInfo(
            build_id=build_id,
            kind=row.get("kind", "same"),
            label=row.get("label", ""),
            note=row.get("note", ""),
            source=row.get("source", build_id),
            set_title=row.get("set_title", ""),
            code_file=row.get("code_file", ""),
            level=row.get("level"),
            ascendancy=row.get("ascendancy", ""),
            stats_valid=bool(row.get("stats_valid")),
            stats=row.get("stats") or {},
            main_skills=row.get("main_skills") or [],
            keystones=row.get("keystones") or [],
            code_length=row.get("code_length", 0),
        )
    return out


@lru_cache(maxsize=1)
def _computed() -> dict:
    """PoB 로 다시 계산한 스타터·고점 수치(있으면). 제작자 저장값 대조를 통과한 빌드만 담긴다."""
    if not STATS_FILE.exists():
        return {}
    try:
        payload = json.loads(STATS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload.get("builds") or {}


def stats_for(build_id: str) -> dict | None:
    """{"starter": {...}, "high": {...}, "verified": True} 또는 None."""
    row = _computed().get(build_id)
    return row if row and row.get("verified") else None


def dps_of(row: dict) -> float:
    """PoB FullDPS·CombinedDPS·지속 피해 중 가장 큰 값(앱의 dps 규칙과 같다)."""
    return max(float(row.get(key) or 0) for key in ("dps", "combined", "dot"))


def info(build_id: str) -> CeilingInfo | None:
    return _index().get(build_id or "")


def entry(starter: library.BuildEntry) -> CeilingEntry | None:
    found = info(starter.id)
    return CeilingEntry(found, starter) if found else None


@lru_cache(maxsize=64)
def guide_for(build_id: str) -> guide.Guide | None:
    """고점 PoB 로 만든 가이드(장비·젬·패시브·메모)."""
    found = info(build_id)
    if found is None:
        return None
    starter = library.BuildLibrary.load(datafiles.DATA_DIR / "starters.json", seed=False).get(build_id)
    if starter is None:
        return None
    return guide.build_guide(CeilingEntry(found, starter))


def has_ceiling(build_id: str) -> bool:
    return info(build_id) is not None
