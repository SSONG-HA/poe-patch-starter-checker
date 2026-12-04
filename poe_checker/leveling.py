"""레벨링 젬 — 액트 초반에 무엇으로 밀고, 언제 주력 스킬로 갈아타는가 (v3.1.2).

문제(정우 님 지적, 2026-12-04):
  "금단의식 보고있는데 액트1에서 금단의식 잼 구할수 있나?"
  "세팅이 갖춰지기전에는 다른걸로 빌드업하라고 가이드를 해야지."

`금단의 의식`(16레벨 · 액트 2), `정의의 화염`(16레벨 · 자해), `신성한 유물`(메커니즘),
`폭발 화살`(28레벨)처럼 **액트 1부터 그대로 낄 수 없는 주력 스킬**을 1레벨부터
끼는 것처럼 보여 주면 안 된다. 그래서 세 단계로 나눠 정한다.

  1. **PoB 우선** — 연결된 검증 스타터 PoB 에 레벨링 스킬 세트(`Act 1 LEVELING`,
     `Level 1-12`, `Campaign` 등)가 있으면 그 주력·보조 젬을 그대로 쓴다.
  2. **빌드업 표** — `data/act_buildup.json` 의 스킬별 계획(왜 · 단계 · 전환 조건).
     신성한 유물 → 면죄, 금단의 의식 → 전염·정수 흡수, 정의의 화염 → 몰려오는 마그마.
  3. **요구 레벨 가드레일** — 위에 없어도 젬 요구 레벨(`gem_requirements.json`)이
     이 단계의 상한을 넘거나 변성 젬이면, 같은 분류·피해 유형에서 가장 먼저 살 수
     있는 젬으로 대신 민다. 표에 없는 젬을 지어내지 않는다.

변성 젬(`X of Y`)은 액트 상점에 없으므로 기본 젬으로 바꿔 보여 주고(1차 미궁 이후 교체),
드랍·후반 전용 보조 젬은 상점 기본 보조로 대체한다. 소켓 색(힘 🔴 / 민첩 🟢 / 지능 🔵)은
PoB Gems.lua 에서 만든 표를 쓴다. 표에 없으면 색 없이 이름만 보여 준다.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from functools import lru_cache

from . import datafiles, korean, naming

VARIANT_BADGE = "🧪 변성 젬 (미궁/거래소 전환)"
LATE_BADGE = "🔒 후반 전용 보조"
BASE_NOTE = "기본 젬"
BUILDUP_BADGE = "🛠️ 초반 빌드업 스킬 (전환 전)"
SWAP_BADGE = "🔄 전환 조건"
EARLY_IN_POB = "1레벨부터 가능"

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

# 변성 젬은 1차 미궁(액트 3) 이후부터 노려볼 수 있다.
SWAP_TIMING = {
    "acts13": "변성 젬·드랍 전용 보조는 아직 쓰지 않습니다. 액트 3 시오사에게서 기본 젬을 삽니다.",
    "acts410": "기본 젬으로 5연결을 맞춥니다. 변성 젬은 1차 미궁(액트 3) 이후부터 교체 후보입니다.",
    "early": "1차 미궁 이후 변성 젬을 거래소에서 사서 하나씩 교체합니다(코어템 확보와 함께).",
    "mid": "치명타 시 시전·각성 보조는 90레벨 이후, 6연결과 치명타 세팅이 갖춰진 뒤에 바꿉니다.",
    "endgame": "최종 6링크 그대로 — 각성 보조·변성 젬을 모두 사용합니다.",
}

# 이 단계에서 「1레벨부터 그냥 끼는」 것으로 봐도 되는 요구 레벨 상한
_LEVEL_CAP = {"acts13": 18, "acts410": 35}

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


@lru_cache(maxsize=1)
def _requirements() -> dict:
    path = datafiles.DATA_DIR / "gem_requirements.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("gems") or {}
    except (OSError, json.JSONDecodeError):
        return {}


@lru_cache(maxsize=1)
def _buildup_table() -> dict:
    path = datafiles.DATA_DIR / "act_buildup.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def requirement(name: str) -> dict:
    """젬 요구 레벨·입수처(poedb 3.30). 보조 젬은 이름 뒤에 ` Support` 가 붙어 있다."""
    table = _requirements()
    if not table:
        return {}
    hit = table.get(name)
    if hit is None:
        hit = table.get(f"{name} Support")
    return hit or {}


def req_level(name: str) -> int | None:
    level = requirement(name).get("level")
    return level if isinstance(level, int) else None


def availability(name: str, game: str = datafiles.GAME_POE1) -> dict:
    """`{"level": 16, "act": 2, "text": "16레벨 · 액트 2 예나 상점"}` — 표에 없으면 빈 값."""
    if datafiles.normalize_game(game) != datafiles.GAME_POE1:
        return {}
    row = requirement(name)
    if not row:
        return {}
    level = row.get("level")
    table = _buildup_table()
    npc_ko = table.get("npc_ko") or {}
    quests = row.get("quest") or []
    vendor = [q for q in quests if q.get("kind") == "vendor"]
    reward = [q for q in quests if q.get("kind") == "reward"]
    act = 0
    text = ""
    if vendor:
        first = min(vendor, key=lambda q: q.get("act") or 99)
        act = first.get("act") or 0
        npc = npc_ko.get(first.get("npc") or "", first.get("npc") or "")
        text = f"액트 {act}" + (f" {npc} 상점" if npc else " 상점")
    elif reward:
        first = min(reward, key=lambda q: q.get("act") or 99)
        act = first.get("act") or 0
        text = f"액트 {act} 퀘스트 보상"
    if level and text:
        text = f"{level}레벨 · {text}"
    elif level:
        text = f"{level}레벨"
    return {"level": level if isinstance(level, int) else None, "act": act, "text": text}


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
    req_level: int | None = None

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
            "req_level": self.req_level,
        }


def _ko(name: str, game: str = datafiles.GAME_POE1) -> str:
    return korean.translate_name(game, name) or name


def chip(name: str, *, support: bool = False, game: str = datafiles.GAME_POE1,
         badge: str = "", note: str = "", original: str = "") -> GemChip:
    return GemChip(name=name, name_ko=_ko(name, game), support=support,
                   colors=colors_of(name), badge=badge, note=note, original=original,
                   req_level=req_level(name))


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
    cap = _LEVEL_CAP.get(stage_key)
    out: list[GemChip] = []

    def usable(name: str) -> bool:
        if is_late_support(name):
            return False
        level = req_level(name)
        return not (cap and level and level > cap)

    if early:
        wanted = max(0, limit)
        for name in names:
            if len(out) >= wanted:
                break
            if is_variant(name):
                base = base_of(name)
                if base and base not in [c.name for c in out] and usable(base):
                    out.append(chip(base, support=True, note="변성 보조 → 기본 보조로 대체",
                                    original=name))
                continue
            if not usable(name):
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
                if candidate in [c.name for c in out] or not usable(candidate):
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

_EARLY_STAGES = ("acts13", "acts410")

# ---------------------------------------------------------------------------
# 1) PoB 레벨링 스킬 세트
# ---------------------------------------------------------------------------

_TITLE_NOISE_RE = re.compile(r"\^[0-9x]|\{[^}]*\}|\s+")


def _clean_title(title: str) -> str:
    return _TITLE_NOISE_RE.sub(" ", title or "").strip()


_RANGE_RE = re.compile(r"(\d{1,2})\s*(?:-|~|–|—|to)\s*(\d{1,3})")
_SINGLE_RE = re.compile(r"(?:lvl|level|lv)\.?\s*(\d{1,3})", re.I)


def _title_span(title: str) -> tuple[int, int] | None:
    """세트 제목에서 레벨 구간을 읽는다. `Level 1-12` → (1, 12)."""
    spans = [(int(a), int(b)) for a, b in _RANGE_RE.findall(title or "") if int(a) < int(b)]
    if spans:
        return min(a for a, _ in spans), max(b for _, b in spans)
    low = (title or "").lower()
    act = re.search(r"acts?\s*(\d{1,2})", low)
    if act:
        # "Act 1 LEVELING [ HF TOTEM ]" 처럼 액트가 적혀 있으면 그 구간만 담당한다.
        value = int(act.group(1))
        upper = re.search(r"acts?\s*\d{1,2}\s*[-~]\s*(\d{1,2})", low)
        if upper:
            return value, int(upper.group(1))
        return value, min(67, value * 10)
    if "campaign" in low or "leveling" in low or "levelling" in low:
        return 1, 67
    single = _SINGLE_RE.search(title or "")
    if single:
        value = int(single.group(1))
        return value, min(100, value + 12)
    return None


def _stage_score(span: tuple[int, int] | None, stage_key: str) -> int:
    if span is None:
        return 0
    low, high = span
    if stage_key == "acts13":
        return max(0, min(high, 30) - max(low, 1))
    return max(0, min(high, 67) - max(low, 30))


def _gem_name(element: ET.Element) -> str:
    return (element.get("nameSpec") or element.get("name") or "").strip()


def _set_groups(skill_set: ET.Element) -> list[dict]:
    groups: list[dict] = []
    for group in skill_set.findall("Skill"):
        if (group.get("enabled") or "true").lower() == "false":
            continue
        gems = [g for g in group.findall("Gem")
                if (g.get("enabled") or "true").lower() != "false" and _gem_name(g)]
        if not gems:
            continue
        actives = [g for g in gems if not naming.is_support_name(_gem_name(g))]
        supports = [g for g in gems if naming.is_support_name(_gem_name(g))]
        if not actives:
            continue
        # 보조가 많은 링크를 주력으로(오라·저주 한 칸짜리는 뒤로)
        groups.append({
            "actives": [_gem_name(g) for g in actives],
            "supports": [_gem_name(g) for g in supports],
            "score": len(supports) * 2 + (1 if len(actives) == 1 else 0),
        })
    groups.sort(key=lambda row: row["score"], reverse=True)
    return groups


def pob_leveling_sets(xml: str) -> list[dict]:
    """PoB `<SkillSet>` 중 레벨 구간을 알 수 있는 세트를 3단계 순서로 돌려준다.

    반환: `[{"title","span","main","supports","actives","score13","score410"}]`
    """
    if not xml or "<PathOfBuilding" not in xml:
        return []
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return []
    skills = root.find("Skills")
    if skills is None:
        return []
    out: list[dict] = []
    for skill_set in skills.findall("SkillSet"):
        title = _clean_title(skill_set.get("title") or "")
        groups = _set_groups(skill_set)
        if not groups:
            continue
        span = _title_span(title)
        best = groups[0]
        out.append({
            "id": skill_set.get("id") or "",
            "title": title,
            "span": span,
            "main": best["actives"][0],
            "actives": best["actives"],
            "supports": best["supports"],
            "score13": _stage_score(span, "acts13"),
            "score410": _stage_score(span, "acts410"),
        })
    return out


def _pob_pick(sets: list[dict], stage_key: str) -> dict | None:
    key = "score13" if stage_key == "acts13" else "score410"
    scored = [row for row in sets if row[key] >= 3]
    if not scored:
        return None
    return max(scored, key=lambda row: row[key])


# ---------------------------------------------------------------------------
# 2) 빌드업 표 · 3) 요구 레벨 가드레일
# ---------------------------------------------------------------------------

def _usable(name: str, cap: int | None) -> bool:
    if not name or is_variant(name):
        return False
    level = req_level(name)
    return not (cap and level and level > cap)


def _archetype(skill) -> dict | None:
    table = (_buildup_table().get("archetypes") or {})
    if not table:
        return None
    category = getattr(skill, "category", "") or ""
    damages = list(getattr(skill, "damage_types", []) or [])
    for damage in damages:
        row = table.get(f"{category}|{damage}")
        if row:
            return row
    for key in (category, "default"):
        row = table.get(key)
        if row:
            return row
    return None


# 피해를 내는 분류 — 이 안에 있으면 액트를 밀 수 있는 주력기다.
_DAMAGE_CATEGORIES = {"melee", "bow", "spell", "dot", "trap", "minion", "totem"}
# 피해 유형이 없어도 이 태그가 있으면 주력기(사이클론·대격변 같은 공격기).
_ATTACK_TAGS = {"attack"}
# 피해 유형이 없는데 이 태그가 붙으면 보조 기술(오라·저주·링크 등).
_UTILITY_TAGS = {"aura", "herald", "link", "warcry", "banner", "stance",
                 "guard", "offering", "golem", "mark", "minion"}


def is_damage_skill(skill) -> bool:
    """액트를 밀 수 있는(피해를 내는) 스킬인가.

    분류만 보면 사이클론·대격변 같은 주력기까지 `movement`/`utility` 로 떨어져
    빌드업에서 빠진다. 반대로 오라·저주는 피해 유형이 없어도 `spell` 태그가 붙는다.
    그래서 분류 → 공격 태그 → 피해 유형(보조 태그 제외) 순으로 본다.
    """
    category = getattr(skill, "category", "") or ""
    tags = set(getattr(skill, "tags", []) or ())
    if tags & _UTILITY_TAGS:
        return False
    if category in _DAMAGE_CATEGORIES:
        return True
    if tags & _ATTACK_TAGS:
        return True
    return bool(getattr(skill, "damage_types", None))


def branch_keys(skill) -> list[str]:
    """액트 레벨링 갈래 후보 — (분류 × 피해 유형) 조합. 앞에서부터 쓴다.

    정우 님 지시(2026-12-04): "직업군이 같다고 다 똑같이 가이드 하지말고,
    전환할 때 노드 변경이 최소화되는 쪽으로."
    """
    damages = set(getattr(skill, "damage_types", []) or [])
    category = getattr(skill, "category", "") or ""
    tags = set(getattr(skill, "tags", []) or ())
    attack = category in ("melee", "bow") or "attack" in tags
    faith = "chaos_attack" if attack else "chaos_spell"
    keys: list[str] = []
    if category == "trap":
        keys.append("trap")
    if category == "minion":
        keys.append("minion")
    if category == "totem":
        keys.append("totem")
    if "카오스" in damages:
        keys.append(faith)
    elif attack:
        keys.append("attack_bow" if category == "bow" else "attack_melee")
        keys.append("attack_bow" if category != "bow" else "attack_melee")
    else:
        keys.append("spell")
    keys.append("default")
    return keys


def class_ladder(skill, class_name: str) -> dict | None:
    """직업 × 아키타입 액트 레벨링 사다리 — 가장 진행하기 쉬운 스킬부터.

    `{"note": ..., "node": ..., "steps": [{"lv","main","also","supports"}]}`
    """
    classes = (_buildup_table().get("classes") or {})
    row = classes.get(class_name or "") or {}
    if not row and class_name:
        # 전직 이름이 들어와도 받아 준다(예: Chieftain → Marauder).
        try:
            from . import treegraph
            row = classes.get(treegraph.class_of(class_name)) or {}
        except Exception:  # noqa: BLE001
            row = {}
    branches = row.get("branches") or {}
    if not branches:
        return None
    for key in branch_keys(skill):
        ladder = branches.get(key)
        if ladder and ladder.get("steps"):
            return ladder
    return None


def _plan_entry(name: str) -> dict | None:
    gems = (_buildup_table().get("gems") or {})
    if not gems:
        return None
    if name in gems:
        return gems[name]
    base = base_of(name)
    return gems.get(base) if base else None


def _why_from_requirement(name: str, main: str, game: str) -> str:
    have = availability(name, game)
    target = _ko(name, game)
    if have.get("level"):
        where = have.get("text", "")
        head = f"({have['level']}레벨" + (f" · {where.split(' · ')[-1]})" if " · " in where else ")")
        target += head
    main_level = req_level(main)
    early = f"{_ko(main, game)}({main_level}레벨)" if main_level else _ko(main, game)
    return (f"{target} 은(는) 액트 초반에 낄 수 없습니다 — 먼저 진행이 편한 {early} 로 밀고, "
            f"조건이 갖춰지면 주력 스킬로 교체합니다.")


def _ladder_steps(ladder: dict, target: str, swap_at: str) -> list[dict]:
    """직업 사다리 → 화면용 단계(1~11 … → 전환).

    사다리 마지막 칸이 이미 주력 스킬이면 전환 칸을 겹쳐 넣지 않는다.
    """
    steps: list[dict] = []
    covered = False
    for row in ladder.get("steps") or []:
        gems = [row.get("main", "")] + list(row.get("also") or [])
        gems = [g for g in gems if g]
        if target and target in gems:
            covered = True
        steps.append({"lv": row.get("lv", ""), "gems": gems, "note": row.get("note", "")})
    if target and not covered:
        steps.append({"lv": swap_at or "전환", "gems": [target], "note": "주력 스킬로 전환"})
    return steps


def _append_swap_step(steps: list[dict], target: str, swap_at: str) -> list[dict]:
    """표의 단계 목록 끝에 「주력 스킬로 전환」 칸을 붙인다(이미 있으면 그대로)."""
    if not target or not steps:
        return steps
    if any(target in (row.get("gems") or []) for row in steps):
        return steps
    return steps + [{"lv": swap_at or "전환", "gems": [target], "note": "주력 스킬로 전환"}]


def buildup_for(skill, stage_key: str, game: str = datafiles.GAME_POE1, *,
                pob_xml: str = "", verified: bool = True,
                class_name: str = "") -> dict | None:
    """이 단계에서 「빌드업 스킬로 미는」 계획. 필요 없으면 None."""
    if datafiles.normalize_game(game) != datafiles.GAME_POE1:
        return None
    if stage_key not in _EARLY_STAGES:
        return None
    name = getattr(skill, "name", "") or ""
    if not name:
        return None
    cap = _LEVEL_CAP[stage_key]
    table = _buildup_table()
    entry = _plan_entry(name) or {}

    # 우선순위 1 — PoB 레벨링 세트 (검증 스타터일 때만: 뼈대 PoB 는 다른 스킬일 수 있다)
    if verified and pob_xml:
        picked = _pob_pick(pob_leveling_sets(pob_xml), stage_key)
        if picked:
            main = picked["main"]
            if is_variant(main) and _usable(base_of(main), cap):
                main = base_of(main)
            if _usable(main, cap) and main != name:
                supports = [s for s in picked["supports"] if _usable(s, cap)]
                return {
                    "source": "pob",
                    "source_label": f"PoB 레벨링 세트 「{picked['title']}」",
                    "target": name,
                    "main": main,
                    "also": [g for g in picked["actives"][1:3] if g != main],
                    "supports": supports,
                    "why": (f"검증 스타터 PoB 의 레벨링 세트 「{picked['title']}」 을 그대로 옮겼습니다 — "
                            f"이 구간은 {_ko(main, game)} 로 밉니다."),
                    "node_reason": "스타터 제작자가 실제로 쓴 레벨링 구성이라 전환 부담도 그대로입니다.",
                    "steps": [{"lv": span_label(picked.get("span")), "gems": [main],
                               "note": "PoB 레벨링 세트 주력"}],
                    "swap": {
                        "at": "다음 단계(" + ("액트 4~10" if stage_key == "acts13" else "초반 맵") + ")",
                        "text": f"{_ko(name, game)} 세팅이 갖춰지면 다음 단계 PoB 세트로 넘어가며 교체합니다.",
                    },
                }

    # 우선순위 2 — 빌드업 표의 이 단계 명시 계획(메커니즘이 특정 램프를 요구하는 스킬)
    step = entry.get(stage_key)
    if step and step.get("main") == name and stage_key == "acts410":
        # 액트 4~10 은 이미 주력 스킬 구간 — 「전환 전」 배지를 붙이지 않는다.
        return None
    if step and _usable(step.get("main", ""), cap):
        swap = entry.get("swap") or {}
        return {
            "source": "table",
            "source_label": f"빌드업 표 · {_ko(name, game)}",
            "target": name,
            "main": step["main"],
            "also": [g for g in (step.get("also") or []) if _usable(g, cap)],
            "supports": [s for s in (step.get("supports") or []) if _usable(s, cap)],
            "why": entry.get("why", ""),
            "node_reason": entry.get("node", ""),
            "steps": (entry.get("steps13") if stage_key == "acts13" else []) or [],
            "swap": {"at": swap.get("at", ""), "text": swap.get("text", "")},
        }

    # 변성 젬 — 액트 상점에 없다. 기본 젬으로 민다.
    if is_variant(name):
        base = base_of(name)
        if base and _usable(base, cap):
            info = table.get("variants") or {}
            return {
                "source": "variant",
                "source_label": f"변성 젬 → 기본 젬 · {_ko(base, game)}",
                "target": name,
                "main": base,
                "also": [],
                "supports": [],
                "why": info.get("why", ""),
                "node_reason": "기본 젬과 변성 젬은 같은 트리를 쓰므로 노드 변경이 없습니다.",
                "steps": [],
                "swap": {"at": info.get("swap_at", ""), "text": info.get("swap", "")},
            }

    level = req_level(name)
    if not is_damage_skill(skill) and not entry.get("why"):
        return None              # 오라·저주·링크 같은 보조 기술은 액트 빌드업 대상이 아니다
    needs = bool(entry.get("why")) or (level is not None and level > 1)
    if not needs:
        return None              # 1레벨부터 쓸 수 있는 주력기 — 빌드업 불필요
    if stage_key == "acts410":
        return None              # 액트 4~10 은 주력 스킬을 이미 쓸 수 있는 구간

    # 우선순위 3 — 직업 × 아키타입 레벨링 사다리 (노드 변경 최소)
    ladder = class_ladder(skill, class_name)
    swap = entry.get("swap") or {}
    if ladder:
        first = ladder["steps"][0]
        main = first.get("main", "")
        if main and main != name and _usable(main, cap):
            swap_at = swap.get("at") or (f"레벨 {level}" if level else "전환 시점")
            why = entry.get("why") or (
                f"{_ko(name, game)}" + (f"({level}레벨)" if level else "") +
                " 은(는) 액트 초반에 낄 수 없습니다 — 진행이 가장 편한 "
                f"{_ko(main, game)}" + (f"({req_level(main)}레벨)" if req_level(main) else "") +
                " 로 액트를 밀고, 조건이 갖춰지면 교체합니다.")
            return {
                "source": "class",
                "source_label": f"{_class_ko(class_name)} 액트 레벨링 · {ladder.get('note', '')}".strip(" ·"),
                "target": name,
                "main": main,
                "also": [g for g in (first.get("also") or []) if _usable(g, cap)],
                "supports": [s for s in (first.get("supports") or []) if _usable(s, cap)],
                "why": why,
                "node_reason": ladder.get("node", ""),
                "steps": _ladder_steps(ladder, name, swap_at),
                "swap": {"at": swap_at,
                         "text": swap.get("text") or f"{_ko(name, game)} 젬과 세팅이 준비되면 교체."},
            }

    # 우선순위 4 — 마지막 안전망: 분류·피해 유형별 초반 젬
    arch = _archetype(skill)
    if not arch or not _usable(arch.get("main", ""), cap):
        return None
    have = availability(name, game)
    swap_at = f"레벨 {level}" + (f" · 액트 {have['act']}" if have.get("act") else "")
    return {
        "source": "requirement",
        "source_label": f"요구 레벨 가드레일 · {_ko(name, game)} {level}레벨",
        "target": name,
        "main": arch["main"],
        "also": [],
        "supports": [s for s in (arch.get("supports") or []) if _usable(s, cap)],
        "why": _why_from_requirement(name, arch["main"], game),
        "node_reason": "",
        "steps": [],
        "swap": {"at": swap_at,
                 "text": f"{_ko(name, game)} 젬을 확보하면 곧바로 교체" + (
                     f"({have['text']})." if have.get("text") else ".")},
    }


def _class_ko(class_name: str) -> str:
    if not class_name:
        return ""
    try:
        from . import treegraph
        return treegraph.class_label(class_name)
    except Exception:  # noqa: BLE001 - 이름 표가 없어도 동작해야 한다
        return class_name


def span_label(span) -> str:
    if not span:
        return ""
    low, high = span
    return f"{low}~{high}레벨"


def _main_note(plan: dict, game: str) -> str:
    """빌드업 주력 칩에 다는 한 줄 — 요구 레벨/입수처."""
    have = availability(plan["main"], game)
    return have.get("text", "")


def build_links(skill, stage_key: str, game: str, plan: dict) -> dict:
    """빌드업 계획 → 화면·Markdown 이 같이 쓰는 링크 dict."""
    count, label = _STAGE_LINKS.get(stage_key, (3, "3연결"))
    main = chip(plan["main"], game=game, note=_main_note(plan, game))
    supports = [chip(name, support=True, note="") for name in plan["supports"]][:count]
    also = [chip(name, game=game, note=availability(name, game).get("text", ""))
            for name in plan.get("also") or []]
    gems = [main.to_dict()] + [c.to_dict() for c in supports]
    title = f"{label}: {main.name_ko}" + (
        " + " + " + ".join(c.name_ko for c in supports) if supports else "")
    raw_steps = _append_swap_step(list(plan.get("steps") or []), plan.get("target", ""),
                                  (plan.get("swap") or {}).get("at", ""))
    steps = []
    for row in raw_steps:
        steps.append({
            "lv": row.get("lv", ""),
            "gems": [{"name": n, "name_ko": _ko(n, game), "dots": "".join(
                _COLOR_DOT[c] for c in colors_of(n))} for n in row.get("gems") or []],
            "note": row.get("note", ""),
        })
    return {
        "label": label,
        "gems": gems,
        "text": title,
        "note": "",
        "swap": SWAP_TIMING.get(stage_key, ""),
        "early": True,
        "buildup": {
            "badge": BUILDUP_BADGE,
            "source": plan["source"],
            "source_label": plan.get("source_label", ""),
            "target": plan.get("target", ""),
            "target_ko": _ko(plan.get("target", ""), game),
            "why": plan.get("why", ""),
            "node_reason": plan.get("node_reason", ""),
            "also": [c.to_dict() for c in also],
            "steps": steps,
            "swap_badge": SWAP_BADGE,
            "swap_at": (plan.get("swap") or {}).get("at", ""),
            "swap_text": (plan.get("swap") or {}).get("text", ""),
        },
    }


def links_for(skill, stage_key: str, game: str = datafiles.GAME_POE1, *,
              pob_xml: str = "", verified: bool = True, class_name: str = "") -> dict:
    """단계별 「주력 젬 + 보조 젬」 링크 한 줄(소켓 색 포함)."""
    name = getattr(skill, "name", "") or ""
    if stage_key in _EARLY_STAGES:
        plan = buildup_for(skill, stage_key, game, pob_xml=pob_xml, verified=verified,
                           class_name=class_name)
        if plan:
            return build_links(skill, stage_key, game, plan)

    count, label = _STAGE_LINKS.get(stage_key, (3, "3연결"))
    early = stage_key in _EARLY_STAGES
    cap = _LEVEL_CAP.get(stage_key)
    entry = _plan_entry(name) or {}
    step = entry.get(stage_key) or {}

    if step and step.get("main") == name:
        # 이미 주력 스킬 구간(액트 4~10) — 표가 정해 둔 보조 젬을 그대로 쓴다.
        main = chip(name, game=game)
        supports = [chip(s, support=True) for s in (step.get("supports") or [])
                    if _usable(s, cap)][:count]
        also = [chip(g, game=game) for g in (step.get("also") or []) if _usable(g, cap)]
    else:
        main = main_chip(name, stage_key, game)
        have = availability(name, game) if early else {}
        if have.get("text"):
            main.note = main.note or have["text"]
        supports = support_chips(skill, stage_key, count)
        also = []

    gems = [main.to_dict()] + [c.to_dict() for c in supports]
    title = f"{label}: {main.name_ko}" + (
        " + " + " + ".join(c.name_ko for c in supports) if supports else "")
    note = SWAP_TIMING.get(stage_key, "")
    if early:
        note = "장비 소켓 색을 주력기 색에 맞추세요 — " + note
    out = {
        "label": label,
        "gems": gems,
        "text": title,
        "note": note,
        "swap": SWAP_TIMING.get(stage_key, ""),
        "early": early,
        "also": [c.to_dict() for c in also],
    }
    have = availability(name, game) if early else {}
    if early and have.get("text"):
        out["availability"] = have["text"]
    swap = entry.get("swap") or {}
    if early and swap.get("text"):
        out["condition"] = {"badge": SWAP_BADGE, "at": swap.get("at", ""), "text": swap["text"]}
    return out
