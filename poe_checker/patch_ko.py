"""패치노트 문장 → 한국어 (규칙 기반, 네트워크·API 키 없이).

카드에는 **한국어가 먼저** 나오고, 영문 원문은 접어 둔 「영문 원문」에서 본다.
두 단계로 만든다.

1. `delta_lines(deltas, line)` — 문장에서 뽑은 수치 변화(델타)로 만드는 요약.
   `Nearby Enemies have -8% → -15% Resistance` → `주변 적 냉기·카오스 저항 -8% → -15%`
   숫자를 그대로 옮기므로 문장 구조를 몰라도 방향·수치가 틀리지 않는다.
2. `translate(text)` — 자주 나오는 패치 문장 구조를 문장 단위로 옮긴다.
   poedb·kor-patch 대조 사전(`korean`)에 통째로 있는 문장은 그 표기를 그대로 쓴다.
   확신이 없으면 **빈 문자열**을 돌려준다(반쯤 영어가 섞인 문장을 만들지 않는다).
   호출 쪽은 1번 요약이나 영문 원문으로 물러선다.
"""
from __future__ import annotations

import re

from . import korean

# ---------------------------------------------------------------------------
# 용어
# ---------------------------------------------------------------------------

_TERMS: dict[str, str] = {
    # 속성·피해 종류
    "cold and chaos resistance": "냉기·카오스 저항",
    "cold and lightning resistances": "냉기·번개 저항",
    "fire and cold resistances": "화염·냉기 저항",
    "all elemental resistances": "모든 원소 저항",
    "elemental resistances": "원소 저항",
    "elemental resistance": "원소 저항",
    "all resistances": "모든 저항",
    "cold and chaos resistances": "냉기·카오스 저항",
    "chaos resistance": "카오스 저항",
    "fire resistance": "화염 저항",
    "cold resistance": "냉기 저항",
    "lightning resistance": "번개 저항",
    "physical damage reduction": "물리 피해 감소",
    "physical damage": "물리 피해",
    "elemental damage": "원소 피해",
    "chaos damage": "카오스 피해",
    "fire damage": "화염 피해",
    "cold damage": "냉기 피해",
    "lightning damage": "번개 피해",
    "spell damage": "주문 피해",
    "attack damage": "공격 피해",
    "minion damage": "소환수 피해",
    "damage over time": "지속 피해",
    "damage taken": "받는 피해",
    "damage dealt": "주는 피해",
    "added fire damage": "추가 화염 피해",
    "added cold damage": "추가 냉기 피해",
    "added lightning damage": "추가 번개 피해",
    "added physical damage": "추가 물리 피해",
    "added chaos damage": "추가 카오스 피해",
    # 능력치
    "maximum life": "최대 생명력",
    "maximum mana": "최대 마나",
    "maximum energy shield": "최대 에너지 보호막",
    "energy shield": "에너지 보호막",
    "life regeneration": "생명력 재생",
    "life leech": "생명력 흡수",
    "mana cost": "마나 소모",
    "life cost": "생명력 소모",
    "reservation efficiency": "예약 효율",
    "mana reservation": "마나 예약",
    "cooldown recovery rate": "재사용 대기시간 회복 속도",
    "cooldown recovery": "재사용 대기시간 회복",
    "cast speed": "시전 속도",
    "attack speed": "공격 속도",
    "movement speed": "이동 속도",
    "projectile speed": "투사체 속도",
    "skill effect duration": "스킬 효과 지속시간",
    "effect duration": "효과 지속시간",
    "critical strike chance": "치명타 확률",
    "critical strike multiplier": "치명타 피해 배율",
    "critical strike": "치명타",
    "accuracy rating": "정확도",
    "chance to block attack damage": "공격 피해 막기 확률",
    "chance to block spell damage": "주문 피해 막기 확률",
    "block chance": "막기 확률",
    # 그 밖
    "strength requirement": "힘 요구",
    "dexterity requirement": "민첩 요구",
    "intelligence requirement": "지능 요구",
    "attribute requirements": "능력치 요구",
    "level requirement": "레벨 요구",
    "area of effect": "효과 범위",
    "skill effect": "스킬 효과",
    "radius": "반경",
    "duration": "지속시간",
    "projectiles": "투사체",
    "projectile": "투사체",
    "charges": "충전",
    "charge": "충전",
    "chance": "확률",
    "quality": "품질",
    "efficiency": "효율", "effect": "효과", "impale": "관통", "throwing": "투척",
    "trap throwing speed": "함정 투척 속도", "mining speed": "지뢰 설치 속도",
    "ailment": "상태 이상",
    "ignite": "점화",
    "poison": "중독",
    "bleed": "출혈",
    "shock": "감전",
    "chill": "냉각",
    "freeze": "동결",
    "withered": "쇠약",
    "stun": "기절",
    "curse": "저주",
    "curses": "저주",
    "aura": "오라",
    "auras": "오라",
    "buff": "버프",
    "buffs": "버프",
    "minions": "소환수",
    "minion": "소환수",
    "totems": "토템",
    "totem": "토템",
    "traps": "함정",
    "trap": "함정",
    "mines": "지뢰",
    "mine": "지뢰",
    "flasks": "플라스크",
    "flask": "플라스크",
    "skills": "스킬",
    "skill": "스킬",
    "spells": "주문",
    "spell": "주문",
    "attacks": "공격",
    "attack": "공격",
    "hits taken": "받는 명중",
    "hits": "명중",
    "hit": "명중",
    "blood": "생명력",
    "life": "생명력",
    "mana": "마나",
    "intelligence": "지능",
    "strength": "힘",
    "dexterity": "민첩",
    "damage": "피해",
    "resistances": "저항",
    "resistance": "저항",
    "speed": "속도",
    "rate": "비율",
    "fire": "화염",
    "cold": "냉기",
    "lightning": "번개",
    "chaos": "카오스",
    "physical": "물리",
    "elemental": "원소",
    "maximum": "최대",
    "additional": "추가",
    "every": "매",
    "each": "각",
    "seconds": "초",
    "second": "초",
    "per": "당",
    "and": "·",
    "or": "또는",
    "all": "모든",
    "nearby": "주변",
    "cursed": "저주받은",
    "hindered": "이동 방해를 받는",
    "blinded": "실명 상태인",
    "chilled": "냉각된",
    "shocked": "감전된",
    "ignited": "점화된",
    "poisoned": "중독된",
    "bleeding": "출혈 중인",
    "enemies": "적",
    "enemy": "적",
    "monsters": "몬스터",
    "monster": "몬스터",
    "allies": "아군",
    "ally": "아군",
    "sentinels": "수호병",
    "sentinel": "수호병",
    "you": "자신",
    "your": "자신의",
    "their": "자신의",
}
# 단어 하나짜리 기능어는 문장부호·낱말 경계를 지켜 바꾼다.
_STOPWORDS = {
    "of": "의", "to": "", "the": "", "a": "", "an": "", "is": "", "are": "",
    "has": "", "have": "", "in": "", "on": "", "with": "으로", "from": "에서",
    "while": "동안", "when": "때", "if": "경우", "else": "", "also": "또한",
}
_ALL_TERMS = {**_TERMS, **_STOPWORDS}
_TERM_RE = re.compile(
    "|".join(r"(?<![A-Za-z])" + re.escape(term) + r"(?![A-Za-z])"
             for term in sorted(_ALL_TERMS, key=len, reverse=True)),
    re.I,
)
_DAMAGE_TYPES = ("피해", "저항", "명중", "확률", "속도", "지속시간")


