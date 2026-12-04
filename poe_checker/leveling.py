"""레벨링 젬 — 변성 젬·고레벨 보조 젬을 액트 1~10 에서 떼어 놓는다 (v3.1.0).

문제: 빌드 PoB 의 최종 6링크를 그대로 레벨링 표에 옮기면
`영혼 희생의 금단의 의식`(변성 젬)이나 `치명타 시 시전 보조`(드랍 전용)처럼
**액트 1~10 에서 구할 수 없는 젬**이 1~30레벨 칸에 들어간다.

규칙:
  · 변성 젬(`X of Y`)은 `🧪 변성 젬 (미궁/거래소 전환)` 배지로 표시하고,
    액트 1~3 · 액트 4~10 표에서는 **기본 젬(`X`)** 으로 바꿔 보여 준다.
  · `강화/확대/계몽 보조`, `각성 …`, `치명타 시 시전`, `시전 중 시전` 처럼
    드랍·후반 전용 보조 젬은 액트 1~10 에서 빼고 상점 기본 보조로 대체한다.
  · 소켓 색(힘 🔴 / 민첩 🟢 / 지능 🔵)은 PoB Gems.lua 에서 만든 표를 쓴다.
  · 어느 것도 지어내지 않는다 — 표에 없으면 색 없이 이름만 보여 준다.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache

from . import datafiles, korean, naming

VARIANT_BADGE = "🧪 변성 젬 (미궁/거래소 전환)"
LATE_BADGE = "🔒 후반 전용 보조"
BASE_NOTE = "기본 젬"

# 드랍·후반 전용이라 액트 1~10 상점에서 살 수 없는 보조 젬
_LATE_SUPPORTS = {
    "empower", "enhance", "enlighten",
    "cast on critical strike", "cast while channelling", "cast when damage taken",
    "greater spell echo", "pinpoint", "sacrifice", "prismatic burst", "fresh meat",
    "spellblade", "awakened empowered", "awakened enhance", "awakened enlighten",
}
_LATE_PREFIX = "awakened "

# 액트 1~3 에서 실제로 쓰는 저레벨 보조(상점·퀘스트 보상) — 대체용
_EARLY_SUPPORTS = {
    "fire": ["Added Fire Damage", "Faster Casting", "Increased Area of Effect"],
    "cold": ["Added Cold Damage", "Faster Casting", "Increased Area of Effect"],
    "lightning": ["Added Lightning Damage", "Faster Casting", "Increased Area of Effect"],
    "chaos": ["Added Chaos Damage", "Faster Casting", "Void Manipulation"],
    "physical": ["Melee Physical Damage", "Faster Attacks", "Added Fire Damage"],
    "attack": ["Added Fire Damage", "Faster Attacks", "Melee Physical Damage"],
    "melee": ["Melee Physical Damage", "Faster Attacks", "Life Gain on Hit"],
    "bow": ["Added Fire Damage", "Faster Attacks", "Pierce"],
    "spell": ["Faster Casting", "Added Lightning Damage", "Increased Area of Effect"],
    "minion": ["Minion Damage", "Minion Life", "Faster Casting"],
    "totem": ["Faster Casting", "Added Lightning Damage", "Elemental Focus"],
    "trap": ["Trap and Mine Damage", "Faster Casting", "Added Fire Damage"],
    "projectile": ["Added Fire Damage", "Faster Attacks", "Pierce"],
    "default": ["Added Fire Damage", "Faster Casting", "Life Gain on Hit"],
}

# 기본 젬조차 없거나 초반에 못 쓰는 주력기를 대신할 「액트 1 상점 스타터」
_STARTER_SKILLS = {
    "melee": "Ground Slam",
    "bow": "Burning Arrow",
    "spell": "Fireball",
    "minion": "Summon Raging Spirit",
    "totem": "Holy Flame Totem",
    "trap": "Explosive Trap",
    "dot": "Fireball",
    "utility": "Fireball",
}

# 변성 젬은 3차 미궁(액트 9) 이후부터 노려볼 수 있다.
SWAP_TIMING = {
    "acts13": "변성 젬·드랍 전용 보조는 아직 쓰지 않습니다. 액트 3 시오사에게서 기본 젬을 삽니다.",
    "acts410": "기본 젬으로 5연결을 맞춥니다. 변성 젬은 3차 미궁(액트 9) 이후부터 교체 후보입니다.",
    "early": "3차 미궁 이후 변성 젬을 거래소에서 사서 하나씩 교체합니다(코어템 확보와 함께).",
    "mid": "치명타 시 시전·각성 보조는 90레벨 이후, 6연결과 치명타 세팅이 갖춰진 뒤에 바꿉니다.",
    "endgame": "최종 6링크 그대로 — 각성 보조·변성 젬을 모두 사용합니다.",
}

_COLOR_KO = {"str": "힘", "dex": "민첩", "int": "지능"}
_COLOR_DOT = {"str": "🔴", "dex": "🟢", "int": "🔵"}

_VARIANT_RE = re.compile(r"^(?P<base>.+?)\s+of\s+(?P<suffix>.+)$", re.I)


@lru_cache(maxsize=1)
def _colors() -> dict:
    path = datafiles.DATA_DIR / "gem_colors.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("gems") or {}
    except (OSError, json.JSONDecodeError):
        return {}


def is_variant(name: str) -> bool:
    """`X of Y` 형태의 변성 젬인지. (Vaal 은 변성 젬이 아니므로 제외)"""
    text = (name or "").strip()
    if text.lower().startswith("vaal "):
        return False
    if not _VARIANT_RE.match(text):
        return False
    base = base_of(text)
    return bool(base) and naming.norm(base) in datafiles.active_gem_keys(datafiles.GAME_POE1)


def base_of(name: str) -> str:
    match = _VARIANT_RE.match((name or "").strip())
    if not match:
        return ""
    base = match.group("base").strip()
    if naming.norm(base) in datafiles.active_gem_keys(datafiles.GAME_POE1):
        return base
    return ""


def is_late_support(name: str) -> bool:
    key = naming.norm(name)
    if key.startswith(_LATE_PREFIX):
        return True
    return key in _LATE_SUPPORTS


def colors_of(name: str) -> list[str]:
    table = _colors()
    raw = table.get(name)
    if raw is None:
        for key, value in table.items():
            if naming.norm(key) == naming.norm(name):
                raw = value
                break
    return [c for c in (raw or []) if c in _COLOR_KO]


@dataclass
class GemChip:
    name: str
    name_ko: str
    support: bool = False
    colors: list[str] = field(default_factory=list)
    badge: str = ""
    note: str = ""
    original: str = ""     # 변성 젬을 기본 젬으로 바꾼 경우 원래 이름

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "name_ko": self.name_ko,
            "support": self.support,
            "colors": list(self.colors),
            "color_ko": " · ".join(_COLOR_KO[c] for c in self.colors),
            "dots": "".join(_COLOR_DOT[c] for c in self.colors),
            "badge": self.badge,
            "note": self.note,
            "original": self.original,
        }


def _ko(name: str, game: str = datafiles.GAME_POE1) -> str:
    return korean.translate_name(game, name) or name


def chip(name: str, *, support: bool = False, game: str = datafiles.GAME_POE1,
         badge: str = "", note: str = "", original: str = "") -> GemChip:
    return GemChip(name=name, name_ko=_ko(name, game), support=support,
                   colors=colors_of(name), badge=badge, note=note, original=original)


def main_chip(name: str, stage_key: str, game: str = datafiles.GAME_POE1) -> GemChip:
    """주력기 칩 — 초반 단계에서는 변성 젬을 기본 젬으로 바꾼다."""
    if stage_key in ("acts13", "acts410") and is_variant(name):
        base = base_of(name)
        if base:
            return chip(base, game=game, note=f"{BASE_NOTE} — {_ko(name, game)} 은(는) 미궁·거래소 전환",
                        original=name)
        starter = _STARTER_SKILLS.get("default", "Fireball")
        return chip(starter, game=game, note="액트 1 상점 스타터", original=name)
    badge = VARIANT_BADGE if is_variant(name) else ""
    return chip(name, game=game, badge=badge)


def support_chips(skill, stage_key: str, limit: int) -> list[GemChip]:
    """검증 링크의 보조 젬 → 단계에 맞는 보조 젬 칩."""
    names: list[str] = []
    for dep in getattr(skill, "dependencies", []) or []:
        if getattr(dep, "kind", "") != "support":
            continue
        if getattr(dep, "basis", "") == "일반 추천":
            continue
        if dep.name not in names:
            names.append(dep.name)

    early = stage_key in ("acts13", "acts410")
    out: list[GemChip] = []
    if early:
        wanted = max(0, limit)
        for name in names:
            if len(out) >= wanted:
                break
            if is_variant(name):
                base = base_of(name)
                if base and base not in [c.name for c in out]:
                    out.append(chip(base, support=True, note="변성 보조 → 기본 보조로 대체",
                                    original=name))
                continue
            if is_late_support(name):
                continue
            out.append(chip(name, support=True))
        # 모자라면 저레벨 상점 보조로 채운다(지어내지 않고 정해 둔 표에서만).
        if len(out) < wanted:
            tags = list(getattr(skill, "tags", []) or [])
            pool: list[str] = []
            for tag in tags + [getattr(skill, "category", "default")]:
                for candidate in _EARLY_SUPPORTS.get(tag, []):
                    if candidate not in pool:
                        pool.append(candidate)
            for candidate in pool + _EARLY_SUPPORTS["default"]:
                if len(out) >= wanted:
                    break
                if candidate in [c.name for c in out] or is_late_support(candidate):
                    continue
                out.append(chip(candidate, support=True, note="액트 1~3 상점 보조"))
    else:
        for name in names[:limit]:
            badge = VARIANT_BADGE if is_variant(name) else (
                LATE_BADGE if is_late_support(name) else "")
            out.append(chip(name, support=True, badge=badge))
    return out


_STAGE_LINKS = {
    "acts13": (2, "3연결"),
    "acts410": (4, "5연결"),
    "early": (5, "6연결 목표"),
    "mid": (5, "6연결 · 젬 20/20"),
    "endgame": (5, "6연결 · 우버용 교체"),
}


def links_for(skill, stage_key: str, game: str = datafiles.GAME_POE1) -> dict:
    """단계별 「주력 젬 + 보조 젬」 링크 한 줄(소켓 색 포함)."""
    count, label = _STAGE_LINKS.get(stage_key, (3, "3연결"))
    main = main_chip(getattr(skill, "name", ""), stage_key, game)
    supports = support_chips(skill, stage_key, count)
    gems = [main.to_dict()] + [c.to_dict() for c in supports]
    title = f"{label}: {main.name_ko}" + (
        " + " + " + ".join(c.name_ko for c in supports) if supports else "")
    early = stage_key in ("acts13", "acts410")
    note = SWAP_TIMING.get(stage_key, "")
    if early:
        note = "장비 소켓 색을 주력기 색에 맞추세요 — " + note
    return {
        "label": label,
        "gems": gems,
        "text": title,
        "note": note,
        "swap": SWAP_TIMING.get(stage_key, ""),
        "early": early,
    }
