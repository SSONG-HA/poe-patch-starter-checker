"""고점 PoB 생성 (v1.6.1 · 개발용).

스타터 PoB 하나에서 「고점(엔드게임) 구성」을 골라 **실제로 열리는 PoB 코드**로 만든다.

세 가지 방식만 쓴다(없는 빌드를 지어내지 않는다).
  1. internal — 같은 PoB 안에 제작자가 넣어 둔 엔드게임 장비/스킬/트리 세트를 활성화한다.
  2. cross    — 같은 목표 빌드가 라이브러리에 따로 있으면 그 빌드의 고점 PoB를 쓴다
                (예: 독성 혼합물 → 꿰뚫기의 칼날비).
  3. same     — 제작자 PoB 자체가 최종 구성이면 그대로 쓴다(별도 상위 세트 없음 표기).

각 결과는 `pob.parse_pob_xml` 로 다시 파싱해 장비·젬·패시브가 읽히는지 확인하고,
`poe_checker/data/ceiling/<id>.txt`(PoB 코드)와 `poe_checker/data/ceiling.json`(색인)에 저장한다.

사용:  python tools/gen_ceiling.py [--check]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from poe_checker import datafiles, library, pob  # noqa: E402

DATA = datafiles.DATA_DIR
OUT_DIR = DATA / "ceiling"
INDEX = DATA / "ceiling.json"

# build_id → (방식, 라벨, 세트 선택 | 원본 빌드)
#   세트 선택: (item_set_id, skill_set_id, spec_title_fragment, level|None)
CEILINGS: dict[str, dict] = {
    # ---------------------------------------------------------------- PoE1
    "rf-chieftain-current": {
        "source": "rf-chieftain-pohx",
        "label": "Pohx 100레벨 완성형 (성운 · 전멸의 접근 · 코그워크 반지)",
        "note": "내 캐릭터(95레벨)와 같은 전직·같은 주력기. Pohx 3.30 로드아웃의 100레벨 세트를 고점으로 삼는다.",
    },
    "rf-chieftain-330": {
        "source": "rf-chieftain-pohx",
        "label": "Pohx 100레벨 완성형 (성운 · 전멸의 접근 · 코그워크 반지)",
        "note": "11-24 갱신본과 같은 전직·같은 주력기. Pohx 100레벨 세트를 고점으로 삼는다.",
    },
    "rf-chieftain-pohx": {
        "set": ("3", "3", "Lvl 100 Cogwork Ring", 100),
        "label": "100레벨 완성형 (성운 · 전멸의 접근 · 코그워크 반지)",
        "note": "Pohx가 PoB 안에 넣어 둔 마지막 장비·스킬·트리 세트(Lvl 100 Cogwork Ring).",
    },
    "poison-holy-relic-necro": {
        "source": "coc-forbidden-rite-assassin",
        "label": "CoC 금단의 의식 어쌔신 (새 그림자 캐릭터)",
        "note": "전환 목표. 93레벨 어쌔신 구성이라 마녀(네크로맨서)에서 전직으로 갈 수 없다 — 그림자 캐릭터를 새로 키우는 목표다.",
    },
    "dominating-blow-guardian": {
        "set": ("14", "13", "Endgame 1h/Shield", 95),
        "label": "엔드게임 세트 (한손 무기 + 방패)",
        "note": "제작자(ArminYou)가 넣어 둔 Endgame 1h/Shield 장비·스킬·트리 세트.",
    },
    "tornado-inquisitor": {
        "set": ("4", "2", "Final Endgame", 94),
        "label": "파이널 엔드게임 세트",
        "note": "BalorMage가 넣어 둔 Endgame 장비 세트와 Final Endgame 트리.",
    },
    "eviscerate-elementalist": {
        "same": True,
        "label": "제작자 최종 구성 (100레벨 내장 적출 엔드게임)",
        "note": "제작자 PoB가 endgame eviscerate 세트를 이미 활성 상태로 저장했다 — 별도 상위 세트는 없다(액트·레벨 세트는 가이드 빌드업 단계에서 본다).",
    },
    "static-strike-guardian": {
        "set": ("8", "7", "Midgame to Endgame", 100),
        "label": "중반~엔드게임 세트",
        "note": "Alohaa가 넣어 둔 Midgame to Endgame 세트. 90+ 세트보다 뒤에 나오는 최종본.",
    },
    "poison-concoction-pathfinder": {
        "source": "bladefall-impaling-pathfinder",
        "label": "꿰뚫기의 칼날비 패스파인더 (같은 전직 · 스킬 교체)",
        "note": "큐레이션이 정한 전환 목표. 전직은 패스파인더 그대로, 활·화살통 세팅으로 갈아탄다.",
    },
    "bladefall-impaling-pathfinder": {
        "same": True,
        "label": "제작자 최종 구성 (우버 보스용 꿰뚫기의 칼날비)",
        "note": "제작자 PoB가 이미 85레벨 우버 보스용 최종 구성이다. 별도 상위 세트는 없다.",
    },
    "cold-dot-spellslinger-elementalist": {
        "set": ("2", "3", "Level 95", 95),
        "label": "95레벨 냉기 도트 세트",
        "note": "Jungroan이 넣어 둔 Level 95 장비·스킬·트리 세트.",
    },
    "stormburst-totem-hierophant": {
        "set": ("4", "4", "Day 4 (bossing)", 93),
        "label": "4일차 보스 세트",
        "note": "aer0이 넣어 둔 Day 4 (bossing) 세트. 리그 4일차 자본 기준 최종본.",
    },
    "incinerate-venting-elementalist": {
        "same": True,
        "label": "제작자 최종 구성 (99레벨 IoV 치명타 엔드게임)",
        "note": "제작자 PoB가 4. IoV Crit Endgame 세트를 이미 활성 상태로 저장했다 — 그보다 상위 세트는 없다.",
    },
    "animate-weapon-ranged-necromancer": {
        "source": "poison-holy-relic-necro",
        "label": "중독 신성한 유물 네크로맨서 (같은 전직 · 주력기 교체)",
        "note": "큐레이션이 정한 전환 목표. 무기 수급 부담 없이 유물 소환수로 넘어간다.",
    },
    "generals-cry-lacerate-champion": {
        "same": True,
        "label": "제작자 최종 구성 (100레벨 장군의 함성 절단)",
        "note": "제작자 PoB가 100레벨 최종 구성이다. 상한이 낮아 별도 고점 세트가 없다.",
    },
    "static-strike-slayer": {
        "same": True,
        "label": "제작자 최종 구성 (100레벨 정전기 타격)",
        "note": "제작자 PoB가 100레벨 최종 구성이다. 이후 투자는 헤드헌터 같은 장비 교체뿐이다.",
    },
    "smite-armor-stacker-luminary": {
        "same": True,
        "label": "제작자 최종 구성 (67레벨 이후 강타 방어구 중첩)",
        "note": "제작자 PoB의 마지막 세트가 lv 67+ 하나뿐이다. 별도 고점 세트는 없다.",
    },
    "arc-crab-totems-reliquarian": {
        "same": True,
        "label": "제작자 최종 구성 (67레벨 연쇄 번개 토템)",
        "note": "3.30 신규 전직이라 제작자 PoB가 67레벨 하나뿐이다. 별도 고점 세트는 없다.",
    },
    "explosive-arrow-ballista-hierophant": {
        "set": ("1", "6", "ENDGAME FULL BUILD", 78),
        "label": "엔드게임 완성 세트 (MAXED)",
        "note": "POEGuy가 넣어 둔 MAXED 장비 세트와 ENDGAME FULL BUILD 트·스킬.",
    },
    "boneshatter-juggernaut": {
        "set": ("1", "1", "Endgame - Delirious Bloodline", 99),
        "label": "엔드게임 세트 (광기의 혈통)",
        "note": "Zizaran이 넣어 둔 마지막 엔드게임 세트(광기의 혈통).",
    },
    "luminary-merc-aurabit": {
        "same": True,
        "label": "제작자 최종 구성 (100레벨 엔드게임 4단계 오라봇)",
        "note": "제작자 PoB가 Aurabot Endgame Part 4 세트를 이미 활성 상태로 저장했다 — 마지막 단계 세트다.",
    },
    "static-strike-assassin-sogl": {
        "source": "coc-forbidden-rite-assassin",
        "label": "CoC 금단의 의식 어쌔신 (같은 전직 · 주력기 교체)",
        "note": "같은 어쌔신의 93레벨 CoC 금단의 의식 구성을 고점으로 삼는다(전진 변경 없이 주력기만 교체).",
    },
    "coc-forbidden-rite-assassin": {
        "same": True,
        "label": "제작자 최종 구성 (93레벨 CoC 금단의 의식)",
        "note": "제작자 PoB가 93레벨 최종 구성이다. 이후 투자는 치명타·생존 장비 교체뿐이다.",
    },
    "impending-doom-elementalist": {
        "same": True,
        "label": "제작자 최종 구성 (97레벨 멸망 폭발)",
        "note": "제작자 PoB가 97레벨 최종 구성이다. 이후 투자는 유니크 교체뿐이다.",
    },
    "dual-strike-gladiator": {
        "same": True,
        "label": "제작자 최종 구성 (98레벨 덧없는 칼날 쌍수)",
        "note": "제작자 PoB가 98레벨 최종 구성이다. 이후 투자는 반지·주얼 교체뿐이다.",
    },
    # ---------------------------------------------------------------- PoE2
    "poe2-spark-stormweaver": {
        "same": True,
        "label": "제작자 최종 구성 (98레벨 전기불꽃 스톰위버)",
        "note": "제작자 PoB가 98레벨 최종 구성이다. 이후 투자는 참·장비 교체뿐이다.",
    },
    "poe2-permafrost-witchhunter": {
        "same": True,
        "label": "제작자 최종 구성 (90레벨 붉은 지도 현재 장비)",
        "note": "제작자(Chem) PoB가 Red Maps/Current Gear 세트를 이미 활성 상태로 저장했다 — 그 뒤 세트는 없다.",
    },
    "poe2-explosive-grenade-witchhunter": {
        "same": True,
        "label": "제작자 최종 구성 (94레벨 폭발 유탄)",
        "note": "제작자 PoB가 94레벨 최종 구성이다. 폭발성 사격 전환은 로드맵 2단계에서 다룬다.",
    },
    "poe2-martial-artist-monk": {
        "set": ("1", "1", "Endgame Crit Swap", 62),
        "label": "엔드게임 치명타 교체 세트",
        "note": "Ghost Activity가 넣어 둔 Endgame Crit Swap 세트(62레벨 레벨링 PoB에 포함).",
    },
    "poe2-falling-thunder-monk": {
        "same": True,
        "label": "제작자 최종 구성 (95레벨 떨어지는 천둥)",
        "note": "제작자 PoB가 95레벨 최종 구성이다. 이후 투자는 무기·참 교체뿐이다.",
    },
    "poe2-ice-strike-amazon": {
        "same": True,
        "label": "제작자 최종 구성 (95레벨 계보 얼음 타격)",
        "note": "Taaki PoB가 Endgame Ice Strike(계보) 스킬 세트를 이미 활성 상태로 저장했다 — 계보 없는 세트보다 상위 구성이다.",
    },
    "poe2-chaos-flicker-chayula": {
        "same": True,
        "label": "제작자 최종 구성 (96레벨 점멸 타격)",
        "note": "제작자 PoB가 96레벨 최종 구성이다. 이후 투자는 생존 장비 교체뿐이다.",
    },
    "poe2-pathfinder-spark": {
        "same": True,
        "label": "제작자 최종 구성 (96레벨 전기불꽃 패스파인더)",
        "note": "제작자 PoB가 96레벨 최종 구성이다. 상한이 높지 않아 별도 고점 세트가 없다.",
    },
    "poe2-twister-gemling": {
        "source": "poe2-gemling-twister",
        "label": "돌개바람 젬링 리저네어 완성형 (같은 전직)",
        "note": "큐레이션이 정한 전환 목표. 하늘의 편린·모리오르 인빅투스·헤드헌터를 갖춘 완성형.",
    },
    "poe2-gemling-twister": {
        "same": True,
        "label": "제작자 최종 구성 (95레벨 완성형 돌개바람)",
        "note": "제작자 PoB가 95레벨 완성형 구성이다.",
    },
    "poe2-minion-infernalist": {
        "same": True,
        "label": "제작자 최종 구성 (90레벨 소환수)",
        "note": "Thyworm PoB가 Lvl 90 세트를 이미 활성 상태로 저장했다 — 마지막 세트다.",
    },
    "poe2-lightning-spear-tactician": {
        "same": True,
        "label": "제작자 최종 구성 (97레벨 번개 창)",
        "note": "제작자 PoB가 97레벨 최종 구성이다. 이후 투자는 무기·허리띠 교체뿐이다.",
    },
}


def _spec_index(tree: ET.Element, fragment: str) -> int:
    """제목 조각으로 Spec 순번(1부터)을 찾는다. 색상 코드(^n)는 무시한다."""
    want = re.sub(r"\^.", "", fragment).strip().lower()
    for index, spec in enumerate(tree.findall("Spec"), start=1):
        title = re.sub(r"\^.", "", spec.get("title") or "").strip().lower()
        if want and want in title:
            return index
    raise SystemExit(f"트리 스펙을 찾지 못했습니다: {fragment}")


def _main_group(xml: str, game: str) -> int:
    """그 구성에서 화면에 대표로 보일 메인 스킬 그룹(1부터)."""
    profile = pob.parse_pob_xml(xml, game=game)
    active = profile.main_skills[0].name if profile.main_skills else ""
    root = ET.fromstring(xml)
    skills = root.find("Skills")
    if skills is None:
        return 1
    for skill_set in skills.findall("SkillSet"):
        if skill_set.get("id") != skills.get("activeSkillSet"):
            continue
        for index, skill in enumerate(skill_set.findall("Skill"), start=1):
            names = [g.get("nameSpec") or g.get("name") for g in skill.findall("Gem")]
            if active and active in names:
                return index
    return 1


def build_code(entry: library.BuildEntry, spec: dict, lib: library.BuildLibrary) -> tuple[str, dict]:
    base_xml = pob.decode_pob_code(entry.payload())
    root = ET.fromstring(base_xml)
    items = root.find("Items")
    skills = root.find("Skills")
    tree = root.find("Tree")
    build = root.find("Build")
    if items is None or skills is None or tree is None or build is None:
        raise SystemExit(f"{entry.id}: PoB 구조를 읽지 못했습니다")

    item_id, skill_id, spec_title, level = spec["set"]
    was = (
        items.get("activeItemSet"),
        skills.get("activeSkillSet"),
        tree.get("activeSpec"),
    )
    items.set("activeItemSet", item_id)
    skills.set("activeSkillSet", skill_id)
    index = _spec_index(tree, spec_title)
    tree.set("activeSpec", str(index))
    if level:
        build.set("level", str(level))
    xml = ET.tostring(root, encoding="unicode")
    group = _main_group(xml, entry.game)
    build.set("mainSocketGroup", str(group))
    xml = ET.tostring(root, encoding="unicode")
    stats_valid = (
        was[0] == item_id and was[1] == skill_id and was[2] == str(index)
    )
    return pob.encode_pob_code(xml), {"stats_valid": stats_valid, "spec_index": index, "group": group}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="파일을 쓰지 않고 검사만")
    args = parser.parse_args(argv)

    lib = library.BuildLibrary.load(DATA / "starters.json", seed=False)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    index: dict[str, dict] = {}
    codes: dict[str, str] = {}

    missing = [b.id for b in lib.builds if b.id not in CEILINGS]
    if missing:
        print("고점 정의 누락:", missing)

    # 1차: 같은 PoB 안에서 만드는 고점(내부 세트·최종 구성)
    built: dict[str, tuple[str, str, dict]] = {}
    for entry in lib.builds:
        spec = CEILINGS.get(entry.id)
        if not spec or spec.get("source"):
            continue
        if spec.get("same"):
            code = pob.code_for(entry.payload())
            built[entry.id] = (code, "same", {"stats_valid": True})
        else:
            code, meta = build_code(entry, spec, lib)
            built[entry.id] = (code, "internal", meta)

    # 2차: 다른 빌드의 고점을 목표로 삼는 경우(전환형)
    for entry in lib.builds:
        spec = CEILINGS.get(entry.id)
        if not spec or not spec.get("source"):
            continue
        source_id = spec["source"]
        if source_id not in built:
            raise SystemExit(f"{entry.id}: 원본 {source_id} 고점이 먼저 필요합니다")
        source_code, _, source_meta = built[source_id]
        built[entry.id] = (source_code, "cross", {"stats_valid": bool(source_meta.get("stats_valid"))})

    for entry in lib.builds:
        spec = CEILINGS.get(entry.id)
        if not spec:
            continue
        code, kind, meta = built[entry.id]
        source_id = spec.get("source") or entry.id

        # 다시 파싱해 장비·젬·스탯이 읽히는지 확인한다.
        profile = pob.parse_pob_xml(pob.decode_pob_code(code), name=entry.name, game=entry.game)
        root = ET.fromstring(pob.decode_pob_code(code))
        item_sets = root.find("Items").findall("ItemSet")
        active_items = next(
            (s for s in item_sets if s.get("id") == root.find("Items").get("activeItemSet")), None
        )
        skill_sets = root.find("Skills").findall("SkillSet")
        active_skills = next(
            (s for s in skill_sets if s.get("id") == root.find("Skills").get("activeSkillSet")), None
        )
        if not profile.class_name or not profile.level:
            raise SystemExit(f"{entry.id}: 고점 PoB 파싱 실패")
        if active_items is None or active_skills is None:
            raise SystemExit(f"{entry.id}: 활성 세트를 찾지 못했습니다")

        rel = f"ceiling/{entry.id}.txt"
        codes[rel] = code
        index[entry.id] = {
            "kind": kind,
            "label": spec["label"],
            "note": spec["note"],
            "source": source_id,
            "set_title": (active_items.get("title") or "").strip(),
            "code_file": rel,
            "level": profile.level,
            "ascendancy": profile.ascendancy,
            "stats_valid": bool(meta.get("stats_valid")),
            "stats": {
                "dps": round(profile.dps, 2),
                "ehp": round(profile.ehp, 2),
                "life": round(profile.stats.get("Life", 0.0), 2),
                "es": round(profile.stats.get("EnergyShield", 0.0), 2),
                "armour": round(profile.stats.get("Armour", 0.0), 2),
            },
            "main_skills": profile.main_skill_names[:3],
            "keystones": profile.keystones,
            "code_length": len(code),
        }
        print(
            f"{entry.id:42s} {kind:8s} L{profile.level:<3} "
            f"dps={profile.dps:>14,.0f} 스탯유효={index[entry.id]['stats_valid']} {spec['label']}"
        )

    if not args.check:
        for rel, code in codes.items():
            (DATA / rel).write_text(code, encoding="utf-8")
        payload = {
            "schema": 1,
            "generated": "v1.6.1",
            "count": len(index),
            "builds": index,
        }
        INDEX.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n저장: {INDEX} · 코드 {len(codes)}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