def has_hangul(text: str) -> bool:
    return korean.has_hangul(text)


def _josa(word: str, pair: tuple[str, str] = ("이", "가")) -> str:
    """받침 유무에 맞는 조사 — `적` → `적이`, `소환수` → `소환수가`."""
    if not word:
        return pair[0]
    last = word[-1]
    if not ("가" <= last <= "힣"):
        return pair[1]
    return pair[0] if (ord(last) - ord("가")) % 28 else pair[1]


def terms(text: str) -> str:
    """짧은 용어구 → 한국어. 모르는 영문 낱말이 남으면 빈 문자열."""
    source = (text or "").strip(" .,:;")
    if not source:
        return ""
    if korean.has_hangul(source):
        return source
    direct = korean.translate_name("poe1", source)
    if direct:
        return direct
    out = _TERM_RE.sub(lambda m: _ALL_TERMS[m.group(0).lower()], source.lower())
    if re.search(r"[A-Za-z]{2,}", out):
        return ""
    out = re.sub(r"\s+", " ", out).strip(" ·")
    out = re.sub(r"\s*·\s*", "·", out)
    return out


_DAMAGE_QUALIFIERS = ("화염", "냉기", "번개", "카오스", "물리", "원소", "주문", "공격",
                      "지속", "소환수", "추가", "받는")


