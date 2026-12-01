"""구간별 PoB 세트 지도 — 「이 구간에서는 어느 PoB의 어느 세트를 여는가」.

PoB 파일 하나에는 트리(`<Spec>`)·스킬(`<SkillSet>`)·장비(`<ItemSet>`) 세트가 여러 개
들어 있을 수 있고, 제작자는 보통 제목으로 구간을 나눈다(`Level 1-12`, `Early Maps`,
`Midgame`, `Endgame` …). 이 모듈은 그 제목을 실제 값으로 읽어

    액트 1~3 / 액트 4~10 / 초반 맵핑 / 자본 수급·중반 / 고점 전환

다섯 구간에 세트를 묶고, 고점(엔드게임) PoB까지 붙여 **AI 가이드 프롬프트**와
**가이드 뷰어의 구간별 PoB 표**에 같은 내용을 넘긴다.

원칙
  · PoB에 실제로 있는 세트 이름만 쓴다(없는 세트를 지어내지 않는다).
  · 한 구간에 전용 세트가 없으면 `empty` 로 표시하고, 어느 세트를 대신 쓰는지 적는다.
  · 세트가 하나뿐인 PoB(최종 구성만 있는 경우)는 `single_set` 으로 알리고,
    같은 세트를 구간마다 열되 「패시브 우선순위·젬/장비 교체 기준」을 표로 쓰라고 지시한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# 세트 제목 → 단계 (webapp 이 쓰던 규칙 그대로. v2.1.0 에서 이 모듈로 옮겼다)
# ---------------------------------------------------------------------------
STAGE_ORDER = ("act1", "act2", "campaign", "mapping", "endgame", "basic")
STAGE_LABELS = {
    "act1": "액트 1~3",
    "act2": "액트 4~10",
    "campaign": "캠페인 전체",
    "mapping": "초반 맵핑",
    "endgame": "엔드게임",
    "basic": "기본 구성",
}
STAGE_HINTS = {
    "act1": "액트 1~3 구간",
    "act2": "액트 4~10 구간",
    "campaign": "액트 1~10 전체를 하나로 둔 세트",
    "mapping": "지도 입문·자본 축적 구간",
    "endgame": "엔드게임 구성",
    "basic": "PoB에 한 가지 구성만 있음",
}

_LEVEL_RE = re.compile(r"(?:lvl|level|레벨)\s*(\d{1,3})", re.I)
_LEVEL_RANGE_RE = re.compile(r"(\d{1,3})\s*[-~]\s*(\d{1,3})")
_ACT_NUM_RE = re.compile(r"\bacts?\s*(\d{1,2})\s*(?:[-~]\s*(\d{1,2}))?", re.I)
_ACT_SHORT_RE = re.compile(r"(?:^|[\s\[({])a\s*(\d{1,2})(?![0-9])", re.I)
_ACT_WORDS = ("leveling", "levelling", "starter", "스타터", "초반", "액트")
_EARLY_MAP_WORDS = ("early map", "early maps", "starting map", "first map", "white map", "yellow map")
_END_WORDS = ("endgame", "end game", "min-max", "minmax", "cluster", "엔드", "최종")
_MID_WORDS = re.compile(r"\bmid\b|midgame|mid[- ]game|중반|자본|수급", re.I)


def _act_span(low: str) -> tuple[int, int] | None:
    """제목에서 액트 범위를 찾는다. `Act 3`, `Acts 4-5`, `A1`, `Act 10 Kitava`."""
    for match in _ACT_NUM_RE.finditer(low):
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if 1 <= start <= 10:
            return start, min(10, max(start, end))
    short = _ACT_SHORT_RE.search(low)
    if short:
        value = int(short.group(1))
        if 1 <= value <= 10:
            return value, value
    return None


def _level_value(low: str) -> int | None:
    best: int | None = None
    for match in _LEVEL_RE.finditer(low):
        value = int(match.group(1))
        best = value if best is None else max(best, value)
    for match in _LEVEL_RANGE_RE.finditer(low):
        value = max(int(match.group(1)), int(match.group(2)))
        best = value if best is None else max(best, value)
    return best


def stage_for(title: str, *, index: int = 0, total: int = 1) -> str:
    """세트 제목으로 빌드업 단계를 정한다(액트 1~3 / 4~10 / 캠페인 / 초반 맵핑 / 엔드게임)."""
    low = (title or "").lower()
    span = _act_span(low)
    if span:
        return "act1" if span[0] <= 3 else "act2"
    if "campaign" in low or "캠페인" in low:
        return "campaign"
    level = _level_value(low)
    if level is not None:
        if level <= 32:
            return "act1"
        if level <= 67:
            return "act2"
        if level < 95:
            return "mapping"
        return "endgame"
    if any(word in low for word in _EARLY_MAP_WORDS):
        return "mapping"
    if any(word in low for word in _ACT_WORDS):
        return "act1"
    if any(word in low for word in _END_WORDS):
        return "endgame"
    if total <= 1:
        return "basic"
    if index == 0:
        return "mapping"
    return "endgame"


# ---------------------------------------------------------------------------
# 가이드가 실제로 요구하는 5구간
# ---------------------------------------------------------------------------
CANONICAL_STAGES = (
    ("act1", "액트 1~3", "캠페인 초반 · 젬을 가장 자주 갈아 끼우는 구간"),
    ("act2", "액트 4~10", "캠페인 후반 · 4링크와 저항 75%를 맞추는 구간"),
    ("mapping", "초반 맵핑", "화이트~레드맵 · 지도 입문"),
    ("midgame", "자본 수급·중반", "T16 파밍으로 디바인을 모으는 구간"),
    ("endgame", "고점 전환", "고점 PoB로 갈아타는 최종 스펙"),
)
CANONICAL_LABELS = {key: label for key, label, _ in CANONICAL_STAGES}
CANONICAL_GOALS = {key: goal for key, _, goal in CANONICAL_STAGES}

KIND_LABELS = {"tree": "트리", "skill": "스킬", "item": "장비"}
POPB_HOWTO = (
    "PoB(Path of Building)에서 세트 여는 법: ① PoB 실행 → 「Import/가져오기」에 PoB 코드를 붙여넣는다. "
    "② 왼쪽 아래 「Passive Tree/패시브 트리」 드롭다운에서 세트 제목을 고른다. "
    "③ 「Skills/스킬」·「Items/장비」 탭의 드롭다운에서도 같은 제목의 세트를 고른다. "
    "세 제목이 서로 다르면 트리·젬·장비가 따로 놀아 수치가 실제와 달라진다."
)


@dataclass
class SetRef:
    kind: str
    title: str
    detail: str = ""
    active: bool = False
    stage: str = ""

    @property
    def label(self) -> str:
        return f"{KIND_LABELS.get(self.kind, self.kind)} '{self.title}'"

    def as_dict(self) -> dict:
        return {
            "kind": self.kind,
            "kind_label": KIND_LABELS.get(self.kind, self.kind),
            "title": self.title,
            "detail": self.detail,
            "active": bool(self.active),
            "label": self.label,
        }


_TITLE_SUFFIX_RE = re.compile(r"\s*\{\d+\}\s*$")


def _clean_title(raw: str) -> str:
    """PoB 세트 제목에서 내부 접미사(`{4}`)를 뗀다 — PoB 화면에 보이는 이름 그대로."""
    return _TITLE_SUFFIX_RE.sub("", (raw or "").strip()).strip()


def _set_title(raw: str, kind: str) -> str:
    return _clean_title(raw) or "기본 세트"


def _stage_of(title: str, raw_title: str, index: int, total: int) -> str:
    """제목이 없으면 구간을 지어내지 않는다(basic). 있으면 제목 규칙 + 중반 단어."""
    if not (raw_title or "").strip():
        return "basic"
    if _MID_WORDS.search(title):
        return "midgame"
    return stage_for(title, index=index, total=total)


def _spec_refs(guide: Any) -> list[SetRef]:
    specs = list(getattr(guide, "specs", []) or [])
    total = len(specs)
    out: list[SetRef] = []
    for index, spec in enumerate(specs):
        raw = str(getattr(spec, "title", "") or "")
        if (getattr(spec, "nodes", 0) or 0) <= 1:
            continue  # AG 전용 2노드 트리 같은 빈 세트는 표에서 뺀다
        title = _set_title(raw, "tree")
        detail = f"{getattr(spec, 'nodes', 0)}개 노드"
        keys = list(getattr(spec, "keystones", []) or [])
        if keys:
            detail += " · 키스톤 " + ", ".join(keys[:4])
        out.append(SetRef("tree", title, detail, False, _stage_of(title, raw, index, total)))
    return out


def _skill_refs(guide: Any) -> list[SetRef]:
    sets = list(getattr(guide, "skill_sets", []) or [])
    total = len(sets)
    out: list[SetRef] = []
    for index, item in enumerate(sets):
        raw = str(getattr(item, "title", "") or "")
        links = list(getattr(item, "links", []) or [])
        if not links:
            continue
        title = _set_title(raw, "skill")
        main = ""
        for link in links:
            gems = [g for g in getattr(link, "gems", []) if not getattr(g, "support", False)]
            if gems:
                main = getattr(gems[0], "korean", "") or getattr(gems[0], "name", "")
                break
        detail = f"{len(links)}개 링크" + (f" · 주력 {main}" if main else "")
        out.append(SetRef("skill", title, detail, bool(getattr(item, "active", False)),
                          _stage_of(title, raw, index, total)))
    return out


def _item_refs(guide: Any) -> list[SetRef]:
    sets = list(getattr(guide, "item_sets", []) or [])
    total = len(sets)
    out: list[SetRef] = []
    for index, item in enumerate(sets):
        raw = str(getattr(item, "title", "") or "")
        items = list(getattr(item, "items", []) or [])
        if len(items) <= 1:
            continue  # 빈 장비 세트(레벨링 초반 틀만 있는 경우)는 표에서 뺀다
        title = _set_title(raw, "item")
        out.append(SetRef("item", title, f"{len(items)}개 아이템", bool(getattr(item, "active", False)),
                          _stage_of(title, raw, index, total)))
    return out


def _main_skill(guide: Any) -> str:
    for want_active in (True, False):
        for item in getattr(guide, "skill_sets", []) or []:
            if want_active and not getattr(item, "active", False):
                continue
            for link in getattr(item, "links", []) or []:
                for gem in getattr(link, "gems", []) or []:
                    if not getattr(gem, "support", False):
                        return getattr(gem, "korean", "") or getattr(gem, "name", "")
    return ""


def _pob_summary(guide: Any, *, link: str, label: str) -> dict:
    return {
        "label": label,
        "name": str(getattr(guide, "name", "") or ""),
        "link": link if str(link or "").startswith("http") else "",
        "level": getattr(guide, "level", None),
        "ascendancy": str(getattr(guide, "ascendancy", "") or ""),
        "tree_count": len(getattr(guide, "specs", []) or []),
        "skill_count": len(getattr(guide, "skill_sets", []) or []),
        "item_count": len(getattr(guide, "item_sets", []) or []),
        "main_skill": _main_skill(guide),
    }


def _active_set_titles(guide: Any) -> tuple[list[str], list[str]]:
    skills = [_clean_title(getattr(s, "title", "")) for s in (getattr(guide, "skill_sets", []) or [])
              if getattr(s, "active", False)]
    items = [_clean_title(getattr(s, "title", "")) for s in (getattr(guide, "item_sets", []) or [])
             if getattr(s, "active", False)]
    return [t for t in skills if t], [t for t in items if t]


def _dedupe(refs: list[SetRef]) -> list[SetRef]:
    seen: set[tuple[str, str]] = set()
    out: list[SetRef] = []
    for ref in refs:
        key = (ref.kind, ref.title.lower())
        if key in seen:
            continue
        seen.add(key)
        out.append(ref)
    return out


def _endgame_active_refs(ceiling: Any, ceiling_refs: list[SetRef]) -> list[SetRef]:
    """고점 PoB 에서 제작자가 최종으로 저장한 세트(트리·스킬·장비 제목이 같은 것)만 고른다."""
    skill_titles, item_titles = _active_set_titles(ceiling)
    targets = {t.lower() for t in skill_titles + item_titles}
    if not targets:
        return ceiling_refs[-3:]
    picked = [ref for ref in ceiling_refs if ref.title.lower() in targets]
    return picked or ceiling_refs[-3:]


def _limit_per_kind(rows: list[SetRef], limits: dict | None = None) -> list[SetRef]:
    """한 구간에 세트가 너무 많으면 종류별로 앞에서부터 자른다(PoB 순서 유지)."""
    caps = limits or {"tree": 6, "skill": 4, "item": 3}
    counts: dict[str, int] = {}
    out: list[SetRef] = []
    for ref in rows:
        if counts.get(ref.kind, 0) >= caps.get(ref.kind, 4):
            continue
        counts[ref.kind] = counts.get(ref.kind, 0) + 1
        out.append(ref)
    return out


def build(guide: Any, *, source_url: str = "", ceiling: Any | None = None,
          ceiling_link: str = "", ceiling_kind: str = "", ceiling_label: str = "",
          ceiling_note: str = "", ceiling_set_title: str = "",
          max_sets_per_stage: int = 6) -> dict:
    """PoB 가이드(+고점 PoB) → 구간별 세트 지도."""
    refs = _dedupe(_spec_refs(guide) + _skill_refs(guide) + _item_refs(guide))
    starter = _pob_summary(guide, link=source_url, label="스타터 PoB")
    single_set = bool(refs) and all(ref.stage in ("basic", "campaign") for ref in refs)
    if starter["tree_count"] <= 1 and starter["skill_count"] <= 1 and starter["item_count"] <= 1:
        single_set = True

    ceiling_pob = None
    endgame_refs: list[SetRef] = []
    if ceiling is not None:
        ceiling_pob = _pob_summary(ceiling, link=ceiling_link, label="고점 PoB")
        ceiling_pob.update({
            "kind": ceiling_kind,
            "kind_label": ceiling_label,
            "note": ceiling_note,
            "set_title": _clean_title(ceiling_set_title),
        })
        all_ceiling = _dedupe(_spec_refs(ceiling) + _skill_refs(ceiling) + _item_refs(ceiling))
        endgame_refs = _endgame_active_refs(ceiling, all_ceiling)
        for ref in endgame_refs:
            ref.stage = "endgame"
        if not ceiling_pob["set_title"]:
            ceiling_pob["set_title"] = endgame_refs[0].title if endgame_refs else ""

    # 스타터 세트는 캠페인 전체만 액트 1~3·4~10 양쪽에 넣는다.
    buckets: dict[str, list[SetRef]] = {key: [] for key, _, _ in CANONICAL_STAGES}
    for ref in refs:
        if ref.stage in ("act1", "act2", "mapping", "midgame"):
            buckets[ref.stage].append(ref)
        elif ref.stage == "campaign":
            buckets["act1"].append(ref)
            buckets["act2"].append(ref)

    stages: list[dict] = []
    last_title = ""
    for key, label, goal in CANONICAL_STAGES:
        if key == "endgame":
            rows = endgame_refs or [r for r in refs if r.stage == "endgame"][-max_sets_per_stage:]
        else:
            rows = buckets[key]
        chosen = _limit_per_kind(rows)
        summary = {"tree": [], "skill": [], "item": []}
        for ref in chosen:
            summary[ref.kind].append(ref.title)
        is_ceiling = key == "endgame" and bool(endgame_refs)
        pob_label = "고점 PoB" if is_ceiling else "스타터 PoB"
        pob_link = (ceiling_link if is_ceiling else source_url) or ""
        if not str(pob_link).startswith("http"):
            pob_link = ""
        note = ""
        if not chosen and single_set:
            note = ("이 PoB는 최종 단일 세트입니다 — 이 구간에서는 다른 세트를 열지 말고 현재 세트를 그대로 두고, "
                    "가이드의 패시브 1·2·3순위와 젬/장비 교체 기준을 따르세요.")
        elif not chosen:
            note = (
                f"이 구간 전용 세트가 PoB에 없습니다 — 「{last_title}」 세트를 그대로 쓰면서 "
                "가이드 표의 젬·패시브 교체 기준을 따르세요."
            ) if last_title else "이 구간 전용 세트가 PoB에 없습니다 — 가이드의 교체 기준을 따르세요."
        elif key == "endgame" and not is_ceiling:
            note = "고점 PoB가 없는 빌드입니다 — 스타터 PoB의 마지막 세트를 그대로 씁니다."
        elif is_ceiling and ceiling_kind in ("internal", "same") and ceiling_pob and ceiling_pob.get("set_title"):
            note = (f"고점은 같은 PoB 안의 「{ceiling_pob['set_title']}」 세트입니다 — "
                    "트리·스킬·장비 드롭다운에서 이 제목을 고릅니다.")
        stages.append({
            "key": key,
            "label": label,
            "goal": goal,
            "pob_label": pob_label,
            "pob_link": pob_link,
            "pob_kind": "ceiling" if is_ceiling else "starter",
            "sets": [ref.as_dict() for ref in chosen],
            "names": summary,
            "empty": not chosen,
            "note": note,
            "is_final_set": bool(is_ceiling),
        })
        if chosen:
            last_title = chosen[-1].title

    shown = {(row["kind"], row["title"]) for stage in stages for row in stage["sets"]}
    extra = [ref.as_dict() for ref in refs + endgame_refs if (ref.kind, ref.title) not in shown]

    return {
        "build_id": str(getattr(guide, "build_id", "") or ""),
        "build_name": str(getattr(guide, "name", "") or ""),
        "game": str(getattr(guide, "game", "") or ""),
        "single_set": bool(single_set),
        "starter": starter,
        "ceiling": ceiling_pob,
        "stages": stages,
        "extra_sets": extra[:12],
        "labels": list(CANONICAL_LABELS.values()),
        "how_to": POPB_HOWTO,
    }

# ---------------------------------------------------------------------------
# 프롬프트 · 화면 공용 문장
# ---------------------------------------------------------------------------

def _stage_line(stage: dict, *, link_text: str) -> str:
    names = stage.get("names") or {}
    bits = []
    for kind in ("tree", "skill", "item"):
        titles = names.get(kind) or []
        if titles:
            bits.append(f"{KIND_LABELS[kind]} " + " / ".join(f"'{t}'" for t in titles))
    body = " · ".join(bits) if bits else "전용 세트 없음"
    link = f" ({link_text})" if link_text else ""
    return f"| {stage['label']} | {stage['pob_label']}{link} | {body} |"


def prompt_lines(stage_map: dict) -> list[str]:
    """프롬프트에 넣을 구간별 PoB 지도(사람이 읽어도 그대로 표가 된다)."""
    starter = stage_map.get("starter") or {}
    lines: list[str] = ["## 구간별 PoB 세트 지도 (앱이 PoB 파일에서 직접 읽은 실제 값)"]
    lines.append(
        f"- 스타터 PoB: {starter.get('name') or '(이름 없음)'} / "
        f"링크 {starter.get('link') or '없음(앱에 내장된 코드 — 「PoB 코드 복사」로 연다)'} / "
        f"트리 세트 {starter.get('tree_count', 0)} · 스킬 세트 {starter.get('skill_count', 0)} · "
        f"장비 세트 {starter.get('item_count', 0)} / 주력기 {starter.get('main_skill') or '?'}"
    )
    ceiling = stage_map.get("ceiling")
    if ceiling:
        lines.append(
            f"- 고점 PoB: {ceiling.get('name') or ''} / {ceiling.get('kind_label') or ''}"
            f"{(' · ' + ceiling['label']) if ceiling.get('label') else ''} / "
            f"링크 {ceiling.get('link') or '없음(앱에 내장된 코드 — 「고점 PoB 코드 복사」로 연다)'} / "
            f"트리 세트 {ceiling.get('tree_count', 0)} · 스킬 세트 {ceiling.get('skill_count', 0)} · "
            f"장비 세트 {ceiling.get('item_count', 0)}"
        )
        if ceiling.get("note"):
            lines.append(f"  · 고점 메모: {ceiling['note']}")
        if ceiling.get("set_title") and ceiling.get("kind") in ("internal", "same"):
            lines.append(
                f"  · 고점은 같은 PoB 안의 「{ceiling['set_title']}」 세트입니다 — "
                "트리·스킬·장비 드롭다운에서 이 제목을 그대로 고른다."
            )
    if stage_map.get("single_set"):
        lines.append(
            "- **세트가 1개뿐인 PoB입니다.** 이 PoB는 최종 단일 세트이므로, 구간마다 다른 세트를 열라고 하지 말고 "
            "각 구간에서 「패시브 노드 1·2·3순위」와 「젬/장비 교체 기준」을 표로 제시하라. "
            "표의 세트 칸에는 '이 PoB는 최종 단일 세트 — 현재 세트를 그대로 열고 아래 우선순위대로 찍는다'고 적어라."
        )
    lines.append("")
    lines.append("| 구간 | 열어 볼 PoB | 트리 / 스킬 / 장비 세트(제목 그대로) |")
    lines.append("| --- | --- | --- |")
    for stage in stage_map.get("stages") or []:
        link_text = ""
        if stage.get("pob_link"):
            link_text = stage["pob_link"]
        lines.append(_stage_line(stage, link_text=link_text))
    for stage in stage_map.get("stages") or []:
        if stage.get("note"):
            lines.append(f"- {stage['label']}: {stage['note']}")
    extra = stage_map.get("extra_sets") or []
    if extra:
        lines.append("- 위 5구간에 묶이지 않은 세트: " + ", ".join(f"{row['label']}" for row in extra[:10]))
    lines.append("- " + POPB_HOWTO)
    return lines


def prompt_rules() -> str:
    """프롬프트 뒤에 붙는 구간별 서술 규칙."""
    return (
        "## 구간별 서술 규칙(반드시 지킨다)\n"
        "1. 위 「구간별 PoB 세트 지도」의 세트 제목을 **그대로 인용**한다. 없는 세트 이름을 만들지 않는다.\n"
        "2. 각 구간(액트 1~3 / 액트 4~10 / 초반 맵핑 / 자본 수급·중반 / 고점 전환)의 첫 줄에 다음 형식의 인용문을 넣는다.\n"
        "   > 이 구간에서 열 PoB: 스타터 PoB — 트리 '세트제목' · 스킬 '세트제목' · 장비 '세트제목' (링크)\n"
        "   세트가 1개뿐인 PoB면: > 이 구간에서 열 PoB: 스타터 PoB(최종 단일 세트) — 현재 세트를 열고 아래 패시브 우선순위대로\n"
        "3. 전용 세트가 없는 구간은 어느 세트를 대신 쓰는지 먼저 밝히고, 무엇을 바꿔야 하는지 적는다.\n"
        "4. 모든 구간에 「⚠️ 초보 주의사항 (여기서 많이 막힙니다)」 블록을 넣고, 최소 3개 항목을 구체적으로 쓴다"
        "(스킬 전환 타이밍·마나와 저항 컷·플라스크/판테온·맵 모드 회피 이유·전직 순서·자주 터지는 실수).\n"
        "5. 약어와 은어는 **첫 등장 시 괄호로 쉬운 뜻을 풀어 쓴다.** 예: CDR(재사용 대기시간 회복 — 스킬이 다시 터지는 간격을 줄이는 수치), "
        "LGoH(명중 시 생명력 획득), CI(카오스 면역 — 생명력을 1로 두고 에너지 보호막으로 버티는 방식), "
        "4석(아틀라스 공허석 4개를 꽂은 상태), 스왑(주력기를 통째로 갈아타는 것), 6링크(젬 6개를 한 장비에 연결).\n"
        "6. 초보가 PoB를 처음 켜도 따라 할 수 있게, 세트를 여는 순서를 해당 구간 안에서 한 번 더 짧게 적는다.\n"
    )
