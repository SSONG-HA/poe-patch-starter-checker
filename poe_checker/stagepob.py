"""5단계 PoB — 구간마다 「이 단계 PoB 복사」로 바로 열 수 있는 코드 (v3.1.0).

PoB 파일 하나에는 트리 세트(`<Spec>`)가 여러 개일 수도, 하나뿐일 수도 있다.

· 세트가 여러 개 → `pob_stages` 의 제목 규칙과 포인트 수로 5단계에 맞춘다.
· 세트가 하나뿐 → `treegraph` 로 출발 노드에서 이어지는 **연결된 트리**를
  포인트 예산(35 / 80 / 100 / 112 / 전체)마다 만들어 `<Spec>` 으로 넣는다.
  (없는 노드를 지어내지 않고, 실제 트리의 연결만 따라간다.)

각 단계 코드는 **그 단계 트리 하나만** 담아 작게 만든다 — PoB 에 붙여 넣으면
드롭다운을 고를 필요 없이 바로 그 구간 트리가 열린다.
"""
from __future__ import annotations

import copy
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from functools import lru_cache

from . import datafiles, korean, pob, pob_stages, treegraph

STAGE_SPECS = (
    {"key": "acts13", "label": "액트 1~3", "level": "1~30레벨", "build_level": 28,
     "budget": 35, "pob_stage": ("act1", "campaign")},
    {"key": "acts410", "label": "액트 4~10", "level": "30~67레벨", "build_level": 62,
     "budget": 80, "pob_stage": ("act2", "campaign")},
    {"key": "early", "label": "초반 맵", "level": "68~85레벨", "build_level": 80,
     "budget": 100, "pob_stage": ("mapping",)},
    {"key": "mid", "label": "미드게임", "level": "85~93레벨", "build_level": 90,
     "budget": 112, "pob_stage": ("midgame", "mapping")},
    {"key": "endgame", "label": "하이엔드", "level": "93레벨+", "build_level": None,
     "budget": None, "pob_stage": ("endgame",)},
)

KIND_LABELS = {
    "author": "제작자 세트",
    "generated": "자동 생성(연결 검증)",
    "final": "최종 트리",
    "skeleton": "레벨링 뼈대",
}

HOW_TO = (
    "PoB(Path of Building)를 처음 쓴다면: ① 「Import/가져오기」 탭을 연다. "
    "② 위 코드를 붙여넣고 「Import」를 누른다. ③ 왼쪽 「Passive Tree/패시브 트리」가 "
    "이 단계 노드로 채워진다. (Skills·Items 는 PoB 파일에 들어 있던 그대로 열립니다.)"
)


@dataclass
class _Spec:
    element: ET.Element
    title: str
    nodes: list[str]
    stage: str

    @property
    def points(self) -> int:
        # nodes 에는 클래스 시작 노드가 포함된다 — 포인트는 그 1개를 뺀 값.
        return max(0, len(self.nodes) - 1)


def _read_specs(root: ET.Element) -> list[_Spec]:
    tree = root.find("Tree")
    if tree is None:
        return []
    out: list[_Spec] = []
    for index, spec in enumerate(tree.findall("Spec")):
        nodes = [n.strip() for n in (spec.get("nodes") or "").split(",") if n.strip()]
        if len(nodes) < 3:
            continue
        title = (spec.get("title") or "").strip()
        out.append(_Spec(spec, title, nodes, pob_stages.stage_for(title, index=index,
                                                                 total=len(tree.findall("Spec")))))
    return out


def _class_name(root: ET.Element, ascendancy: str = "") -> str:
    """화면에서 고른 전직이 있으면 그 직업이 우선이다(PoB 파일의 직업보다 먼저)."""
    if ascendancy:
        picked = treegraph.class_of(ascendancy)
        if picked:
            return picked
    build = root.find("Build")
    name = (build.get("className") if build is not None else "") or ""
    if name:
        return name
    return treegraph.class_of(ascendancy)


def _xml_class(root: ET.Element) -> str:
    build = root.find("Build")
    return ((build.get("className") if build is not None else "") or "").strip()


def _pick(specs: list[_Spec], stage: dict, final: _Spec | None) -> tuple[_Spec | None, str]:
    """(쓸 세트, 종류). 없으면 (None, 'generated')."""
    if not specs:
        return None, "generated"
    if stage["key"] == "endgame":
        return final or max(specs, key=lambda s: s.points), "final"
    budget = stage["budget"]
    wanted = stage["pob_stage"]
    titled = [s for s in specs if s.stage in wanted and s.points >= 8]
    if titled:
        return min(titled, key=lambda s: abs(s.points - (budget or 0))), "author"
    nearest = min(specs, key=lambda s: abs(s.points - (budget or 0)))
    if abs(nearest.points - (budget or 0)) <= 8:
        return nearest, "author"
    return None, "generated"