def _damage_phrase(text: str) -> str:
    """`Damage` 앞의 수식어를 붙인 피해 이름 — `Fire Damage` → `화염 피해`.

    피해 종류가 분명한 수식어만 쓴다(`each Damage Type` 같은 문장을 `각 피해`로
    만들지 않게).
    """
    for m in re.finditer(r"(?:([A-Za-z]+)[ ]){1,3}Damage\b", text):
        words = m.group(0)[: -len("Damage")].split()
        for span in range(min(3, len(words)), 0, -1):
            ko = terms(" ".join(words[-span:]))
            if not ko:
                continue
            if any(kind in ko for kind in _DAMAGE_QUALIFIERS):
                return ko if "피해" in ko else f"{ko} 피해"
            return ""
    return ""


def _subject_phrase(text: str) -> str:
    """`Nearby Hindered Enemies` → `이동 방해를 받는 주변 적`."""
    low = text.lower()
    qualifier = ""
    for word, ko in (("hindered", "이동 방해를 받는"), ("cursed", "저주받은"),
                     ("blinded", "실명 상태인"), ("chilled", "냉각된"),
                     ("shocked", "감전된"), ("ignited", "점화된")):
        if re.search(r"\b" + word + r"\b", low):
            qualifier = ko
            break
    if re.search(r"\bnearby\b", low):
        return f"{qualifier} 주변 적".strip()
    if re.search(r"\bmonsters?\b", low):
        return f"{qualifier} 몬스터".strip()
    if re.search(r"\b(?:your |allied )?minions?\b", low):
        return "소환수"
    if re.search(r"\bsentinels?\b", low):
        return "수호병"
    if re.search(r"\ballies\b", low):
        return "아군"
    if re.search(r"\b(?:enemies|enemy)\b", low):
        return f"{qualifier} 적".strip()
    return ""


# ---------------------------------------------------------------------------
# 수치 표기
# ---------------------------------------------------------------------------

_NUM = r"[-+]?\d+(?:\.\d+)?"
_RANGE_NUM = r"[-+]?\d+(?:\.\d+)?(?:\s*[-–~]\s*\d+(?:\.\d+)?)?"
_PCT = rf"(?P<v>{_RANGE_NUM})"
_STAT = r"(?P<stat>[A-Za-z][A-Za-z' ,-]*?)"


def _num(value: float, unit: str = "") -> str:
    if abs(value - round(value)) < 1e-9:
        text = f"{int(round(value)):,}"
    else:
        text = f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{text}{'%' if unit == '%p' else unit}"


def _time_suffix(line: str, metric: str) -> str:
    if metric in ("damage", "regeneration", "leech", "cost", "mana cost", "life cost"):
        return "/초" if re.search(r"per second|per sec\b", line, re.I) else ""
    if metric in ("cooldown", "duration", "interval", "cast time", "attack time",
                  "cooldown recovery"):
        return "초" if re.search(r"\bseconds?\b", line, re.I) else ""
    return ""


# ---------------------------------------------------------------------------
# 1) 델타 요약
# ---------------------------------------------------------------------------

