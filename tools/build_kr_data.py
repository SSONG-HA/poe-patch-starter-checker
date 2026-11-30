"""kor-patch 한글 데이터 → poe_checker 경량 번들(JSON) 생성.

kor-patch(SSONG-HA/kor-patch) v2.0.3 의 표시 문자열 사전을 읽어
`poe_checker/data/kr_poe1.json`, `kr_poe2.json` 으로 합친다.

사전 원본은 릴리스 자산입니다.
    gh release download v2.0.3 -R SSONG-HA/kor-patch -p "KR-data.zip" -p "KR-data-poe2.zip"
    (KR-data.zip → PoE1 `Data/exact.lua` · `Data/templates.lua`,
     KR-data-poe2.zip → PoE2 같은 구조)

사용 예:
    python tools/build_kr_data.py --p1 tmp/KR --p2 tmp/KR2 --names poe_checker/data/names_kr.json
    python tools/build_kr_data.py                 # 환경 변수 KOR_PATCH_DIR 기준

`--p1`/`--p2` 는 `exact.lua`·`templates.lua` 가 든 폴더(또는 `Data` 폴더)이며,
지정하지 않으면 `KOR_PATCH_DIR`(기본 ../../work/kor-patch)의 `src/KR`, `src/KR2` 를 씁니다.
`bases`/`uniques` 이름 표는 릴리스 zip 에 없어서 kor-patch 저장소의 `data/*.json` 에서 읽습니다
(없으면 건너뜁니다 — 매직 아이템 이름에서 베이스를 찾는 데만 씁니다).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "poe_checker" / "data"

_ENTRY_RE = re.compile(r'^\["((?:[^"\\]|\\.)*)"\]="((?:[^"\\]|\\.)*)",?$')

_ESCAPES = {"\\": "\\", '"': '"', "n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b",
            "f": "\f", "v": "\v"}


def _unescape(text: str) -> str:
    if "\\" not in text:
        return text
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            out.append(_ESCAPES.get(text[i + 1], text[i + 1]))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def load_lua(path: Path) -> dict[str, str]:
    rows: dict[str, str] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            match = _ENTRY_RE.match(line.rstrip("\n"))
            if not match:
                continue
            rows[_unescape(match.group(1))] = _unescape(match.group(2))
    return rows


def find_data_dir(base: Path) -> Path:
    """`Data` 폴더가 있으면 그쪽, 아니면 base 자체."""
    if (base / "Data" / "exact.lua").exists():
        return base / "Data"
    return base


def load_names(path: Path | None, game: str) -> dict[str, str]:
    """앱에 이미 있던 poedb 색인(names_kr.json). 사전에 없는 고유 이름을 메운다."""
    if path is None or not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    table = data.get(game) or {}
    out: dict[str, str] = {}
    for section in ("gems", "uniques", "keystones", "ascendancies"):
        rows = table.get(section) or {}
        if isinstance(rows, dict):
            out.update({str(k): str(v) for k, v in rows.items() if k and v})
    return out


def load_json(path: Path | None) -> dict[str, str]:
    if path is None or not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return {str(k): str(v) for k, v in data.items() if k and v}


def build(data_dir: Path, names: dict[str, str], bases: dict[str, str],
          uniques: dict[str, str], game: str) -> dict:
    exact = load_lua(data_dir / "exact.lua")
    templates = load_lua(data_dir / "templates.lua")
    # poedb 색인 쪽에만 있는 이름(신규 시즌 고유 아이템 등)을 채운다. kor-patch 표기가 우선.
    for english, korean in names.items():
        exact.setdefault(english, korean)
    for table in (bases, uniques):
        for english, korean in table.items():
            exact.setdefault(english, korean)
    return {
        "schema": 1,
        "source": "kor-patch v2.0.3",
        "game": game,
        "exact": exact,
        "templates": templates,
        "bases": bases,
        "uniques": uniques,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--p1", help="PoE1 사전 폴더(exact.lua·templates.lua)")
    parser.add_argument("--p2", help="PoE2 사전 폴더")
    parser.add_argument("--kor-patch", default=os.environ.get("KOR_PATCH_DIR"),
                        help="kor-patch 저장소 경로(기본: ../../work/kor-patch)")
    parser.add_argument("--names", default=str(OUT_DIR / "names_kr.json"),
                        help="poedb 색인 JSON(기본: poe_checker/data/names_kr.json)")
    parser.add_argument("--bases-p1", default=None,
                        help="PoE1 베이스 이름 JSON(기본: <kor-patch>/data/bases.json)")
    parser.add_argument("--bases-p2", default=None,
                        help="PoE2 베이스 이름 JSON(기본: <kor-patch>/poe2/data/bases.json)")
    args = parser.parse_args(argv)

    kor = Path(args.kor_patch) if args.kor_patch else ROOT.parent.parent / "work" / "kor-patch"
    dirs = {
        "poe1": find_data_dir(Path(args.p1)) if args.p1 else kor / "src/KR/Data",
        "poe2": find_data_dir(Path(args.p2)) if args.p2 else kor / "src/KR2/Data",
    }
    base_paths = {
        "poe1": Path(args.bases_p1) if args.bases_p1 else kor / "data/bases.json",
        "poe2": Path(args.bases_p2) if args.bases_p2 else kor / "poe2/data/bases.json",
    }
    unique_paths = {
        "poe1": kor / "data/uniques.json",
        "poe2": kor / "poe2/data/uniques.json",
    }
    names_path = Path(args.names) if args.names else None
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for game, data_dir in dirs.items():
        if not (data_dir / "exact.lua").exists():
            print(f"[{game}] exact.lua 를 찾지 못했습니다: {data_dir}", file=sys.stderr)
            return 1
        payload = build(data_dir, load_names(names_path, game), load_json(base_paths[game]),
                        load_json(unique_paths[game]), game)
        target = OUT_DIR / f"kr_{game}.json"
        target.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
        print(
            f"{target.name}: exact {len(payload['exact'])}, templates "
            f"{len(payload['templates'])}, bases {len(payload['bases'])}, "
            f"uniques {len(payload['uniques'])}, {target.stat().st_size/1024:.0f} KB"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
