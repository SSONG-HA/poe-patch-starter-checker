"""방어구 베이스 가이드 — 방어도 / 회피 / 에너지 보호막 (v3.1.2).

정우 님 요청(2026-12-04): "빌드 가이드에서 장비는 방어/회피/에쉴 어떤걸로 맞춰야
하는지 알려주면 좋겠다."

읽는 순서
  1. 검증 스타터 PoB — 실제 착용 장비의 `Armour:` / `Evasion Rating:` /
     `Energy Shield:` 수치와 키스톤(`Chaos Inoculation` 등)에서 주 방어 기제를 읽는다.
     (지어내지 않고 PoB 에 적힌 숫자만 더한다.)
  2. PoB 가 없거나 장비가 비어 있으면 전직 → 직업 순으로 표에서 고른다(추정 표시).

각 유형에는 「무엇을 챙기면 되는지」 초보자용 한 줄을 붙인다.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from functools import lru_cache

from . import datafiles, treegraph

_SOURCE_POB = "PoB 장비"
_SOURCE_ASC = "전직 기준(추정)"

_TYPES = {
    "armour": {
        "label": "방어도",
        "bases": "힘 🔴 베이스",
        "tip": "사슬·판금 갑옷과 방패. 「방어도 % 증가」·생명력·원소 저항을 챙기고 결의(Determination) 오라를 켭니다.",
    },
    "evasion": {
        "label": "회피",
        "bases": "민첩 🟢 베이스",
        "tip": "가죽·사슬 갑옷. 「회피 % 증가」·주문 억제·생명력 위주로 챙기고 은총(Grace) 오라를 켭니다.",
    },
    "es": {
        "label": "에너지 보호막",
        "bases": "지능 🔵 베이스",
        "tip": "천·갑옷 베이스. 「에너지 보호막 % 증가」·에쉴 재생을 챙기고 단련(Discipline) 오라를 켭니다. 카오스 면역(CI)이면 생명력 대신 에쉴을 봅니다.",
    },
    "armour+evasion": {
        "label": "방어도 + 회피",
        "bases": "힘/민첩 🔴🟢 베이스",
        "tip": "혼합 베이스. 방어도 %·회피 %·주문 억제를 반씩 챙기고 결의·은총 중 하나를 고릅니다.",
    },
    "armour+es": {
        "label": "방어도 + 에너지 보호막",
        "bases": "힘/지능 🔴🔵 베이스",
        "tip": "혼합 베이스. 방어도 %·에쉴 %·생명력을 함께 챙기고 단련 오라를 곁들입니다.",
    },
    "evasion+es": {
        "label": "회피 + 에너지 보호막",
        "bases": "민첩/지능 🟢🔵 베이스",
        "tip": "혼합 베이스. 회피 %·에쉴 %·주문 억제를 챙기고 은총·단련을 같이 씁니다.",
    },
}

# 전직(승천) → 주 방어 기제. PoB 가 없을 때만 쓰는 추정 표.
_ASCENDANCY = {
    "Chieftain": "armour", "Juggernaut": "armour", "Berserker": "armour",
    "Gladiator": "armour", "Champion": "armour+evasion", "Slayer": "armour+evasion",
    "Deadeye": "evasion", "Pathfinder": "evasion", "Warden": "evasion",
    "Assassin": "evasion", "Saboteur": "evasion+es", "Trickster": "evasion+es",
    "Necromancer": "armour+es", "Occultist": "es", "Elementalist": "evasion",
    "Inquisitor": "armour+es", "Guardian": "armour+es", "Hierophant": "es",
    "Luminary": "armour+es", "Reliquarian": "armour+es", "Scavenger": "evasion+es",
    "Untouchable": "evasion", "Ancestral Commander": "armour", "Paladin": "armour",
}

_CLASS = {
    "Marauder": "armour",
    "Duelist": "armour",
    "Ranger": "evasion",
    "Shadow": "evasion",
    "Witch": "es",
    "Templar": "armour+es",
    "Scion": "armour+evasion",
}

_ARMOUR_RE = re.compile(r"^Armour:\s*([\d,]+)", re.M)
_EVASION_RE = re.compile(r"^Evasion Rating:\s*([\d,]+)", re.M)
_ES_RE = re.compile(r"^Energy Shield:\s*([\d,]+)", re.M)

_CI_KEYSTONES = {"Chaos Inoculation", "Eldritch Battery", "Mind over Matter"}

_AURA_HINTS = {
    "Determination": "armour",
    "Grace": "evasion",
    "Discipline": "es",
    "Defiance Banner": "armour",
}


@lru_cache(maxsize=1)
def types() -> dict:
    return _TYPES


def _num(raw: str) -> int:
    return int((raw or "0").replace(",", "") or 0)


def _active_items(root: ET.Element) -> list[str]:
    """활성 아이템 세트의 슬롯에 물린 아이템 텍스트(PoB XML)."""
    items = root.find("Items")
    if items is None:
        return []
    by_id = {}
    for item in items.findall("Item"):
        text = (item.text or "").strip()
        if text:
            by_id[item.get("id") or ""] = text
    sets = items.findall("ItemSet")
    active = items.get("activeItemSet")
    chosen = None
    for row in sets:
        if row.get("id") == active:
            chosen = row
            break
    if chosen is None and sets:
        chosen = sets[0]
    if chosen is not None:
        texts = []
        for slot in chosen.findall("Slot"):
            item_id = slot.get("itemId")
            if item_id and item_id in by_id:
                texts.append(by_id[item_id])
        if texts:
            return texts
    return list(by_id.values())


def from_pob(xml: str) -> dict | None:
    """PoB XML 의 실제 장비 수치로 주 방어 기제를 읽는다. 장비가 비면 None."""
    if not xml or "<PathOfBuilding" not in xml:
        return None
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return None
    armour = evasion = es = 0
    pieces = {"armour": 0, "evasion": 0, "es": 0}
    seen: set[str] = set()
    for text in _active_items(root):
        fingerprint = text[:120]
        if fingerprint in seen:      # 무기 교체 슬롯 등 중복 장비는 한 번만 센다
            continue
        seen.add(fingerprint)
        a = sum(_num(v) for v in _ARMOUR_RE.findall(text))
        e = sum(_num(v) for v in _EVASION_RE.findall(text))
        s = sum(_num(v) for v in _ES_RE.findall(text))
        armour += a
        evasion += e
        es += s
        # 부위 수로도 센다 — 수치보다 「어떤 베이스를 입었나」가 초보자에게 더 직접적이다
        for key, value in (("armour", a), ("evasion", e), ("es", s)):
            if value > 0:
                pieces[key] += 1
    total = armour + evasion + es
    if total < 100:
        return None

    build = root.find("Build")
    ascendancy = (build.get("ascendClassName") if build is not None else "") or ""
    keystones: set[str] = set()
    tree = root.find("Tree")
    if tree is not None:
        spec = tree.findall("Spec")
        if spec:
            node_ids = [n for n in (spec[0].get("nodes") or "").split(",") if n.strip()]
            keymap = datafiles.keystones(datafiles.GAME_POE1)
            keystones = {keymap[n.strip()] for n in node_ids if n.strip() in keymap}

    count = sum(pieces.values()) or 1
    share = {"armour": pieces["armour"] / count, "evasion": pieces["evasion"] / count,
             "es": pieces["es"] / count}
    ranked = sorted(pieces.items(), key=lambda row: (row[1], {"armour": armour, "evasion": evasion,
                                                             "es": es}[row[0]]), reverse=True)
    first, second = ranked[0], ranked[1]
    if "Chaos Inoculation" in keystones or "Eldritch Battery" in keystones:
        key = "es"
    elif second[1] >= 2 and (first[1] - second[1]) <= 1:
        key = f"{first[0]}+{second[0]}"
        if key not in _TYPES:
            key = f"{second[0]}+{first[0]}"
    else:
        key = first[0]
    if key not in _TYPES:
        key = _fallback(ascendancy) or "armour"
    detail = (f"검증 PoB 장비 기준 — 방어도 {armour:,} · 회피 {evasion:,} · 에쉴 {es:,}"
              f" (부위 수 방어도 {pieces['armour']} · 회피 {pieces['evasion']} · 에쉴 {pieces['es']})"
              + (f" · 키스톤 {', '.join(sorted(keystones & _CI_KEYSTONES))}" if keystones & _CI_KEYSTONES else ""))
    return _payload(key, _SOURCE_POB, detail)


def _fallback(ascendancy: str, class_name: str = "") -> str:
    if ascendancy in _ASCENDANCY:
        return _ASCENDANCY[ascendancy]
    if not class_name:
        try:
            class_name = treegraph.class_of(ascendancy, datafiles.GAME_POE1)
        except Exception:  # noqa: BLE001
            class_name = ""
    return _CLASS.get(class_name or "", "")


def _payload(key: str, source: str, detail: str) -> dict:
    row = _TYPES.get(key) or _TYPES["armour"]
    return {
        "key": key,
        "label": row["label"],
        "bases": row["bases"],
        "tip": row["tip"],
        "source": source,
        "detail": detail,
    }


def guide(ascendancy: str = "", class_name: str = "", xml: str = "") -> dict:
    """방어구 베이스 가이드 — PoB 우선, 없으면 전직·직업 표."""
    found = from_pob(xml) if xml else None
    if found:
        return found
    key = _fallback(ascendancy, class_name)
    if key:
        asc_ko = ""
        try:
            asc_ko = treegraph.ascendancy_class_label(ascendancy, datafiles.GAME_POE1) if ascendancy else ""
        except Exception:  # noqa: BLE001
            asc_ko = ascendancy
        detail = f"{asc_ko or class_name} 기준 추정 — 검증 PoB 가 없어 전직 성향으로 골랐습니다."
        return _payload(key, _SOURCE_ASC, detail)
    return _payload("armour", _SOURCE_ASC, "전직 정보가 없어 기본값(방어도)으로 표시합니다.")
