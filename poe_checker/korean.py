"""게임 용어·아이템·옵션 한국어 표기.

`data/kr_poe1.json` · `data/kr_poe2.json` 은 [tools/build_kr_data.py](../tools/build_kr_data.py) 가
kor-patch(SSONG-HA/kor-patch v2.0.3)의 사전에서 만든 경량 번들이다.

사전은 네 층으로 쓴다(kor-patch 의 `init.lua`·`shape.lua` 와 같은 규칙).

0. **검증 표기** — `kr_verified_{게임}.json`. poedb.tw/kr · poe2db.tw/kr 의 아이템·모드
   페이지와 줄 단위로 대조해 확인한 표기. kor-patch 사전에 없는 줄을 메운다.
1. **정확 일치** — `exact[문장]`. poedb/poe2db 에서 받은 표시 문자열 전체.
2. **모드 템플릿** — 숫자를 `#` 로 바꾸고 공백을 지운 키로 찾은 뒤, `%1` 자리에 원래
   숫자를 되돌려 넣는다. (`+125 to maximum Life` → `생명력 최대치 +%1`)
3. **부분 번역** — `고유이름, 베이스`, `A / B`, `이름 (태그)`, `라벨: 값` 처럼 사전에
   통째로 없는 줄은 번역되는 조각만 바꾼다.

번역이 안 되면 **빈 문자열**을 돌려준다. 호출 쪽은 영문을 그대로 두고 잔여 목록에
남긴다(없는 이름을 지어내지 않는다).
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from . import datafiles

_BUNDLE_FILES = {
    datafiles.GAME_POE1: "kr_poe1.json",
    datafiles.GAME_POE2: "kr_poe2.json",
}

# shape.lua 의 NUM_TOKEN_RE 와 같은 규칙: 부호·괄호·범위·천 단위 쉼표를 한 토큰으로 본다.
_DIGITS = r"(?:\d{1,3}(?:,\d{3})+|\d+)"
# 범위형(`(15-20)`)·부호가 붙은 범위(`+(-15-15)`)도 한 토큰으로 본다.
_NUM_RE = re.compile(
    r"[+-]?\(?[+-]?%s(?:\.\d+)?(?:-[+-]?%s(?:\.\d+)?)?\)?" % (_DIGITS, _DIGITS)
)
_PLACEHOLDER_RE = re.compile(r"%(\d+)")
# 사전에 없는 아이템 속성 라벨(poedb 색인에 문자열이 없을 때만 쓴다)
_BUILTIN_LABELS = {
    "Sockets:": "홈:", "Bonded:": "결속:", "Rune:": "룬:", "Item Level:": "아이템 레벨:",
    "Stack Size:": "개수:", "Limited to:": "최대:", "Requires": "요구",
}
_COLOR_PREFIX_RE = re.compile(r"^(?:\^x[0-9A-Fa-f]{6}|\^.)+")
_KOREAN_RE = re.compile(r"[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f]")


def has_hangul(text: str) -> bool:
    return bool(_KOREAN_RE.search(text or ""))


@lru_cache(maxsize=2)
def bundle(game: str) -> dict:
    key = datafiles.normalize_game(game)
    name = _BUNDLE_FILES.get(key)
    if not name:
        key, name = datafiles.GAME_POE1, _BUNDLE_FILES[datafiles.GAME_POE1]
    path = datafiles.DATA_DIR / name
    if not path.exists():
        return {"exact": {}, "templates": {}, "extra": {}, "bases": {}, "uniques": {},
                "_index": {}, "_base_keys": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    exact = {k: v for k, v in (data.get("exact") or {}).items() if v and has_hangul(v)}
    templates = data.get("templates") or {}
    index: dict[str, str] = {}
    for english, korean in exact.items():
        key_ = _loose(english)
        if key_ and key_ not in index:
            index[key_] = korean
    # poedb 를 줄 단위로 다시 대조해 만든 보충 사전(있으면 우선)
    extra: dict[str, str] = {}
    extra_bases: dict[str, str] = {}
    extra_gems: dict[str, str] = {}
    verified: dict[str, str] = {}
    verified_path = datafiles.DATA_DIR / f"kr_verified_{key}.json"
    if verified_path.exists():
        try:
            vpayload = json.loads(verified_path.read_text(encoding="utf-8")) or {}
        except json.JSONDecodeError:
            vpayload = {}
        verified = {k: v for k, v in (vpayload.get("templates") or {}).items() if k and v}
        verified_bases = {k: v for k, v in (vpayload.get("bases") or {}).items()
                          if k and v and has_hangul(v)}
        # 손으로 확인한 표기는 kor-patch 표기보다 우선한다(최신 패치 문구반영).
        for english, korean_text in (vpayload.get("exact") or {}).items():
            if not english or not korean_text or not has_hangul(korean_text):
                continue
            exact[english] = korean_text
            index[_loose(english)] = korean_text
    else:
        verified_bases = {}
    extra_path = datafiles.DATA_DIR / f"kr_extra_{key}.json"
    if extra_path.exists():
        try:
            payload = json.loads(extra_path.read_text(encoding="utf-8")) or {}
        except json.JSONDecodeError:
            payload = {}
        extra = payload.get("templates") or {}
        extra_bases = payload.get("bases") or {}
        extra_gems = payload.get("gems") or {}
        # 보충 자료로만 채운다(kor-patch v2.0.3 표기가 항상 우선).
        for english, korean in {**extra_bases, **extra_gems}.items():
            if not english or not korean or not has_hangul(korean):
                continue
            exact.setdefault(english, korean)
            index.setdefault(_loose(english), korean)
    data["bases"] = {**data.get("bases", {}), **extra_bases, **verified_bases}
    data["exact"] = exact
    data["templates"] = templates
    data["verified"] = verified
    data["_index"] = index
    data["extra"] = extra
    # 매직 아이템 이름("Seething Divine Life Flask of Alleviation")에서 베이스를 찾기 위한 색인
    data["_base_keys"] = sorted((data.get("bases") or {}), key=len, reverse=True)
    return data


def _loose(text: str) -> str:
    """대소문자·공백 차이만 흡수하는 색인 키."""
    return re.sub(r"\s+", " ", (text or "").strip()).casefold()


def shape(text: str) -> tuple[str, list[str]]:
    """문장 → (숫자를 `#` 로 바꾼 키, 숫자 목록). shape.lua 포팅."""
    s = (text or "").replace("\u2014", "-").replace("\u2013", "-")
    s = re.sub(r"(?<=\d)\s+to\s+(?=\d)", "-", s)
    # PoB 가 로캘 설정에 따라 소수를 "1,50" 처럼 쉼표로 그린다 — 사전 키("1.50")에 맞춘다.
    s = re.sub(r"(?<=\d),(?=\d{2}(?!\d))", ".", s)
    out: list[str] = []
    nums: list[str] = []
    i, n = 0, len(s)
    while i < n:
        match = _NUM_RE.match(s, i)
        if match and match.end() > i:
            # 소수 쉼표("0,96")는 마침표로 돌려 넣는다(게임 표기는 마침표).
            nums.append(re.sub(r"(?<=\d),(?=\d{2}$)", ".", match.group(0)))
            out.append("#")
            i = match.end()
            continue
        out.append(s[i])
        i += 1
    return "".join(out).replace(" ", "").replace("\u00a0", ""), nums


def _fill(template: str, numbers: list[str]) -> str:
    def repl(match: re.Match) -> str:
        index = int(match.group(1))
        if 1 <= index <= len(numbers):
            return numbers[index - 1]
        return match.group(0)

    out = _PLACEHOLDER_RE.sub(repl, template)
    # `+%1` 처럼 사전 표기에 부호가 붙어 있는데 값이 이미 `+3`·`+(-15-15)` 로 오면 부호가 겹친다.
    return re.sub(r"\+(?=[+-]\(?\d)", "", out)


def _lookup_exact(game: str, text: str) -> str:
    data = bundle(game)
    hit = data["exact"].get(text)
    if hit:
        return hit
    trimmed = text.rstrip()
    if trimmed != text:
        hit = data["exact"].get(trimmed)
        if hit:
            return hit
    idx = data["_index"]
    hit = idx.get(_loose(text))
    if hit:
        return hit
    if trimmed != text:
        hit = idx.get(_loose(trimmed))
        if hit:
            return hit
    return ""


def _lookup_template(game: str, text: str) -> str:
    data = bundle(game)
    key, numbers = shape(text)
    for table_name in ("verified", "extra", "templates"):
        table = data.get(table_name) or {}
        if not table:
            continue
        template = table.get(key)
        if template is None:
            continue
        return _fill(template, numbers) if numbers else template
    return ""


def translate(game: str, text: str) -> str:
    """한 줄 번역. 모르면 빈 문자열."""
    raw = (text or "").strip()
    if not raw:
        return ""
    if has_hangul(raw):
        # 이미 한국어(사용자 메모·직접 입력)면 그대로 둔다.
        return raw
    prefix = ""
    match = _COLOR_PREFIX_RE.match(raw)
    if match:
        prefix, raw = match.group(0), raw[match.end():]
    result = _translate_body(game, raw)
    if not result:
        return ""
    return prefix + result


# 사전에 없지만 게임 공식 한국어 표기가 정해진 이름(전직 등) — 화면에 영문이 남지 않게.
_MANUAL_NAMES = {
    ("poe1", "Raider"): "레이더",
    ("poe1", "Warden"): "워든",
}


def translate_name(game: str, text: str) -> str:
    """이름(젬·아이템·전직) 번역. 두 게임 사전을 모두 본다.

    PoE2 빌드에 PoE1 과 이름이 같은 스킬이 들어오는 경우가 있어
    (Convocation·Mana-Infused Staff 등) 없으면 다른 게임 사전을 한 번 더 본다.
    문장(옵션 줄)에는 쓰지 않는다 — 같은 영문이 다른 뜻일 수 있다.
    """
    hit = translate(game, text)
    if not hit:
        for prefix in ("Foulborn ", "Nerfed "):
            if text.startswith(prefix):
                hit = translate(game, text[len(prefix):])
                break
    if hit:
        return hit
    manual = _MANUAL_NAMES.get((datafiles.normalize_game(game), (text or "").strip()))
    if manual:
        return manual
    other = datafiles.GAME_POE2 if datafiles.normalize_game(game) == datafiles.GAME_POE1 else datafiles.GAME_POE1
    return translate(other, text)


def _translate_body(game: str, text: str) -> str:
    hit = _lookup_exact(game, text)
    if hit:
        return hit
    hit = _lookup_template(game, text)
    if hit:
        return hit

    # "고유/베이스 이름, 베이스 종류" — 뒤쪽만 번역
    pos = 0
    while True:
        index = text.find(", ", pos)
        if index < 0:
            break
        tail = _lookup_exact(game, text[index + 2:])
        if tail:
            return text[: index + 1] + " " + tail
        pos = index + 2

    # "스킬A, 스킬B" — 모든 조각이 번역되면 이어 붙인다
    if ", " in text:
        parts = [piece.strip() for piece in text.split(",")]
        translated = [_lookup_exact(game, piece) or _lookup_template(game, piece) for piece in parts]
        if len(parts) > 1 and all(translated):
            return ", ".join(translated)

    # "A / B" (숙련 선택지 등)
    if " / " in text:
        parts = [piece.strip() for piece in text.split(" / ")]
        translated = [_lookup_exact(game, piece) for piece in parts]
        if len(parts) > 1 and all(translated):
            return " / ".join(translated)

    # "라벨: 값" — 라벨을 번역하고, 값이 문장이면 값도 번역(에너지 보호막: 107)
    colon = text.find(":")
    if 0 < colon < 40:
        head = text[: colon + 1]
        label = _lookup_exact(game, head) or _BUILTIN_LABELS.get(head)
        if not label:
            base_label = _lookup_exact(game, text[:colon])
            if base_label:
                label = base_label + ":"
        if label:
            rest = text[colon + 1:].strip()
            if rest and not rest.isdigit():
                rest = _lookup_exact(game, rest) or _lookup_template(game, rest) or rest
            return f"{label} {rest}".strip()

    # "Allocates X"(기름 부여·성유) — 패시브 이름만 번역하고 동사를 붙인다
    if text.startswith("Allocates "):
        inner = _lookup_exact(game, text[len("Allocates "):])
        if inner:
            return f"{inner} 할당"

    # "... during Effect" — 플라스크 효과 중에만 적용되는 모드(poedb 는 이 꼬리를 따로 적는다)
    for suffix, prefix in ((" during Effect", "효과를 받는 동안 "),
                           (" during any Flask Effect", "플라스크 효과를 받는 동안 ")):
        if text.endswith(suffix):
            head = _translate_body(game, text[: -len(suffix)].strip())
            if head:
                return prefix + head

    # "이름 (태그) ..." — 앞쪽 이름만
    head = re.match(r"^(.-) \((.*)$", text)
    if head:
        name = _lookup_exact(game, head.group(1))
        if name:
            return f"{name} ({head.group(2)}"

    # "이름 B-G-R" — 소켓 색 표기는 그대로
    tail = re.match(r"^(.*\S) ([BGRWA= \-]+)$", text)
    if tail:
        name = _lookup_exact(game, tail.group(1))
        if name:
            return f"{name} {tail.group(2)}"
    return ""


def translate_lines(game: str, lines: list[str]) -> list[str]:
    return [translate(game, line) for line in lines]


def name(game: str, english: str) -> str:
    """아이템·전직·젬 같은 이름 하나. 모르면 빈 문자열."""
    return translate(game, english)


def find_base(game: str, text: str) -> tuple[str, str]:
    """문장 안에 들어 있는 베이스 이름 → (영문 베이스, 한국어). 없으면 ("", "")."""
    data = bundle(game)
    bases = data.get("bases") or {}
    if not bases or not text:
        return "", ""
    low = text.casefold()
    for key in data["_base_keys"]:
        if key.casefold() in low:
            return key, bases[key]
    return "", ""


# ---------------------------------------------------------------------------
# 슬롯 이름
# ---------------------------------------------------------------------------

_SLOT_WORDS = {
    "weapon 1": "무기 1", "weapon 2": "무기 2", "weapon": "무기",
    "weapon 1 swap": "무기 1(교체)", "weapon 2 swap": "무기 2(교체)",
    "offhand 1": "보조 장비 1", "offhand 2": "보조 장비 2", "offhand": "보조 장비",
    "offhand 1 swap": "보조 장비 1(교체)", "offhand 2 swap": "보조 장비 2(교체)",
    "helmet": "투구", "head": "투구",
    "body armour": "갑옷", "body": "갑옷",
    "gloves": "장갑", "arm 1": "장갑 1", "arm 2": "장갑 2",
    "boots": "장화", "leg 1": "장화 1", "leg 2": "장화 2",
    "amulet": "목걸이",
    "ring 1": "반지 1", "ring 2": "반지 2", "ring 3": "반지 3", "ring": "반지",
    "belt": "허리띠",
    "flask 1": "플라스크 1", "flask 2": "플라스크 2", "flask 3": "플라스크 3",
    "flask 4": "플라스크 4", "flask 5": "플라스크 5",
    "charm 1": "부적 1", "charm 2": "부적 2", "charm 3": "부적 3",
    "graft 1": "접목 1", "graft 2": "접목 2",
}

_NESTED_RE = re.compile(r"^(.*?)\s+(Abyssal Socket|Jewel Socket)\s+(\d+)$")
_NESTED_WORDS = {"Abyssal Socket": "심연 소켓", "Jewel Socket": "주얼 소켓"}


def slot_label(slot: str) -> str:
    """`Belt Abyssal Socket 1` → `허리띠 심연 소켓 1`, `Body Armour` → `갑옷`."""
    text = (slot or "").strip()
    if not text:
        return ""
    if has_hangul(text):
        return text
    match = _NESTED_RE.match(text)
    if match:
        base = slot_label(match.group(1)) or match.group(1)
        return f"{base} {_NESTED_WORDS[match.group(2)]} {match.group(3)}"
    return _SLOT_WORDS.get(text.lower(), text)


def class_label(game: str, name: str) -> str:
    """전직·클래스 이름(Chieftain → 치프틴). 모르면 원문."""
    if not name:
        return ""
    return translate_name(game, name) or name


# 패치노트 매칭 대상 종류 → 사전 구분
_KIND_SECTIONS = {
    "main_skill": "gems",
    "secondary_skill": "gems",
    "support": "gems",
    "gem": "gems",
    "unique": "uniques",
    "ascendancy": "ascendancies",
    "keystone": "keystones",
}


def section_for_kind(kind: str) -> str:
    return _KIND_SECTIONS.get(kind or "", "gems")


def is_english_only(text: str) -> bool:
    """한글이 없고 알파벳이 있는 줄인지 — 잔여 영어 집계용."""
    if not text:
        return False
    if has_hangul(text):
        return False
    return bool(re.search(r"[A-Za-z]", text))