_METRIC_KO = {
    "mana cost": "마나 소모", "life cost": "생명력 소모", "reservation": "마나 예약",
    "reservation efficiency": "예약 효율", "cooldown recovery": "재사용 대기시간 회복",
    "cooldown": "재사용 대기시간", "cast time": "시전 시간", "attack time": "공격 시간",
    "interval": "주기", "attribute requirements": "능력치 요구", "level requirement": "레벨 요구",
    "damage taken": "받는 피해", "self damage": "자신이 받는 피해", "cost": "소모",
    "chain": "연쇄", "projectile": "투사체", "area of effect": "효과 범위",
    "duration": "지속시간", "speed": "속도", "damage": "피해", "life": "생명력",
    "armour": "방어도", "evasion": "회피", "energy shield": "에너지 보호막", "block": "막기",
    "resistance": "저항", "critical": "치명타", "chance": "확률", "quality": "품질",
    "charges": "충전", "regeneration": "재생", "leech": "흡수", "ailment": "상태 이상",
    "defences": "방어", "value": "수치",
    "mana burn rate": "마나 연소율",
    "suppressed spell damage prevented": "주문 피해 억제량",
    "maximum level": "최대 레벨",
}


def metric_ko(metric: str) -> str:
    return _METRIC_KO.get(metric, "")


def _subject_ko(line: str) -> str:
    """수치의 주인 — 문장에서 가장 가까운(오른쪽) 주체."""
    found = _subject_phrase(line)
    return found


def _metric_label(line: str, metric: str) -> str:
    """수치 이름 전체 — `화염 피해`, `주변 적 저항`, `폭발 확률`처럼 바로 쓸 수 있게."""
    if metric in ("damage", "damage taken", "ailment"):
        phrase = _damage_phrase(line)
        if phrase:
            return phrase
        if metric == "damage taken":
            return "받는 피해"
        return metric_ko(metric) or "피해"
    if metric == "resistance":
        m = re.search(r"to ([A-Za-z·& ]+?) resistances?\b", line, re.I)
        ko = terms(m.group(1)) if m else ""
        return f"{ko} 저항" if ko and "저항" not in ko else "저항"
    if metric == "chance":
        m = re.search(r"chance to ([A-Za-z]+)", line, re.I)
        verb = {"explode": "폭발", "ignite": "점화", "freeze": "동결", "shock": "감전",
                "poison": "중독", "bleed": "출혈", "block": "막기", "evade": "회피",
                "stun": "기절", "gain": "획득"}.get(m.group(1).lower()) if m else ""
        return f"{verb} 확률" if verb else "확률"
    if metric == "speed":
        for kind, ko in (("attack", "공격 속도"), ("cast", "시전 속도"),
                         ("movement", "이동 속도"), ("projectile", "투사체 속도")):
            if re.search(kind + r"\s+speed", line, re.I):
                return ko
    if metric == "self damage":
        m = re.search(r"(?:damage taken|taken) from ([A-Za-z ]+)", line, re.I)
        source = terms(m.group(1)) if m else ""
        return f"{source}에게 받는 피해".strip() if source else "받는 피해"
    if metric == "cost" and re.search(r"mana cost", line, re.I):
        return "마나 소모"
    return metric_ko(metric) or "수치"


def _qualifier(line: str, metric: str) -> str:
    if metric == "resistance":
        m = re.search(r"to ([A-Za-z·& ]+?) resistances?\b", line, re.I)
        if m:
            ko = terms(m.group(1))
            return f"{ko} " if ko and "저항" not in ko else ""
        return ""
    if metric == "chance":
        m = re.search(r"chance to (\w+)", line, re.I)
        if m:
            verb = {"explode": "폭발", "ignite": "점화", "freeze": "동결", "shock": "감전",
                    "poison": "중독", "bleed": "출혈", "block": "막기", "evade": "회피",
                    "stun": "기절", "gain": "획득"}.get(m.group(1).lower())
            if verb:
                return f"{verb} "
        return ""
    if metric in ("damage", "damage taken", "ailment"):
        return f"{_damage_phrase(line)} " if _damage_phrase(line) not in ("", "피해") else ""
    if metric == "speed":
        for kind in ("attack", "cast", "movement", "projectile"):
            if re.search(kind + r"\s+speed", line, re.I):
                return {"attack": "공격 ", "cast": "시전 ", "movement": "이동 ",
                        "projectile": "투사체 "}[kind]
    return ""


