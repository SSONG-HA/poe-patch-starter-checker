"""3단계 위자드의 두뇌 (v3.0.0).

Step 1 — 패치노트를 ①전직 ②주력 스킬 ③보조 젬·고유 장비로 나누고,
         전체 액티브 스킬 DB(561종)에 `버프/너프/리워크/변동 없음` 배지를 붙인다.
Step 2 — 고른 스킬의 플레이 스타일 카드 + **간접 버프/너프 교차 판정**.
         스킬 자체는 그대로여도 코어 고유 장비·보조 젬·전직이 너프되면 잡아낸다.
Step 3 — 액트 1~3 / 4~10 / 초반 맵 / 미드게임 / 하이엔드 5단계 가이드,
         젬 입수처·액트 체크리스트·용어 풀이·PoB 연계.

판정 근거는 `skill_deps.json`(내장 스타터 37종의 실제 PoB)이고, 근거가 없으면
「추론」이라고 밝힌다. 없는 근거를 지어내지 않는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import (datafiles, defense, deltas, korean, leveling, naming, patchnotes, patch_ko, pob,
               pricing, skilldb, stagepob, trade, treegraph)

# ---------------------------------------------------------------------------
# 배지
# ---------------------------------------------------------------------------

BADGE_BUFF = "🔥 버프"
BADGE_NERF = "⚠️ 너프"
BADGE_REWORK = "🔄 리워크"
BADGE_MIXED = "🔀 혼합"
BADGE_CHANGE = "📝 변경"
BADGE_UNCHANGED = "🛡️ 변동 없음"

GROUP_LABELS = {
    "ascendancy": "전직",
    "active": "주력 스킬",
    "support_unique": "보조 젬·고유 장비",
    "other": "기타 변경(참고)",
}

_QUALIFIERS = (
    r"\s+unique\s+(?:gloves|boots|helmet|body armour|belt|amulet|ring|shield|quiver|"
    r"sword|axe|mace|bow|wand|staff|claw|dagger|jewel|flask)s?",
    r"\s+unique\b",
    r"\s+notable\s+passive(?:\s+skills?)?\b",
    r"\s+notable\b",
    r"\s+passive\s+skill\b",
    r"\s+ascendancy\b",
    r"\s+support\b",
)


def _clean_name(raw: str) -> str:
    text = (raw or "").strip()
    for _ in range(3):
        before = text
        for pattern in _QUALIFIERS:
            text = re.sub(pattern + r"\s*$", "", text, flags=re.I)
        text = re.sub(r"^the\s+", "", text, flags=re.I) if text.lower().startswith("the ") else text
        if text == before:
            break
    return text.strip(" .,:—-")


def _is_junk(name: str) -> bool:
    text = (name or "").strip()
    if not text or len(text) < 3:
        return True
    if re.fullmatch(r"[\d%.,+\-–~/ ]+", text):
        return True
    if text.lower() in {"modified", "added", "removed", "reworked", "new", "the following"}:
        return True
    return False


def _badge_for(entry: patchnotes.PatchEntry) -> str:
    """배지 판정 — 이름이 붙은 첫 줄 중심으로 다시 계산한다.

    패치노트 파서는 이름이 없는 불릿을 앞 항목에 이어 붙이기 때문에, 항목 전체
    줄로 방향을 정하면 뒤에 붙은 무관한 너프 문장이 앞 스킬의 배지를 바꿔 버린다.
    그래서 **첫 줄 + 이름이 다시 나오는 줄**만으로 방향을 다시 본다.
    """
    lines = [line for line in entry.lines
             if line.strip().lower() not in {"added", "removed", "modified", "reworked"}]
    tokens = [tok for tok in re.split(r"[^A-Za-z가-힣']+", entry.name) if len(tok) >= 4]
    focus = lines[:1]
    for line in lines[1:8]:
        low = line.lower()
        if any(tok.lower() in low for tok in tokens):
            focus.append(line)
    signal = deltas.summarize([], focus) if focus else entry.signal
    text = " ".join([entry.header_note, *focus]).lower()
    if entry.header_note.lower() == "reworked" or "has been reworked" in text or "have been reworked" in text:
        return BADGE_REWORK
    if "description change" in text or "purely a description" in text:
        return BADGE_CHANGE
    # `no longer grants A. It now grants B.` — 없어진 것과 생긴 것이 함께 있다.
    if re.search(r"no longer\b", text) and re.search(
            r"(?:it|they) now (?:grants?|have|has|deal|deals)", text):
        return BADGE_MIXED
    direction = signal.direction if focus else entry.direction
    if direction == "buff":
        return BADGE_BUFF
    if direction == "nerf":
        return BADGE_NERF
    if direction == "mixed":
        return BADGE_MIXED
    if entry.added_block and not entry.removed_block:
        return BADGE_BUFF
    if entry.removed_block:
        return BADGE_NERF
    if direction == "neutral" and not focus:
        return BADGE_CHANGE
    return BADGE_CHANGE if direction == "neutral" else BADGE_MIXED


def _direction_of(badge: str) -> str:
    return {BADGE_BUFF: "buff", BADGE_NERF: "nerf", BADGE_REWORK: "rework",
            BADGE_MIXED: "mixed", BADGE_CHANGE: "neutral"}.get(badge, "neutral")

_METRIC_KO = {
    "mana cost": "마나 소모", "life cost": "생명력 소모", "reservation": "마나 예약",
    "cooldown recovery": "재사용 대기 회복", "cooldown": "재사용 대기시간",
    "cast time": "시전 시간", "attack time": "공격 시간", "interval": "주기",
    "attribute requirements": "능력치 요구", "level requirement": "레벨 요구",
    "damage taken": "받는 피해", "cost": "소모", "chain": "연쇄",
    "projectile": "투사체", "area of effect": "효과 범위", "duration": "지속시간",
    "speed": "속도", "damage": "피해", "life": "생명력", "armour": "방어도",
    "evasion": "회피", "energy shield": "에너지 보호막", "block": "막기",
    "resistance": "저항", "critical": "치명타", "chance": "확률", "quality": "품질",
    "charges": "충전", "regeneration": "재생", "leech": "흡수", "ailment": "상태 이상",
    "defences": "방어", "value": "수치",
}


def _fmt_num(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return f"{int(round(value)):,}"
    return f"{value:,.1f}".rstrip("0").rstrip(".")


def _summary_ko(entry: patchnotes.PatchEntry, limit: int = 2) -> list[str]:
    """패치 문장을 **한국어**로 요약한다(v3.1.1).

    숫자 변화가 있으면 `주변 적 냉기·카오스 저항 -8% → -15%` 처럼 수치를 그대로 옮기고,
    없으면 문장 번역(`patch_ko`)을 쓴다. 둘 다 안 되면 비운다 — 영문 원문은 화면의
    「영문 원문」 접이식에 그대로 남는다.
    """
    lines = _evidence(entry, limit=3)
    rows = patch_ko.summary(lines, entry.signal.deltas, limit=limit)
    if rows:
        return rows
    fallback = [line.strip() for line in entry.lines if line.strip()][:2]
    return patch_ko.summary(fallback, entry.signal.deltas, limit=limit)


# 패치노트 본문에 섞여 들어오는 껍데기 줄
_JUNK_LINE_RE = re.compile(r"^(?:return to top|back to top|top|previous|next)\b", re.I)


def _evidence(entry: patchnotes.PatchEntry, limit: int = 4) -> list[str]:
    lines = [line.strip() for line in entry.display_lines(limit=limit) if line.strip()]
    if not lines:
        lines = [line.strip() for line in entry.lines if line.strip()][:limit]
    out = []
    for line in lines:
        if not line or line.lower() in {"added", "removed", "modified", "reworked"}:
            continue
        if _JUNK_LINE_RE.match(line):
            continue
        out.append(line if len(line) <= 220 else line[:217] + "…")
    return out[:limit]


# ---------------------------------------------------------------------------
# 패치노트 스캔
# ---------------------------------------------------------------------------

@dataclass
class Change:
    name: str
    name_ko: str
    kind: str                 # ascendancy / active / support / unique / other
    badge: str
    score: float
    evidence: list[str]
    section: str = ""
    owner: str = ""           # 전직 노드의 주인 전직
    source_name: str = ""     # 패치노트 원문 표기
    scope: str = ""           # "" 전체 / "mercenary" 용병 한정
    summary_ko: list[str] = field(default_factory=list)
    evidence_ko: list[str] = field(default_factory=list)  # 근거 줄의 한국어 번역(실패는 "")

    @property
    def direction(self) -> str:
        return _direction_of(self.badge)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "name_ko": self.name_ko,
            "kind": self.kind,
            "badge": self.badge,
            "direction": self.direction,
            "score": round(self.score, 1),
            "summary_ko": list(self.summary_ko),
            "evidence": list(self.evidence),
            "evidence_ko": list(self.evidence_ko),
            "section": self.section,
            "owner": self.owner,
            "owner_ko": korean.translate_name(datafiles.GAME_POE1, self.owner) if self.owner else "",
            "source_name": self.source_name,
            "scope": self.scope,
            "scope_ko": "용병 한정" if self.scope == "mercenary" else "",
        }


class _Resolver:
    """패치노트의 이름 표기를 게임의 정식 이름으로 맞춘다."""

    def __init__(self, game: str):
        self.game = datafiles.normalize_game(game)
        self.actives = {naming.norm(n): n for n in datafiles.active_gems(self.game)}
        self.supports = {naming.norm(n): n for n in datafiles.support_gems(self.game)}
        self.uniques = {naming.norm(n): n for n in datafiles.all_unique_names()}
        self.ascendancies = {naming.norm(n): n for n in datafiles.ascendancy_names(self.game)}
        # 전직은 데이터에 빠진 것(Warden 등)을 보완한다.
        for extra in ("warden", "reliquarian", "luminary"):
            self.ascendancies.setdefault(extra, extra.title())
        self.keystones = {naming.norm(n): n for n in datafiles.keystone_names(self.game)}
        self._unique_keys = sorted([(k, v) for k, v in self.uniques.items()],
                                   key=lambda row: -len(row[0]))

    def resolve(self, raw: str) -> tuple[str, str, str]:
        """(정식 이름, 종류, 전직 주인) — 못 찾으면 ('', '', '').

        젬·전직은 **정확 일치**만 인정한다. 이름 안에 포함된 낱말로 찾는 것은
        유니크 아이템에만 했다(「The Hallowed Monarch …」처럼 앞뒤 수식어가 붙는 표기).
        이렇게 하지 않으면 「empower all Map Bosses」가 「강화 보조(Empower Support)」로
        잘못 잡혀 없는 너프를 만들어 낸다.
        """
        key = naming.norm(_clean_name(raw))
        if not key:
            return "", "", ""
        for kind, table in (("ascendancy", self.ascendancies), ("active", self.actives),
                            ("support", self.supports), ("unique", self.uniques),
                            ("keystone", self.keystones)):
            if key in table:
                return table[key], kind, ""
        # "The Trickster's Heartstopper Notable Passive" → 주인 전직 + 노드 이름
        match = re.match(r"^(?:the\s+)?([a-z' ]+?)'s\s+(.+)$", _clean_name(raw), flags=re.I)
        if match:
            owner_raw = match.group(1).strip()
            owner_key = naming.norm(owner_raw)
            owner = self.ascendancies.get(owner_key, "")
            node = match.group(2).strip()
            if owner:
                return node, "ascendancy", owner
        # 유니크만: 이름 안에 정식 이름이 **낱말 단위로** 들어 있는 경우(가장 긴 것)
        for known_key, display in self._unique_keys:
            if len(known_key) < 6 or known_key not in key:
                continue
            pattern = r"(?<![a-z0-9])" + re.escape(known_key) + r"(?![a-z0-9])"
            if re.search(pattern, key):
                return display, "unique", ""
        return "", "", ""


@dataclass
class PatchScan:
    game: str
    title: str
    source: str
    version_hint: str
    entry_count: int
    changes: list[Change] = field(default_factory=list)
    other: list[Change] = field(default_factory=list)
    analyzed_at: str = ""

    def by_key(self) -> dict[str, Change]:
        out: dict[str, Change] = {}
        for change in self.changes:
            key = (f"{naming.norm(change.owner)}:{naming.norm(change.name)}"
                   if change.owner else naming.norm(change.name))
            out[key] = change
        return out

    def for_ascendancy(self, ascendancy: str) -> list[Change]:
        key = naming.norm(ascendancy)
        return [c for c in self.changes if c.owner and naming.norm(c.owner) == key]

    def counts(self) -> dict:
        out: dict[str, dict[str, int]] = {}
        for group, kinds in (("ascendancy", ("ascendancy",)),
                             ("active", ("active",)),
                             ("support_unique", ("support", "unique"))):
            rows = [c for c in self.changes if c.kind in kinds]
            out[group] = {
                "total": len(rows),
                "buff": len([c for c in rows if c.badge == BADGE_BUFF]),
                "nerf": len([c for c in rows if c.badge == BADGE_NERF]),
                "rework": len([c for c in rows if c.badge == BADGE_REWORK]),
                "mixed": len([c for c in rows if c.badge == BADGE_MIXED]),
                "change": len([c for c in rows if c.badge == BADGE_CHANGE]),
            }
        return out


def scan_patch(notes: patchnotes.PatchNotes, *, game: str = "", analyzed_at: str = "") -> PatchScan:
    key_game = datafiles.normalize_game(game or notes.game or datafiles.GAME_POE1)
    resolver = _Resolver(key_game)
    scan = PatchScan(
        game=key_game,
        title=notes.title or "패치노트",
        source=notes.source,
        version_hint="",
        entry_count=len(notes.entries),
        analyzed_at=analyzed_at,
    )
    for entry in notes.entries:
        canonical, kind, owner = resolver.resolve(entry.name)
        cleaned = _clean_name(entry.name)
        badge = _badge_for(entry)
        if kind == "gem":
            kind = "active"
        if not canonical:
            if _is_junk(cleaned):
                continue
            # 정식 이름을 못 찾은 항목은 '기타'로만 남긴다(카테고리 목록을 도배하지 않게).
            other_evidence = _evidence(entry)
            change = Change(name=cleaned, name_ko=cleaned, kind="other", badge=badge,
                            score=entry.score, evidence=other_evidence,
                            summary_ko=_summary_ko(entry),
                            evidence_ko=patch_ko.evidence_ko(other_evidence),
                            section=entry.section, source_name=entry.name)
            if badge in (BADGE_BUFF, BADGE_NERF, BADGE_REWORK):
                scan.other.append(change)
            continue
        name_ko = korean.translate_name(key_game, canonical) or canonical
        if owner:
            owner_ko = korean.translate_name(key_game, owner) or owner
            node_ko = name_ko if korean.has_hangul(name_ko) else "전직 노드"
            name_ko = f"{owner_ko} — {node_ko}"
        evidence = _evidence(entry)
        scope = "mercenary" if any("mercenar" in line.lower() for line in evidence) else ""
        summary = _summary_ko(entry)
        summary_ko_lines = patch_ko.evidence_ko(evidence)
        existing = next((c for c in scan.changes
                         if naming.norm(c.name) == naming.norm(canonical) and c.kind == kind
                         and naming.norm(c.owner) == naming.norm(owner)), None)
        if existing is not None:
            for line, line_ko in zip(evidence, summary_ko_lines):
                if line not in existing.evidence and len(existing.evidence) < 6:
                    existing.evidence.append(line)
                    existing.evidence_ko.append(line_ko)
            for line in summary:
                if line not in existing.summary_ko and len(existing.summary_ko) < 4:
                    existing.summary_ko.append(line)
            continue
        scan.changes.append(Change(
            name=canonical, name_ko=name_ko, kind=kind, badge=badge, score=entry.score,
            evidence=evidence, section=entry.section, owner=owner,
            source_name=entry.name, scope=scope, summary_ko=summary,
            evidence_ko=summary_ko_lines,
        ))
    order = {"ascendancy": 0, "active": 1, "support": 2, "unique": 3, "other": 4}
    scan.changes.sort(key=lambda c: (order.get(c.kind, 9), _badge_rank(c.badge), c.name_ko))
    scan.other = scan.other[:25]
    return scan


def _badge_rank(badge: str) -> int:
    return {BADGE_NERF: 0, BADGE_REWORK: 1, BADGE_MIXED: 2, BADGE_BUFF: 3}.get(badge, 9)


# ---------------------------------------------------------------------------
# Step 1 payload
# ---------------------------------------------------------------------------

_PATCH_KIND_RE = [
    (re.compile(r"content update\s*([\d.]+[a-z]?)", re.I), "콘텐츠 업데이트"),
    (re.compile(r"([\d.]+[a-z]?)\s*patch notes", re.I), "패치노트"),
    (re.compile(r"([\d.]+[a-z]?)\s*hotfix", re.I), "핫픽스"),
]


def patch_label_ko(title: str) -> str:
    """영문 패치노트 제목을 한국어 라벨로. (제목 자체는 원문 보관)"""
    text = (title or "").replace("Patch Notes - ", "").strip()
    low = text.lower()
    for pattern, label in _PATCH_KIND_RE:
        match = pattern.search(text)
        if match:
            return f"{label} {match.group(1)}"
    if "hotfix" in low:
        return "핫픽스"
    return text


def _asc_badge(scan: PatchScan | None, ascendancy: str) -> tuple[str, int]:
    """전직 노드 변경의 대표 배지 + 건수(없으면 빈 문자열)."""
    if scan is None or not ascendancy:
        return "", 0
    rows = [c for c in scan.for_ascendancy(ascendancy) if c.scope != "mercenary"]
    if not rows:
        return "", 0
    rank = {BADGE_NERF: 0, BADGE_REWORK: 1, BADGE_MIXED: 2, BADGE_BUFF: 3, BADGE_CHANGE: 4}
    best = sorted(rows, key=lambda c: rank.get(c.badge, 9))[0]
    return best.badge, len(rows)


def _asc_rows(skill: skilldb.Skill, scan: PatchScan | None, game: str) -> list[dict]:
    """스킬 카드의 추천 전직 — 시작 직업·패치 배지를 함께 붙인다(v3.1.0)."""
    out: list[dict] = []
    for pick in skill.ascendancies:
        badge, changed = _asc_badge(scan, pick.name)
        cls = treegraph.class_of(pick.name, game)
        out.append({
            "name": pick.name,
            "name_ko": pick.name_ko,
            "reason": pick.reason,
            "basis": pick.basis,
            "class": cls,
            "class_ko": treegraph.class_label(cls, game),
            "class_line": treegraph.ascendancy_class_label(pick.name, game),
            "asc_badge": badge,
            "asc_changed": changed,
        })
    return out


def _is_beginner(skill: skilldb.Skill) -> bool:
    """⭐ 입문 추천 — 원버튼·낮은 난이도·낮은 자본."""
    style = skill.style
    if skill.category in ("utility", "movement", "other"):
        return False
    if style.control != "원버튼":
        return False
    if style.difficulty != "쉬움":
        return False
    return style.cost in ("저자본", "중자본")


# 전직 패널에 보여 줄 추천 스킬 수
_ASC_SKILLS = 6


def ascendancy_catalog(scan: PatchScan | None, game: str) -> list[dict]:
    """전직 21종 — 시작 직업 · 패치 배지 · 추천 스킬 목록(양방향 연동의 반대쪽)."""
    key_game = datafiles.normalize_game(game)
    table = datafiles.ascendancies(key_game)
    by_asc: dict[str, list[dict]] = {}
    for skill in skilldb.all_skills(key_game):
        badge = BADGE_UNCHANGED
        if scan is not None:
            change = scan.by_key().get(skill.key)
            badge = change.badge if change else BADGE_UNCHANGED
        for index, pick in enumerate(skill.ascendancies):
            by_asc.setdefault(pick.name, []).append({
                "name": skill.name,
                "name_ko": skill.name_ko,
                "category_label": skill.category_label,
                "control": skill.style.control,
                "cost": skill.style.cost,
                "difficulty": skill.style.difficulty,
                "verified": skill.has_verified_build,
                "beginner": _is_beginner(skill),
                "badge": badge,
                "primary": index == 0,
                "reason": pick.reason,
            })

    out: list[dict] = []
    for cls, names in (table or {}).items():
        for name in names or []:
            rows = by_asc.get(name, [])
            rows.sort(key=lambda r: (not r["verified"], not r["primary"],
                                     0 if r["beginner"] else 1, r["name_ko"]))
            badge, changed = _asc_badge(scan, name)
            out.append({
                "name": name,
                "name_ko": korean.translate_name(key_game, name) or name,
                "class": cls,
                "class_ko": treegraph.class_label(cls, key_game),
                "label": f"{treegraph.class_label(cls, key_game)} → {korean.translate_name(key_game, name) or name}",
                "badge": badge or BADGE_UNCHANGED,
                "changed": changed,
                "skills": rows[:_ASC_SKILLS],
                "skills_total": len(rows),
                "verified_total": len([r for r in rows if r["verified"]]),
            })
    # 검증 스타터가 많은 전직을 위에 — 처음 열었을 때 바로 쓸모 있는 추천이 보이게.
    classes = list((table or {}).keys())
    out.sort(key=lambda row: (-row["verified_total"], -row["skills_total"],
                              classes.index(row["class"]) if row["class"] in classes else 99,
                              (table or {}).get(row["class"], []).index(row["name"])
                              if row["name"] in (table or {}).get(row["class"], []) else 99))
    return out


def step1_payload(scan: PatchScan, game: str | None = None) -> dict:
    key_game = datafiles.normalize_game(game or scan.game)
    by_key = scan.by_key()
    skills = []
    unchanged = 0
    for skill in skilldb.all_skills(key_game):
        change = by_key.get(skill.key)
        if change is None:
            unchanged += 1
            badge = BADGE_UNCHANGED
            note = ""
            direction = "unchanged"
            evidence: list[str] = []
        else:
            badge = change.badge
            direction = change.direction
            note = change.evidence[0] if change.evidence else ""
            evidence = change.evidence[:3]
        skills.append({
            "name": skill.name,
            "name_ko": skill.name_ko,
            "category": skill.category,
            "category_label": skill.category_label,
            "control": skill.style.control,
            "cost": skill.style.cost,
            "difficulty": skill.style.difficulty,
            "verified": skill.has_verified_build,
            "beginner": _is_beginner(skill),
            "badge": badge,
            "direction": direction,
            "note": note,
            "summary_ko": list(change.summary_ko) if change else [],
            "evidence": evidence,
            "evidence_ko": list(change.evidence_ko[:3]) if change else [],
            "ascendancies": _asc_rows(skill, scan, key_game),
        })
    groups = {
        "ascendancy": [c.to_dict() for c in scan.changes if c.kind == "ascendancy"],
        "active": [c.to_dict() for c in scan.changes if c.kind == "active"],
        "support_unique": [c.to_dict() for c in scan.changes if c.kind in ("support", "unique")],
        "other": [c.to_dict() for c in scan.other],
    }
    return {
        "patch": {
            "title": scan.title,
            "label_ko": patch_label_ko(scan.title),
            "source": scan.source,
            "version_hint": scan.version_hint,
            "entry_count": scan.entry_count,
            "analyzed_at": scan.analyzed_at,
            "game": key_game,
        },
        "groups": groups,
        "counts": scan.counts(),
        "skills": skills,
        "ascendancies": ascendancy_catalog(scan, key_game),
        "skill_stats": skilldb.stats(key_game),
        "unchanged_count": unchanged,
    }


# ---------------------------------------------------------------------------
# Step 2 — 간접 버프/너프
# ---------------------------------------------------------------------------

@dataclass
class IndirectHit:
    dependency: skilldb.Dependency
    change: Change

    @property
    def impact(self) -> str:
        return "nerf" if self.change.direction in ("nerf", "rework") else "buff"

    def to_dict(self) -> dict:
        return {
            "kind": self.dependency.kind,
            "kind_label": self.dependency.kind_label,
            "name": self.dependency.name,
            "name_ko": self.dependency.name_ko,
            "core": self.dependency.core,
            "basis": self.dependency.basis,
            "count": self.dependency.count,
            "total": self.dependency.total,
            "badge": self.change.badge,
            "direction": self.change.direction,
            "impact": self.impact,
            "summary_ko": list(self.change.summary_ko),
            "node": self.change.name_ko if self.change.owner else "",
            "evidence": list(self.change.evidence),
            "evidence_ko": list(self.change.evidence_ko),
        }


def _substantial(change: Change) -> bool:
    """카드로 보여 줄 내용이 있는 변경인지.

    · 한국어 요약(수치 변화 또는 문장 번역)이 있으면 OK
    · 요약은 없어도 원문이 있으면 OK(영문 원문 접이식으로 보여 준다)
    · 둘 다 없으면 카드에서 뺀다
    """
    if change.summary_ko:
        return True
    return any(line.strip() for line in change.evidence)


def indirect_check(scan: PatchScan, skill: skilldb.Skill) -> dict:
    by_key = scan.by_key()
    hits: list[IndirectHit] = []
    for dep in skill.dependencies:
        if dep.kind == "ascendancy":
            continue
        change = by_key.get(naming.norm(dep.name))
        if change is None or change.scope == "mercenary":
            continue
        hits.append(IndirectHit(dependency=dep, change=change))
    for pick in skill.ascendancies:
        # 전직 노드 변경은 어느 노드가 이 스킬과 직접 관계있는지 알 수 없으므로
        # '짬고 증거'로만 넣는다(판정을 뒤집지 않게 core=False).
        for change in scan.for_ascendancy(pick.name)[:3]:
            if change.scope == "mercenary" or change.badge == BADGE_UNCHANGED:
                continue
            dep = skilldb.Dependency(kind="ascendancy", name=pick.name, name_ko=pick.name_ko,
                                     count=0, total=0, core=False, basis=pick.basis)
            hits.append(IndirectHit(dependency=dep, change=change))

    # 화면에 보여 줄 내용이 없는 변경(원문도 한국어 요약도 없음, 숫자 없는 📝 변경)은
    # 카드로 만들지 않는다 — 스크린샷의 빈 「변경 · 오컬티스트」 카드가 그런 경우였다.
    hits = [h for h in hits if _substantial(h.change)]

    core_nerf = [h for h in hits if h.impact == "nerf" and h.dependency.core]
    soft_nerf = [h for h in hits if h.impact == "nerf" and not h.dependency.core]
    core_buff = [h for h in hits if h.impact == "buff" and h.dependency.core]
    if core_nerf and (core_buff or soft_nerf):
        verdict, label = "mixed", "혼합 — 코어 구성에 상향과 하향이 함께 있습니다"
    elif core_nerf:
        verdict, label = "nerf", "간접 너프 — 코어 구성이 약해졌습니다"
    elif len(soft_nerf) >= 2:
        verdict, label = "caution", "간접 주의 — 함께 쓰는 구성이 조정됐습니다"
    elif core_buff:
        verdict, label = "buff", "간접 버프 — 코어 구성이 강해졌습니다"
    elif hits:
        verdict, label = ("watch", "참고 — 추천 전직 노드가 바뀌었습니다(스킬 자체 영향은 별도)"
                          if not skill.has_verified_build else
                          "변동은 있지만 주력 딜에는 영향이 작습니다")
    else:
        verdict, label = "none", "연관된 코어 구성 변경 없음"
    return {
        "verdict": verdict,
        "label": label,
        "hits": sorted([h.to_dict() for h in hits],
                       key=lambda row: (0 if row["impact"] == "nerf" else 1,
                                        0 if row["core"] else 1, -abs(row["count"]))),
        "core_nerfs": len(core_nerf),
        "soft_nerfs": len(soft_nerf),
        "buffs": len(core_buff) + len([h for h in hits if h.impact == "buff"]),
        "has_dependency_data": skill.has_verified_build,
    }


def core_preview(skill: skilldb.Skill, game: str, *, refresh_price: bool = False) -> dict:
    """코어템 미리보기 + 예상 비용 (v3.1.0 Step 2).

    · 코어 고유 장비·주요 보조 젬·키스톤을 한 번에 보여 준다.
    · 가격은 poe.ninja 에서 실제로 읽고, 못 읽으면 「시세 미조회(거래소 확인 필요)」.
      숫자를 지어내지 않는다.
    """
    key_game = datafiles.normalize_game(game)
    uniques = [d for d in skill.dependencies if d.kind == "unique"]
    core = [d for d in uniques if d.core]
    others = [d for d in uniques if not d.core]
    picked = core or others[:4]
    supports = [d for d in skill.dependencies
                if d.kind == "support" and d.basis != "일반 추천"]
    keystones = [d for d in skill.dependencies if d.kind == "keystone"]

    league = trade.league(key_game)
    cost = pricing.estimate([d.name for d in picked], key_game, refresh=refresh_price)
    price_by = {row["name"]: row for row in cost.get("items") or []}

    def item(dep: skilldb.Dependency, is_core: bool) -> dict:
        price = price_by.get(dep.name) or {}
        ko = dep.name_ko or dep.name
        return {
            "name": dep.name,
            "name_ko": ko,
            "core": is_core,
            "count": dep.count,
            "total": dep.total,
            "verified": f"{dep.count}/{dep.total}" if dep.total else "",
            "basis": dep.basis,
            "price_label": price.get("label") or "시세 미조회",
            "chaos": price.get("chaos"),
            "divine": price.get("divine"),
            "known": bool(price.get("known")),
            "search_url": trade.search_url(league, ko),
        }

    band = {"저자본": "초반 스타터 기준(저자본)",
            "중자본": "중자본 기준",
            "고자본": "하이엔드 기준(고자본)"}.get(skill.style.cost, "")
    return {
        "uniques": [item(dep, True) for dep in core] + [item(dep, False) for dep in others[:6]],
        "core_count": len(core),
        "supports": [{"name": d.name, "name_ko": d.name_ko, "badge":
                      leveling.VARIANT_BADGE if leveling.is_variant(d.name) else ""}
                     for d in supports[:6]],
        "keystones": [{"name": d.name, "name_ko": d.name_ko} for d in keystones],
        "cost": cost,
        "band": band,
        "has_verified_build": skill.has_verified_build,
        "league": {"id": league.league_id, "label": league.label},
    }



def _defense_row(skill, game: str, library=None, ascendancy: str = "") -> dict:
    """방어구 베이스 가이드 — 검증 PoB 장비 우선, 없으면 전직 기준."""
    asc = ascendancy or (skill.ascendancies[0].name if skill.ascendancies else "")
    start = treegraph.class_of(asc, game) if asc else ""
    xml = ""
    if library is not None:
        try:
            _entry, xml = _stage_build(skill, library, game, asc)
        except Exception:  # noqa: BLE001 - PoB 를 못 읽어도 가이드는 나간다
            xml = ""
    return defense.guide(asc, start, xml)


def step2_payload(scan: PatchScan | None, game: str, name: str, library=None) -> dict:
    skill = skilldb.get_skill(game, name)
    if skill is None:
        raise KeyError(name)
    change = scan.by_key().get(skill.key) if scan else None
    key_game = datafiles.normalize_game(game)
    ascendancies = _asc_rows(skill, scan, key_game)
    payload = {
        "skill": skill.to_dict(),
        "ascendancies": ascendancies,
        "direct": {
            "badge": change.badge if change else BADGE_UNCHANGED,
            "direction": change.direction if change else "unchanged",
            "summary_ko": list(change.summary_ko) if change else [],
            "evidence": change.evidence if change else [],
            "evidence_ko": change.evidence_ko if change else [],
        },
        "similar": skilldb.similar(game, name),
        "core": core_preview(skill, game),
        "defense": _defense_row(skill, key_game, library),
    }
    payload["indirect"] = (indirect_check(scan, skill) if scan else
                           {"verdict": "unknown", "label": "패치노트를 먼저 분석해 주세요.",
                            "hits": [], "core_nerfs": 0, "soft_nerfs": 0, "buffs": 0,
                            "has_dependency_data": False})
    return payload


# ---------------------------------------------------------------------------
# Step 3 — 5단계 가이드
# ---------------------------------------------------------------------------

STAGE_LABELS = ["액트 1~3", "액트 4~10", "초반 맵", "미드게임", "하이엔드"]

_STAGE_META = [
    {"key": "acts13", "label": "액트 1~3", "level": "1~30레벨",
     "goal": "주력 젬을 얻고 3~4연결로 캠페인을 밀 기본 골격을 만듭니다."},
    {"key": "acts410", "label": "액트 4~10", "level": "30~67레벨",
     "goal": "보조 젬을 갖추고 5연결·저항 75%·전직을 확정합니다."},
    {"key": "early", "label": "초반 맵", "level": "68~85레벨",
     "goal": "지도에 맞는 방어(생명력 4,000 전후)와 6연결을 준비합니다."},
    {"key": "mid", "label": "미드게임", "level": "85~93레벨",
     "goal": "딜 젬 20레벨·품질 20%, 코어 유니크와 주얼을 채웁니다."},
    {"key": "endgame", "label": "하이엔드", "level": "93레벨+",
     "goal": "우버 보스·T17을 보며 남은 한계를 메웁니다."},
]

_STAGE_META_POE2 = [
    {"key": "acts13", "label": "액트 1~3", "level": "1~30레벨",
     "goal": "잘린 젬으로 주력 기술을 만들고 보조 젬을 붙입니다."},
    {"key": "acts410", "label": "크루얼 액트", "level": "30~65레벨",
     "goal": "크루얼 난이도에서 저항과 생존을 맞추고 전직을 마칩니다."},
    {"key": "early", "label": "초반 맵", "level": "65~85레벨",
     "goal": "지도에 맞는 방어와 5~6연결을 준비합니다."},
    {"key": "mid", "label": "미드게임", "level": "85~93레벨",
     "goal": "주력 젬 20레벨과 코어 유니크를 채웁니다."},
    {"key": "endgame", "label": "하이엔드", "level": "93레벨+",
     "goal": "상위 보스와 핀너클 콘텐츠를 봅니다."},
]

_ARCHETYPE_TEXT = {
    "melee": {
        "acts13": ["근접은 맞으면서 싸우므로 생명력·방어도가 먼저입니다.",
                   "주력 타격 젬 + 근접 보조 젬 2개를 3연결로 맞춥니다."],
        "acts410": ["5연결로 보조 젬을 4개까지 늘립니다.",
                    "방어도·생명력 흡수(또는 재생)를 한 줄 확보합니다."],
        "early": ["생명력 4,000과 원소 저항 75%를 먼저 맞춥니다.",
                  "무기 피해가 딜의 절반이므로 무기 교체를 우선합니다."],
        "mid": ["딜 젬 20레벨·품질 20%를 맞춥니다.",
                "코어 유니크 1~2개와 주얼로 피해를 올립니다."],
        "endgame": ["우버 보스용 단일 딜 보조 젬(집중 효과·관통 등)을 교체합니다.",
                    "생존이 부족하면 방어도·막기·생명력 쪽을 먼저 올립니다."],
    },
    "bow": {
        "acts13": ["활은 초반 피해가 낮아 화살통·활 교체가 잦습니다.",
                   "주력 젬 + 투사체 보조 2개를 3연결로 맞춥니다."],
        "acts410": ["5연결로 투사체 수·피해 보조를 늘립니다.",
                    "이동기를 꼭 하나 넣어 거리를 벌립니다."],
        "early": ["활·화살통을 희귀 6~8티어로 교체합니다.",
                  "생명력 4,000과 저항 75%를 맞춥니다."],
        "mid": ["딜 젬 20레벨·품질 20%와 활 피해 옵션을 맞춥니다.",
                "코어 유니크와 주얼로 단일 딜을 보완합니다."],
        "endgame": ["보스용 단일 딜 세팅(집중 효과·관통)과 맵핑용 세팅을 나눕니다.",
                    "활·화살통 상위 옵션이 마지막 투자입니다."],
    },
    "spell": {
        "acts13": ["시전 속도와 마나 관리가 먼저입니다.",
                   "주력 주문 + 보조 2개를 3연결로 맞춥니다."],
        "acts410": ["5연결로 보조 젬을 늘리고, 마나 회복 수단을 확보합니다.",
                    "주문 피해 옵션이 붙은 무기·반지를 챙깁니다."],
        "early": ["생명력 4,000과 저항 75%를 맞춥니다.",
                  "젬 레벨이 곧 딜이므로 20레벨을 목표로 합니다."],
        "mid": ["딜 젬 20/20과 코어 유니크를 채웁니다.",
                "치명타 또는 지속 피해 중 한 축을 정해 집중합니다."],
        "endgame": ["우버용 보조 젬·주얼 교체, 저항 관통을 확인합니다.",
                    "생존은 생명력·에너지 보호막·막기 중 하나로 정리합니다."],
    },
    "minion": {
        "acts13": ["소환수를 유지할 마나와 소환수 젬 레벨이 핵심입니다.",
                   "주력 소환 젬 + 소환수 보조 2개를 3연결로 맞춥니다."],
        "acts410": ["5연결로 소환수 피해·생명력 보조를 늘립니다.",
                    "소환수가 죽지 않게 생명력 보조를 하나 넣습니다."],
        "early": ["생명력 4,000과 저항 75%를 맞춥니다.",
                  "소환수 젬 레벨 +1 옵션(무기·목걸이)을 우선합니다."],
        "mid": ["소환수 젬 20레벨과 코어 유니크를 채웁니다.",
                "소환수 생명력·공격 속도를 함께 올립니다."],
        "endgame": ["우버용 소환수 딜 보조와 생존 보조를 나눠 씁니다.",
                    "소환수 젬 레벨을 최대한 올리는 것이 마지막 투자입니다."],
    },
    "totem": {
        "acts13": ["토템을 깔고 도망치는 운영이 기본입니다.",
                   "토템 젬 + 토템 보조 2개를 3연결로 맞춥니다."],
        "acts410": ["5연결로 토템 피해·설치 수 보조를 늘립니다.",
                    "토템이 빨리 죽으면 생명력 보조를 넣습니다."],
        "early": ["생명력 4,000과 저항 75%를 맞춥니다.",
                  "토템 설치 속도·피해 옵션을 챙깁니다."],
        "mid": ["토템 젬 20/20과 코어 유니크를 채웁니다.",
                "토템 수·설치 속도를 함께 올립니다."],
        "endgame": ["우버용 토템 딜 보조와 생존 보조를 교체합니다.",
                    "설치 위치가 딜의 절반이라 지도 구조를 봅니다."],
    },
    "trap": {
        "acts13": ["함정은 던진 뒤 시간차로 터져 손이 한 번 더 갑니다.",
                   "함정 젬 + 함정 보조 2개를 3연결로 맞춥니다."],
        "acts410": ["5연결로 함정 피해·재사용 보조를 늘립니다.",
                    "함정 투척 속도를 확보합니다."],
        "early": ["생명력 4,000과 저항 75%를 맞춥니다.",
                  "보스전은 함정을 미리 깔고 유인합니다."],
        "mid": ["함정 젬 20/20과 코어 유니크를 채웁니다.",
                "재사용 대기시간 회복을 우선합니다."],
        "endgame": ["우버용 단일 딜 함정과 맵핑용 함정을 나눕니다.",
                    "함정 피해 옵션을 최대로 올립니다."],
    },
    "dot": {
        "acts13": ["지속 피해는 즉발이 아니라 쌓아 두는 방식입니다.",
                   "주력 젬 + 지속 피해 보조 2개를 3연결로 맞춥니다."],
        "acts410": ["5연결로 지속 배율·원소 관통 보조를 늘립니다.",
                    "지속 시간과 피해 배율을 함께 봅니다."],
        "early": ["생명력 4,000과 저항 75%를 맞춥니다.",
                  "지속 피해는 젬 레벨 영향이 커서 20레벨을 우선합니다."],
        "mid": ["딜 젬 20/20과 코어 유니크를 채웁니다.",
                "점화·중독이면 확률과 배율을 함께 올립니다."],
        "endgame": ["우버용 배율 보조·주얼을 교체합니다.",
                    "지속 피해는 생존이 곧 딜 시간이라 방어도 같이 봅니다."],
    },
    "utility": {
        "acts13": ["보조 기술은 주력 딜 스킬이 아닙니다. 주력 스킬을 먼저 고르세요."],
        "acts410": ["보조 기술은 링크 한 칸에 넣어 두면 충분합니다."],
        "early": ["오라는 마나 예약을 확인하며 켭니다."],
        "mid": ["보조 기술 레벨은 후순위입니다."],
        "endgame": ["보조 기술은 생존·편의 목적일 뿐 딜 상한을 만들지 않습니다."],
    },
}

_GEM_VENDORS_POE1 = [
    {"act": "액트 1", "where": "네사 · 라이온아이의 안식처",
     "note": "퀘스트 보상으로 주력 젬을 받습니다. 없으면 액트 3까지 진행합니다."},
    {"act": "액트 2", "where": "예나 · 숲의 야영지",
     "note": "액트 1에서 못 받은 젬을 여기서 살 수 있습니다."},
    {"act": "액트 3", "where": "클라리사 · 솔라리스 사원 2층 / 시오사 · 도서관",
     "note": "「운명의 장치」를 완료하면 시오사가 모든 젬을 판매합니다 — 여기가 첫 번째 확실한 보급소입니다."},
    {"act": "액트 4", "where": "페타루스·반야 · 하이게이트",
     "note": "액트 4 이후 젬을 추가로 구매합니다."},
    {"act": "액트 6", "where": "릴리 로스 · 오리아스 항구",
     "note": "액트 6에 도착하면 사실상 모든 젬을 살 수 있어 이후로는 젬 걱정이 없습니다."},
]

_ACT_CHECKS_POE1 = [
    {"act": "액트 1", "items": ["주력 젬 획득", "3연결(주력+보조 2)", "생명력·마나 플라스크 2개", "리그 시작 벤더 레시피로 무기 교체"]},
    {"act": "액트 2", "items": ["도적 퀘스트 선택(빌드에 맞게 생명력/저항/공격 속도)", "4연결", "두 번째 보조 젬"]},
    {"act": "액트 3", "items": ["시오사에게서 보조 젬 구매", "원소 저항 반지 2개", "전직 1차(미궁) 도전"]},
    {"act": "액트 4", "items": ["5연결 준비", "보조 젬 레벨 올리기", "생명력 1,500 목표"]},
    {"act": "액트 5", "items": ["키타바 저항 페널티 −30% 대비(반지·장비 저항 미리 확보)", "5연결", "출혈·동결 면역 플라스크 1개 준비", "주력 젬 레벨 16~18"]},
    {"act": "액트 6", "items": ["릴리 로스에게서 모든 젬 확보", "저항 −30% 보정(75% 재정비)", "은신처 작업대에서 빈 접두어에 저항 크래프팅", "생명력 2,000"]},
    {"act": "액트 7", "items": ["전직 2차", "6연결 준비", "방어도·회피 세팅 시작"]},
    {"act": "액트 8", "items": ["생명력 3,000", "원소 저항 75% 유지", "이동기 젬 확보"]},
    {"act": "액트 9", "items": ["전직 3차(미궁) — 변성 젬 교체는 이후", "지도 진입 준비", "플라스크 4종 정비"]},
    {"act": "액트 10", "items": ["키타바 처치 — 누적 저항 −60% 다시 맞추기", "저항 75%·카오스 대비", "출혈·동결 면역 플라스크 재확인", "맵 진입 전 5~6연결 확인"]},
]

_ACT_CHECKS_POE2 = [
    {"act": "액트 1", "items": ["주력 스킬 잘린 젬 획득", "보조 젬 2개", "생명력·마나 플라스크"]},
    {"act": "액트 2", "items": ["전직 시험(세케마스/카오스) 확인", "4연결", "저항 장비 준비"]},
    {"act": "액트 3", "items": ["주력 젬 레벨 올리기", "보조 젬 교체", "생명력 1,500"]},
    {"act": "크루얼 액트", "items": ["저항 재정비", "5연결", "전직 2차"]},
    {"act": "초반 맵", "items": ["생명력 3,000", "저항 75%", "주력 젬 20레벨 목표"]},
]

_GLOSSARY = [
    ("링크", "장비 홈에 젬을 연결하는 것. 4연결·5연결·6연결이 딜의 기준이 됩니다."),
    ("보조 젬", "주력 스킬에 붙여 피해·효과를 바꾸는 젬. 링크 한 칸을 씁니다."),
    ("전직", "캐릭터 직업의 상위 3개 중 하나를 고르는 것. 액트 3·7·9와 맵에서 4차까지 열립니다."),
    ("키스톤", "패시브 트리의 큰 갈림길 노드. 강력하지만 대가가 있습니다."),
    ("DPS", "초당 피해량. PoB에서 계산한 값을 뜻합니다."),
    ("EHP", "유효 생명력. 방어를 포함해 버틸 수 있는 총량입니다."),
    ("지속 피해", "즉발 대신 시간에 걸쳐 들어가는 피해(점화·중독·출혈 등)."),
    ("점화", "화염 피해로 걸리는 지속 피해 상태."),
    ("중독", "카오스 피해로 걸리는 지속 피해 상태. 중첩됩니다."),
    ("막기", "공격을 막아 피해를 줄이는 확률. 방패·패시브로 올립니다."),
    ("생명력 재생", "초당 회복량. 정의의 화염처럼 자해가 있는 빌드의 핵심입니다."),
    ("카오스 저항", "카오스 피해를 줄이는 저항. 보통 -60%에서 시작해 0% 이상을 목표로 합니다."),
    ("T16/T17", "지도 등급. T16이 일반 최상위, T17은 상위 보스급 지도입니다."),
    ("우버 보스", "일반 보스보다 강화된 상위 보스(우버 엘더·우버 슈레이퍼 등)."),
    ("pobb.in", "PoB 코드를 짧은 주소로 공유하는 사이트. 코드를 붙여 넣으면 열립니다."),
]


def _stage_content(skill: skilldb.Skill, ascendancy: str, stage_index: int,
                   game: str = datafiles.GAME_POE1) -> dict:
    meta = (_STAGE_META_POE2 if game == datafiles.GAME_POE2 else _STAGE_META)[stage_index]
    arche = skill.category if skill.category in _ARCHETYPE_TEXT else "spell"
    texts = _ARCHETYPE_TEXT[arche].get(meta["key"]) or _ARCHETYPE_TEXT["spell"][meta["key"]]
    supports = [d.name_ko for d in skill.dependencies
                if d.kind == "support" and d.basis != "일반 추천"][:5]
    if not supports:
        supports = [d.name_ko for d in skill.dependencies if d.kind == "support"][:3]
    links = {
        0: f"3~4연결: {skill.name_ko}" + (" + " + " + ".join(supports[:2]) if supports else ""),
        1: f"5연결: {skill.name_ko}" + (" + " + " + ".join(supports[:4]) if supports else ""),
        2: f"6연결 목표: {skill.name_ko}" + (" + " + " + ".join(supports[:5]) if supports else ""),
        3: f"6연결 + 젬 20/20: {skill.name_ko}",
        4: f"6연결 + 우버용 보조 교체: {skill.name_ko}",
    }
    transitions = {
        0: ["액트 3: 전직 1차", "액트 3: 시오사에게서 보조 젬 확보"],
        1: ["액트 7: 전직 2차", "액트 9: 전직 3차", "5연결 확보 시 보조 젬 4개로 확장"],
        2: ["생명력 4,000 도달 시 딜 투자로 전환", "저항 75% 미만이면 장비 교체 우선"],
        3: ["젬 20/20 완료 시 주얼·유니크 투자", "딜이 부족하면 무기·반지부터"],
        4: ["우버 진입 전 카오스 저항 0% 이상", "생존이 부족하면 방어를 먼저"],
    }[stage_index]
    return {
        "key": meta["key"],
        "label": meta["label"],
        "level_range": meta["level"],
        "goal": meta["goal"],
        "link": links[stage_index],
        "notes": list(texts),
        "transitions": transitions,
        "ascendancy": ascendancy,
    }


def _stage_build(skill: skilldb.Skill, library, game: str, ascendancy: str = ""):
    """이 스킬의 검증 스타터 중 PoB 파일이 있는 빌드.

    화면에서 전직을 골랐으면 **그 전직의 빌드만** 쓴다. 다른 직업 PoB 를 그대로
    내보내면 PoB 에 엉뚱한 직업이 찍힌다(정우 님 제보, 2026-12-04).
    """
    if library is None:
        return None, ""
    keys = [naming.norm(ascendancy)] if ascendancy else []
    fallback: tuple | None = None
    for row in skill.builds:
        try:
            entry = library.get(row.get("id", ""))
        except Exception:  # noqa: BLE001
            entry = None
        if entry is None:
            continue
        try:
            xml = pob.resolve_source(entry.payload())
        except Exception:  # noqa: BLE001
            continue
        if not xml:
            continue
        if not keys:
            return entry, xml
        try:
            profile = pob.parse_pob_xml(xml, name=entry.name, game=game)
        except Exception:  # noqa: BLE001
            profile = None
        if profile is not None and naming.norm(profile.ascendancy) in keys:
            return entry, xml
        if fallback is None:
            fallback = (entry, xml)
    return (None, "") if keys else (fallback or (None, ""))


def _skeleton_build(skill: skilldb.Skill, library, game: str, ascendancy: str = ""):
    """내장 PoB 가 없는 스킬 — 같은 전직의 동종 스타터를 「레벨링 뼈대」로.

    화면에서 고른 전직이 있으면 그 전직의 빌드를 가장 먼저 본다. 없으면 같은 직업으로
    내려가고, 그래도 없으면 같은 분류·피해 유형으로 넓힌다(PoB XML 의 직업은
    stagepob 이 고른 전직으로 다시 못박는다).
    """
    if library is None:
        return None, ""
    wants = {a.name for a in skill.ascendancies}
    start_class = treegraph.class_of(ascendancy, game) if ascendancy else ""
    scored: list[tuple[int, skilldb.Skill]] = []
    for other in skilldb.all_skills(game):
        if not other.has_verified_build or other.key == skill.key:
            continue
        score = 0
        if ascendancy and any(naming.norm(a.name) == naming.norm(ascendancy)
                              for a in other.ascendancies):
            score += 12         # 고른 전직과 같은 빌드가 1순위
        elif start_class and any(treegraph.class_of(a.name, game) == start_class
                                 for a in other.ascendancies):
            score += 8          # 같은 시작 직업
        if other.category == skill.category:
            score += 3
        score += 2 * len({a.name for a in other.ascendancies} & wants)
        score += 2 * len(set(other.damage_types) & set(skill.damage_types))
        if score:
            scored.append((score, other))
    ordered = [row for _, row in sorted(scored, key=lambda row: (-row[0], row[1].name_ko))]

    def same_class(other: skilldb.Skill) -> bool:
        return bool(start_class) and any(treegraph.class_of(a.name, game) == start_class
                                         for a in other.ascendancies)

    # 1) 고른 전직 그대로  2) 같은 시작 직업  3) 그래도 없으면 아무거나(직업은 코드에서 못박는다)
    def build_of_class(other: skilldb.Skill) -> tuple | None:
        """같은 시작 직업의 PoB 만 고른다(전직은 달라도 된다 — 직업은 코드에서 못박는다)."""
        for row in other.builds:
            try:
                entry = library.get(row.get("id", ""))
                if entry is None:
                    continue
                xml = pob.resolve_source(entry.payload())
                profile = pob.parse_pob_xml(xml, name=entry.name, game=game)
            except Exception:  # noqa: BLE001
                continue
            if profile is not None and profile.class_name == start_class:
                return entry, xml
        return None

    # 1) 고른 전직 그대로
    for other in ordered:
        if not any(naming.norm(a.name) == naming.norm(ascendancy) for a in other.ascendancies):
            continue
        entry, payload = _stage_build(other, library, game, ascendancy)
        if entry is not None:
            return entry, payload
    # 2) 같은 시작 직업(전직만 다름)
    for other in [row for row in ordered if same_class(row)]:
        hit = build_of_class(other)
        if hit is not None:
            return hit
    # 3) 그래도 없으면 아무거나 — 코드에 직업을 못박아 내보낸다.
    for other in ordered[:6]:
        entry, payload = _stage_build(other, library, game)
        if entry is not None:
            return entry, payload
    return None, ""



def _stage_skill_sets(stages: list[dict], *, skeleton: bool = False) -> dict:
    """구간별 「주력 + 보조 + 함께 쓰는 스킬」 — PoB 코드 <Skills> 용.

    · 빌드업 구간: 화면에 보이는 빌드업 링크 그대로.
    · 뼈대 PoB(다른 스킬 빌드를 빌려온 경우): 그 파일의 스킬은 이 스킬이 아니므로
      모든 구간을 화면 링크로 바꿔 넣는다(코드와 설명이 어긋나지 않게).
    """
    out: dict[str, dict] = {}
    for stage in stages:
        links = stage.get("links") or {}
        buildup = links.get("buildup") or {}
        gems = links.get("gems") or []
        if not gems:
            continue
        if not buildup and not skeleton:
            continue
        main = gems[0].get("name", "")
        if not main:
            continue
        out[stage["key"]] = {
            "title": (f"{buildup.get('target_ko')} 전환 전" if buildup
                      else f"{stage.get('label', '')} — {gems[0].get('name_ko', '')}"),
            "main": main,
            "supports": [g.get("name", "") for g in gems[1:] if g.get("support")],
            "also": [g.get("name", "") for g in (buildup.get("also") or []) if g.get("name")],
        }
    return out



def _build_matches_skill(entry, skill, game: str) -> bool:
    """빌려온 PoB 의 주력 스킬이 이 스킬(또는 그 기본 젬)과 같은 계열인가."""
    try:
        profile = pob.parse_pob_xml(pob.resolve_source(entry.payload()), name=entry.name,
                                    game=game)
    except Exception:  # noqa: BLE001
        return False
    def family(name: str) -> str:
        return naming.norm(leveling.base_of(name) or name)

    wanted = {family(skill.name)}
    have = {family(g.name) for g in profile.main_skills}
    return bool(wanted & have)


def build_guide(scan: PatchScan | None, game: str, name: str, ascendancy: str = "",
                library=None) -> dict:
    skill = skilldb.get_skill(game, name)
    if skill is None:
        raise KeyError(name)
    key_game = datafiles.normalize_game(game)
    asc_name = ascendancy or (skill.ascendancies[0].name if skill.ascendancies else "")
    asc_ko = korean.translate_name(key_game, asc_name) or asc_name
    start_class = treegraph.class_of(asc_name, key_game)

    stages = [_stage_content(skill, asc_ko, i, key_game) for i in range(5)]

    # 5단계 PoB — 실제 검증 스타터의 PoB 파일에서 구간별 코드를 만든다.
    entry, source = _stage_build(skill, library, key_game, asc_name)
    build_kind = "verified"
    build_note = "검증 스타터의 실제 PoB 에서 이 단계 트리를 만듭니다."
    if entry is None:
        entry, source = _skeleton_build(skill, library, key_game, asc_name)
        build_kind = "skeleton" if entry is not None else "none"
        build_note = ("내장 PoB 가 없는 스킬입니다 — 같은 시작 직업의 검증 스타터 PoB 를 "
                      "레벨링 뼈대로 엮습니다(직접 커스텀 참고)." if entry is not None
                      else "연결할 PoB 가 없습니다.")
        if entry is not None:
            build_note = (
                f"내장 PoB 가 없는 스킬입니다 — 같은 시작 직업의 검증 스타터 「{entry.name}」 를 "
                f"레벨링 뼈대로 쓰고, PoB 의 직업·전직은 화면에서 고른 "
                f"{asc_ko}({treegraph.class_label(start_class, key_game)}) 로 맞췄습니다.")
    for stage in stages:
        stage["links"] = leveling.links_for(
            skill, stage["key"], key_game,
            pob_xml=source if build_kind == "verified" else "",
            verified=(build_kind == "verified"), class_name=start_class)
        stage["link"] = stage["links"]["text"]  # 변성·후반 전용 젬을 뺀 실제 레벨링 링크

    # 5단계 PoB — 빌드업 구간은 그 구간 스킬 세트를 코드 안에도 넣는다
    # (화면 설명과 코드의 <Skills> 가 어긋나지 않게).
    skills_by_stage = _stage_skill_sets(stages, skeleton=(build_kind == "skeleton"))
    # 빌려온 뼈대 PoB 의 트리 세트는 이 스킬 것이 아니다 — 같은 스킬 계열일 때만 그대로 쓴다.
    author_ok = True
    if build_kind == "skeleton" and entry is not None:
        author_ok = _build_matches_skill(entry, skill, key_game)
    plan = stagepob.plan(source, ascendancy=asc_name, game=key_game,
                         skeleton=(build_kind == "skeleton"),
                         skills_by_stage=skills_by_stage,
                         author_ok=author_ok) if source else None
    code_by_key = {row["key"]: row for row in (plan or {}).get("stages", [])}

    for stage in stages:
        row = code_by_key.get(stage["key"]) or {}
        stage["pob"] = {
            "kind": row.get("kind", ""),
            "label": row.get("kind_label", ""),
            "title": row.get("title", ""),
            "points": row.get("points", 0),
            "code": row.get("code", ""),
            "note": row.get("note", ""),
            "available": bool(row.get("code")),
        }
        buildup = stage["links"].get("buildup") or {}
        condition = stage["links"].get("condition") or {}
        stage["swap"] = (buildup.get("swap_text") or condition.get("text")
                         or leveling.SWAP_TIMING.get(stage["key"], ""))

    core_preview_data = core_preview(skill, key_game)

    # 코어 구성
    core_uniques = [d for d in skill.dependencies if d.kind == "unique" and d.core]
    other_uniques = [d for d in skill.dependencies if d.kind == "unique" and not d.core]
    supports = [d for d in skill.dependencies if d.kind == "support" and d.basis != "일반 추천"]
    keystones = [d for d in skill.dependencies if d.kind == "keystone"]

    indirect = indirect_check(scan, skill) if scan else None
    direct = scan.by_key().get(skill.key) if scan else None

    summary = [
        f"스킬: {skill.name_ko} ({skill.category_label} · {skill.style.control})",
        f"추천 전직: {asc_ko}" + (f" — {skill.ascendancies[0].reason}" if skill.ascendancies else ""),
        f"코어 구성: " + (", ".join(d.name_ko for d in (core_uniques + supports)[:4]) or "검증 스타터 없음(직접 구성)"),
        f"이번 패치: {direct.badge if direct else BADGE_UNCHANGED}" + (
            f" — {' · '.join(direct.summary_ko[:2])} 수치 변경" if direct and direct.summary_ko
            else (" — 정성 변경(원문 참고)" if direct else " — 이번 패치에 언급 없음")),
        f"간접 영향: {indirect['label'] if indirect else '패치노트 미분석'}",
    ]

    related = []
    if library is not None:
        for row in skill.builds:
            try:
                entry = library.get(row.get("id", ""))
            except Exception:  # noqa: BLE001
                entry = None
            if entry is None:
                continue
            related.append({
                "id": entry.id,
                "name": entry.name,
                "source": entry.source,
                "has_code": bool(entry.code or entry.code_file),
                "level": row.get("level") or 0,
            })
    gem_sources = (_GEM_VENDORS_POE1 if key_game == datafiles.GAME_POE1 else [
        {"act": "전 구간", "where": "잘린 스킬 젬 · 잘린 보조 젬",
         "note": "PoE2는 젬 상점이 없습니다. 몬스터 드랍·퀘스트 보상으로 잘린 젬을 얻어 원하는 기술을 해금합니다."},
        {"act": "액트 1~3", "where": "퀘스트 보상",
         "note": "주요 퀘스트가 주력 기술·보조 젬을 보상으로 줍니다. 먼저 주력 기술을 해금하세요."},
        {"act": "크루얼 액트", "where": "드랍 · 상점(보조 젬)",
         "note": "크루얼에서는 보조 젬이 상점에도 풀립니다. 부족한 보조 젬을 여기서 채웁니다."},
    ])
    checks = _ACT_CHECKS_POE1 if key_game == datafiles.GAME_POE1 else _ACT_CHECKS_POE2
    return {
        "skill": skill.to_dict(),
        "ascendancy": {"name": asc_name, "name_ko": asc_ko,
                        "class_name": start_class,
                        "class_ko": treegraph.class_label(start_class, key_game),
                        "line": treegraph.ascendancy_class_label(asc_name, key_game)},
        "start_class": {"name": start_class, "name_ko": treegraph.class_label(start_class, key_game)},
        "summary": summary,
        "stages": stages,
        "pob_plan": {
            "kind": build_kind,
            "build_id": getattr(entry, "id", "") if entry is not None else "",
            "build_name": getattr(entry, "name", "") if entry is not None else "",
            "label": (plan or {}).get("label", ""),
            "how_to": (plan or {}).get("how_to", stagepob.HOW_TO),
            "note": build_note,
            "skeleton": build_kind == "skeleton",
            "final_points": (plan or {}).get("final_points", 0),
        },
        "core": {
            "uniques": [{"name": d.name, "name_ko": d.name_ko, "count": d.count,
                         "total": d.total, "core": d.core} for d in core_uniques + other_uniques[:6]],
            "supports": [{"name": d.name, "name_ko": d.name_ko} for d in supports[:6]],
            "keystones": [{"name": d.name, "name_ko": d.name_ko} for d in keystones],
            "cost": core_preview_data["cost"],
            "band": core_preview_data["band"],
            "items": core_preview_data["uniques"],
            "league": core_preview_data["league"],
        },
        "defense": _defense_row(skill, key_game, library, asc_name),
        "gem_sources": gem_sources,
        "act_checks": checks,
        "glossary": [{"term": t, "desc": d} for t, d in _GLOSSARY],
        "pob": {
            "related": related,
            "ninja_url": _ninja_url(key_game, skill.name),
            "search_hint": "PoB 코드를 붙여 넣거나 아래 검증 스타터의 코드를 복사해 PoB에서 여세요.",
        },
        "indirect": indirect,
        "direct": {"badge": direct.badge, "evidence": direct.evidence} if direct else
                  {"badge": BADGE_UNCHANGED, "evidence": []},
        "generated_note": "기본 가이드는 검증 스타터 데이터와 젬 태그로 만든 결정론적 문서입니다. AI 키가 있으면 문장을 다듬을 수 있습니다.",
    }


def _ninja_url(game: str, name: str) -> str:
    from urllib.parse import quote
    if game == datafiles.GAME_POE1:
        return f"https://poe.ninja/poe1/builds?skill={quote(name.replace(' ', '_'), safe='_')}"
    return "https://poe.ninja/poe2/builds"


def guide_markdown(guide: dict) -> str:
    """복사·인쇄·Google Docs 업로드용 Markdown."""
    skill = guide["skill"]
    lines = [f"# {skill['name_ko']} 스타터 가이드", ""]
    lines.append(f"- 분류: {skill['category_label']} · 조작감: {skill['style']['control']}")
    lines.append(f"- 추천 전직: {guide['ascendancy']['name_ko']}")
    lines.append("")
    lines.append("## 핵심 5줄 요약")
    lines += [f"{i+1}. {row}" for i, row in enumerate(guide["summary"])]
    lines.append("")
    lines.append("## 5단계 로드맵")
    for stage in guide["stages"]:
        lines.append(f"### {stage['label']} ({stage['level_range']})")
        lines.append(f"- 목표: {stage['goal']}")
        lines.append(f"- 링크: {stage['link']}")
        links = stage.get("links") or {}
        link_text = links.get("text")
        if link_text:
            lines.append(f"- 소켓: {link_text}")
        buildup = links.get("buildup") or {}
        if buildup:
            lines.append(f"- 빌드업: {buildup.get('badge', '')} — {buildup.get('source_label', '')}")
            if buildup.get("why"):
                lines.append(f"- 왜 이 스킬로 미나: {buildup['why']}")
            if buildup.get("node_reason"):
                lines.append(f"- {buildup['node_reason']}")
            for row in buildup.get("steps") or []:
                gems = " · ".join(g.get("name_ko", "") for g in row.get("gems") or [])
                note = f" ({row['note']})" if row.get("note") else ""
                lines.append(f"  - {row.get('lv', '')}: {gems}{note}")
            if buildup.get("also"):
                lines.append("- 함께 쓰는 스킬: " + ", ".join(
                    g.get("name_ko", "") for g in buildup["also"]))
            lines.append(f"- {buildup.get('swap_badge', '🔄 전환 조건')}: "
                         f"{buildup.get('swap_at', '')} — {buildup.get('swap_text', '')}")
        elif links.get("availability"):
            lines.append(f"- 젬 입수: {links['availability']}")
        for note in stage["notes"]:
            lines.append(f"- {note}")
        if stage["transitions"]:
            lines.append("- 전환: " + " / ".join(stage["transitions"]))
        if stage.get("swap"):
            lines.append(f"- 젬 전환: {stage['swap']}")
        pob = stage.get("pob") or {}
        if pob.get("available"):
            label, title = str(pob.get("label") or ""), str(pob.get("title") or "")
            points = pob.get("points") or 0
            meta = title or label
            if label and title and label != title:
                meta = f"{label} · {title}"
            if points and f"{points}포인트" not in meta:
                meta += f" ({points}포인트)"
            lines.append(f"- 이 단계 PoB: {meta} — 앱의 「PoB 복사」 버튼으로 코드를 받습니다.")
        lines.append("")
    if guide["core"]["uniques"]:
        lines.append("## 코어 구성")
        lines.append("- 고유 장비: " + ", ".join(
            f"{u['name_ko']}" + (f" ({u['count']}/{u['total']} 검증)" if u["total"] else "")
            for u in guide["core"]["uniques"]))
        if guide["core"]["supports"]:
            lines.append("- 보조 젬: " + ", ".join(s["name_ko"] for s in guide["core"]["supports"]))
        if guide["core"]["keystones"]:
            lines.append("- 키스톤: " + ", ".join(k["name_ko"] for k in guide["core"]["keystones"]))
        lines.append("")
    defense_row = guide.get("defense") or {}
    if defense_row:
        lines.append("## 방어구 베이스")
        lines.append(f"- **{defense_row.get('label', '')}** ({defense_row.get('bases', '')}) — {defense_row.get('tip', '')}")
        if defense_row.get("detail"):
            lines.append(f"- 근거: {defense_row['detail']}")
        lines.append("")
    if guide["gem_sources"]:
        lines.append("## 액트별 젬 입수처")
        for row in guide["gem_sources"]:
            lines.append(f"- **{row['act']}** {row['where']} — {row['note']}")
        lines.append("")
    lines.append("## 액트 체크리스트")
    for row in guide["act_checks"]:
        lines.append(f"- **{row['act']}**: " + ", ".join(row["items"]))
    lines.append("")
    if guide["pob"]["related"]:
        lines.append("## 검증 스타터 PoB")
        for row in guide["pob"]["related"]:
            lines.append(f"- {row['name']}" + (f" — {row['source']}" if row["source"] else ""))
        lines.append("")
    lines.append("## 용어")
    for row in guide["glossary"]:
        lines.append(f"- **{row['term']}**: {row['desc']}")
    return "\n".join(lines)
