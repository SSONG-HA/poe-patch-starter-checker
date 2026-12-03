"""검증 스타터(PoB)에서 스킬별 의존성 맵을 뽑아 `data/skill_deps.json` 으로 저장한다.

v3.0.0 의 「간접 버프/너프」 교차 판정은 추측이 아니라 **이 프로그램에 들어 있는
검증 스타터 37종의 실제 PoB 구성**을 근거로 한다. 링크(젬 그룹) 단위로 읽기 때문에
「정의의 화염의 보조 젬」과 「제물의 작열 광선의 보조 젬」이 섞이지 않는다.
스타터를 갱신하면 이 스크립트를 다시 돌려 의존성 맵도 함께 최신으로 만든다.

사용:
    python tools/gen_skill_deps.py [--out poe_checker/data/skill_deps.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from poe_checker import datafiles, library, naming, pob  # noqa: E402

# 소환수 유지·오라·이동기처럼 '주력 딜'이 아닌 젬은 의존성 맵의 주인공으로 삼지 않는다.
_UTILITY_TAGS = set(pob._UTILITY_TAGS) | {"buff"}

# 태그만으로 걸러지지 않는 보조 기술(방어 버프·시체 생성·저주 표식 등).
_UTILITY_NAMES = {
    "tempest shield", "blood rage", "berserk", "petrified blood", "arctic armour",
    "frost shield", "sigil of power", "arcane cloak", "plague bearer", "convocation",
    "assassins mark", "desecrate", "bone offering", "flesh offering", "spirit offering",
    "enemyexplode", "doom blast", "primal aegis", "wave of conviction", "flame wall",
    "punishment", "enduring cry", "intimidating cry", "rallying cry", "seismic cry",
    "ancestral cry", "battlemages cry", "generals cry", "berserk", "vaal impurity of fire",
}


def _is_damage_gem(name: str, game: str) -> bool:
    if not name or naming.norm(name) in _UTILITY_NAMES:
        return False
    if naming.norm(name) not in datafiles.active_gem_keys(game):
        return False
    tags = set(pob._gem_tags(name, game))
    if tags & _UTILITY_TAGS:
        return False
    return "grants_active_skill" in tags or not tags


def _payload_xml(entry: library.BuildEntry) -> str:
    payload = entry.payload()
    if pob.looks_like_xml(payload):
        return payload
    return pob.decode_pob_code(payload)


def _xml_parts(xml: str, game: str, profile: pob.BuildProfile):
    root = ET.fromstring(xml)
    skill_set = root.find("Skills/SkillSet")
    support_keys = datafiles.all_support_gem_keys()
    groups: list[dict] = []
    if skill_set is not None:
        for skill in skill_set.findall("Skill"):
            if (skill.get("enabled") or "true").lower() == "false":
                continue
            actives, supports = [], []
            for gem in skill.findall("Gem"):
                name = (gem.get("nameSpec") or "").strip()
                if not name or (gem.get("enabled") or "true").lower() == "false":
                    continue
                if (gem.get("support") or "").lower() == "true" or naming.norm(name) in support_keys:
                    supports.append(name)
                else:
                    actives.append(name)
            if actives:
                groups.append({"actives": list(dict.fromkeys(actives)), "supports": supports,
                               "slot": skill.get("slot", ""),
                               "full_dps": (skill.get("includeInFullDPS") or "").lower() == "true"})
    return groups


def collect() -> dict:
    lib = library.BuildLibrary.load()
    rows: dict[str, dict] = {}

    def bucket(game: str, name: str) -> dict:
        key = f"{game}:{name}"
        if key not in rows:
            rows[key] = {
                "game": game,
                "skill": name,
                "builds": [],
                "supports": defaultdict(int),
                "uniques": defaultdict(int),
                "ascendancies": defaultdict(int),
                "keystones": defaultdict(int),
                "secondary": defaultdict(int),
            }
        return rows[key]

    errors = []
    for entry in lib.builds:
        game = entry.game or "poe1"
        try:
            xml = _payload_xml(entry)
            profile = pob.parse_pob_xml(xml, name=entry.name, game=game)
            groups = _xml_parts(xml, game, profile)
        except Exception as exc:  # noqa: BLE001 - 한 빌드가 깨져도 나머지를 살린다
            errors.append(f"{entry.id}: {exc}")
            continue

        # 주력 딜 젬: ① PoB 가 1순위로 뽑은 젬 ② 전체 DPS 에 포함된 링크의 젬
        # ③ '액티브 1개 + 보조 젬' 로 이루어진 단일 딜 링크의 젬
        mains: list[str] = []

        def add(name: str) -> None:
            if name and name not in mains and _is_damage_gem(name, game):
                mains.append(name)

        if profile.main_skills:
            add(profile.main_skills[0].name)
        for group in groups:
            single_damage_link = len(group["actives"]) == 1 and group["supports"]
            if group["full_dps"] or single_damage_link:
                for name in group["actives"]:
                    add(name)
        if not mains and profile.main_skills:
            mains = [profile.main_skills[0].name]
        if not mains:
            continue

        link_supports: dict[str, list[str]] = defaultdict(list)
        for group in groups:
            for name in group["actives"]:
                link_supports[name].extend(group["supports"])

        for idx, skill in enumerate(mains):
            row = bucket(game, skill)
            row["builds"].append({"id": entry.id, "name": entry.name, "main": idx == 0,
                                  "level": profile.level or 0})
            for gem in dict.fromkeys(link_supports.get(skill, [])):
                row["supports"][gem] += 1
            for unique in profile.uniques:
                row["uniques"][unique] += 1
            if profile.ascendancy:
                row["ascendancies"][profile.ascendancy] += 1
            for keystone in profile.keystones:
                row["keystones"][keystone] += 1

        for group in groups:
            for name in group["actives"]:
                if name in mains:
                    continue
                for skill in mains:
                    bucket(game, skill)["secondary"][name] += 1

    out = {}
    for key, row in rows.items():
        out[key] = {
            "game": row["game"],
            "skill": row["skill"],
            "builds": row["builds"],
            "supports": dict(sorted(row["supports"].items(), key=lambda kv: -kv[1])),
            "uniques": dict(sorted(row["uniques"].items(), key=lambda kv: -kv[1])),
            "ascendancies": dict(sorted(row["ascendancies"].items(), key=lambda kv: -kv[1])),
            "keystones": dict(sorted(row["keystones"].items(), key=lambda kv: -kv[1])),
            "secondary": dict(sorted(row["secondary"].items(), key=lambda kv: -kv[1])),
        }
    return {
        "schema": 1,
        "generated": dt.datetime.now().isoformat(timespec="seconds"),
        "source": "내장 검증 스타터 PoB 37종(링크 단위 보조 젬)",
        "errors": errors,
        "skills": out,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "poe_checker" / "data" / "skill_deps.json"))
    args = parser.parse_args()
    data = collect()
    target = Path(args.out)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(data['skills'])}개 스킬 의존성 → {target}")
    for err in data["errors"]:
        print("  !", err)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