def delta_line(delta, line: str = "") -> str:
    """델타 하나 → `주변 적 냉기·카오스 저항 -8% → -15%`."""
    line = line or getattr(delta, "note", "") or ""
    unit = "%" if delta.unit in ("%", "%p") else ""
    suffix = "" if unit else _time_suffix(line, delta.metric)
    subject = _subject_ko(line) if getattr(delta, "enemies", False) else ""
    label = _metric_label(line, delta.metric)
    if subject and ("받는" in label or "주는" in label):
        subject = subject + _josa(subject)
    head = " ".join(part for part in (subject, label) if part)
    old = _num(delta.old, unit) + suffix
    new = _num(delta.new, unit) + suffix
    return f"{head} {old} → {new}"


def delta_lines(deltas, line: str = "", limit: int = 2) -> list[str]:
    out: list[str] = []
    for delta in deltas or []:
        text = delta_line(delta, line or getattr(delta, "note", ""))
        if text not in out:
            out.append(text)
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------------------
# 2) 문장 번역
# ---------------------------------------------------------------------------

_OWNER_RE = re.compile(
    r"^(?:the\s+)?[\w' ,.-]*?'s\s+(?:[\w' ,.-]+?\s+)?"
    r"(?:notable\s+passive(?:\s+skill)?|ascendancy\s+passive\s+skill|passive\s+skill)\b\s*",
    re.I,
)


def _clean(text: str) -> str:
    s = (text or "").strip()
    s = _OWNER_RE.sub("", s)
    s = re.sub(r"\bnotable passive skill\b", "", s, flags=re.I)
    return s.strip(" ,.")


def _note_ko(note: str) -> str:
    note = note.strip()
    if re.fullmatch(rf"{_NUM}\s*%", note):
        return note.replace(" ", "")
    if re.fullmatch(rf"{_NUM}\s*to\s*{_NUM}", note, re.I):
        return re.sub(r"\s*to\s*", "~", note)
    if re.fullmatch(rf"{_NUM}", note):
        return note
    return ""