def _generated_spec(final: _Spec, nodes: list[str], title: str) -> ET.Element:
    element = copy.deepcopy(final.element)
    element.set("nodes", ",".join(nodes))
    element.set("title", title)
    element.set("treeVersion", treegraph.graph().version if treegraph.graph() else
                (final.element.get("treeVersion") or "3_30"))
    return element


# 빌드업 구간 PoB 코드에 넣는 젬 레벨(캐릭터 레벨에 맞춘 어림값)
_GEM_LEVEL = {"acts13": 10, "acts410": 18}


@lru_cache(maxsize=1)
def _gem_ids() -> dict:
    path = datafiles.DATA_DIR / "gem_ids.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("gems") or {}
    except (OSError, json.JSONDecodeError):
        return {}


def _gem_element(name: str, level: int) -> ET.Element:
    row = _gem_ids().get(name) or {}
    variant = row.get("variantId") or name
    return ET.Element("Gem", {
        "count": "1", "enableGlobal1": "true", "enableGlobal2": "true",
        "enabled": "true", "gemId": row.get("gemId") or "",
        "level": str(level), "nameSpec": name, "quality": "0",
        "skillId": variant, "variantId": variant,
    })


def _skills_element(skills: dict, level: int) -> ET.Element:
    """빌드업 스킬 세트 — 주력 + 보조 링크, 함께 쓰는 스킬은 따로 한 칸씩."""
    element = ET.Element("Skills", {"activeSkillSet": "1"})
    skill_set = ET.SubElement(element, "SkillSet",
                              {"id": "1", "title": skills.get("title") or "레벨링"})
    main = ET.SubElement(skill_set, "Skill",
                         {"enabled": "true", "label": "", "mainActiveSkill": "1"})
    main.append(_gem_element(skills["main"], level))
    for support in skills.get("supports") or []:
        main.append(_gem_element(support, level))
    for extra in skills.get("also") or []:
        if extra == skills["main"]:
            continue
        group = ET.SubElement(skill_set, "Skill", {"enabled": "true", "label": ""})
        group.append(_gem_element(extra, level))
    return element


def _encode(root: ET.Element, spec: ET.Element, level: int | None,
            skills: dict | None = None, gem_level: int = 20,
            class_name: str = "", ascendancy: str = "") -> str:
    tree = root.find("Tree")
    for child in list(tree.findall("Spec")):
        tree.remove(child)
    tree.append(spec)
    tree.set("activeSpec", "1")
    build = root.find("Build")
    if build is not None and level:
        build.set("level", str(level))
    # 사용자가 고른 전직으로 못박는다 — 다른 직업 PoB 를 뼈대로 썼을 때
    # PoB 를 열면 어쌔신으로 뜨던 문제(v3.1.2 정우 님 제보)를 막는다.
    if build is not None and class_name:
        build.set("className", class_name)
    if build is not None and ascendancy:
        class_id = treegraph.class_id(class_name)
        asc_id = treegraph.ascend_class_id(ascendancy)
        if class_id is not None:
            build.set("classId", str(class_id))
        if asc_id is not None:
            build.set("ascendClassId", str(asc_id))
        build.set("ascendClassName", ascendancy)
        if class_id is not None:
            spec.set("classId", str(class_id))
        if asc_id is not None:
            spec.set("ascendClassId", str(asc_id))
    if skills and skills.get("main"):
        old_skills = root.find("Skills")
        index = list(root).index(old_skills) if old_skills is not None else len(root)
        if old_skills is not None:
            root.remove(old_skills)
        root.insert(index, _skills_element(skills, gem_level))
        if build is not None:
            build.set("mainSocketGroup", "1")
    xml = ET.tostring(root, encoding="unicode")
    if not xml.lstrip().startswith("<?xml"):
        xml = '<?xml version="1.0" encoding="UTF-8"?>\n' + xml
    return pob.encode_pob_code(xml)