def _clause(body: str) -> str:
    """한 절(영문) → 한국어. 확신 없으면 빈 문자열."""
    text = body.strip(" ,.")
    if not text:
        return ""
    text = re.sub(r"^(?:it |this |they |these )?(?:now\s+)?(?:also\s+|additionally\s+)?", "", text,
                  flags=re.I)
    text = re.sub(r"^(?:grants?|deals?|has|have|gains?|fires?|causes?|triggers?)\s+", "", text,
                  flags=re.I)

    # poedb·kor-patch 대조 사전에 통째로 있는 문장이면 그 표기가 가장 정확하다.
    direct = korean.translate("poe1", text)
    if direct:
        return direct

    # `Supported Skills have 25% less Trap Throwing Speed`
    m = re.match(rf"^(?P<subj>[A-Za-z ]+?) (?:have|has) {_PCT}\s*%\s+"
                 rf"(?P<adj>increased|reduced|more|less) (?P<stat2>.+)$", text, re.I)
    if m:
        subj, stat = terms(m.group("subj")), terms(m.group("stat2"))
        if stat:
            word = {"increased": "증가", "reduced": "감소", "more": "증폭", "less": "감폭"}[
                m.group("adj").lower()]
            prefix = f"{subj} " if subj else ""
            return f"{prefix}{stat} {m.group('v')}% {word}"

    # `Nearby Enemies deal 15% reduced Damage over Time`
    m = re.match(
        rf"^(?P<subj>[A-Za-z ]+?) (?P<verb2>deal|deals|take|takes) {_PCT}\s*%\s+"
        rf"(?P<adj>increased|reduced|more|less) (?P<stat2>.+)$", text, re.I)
    if m:
        subj, stat = _subject_phrase(m.group("subj")), terms(m.group("stat2"))
        if subj and stat:
            verb = ("받는" if m.group("verb2").lower().startswith("tak")
                    else "주는")
            word = {"increased": "증가", "reduced": "감소", "more": "증폭", "less": "감폭"}[
                m.group("adj").lower()]
            return f"{subj}{_josa(subj)} {verb} {stat} {m.group('v')}% {word}"

    # `20% more Spell Damage` / `6% increased Elemental Damage per 100 Intelligence`
    m = re.match(rf"^{_PCT}\s*%\s+(?P<adj>increased|reduced|more|less) (?P<stat2>.+)$",
                 text, re.I)
    if m:
        stat_text = m.group("stat2")
        cond = ""
        mc = re.search(r"\s+per (?:each )?(?P<n>\d+) (?P<what>[A-Za-z ]+)$", stat_text, re.I)
        if mc:
            what = terms(mc.group("what"))
            if what:
                cond = f"{what} {mc.group('n')}당 "
                stat_text = stat_text[: mc.start()]
        stat = terms(stat_text)
        if stat:
            word = {"increased": "증가", "reduced": "감소", "more": "증폭", "less": "감폭"}[
                m.group("adj").lower()]
            return f"{cond}{stat} {m.group('v')}% {word}"

    # `Nearby Enemies have -15% to Cold and Chaos Resistance`
    m = re.match(rf"^(?P<subj>[A-Za-z ]+?) (?:have|has|gain|gains) {_PCT}\s*%\s+to (?P<stat2>.+?)"
                 rf"\s+resistances?$", text, re.I)
    if m:
        subj, stat = _subject_phrase(m.group("subj")), terms(m.group("stat2"))
        if stat:
            return f"{subj} {stat} 저항 {m.group('v')}%".strip()

    # `base Fire Damage per second` / `deals 39.7 base Fire Damage per second at gem level 1`
    m = re.match(rf"^(?:deals? )?(?:{_NUM} )?base (?P<stat2>.+?)(?: at gem level \d+)?$", text,
                 re.I)
    if m:
        stat_text = re.sub(r"\s*(?:per second|per sec)\b", "", m.group("stat2"), flags=re.I)
        stat = _damage_phrase(stat_text) or terms(stat_text)
        if stat:
            per = " /초" if re.search(r"per second", text, re.I) else ""
            return f"기본 {stat}{per}"

    # `307 to 460 Cold Damage`
    m = re.match(rf"^(?:deals? )?(?P<a>{_NUM}) to (?P<b>{_NUM}) (?P<stat2>.+)$", text, re.I)
    if m:
        stat = _damage_phrase(m.group("stat2"))
        if stat:
            return f"{stat} {m.group('a')}~{m.group('b')}"

    # `2 additional Projectiles` / `additional Physical Damage Reduction`
    m = re.match(rf"^(?:(?P<subj>[A-Za-z ]+?) )?(?:{_PCT}\s+)?additional (?P<stat2>.+)$",
                 text, re.I)
    if m:
        stat = terms(m.group("stat2"))
        if stat:
            count = f" {m.group('v')}개" if m.group("v") else ""
            subj = _subject_phrase(m.group("subj") or "")
            prefix = f"{subj} " if subj else ""
            return f"{prefix}{stat}{count} 추가"

    # `50% chance to Explode, dealing ...`
    m = re.match(rf"^{_PCT}\s*%\s+chance to (?P<verb>[A-Za-z]+)(?: (?P<what>.+))?$", text, re.I)
    if m:
        verb = terms(m.group("verb"))
        what = terms(m.group("what") or "")
        if verb and what and "피해" in what:
            return f"{what} {verb} 확률 {m.group('v')}%"
        if verb:
            return f"{verb} 확률 {m.group('v')}%"

    # `maximum level of 80`
    m = re.match(rf"^(?:have |has |a )?maximum level of (?P<v>{_NUM})$", text, re.I)
    if m:
        return f"최대 레벨 {m.group('v')}"

    # `30% of Damage to be taken from Mana before Life`
    m = re.match(rf"^{_PCT}\s*%\s+of Damage to be taken from Mana before Life$", text, re.I)
    if m:
        return f"피해의 {m.group('v')}%를 생명력보다 마나에서 먼저 받음"

    # `Regenerate 2% of Life per second`
    m = re.match(rf"^(?:regenerate|regenerates) {_PCT}\s*%\s+of (?P<stat2>.+?)(?: per second)?$",
                 text, re.I)
    if m:
        stat = terms(m.group("stat2"))
        if stat:
            return f"초당 {stat} {m.group('v')}% 재생"

    return ""


def _sentence_ko(sentence: str) -> str:
    """문장 하나(영문) → 한국어. `no longer`/`now also` 는 그 문장에만 붙인다."""
    text = sentence.strip(" ,.")
    if not text:
        return ""
    removed = added = False
    if re.search(r"\bno longer\b", text, re.I):
        removed = True
        text = re.sub(r"\bno longer\s+(?:have |has |grant |grants |deal |deals )?", "", text,
                      flags=re.I)
    elif re.match(r"^now also\b", text, re.I):
        added = True
        text = re.sub(r"^now also\s+", "", text, flags=re.I)
    text = re.sub(r"^(?:it |this |they |these )?(?:now\s+)?", "", text, flags=re.I)
    text = re.sub(r"^(?:grants?|deals?|has|have|gains?|fires?|causes?|triggers?)\s+", "",
                  text, flags=re.I)
    # `Skills now grants ...` 처럼 주어+동사가 남은 꼬리 제거
    text = re.sub(r"^[A-Za-z'’,. ]{0,40}?\s+now\s+(?:grants?|deals?|has|have|gains?)\s+"
                  r"(?=\d|[-+]\d)", "", text, flags=re.I)
    parts: list[str] = []
    for piece in re.split(r";|, and (?=\d|\w+ )|\bwhile\b", text):
        ko = _clause(piece)
        if ko:
            parts.append(ko)
    if not parts:
        return ""
    out = ", ".join(parts)
    if removed:
        out = "더 이상 " + out + " 없음"
    elif added:
        out = out + " 추가"
    return out


def translate(text: str) -> str:
    """문장 → 한국어. 구조를 모르면 빈 문자열(영문 그대로 두게)."""
    source = (text or "").strip()
    if not source:
        return ""
    if korean.has_hangul(source):
        return source
    direct = korean.translate_name("poe1", _clean(source))
    if direct and len(direct) > 1:
        return direct

    note = ""
    m = re.search(r"\(\s*previously\s+([^)]*)\)", source, re.I)
    if m:
        note = m.group(1).strip()
        source = (source[: m.start()] + source[m.end():]).strip()
    m = re.search(r"\(\s*from\s+([^)]*)\)", source, re.I)
    if m and not note:
        note = m.group(1).strip()
        source = (source[: m.start()] + source[m.end():]).strip()

    body = _clean(source)
    parts: list[str] = []
    for sentence in re.split(r"(?<=\.)\s+(?=[A-Z])", body):
        ko = _sentence_ko(sentence)
        if ko:
            parts.append(ko)
    if not parts:
        return ""
    out = ", ".join(parts)
    if note:
        short = _note_ko(note)
        if short:
            out += f" (이전 {short})"
        else:
            ko_note = translate(note)
            if ko_note:
                out += f" (이전 {ko_note})"
    return out


def evidence_ko(lines: list[str], game: str = "poe1") -> list[str]:
    """영문 근거 줄들을 한국어 문장으로(번역 실패 줄은 빈 문자열로 자리 유지)."""
    return [translate(line) for line in lines or []]


# ---------------------------------------------------------------------------
# 3) 카드용 요약
# ---------------------------------------------------------------------------

def summary(lines: list[str], deltas, *, limit: int = 2) -> list[str]:
    """카드에 바로 보여 줄 한국어 요약 줄.

    `[수치 요약]` → 없으면 `[문장 번역]` → 그것도 없으면 `[]`(영문 원문만).
    """
    out: list[str] = []
    for line in lines or []:
        own = [d for d in (deltas or [])
               if not getattr(d, "note", "") or getattr(d, "note", "") == line]
        picked = delta_lines(own, line, limit=max(1, limit - len(out))) if own else []
        if picked:
            for text in picked:
                if text not in out:
                    out.append(text)
        else:
            translated = translate(line)
            if translated and translated not in out:
                out.append(translated)
        if len(out) >= limit:
            break
    return out[:limit]