def plan(xml: str, *, ascendancy: str = "", game: str = datafiles.GAME_POE1,
         skeleton: bool = False, skills_by_stage: dict | None = None,
         author_ok: bool = True) -> dict:
    """PoB XML → 5단계 계획(코드 포함)."""
    key_game = datafiles.normalize_game(game)
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return {"ok": False, "label": "PoB XML 을 읽지 못했습니다.", "stages": []}
    specs = _read_specs(root)
    final = max(specs, key=lambda s: s.points) if specs else None
    class_name = _class_name(root, ascendancy)
    file_class = _xml_class(root)
    # 파일의 직업이 화면에서 고른 직업과 다르면, 제작자 트리 세트를 그대로 쓰면 안 된다
    # (다른 직업 시작 노드에서 끊긴 트리가 열린다). 이때는 고른 직업 기준으로 다시 만든다.
    mismatched = bool(file_class and class_name and file_class != class_name)
    tree = treegraph.graph()
    start = tree.start_node(class_name) if (tree and key_game == datafiles.GAME_POE1) else ""

    stages: list[dict] = []
    for stage in STAGE_SPECS:
        chosen, kind = _pick(specs, stage, final)
        if mismatched or not author_ok:
            chosen, kind = None, "generated"
        nodes: list[str] = []
        title = ""
        points = 0
        note = ""
        if chosen is not None and kind == "author":
            nodes = list(chosen.nodes)
            title = chosen.title or stage["label"]
            points = chosen.points
            note = f"PoB 파일의 「{title}」 세트를 이 단계에 맞춰 열었습니다."
        elif chosen is not None and kind == "final":
            nodes = list(chosen.nodes)
            title = chosen.title or "최종 트리"
            points = chosen.points
            note = "최종 트리 그대로입니다 — 이 단계부터는 추가 노드 투자만 남습니다."
        if not nodes or kind in ("generated",):
            generated = []
            if start and final is not None and key_game == datafiles.GAME_POE1:
                # 예산이 없는 하이엔드도 「연결된」 트리로 만든다(다른 스킬 빌드에서 빌려온
                # 최종 트리를 그대로 쓰면 시작 노드에서 끊긴 채 열린다).
                budget = stage["budget"] if stage["budget"] is not None else max(1, final.points)
                generated = treegraph.progressive_nodes(final.nodes, start, budget, tree)
            if not generated:
                # 생성할 수 없으면 최종 트리를 그대로(정직하게 표시)
                if final is None:
                    stages.append({
                        "key": stage["key"], "label": stage["label"], "level": stage["level"],
                        "points": 0, "kind": "none", "kind_label": "사용 불가",
                        "title": "", "code": "", "note": "이 빌드 파일에 트리 세트가 없습니다.",
                        "budget": stage["budget"],
                    })
                    continue
                nodes = list(final.nodes)
                kind = "final"
                title = final.title or "최종 트리"
                points = final.points
                note = ("이 구간 전용 세트가 없고 자동 생성도 할 수 없어 최종 트리를 그대로 엽니다 "
                        "(PoE2 또는 트리 자료 없음).")
            else:
                nodes = generated
                points = max(0, len(nodes) - 1)
                kind = "generated"
                title = f"{stage['label']} ({points}포인트)"
                note = (f"출발 노드에서 이어지는 경로로 {points}포인트 트리를 만들었습니다 "
                        "— PoB 에서 끊긴 노드 없이 열립니다.")
        spec_element = (chosen.element if chosen is not None and kind in ("author", "final")
                        else _generated_spec(final, nodes, title))
        level = stage["build_level"] or (int(root.find("Build").get("level"))
                                          if (root.find("Build") is not None
                                              and (root.find("Build").get("level") or "").isdigit())
                                          else None)
        try:
            skills = (skills_by_stage or {}).get(stage["key"])
            code = _encode(copy.deepcopy(root), copy.deepcopy(spec_element), level, skills,
                           _GEM_LEVEL.get(stage["key"], 20), class_name, ascendancy)
        except Exception:  # noqa: BLE001 - 한 단계 실패가 전체를 막지 않게
            code = ""
            note = "이 단계 PoB 코드를 만들지 못했습니다."
        if skills and code:
            def _ko(name: str) -> str:
                return korean.translate_name(datafiles.GAME_POE1, name) or name
            names = " + ".join([_ko(skills["main"])] + [_ko(s) for s in (skills.get("supports") or [])])
            note = (note + " " if note else "") + (
                f"스킬은 이 구간 빌드업 구성으로 넣었습니다 — {names}.")
        stages.append({
            "key": stage["key"],
            "label": stage["label"],
            "level": stage["level"],
            "points": points,
            "budget": stage["budget"],
            "kind": kind,
            "kind_label": KIND_LABELS.get(kind, kind),
            "title": title,
            "code": code,
            "note": note,
        })

    generated_count = len([s for s in stages if s["kind"] == "generated"])
    final_count = len([s for s in stages if s["kind"] == "final"])
    if specs:
        summary = (f"트리 세트 {len(specs)}개 — 이 단계에 맞춘 제작자 세트 "
                   f"{5 - generated_count - final_count}개 · 자동 생성 {generated_count}개")
        if final_count:
            summary += f" · 최종 트리 재사용 {final_count}개"
    else:
        summary = "트리 세트 없음"
    return {
        "ok": bool(stages),
        "class_name": class_name,
        "class_label": treegraph.class_label(class_name, key_game),
        "spec_count": len(specs),
        "final_points": final.points if final else 0,
        "generated": generated_count,
        "skeleton": bool(skeleton),
        "label": summary,
        "how_to": HOW_TO,
        "stages": stages,
    }
