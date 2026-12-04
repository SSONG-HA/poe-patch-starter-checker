"""PoB 트리/젬 Lua → 앱이 쓰는 JSON (v3.1.0).

두 가지를 만든다.

1. `poe_checker/data/tree_3_30.json`
   PoE1 3.30 패시브 트리의 **노드 연결 그래프**. 5단계 PoB 를 자동 생성할 때
   「출발 노드에서 주요 노드까지 실제로 이어진 경로」를 따라가야 하므로 필요하다.
   PoB(Path of Building)가 배포하는 `src/TreeData/3_30/tree.lua` 를 그대로 읽는다.

2. `poe_checker/data/gem_colors.json`
   젬 이름 → 소켓 색(힘=빨강 / 민첩=초록 / 지능=파랑). PoB `src/Data/Gems.lua` 의
   태그(reqStr/reqDex/reqInt·strength/dexterity/intelligence)에서 만든다.
   변성 젬(`X of Y`)까지 같은 표에 들어가므로 화면에서 색을 바로 붙일 수 있다.

사용법(개발자용):

    python tools/gen_tree_data.py --tree work/poe1_tree_3_30.lua \
        --gems work/pob_gems.lua

원본 Lua 파일은 저장소에 넣지 않는다(수 MB). 필요하면 위 주소에서 다시 받는다.

    https://raw.githubusercontent.com/PathOfBuildingCommunity/PathOfBuilding/dev/src/TreeData/3_30/tree.lua
    https://raw.githubusercontent.com/PathOfBuildingCommunity/PathOfBuilding/dev/src/Data/Gems.lua
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "poe_checker" / "data"

ATTR_KEYS = (("strength", "str"), ("dexterity", "dex"), ("intelligence", "int"))


# ---------------------------------------------------------------------------
# 아주 작은 Lua 테이블 파서 (PoB 가 자동 생성한 파일 전용)
# ---------------------------------------------------------------------------

class _Lua:
    def __init__(self, text: str) -> None:
        self.text = text
        self.i = 0
        self.n = len(text)

    def error(self, message: str) -> ValueError:
        return ValueError(f"{message} (위치 {self.i})")

    def ws(self) -> None:
        text, n = self.text, self.n
        while self.i < n:
            ch = text[self.i]
            if ch in " \t\r\n,":
                self.i += 1
            elif text.startswith("--", self.i):
                while self.i < n and text[self.i] != "\n":
                    self.i += 1
            else:
                break

    def parse(self):
        self.ws()
        if self.text.startswith("return", self.i):
            self.i += len("return")
        self.ws()
        value = self.value()
        return value

    def value(self):
        self.ws()
        if self.i >= self.n:
            raise self.error("값이 끝났습니다")
        ch = self.text[self.i]
        if ch == "{":
            return self.table()
        if ch == '"' or ch == "'":
            return self.string()
        if ch == "[":
            # [123] = 값  /  ["키"] = 값
            self.i += 1
            key = self.value()
            self.ws()
            if self.i < self.n and self.text[self.i] == "]":
                self.i += 1
            self.ws()
            if self.i < self.n and self.text[self.i] == "=":
                self.i += 1
            return self.value() if key is None else key
        if ch == "-" or ch.isdigit():
            return self.number()
        word = self.word()
        if word in ("true", "false"):
            return word == "true"
        if word in ("nil", "null"):
            return None
        return word

    def word(self) -> str:
        start = self.i
        while self.i < self.n and (self.text[self.i].isalnum() or self.text[self.i] in "_."):
            self.i += 1
        return self.text[start:self.i]

    def number(self):
        start = self.i
        if self.text[self.i] == "-":
            self.i += 1
        while self.i < self.n and (self.text[self.i].isdigit() or self.text[self.i] in ".eE+-"):
            self.i += 1
        raw = self.text[start:self.i]
        try:
            return float(raw) if any(c in raw for c in ".eE") else int(raw)
        except ValueError:
            return raw

    def string(self) -> str:
        quote = self.text[self.i]
        self.i += 1
        out: list[str] = []
        while self.i < self.n:
            ch = self.text[self.i]
            if ch == "\\":
                nxt = self.text[self.i + 1] if self.i + 1 < self.n else ""
                if nxt == "\n":            # Lua 줄 이음 — 문자열 안에서는 실제 줄바꿈
                    out.append("\n")
                    self.i += 2
                    continue
                mapping = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "'": "'", "\\": "\\"}
                out.append(mapping.get(nxt, nxt))
                self.i += 2
                continue
            if ch == quote:
                self.i += 1
                return "".join(out)
            out.append(ch)
            self.i += 1
        raise self.error("문자열이 닫히지 않았습니다")

    def table(self) -> dict | list:
        self.i += 1  # {
        items: dict = {}
        array: list = []
        while True:
            self.ws()
            if self.i >= self.n:
                raise self.error("테이블이 닫히지 않았습니다")
            if self.text[self.i] == "}":
                self.i += 1
                break
            if self.text[self.i] == "[":
                self.i += 1
                key = self.value()
                self.ws()
                if self.i < self.n and self.text[self.i] == "]":
                    self.i += 1
                self.ws()
                if self.i < self.n and self.text[self.i] == "=":
                    self.i += 1
                value = self.value()
                items[str(key)] = value
                continue
            # 이름 = 값  아니면  위치 값
            start = self.i
            if self.text[self.i] == '"' or self.text[self.i] == "'":
                value = self.string()
                self.ws()
                if self.i < self.n and self.text[self.i] == "=":
                    self.i += 1
                    items[value] = self.value()
                else:
                    array.append(value)
                continue
            word = self.word()
            self.ws()
            if word and self.i < self.n and self.text[self.i] == "=":
                self.i += 1
                items[word] = self.value()
                continue
            # 숫자/키워드 위치 값
            self.i = start
            array.append(self.value())
        if items and array:
            for index, value in enumerate(array, start=1):
                items[str(index)] = value
            return items
        if items:
            return items
        return array


def parse_lua(text: str):
    return _Lua(text).parse()


# ---------------------------------------------------------------------------
# 1. 트리
# ---------------------------------------------------------------------------

def build_tree(tree_lua: Path, version: str = "3_30") -> dict:
    raw = parse_lua(tree_lua.read_text(encoding="utf-8"))
    nodes_raw = raw["nodes"]
    classes_raw = raw["classes"]

    nodes: dict[str, dict] = {}
    start_by_index: dict[int, str] = {}
    for node_id, node in nodes_raw.items():
        if not isinstance(node, dict):
            continue
        if node.get("ascendancyName"):
            continue  # 전직 트리는 본 트리와 연결되지 않는다
        out = node.get("out") or []
        if isinstance(out, dict):
            out = list(out.values())
        links = [str(x) for x in out if str(x).strip()]
        flags = 0
        if node.get("isKeystone"):
            flags |= 1
        if node.get("isNotable"):
            flags |= 2
        if node.get("isMastery"):
            flags |= 4
        entry: dict = {"n": node.get("name") or "", "o": links}
        if flags:
            entry["f"] = flags
        index = node.get("classStartIndex")
        if isinstance(index, int):
            entry["c"] = index
            start_by_index[index] = str(node_id)
        nodes[str(node_id)] = entry

    # 들어오는 연결도 함께 넣어 그래프를 무방향으로 만든다(PoB 는 out 만 정확히 채운다).
    for node_id, entry in nodes.items():
        for other in entry["o"]:
            target = nodes.get(other)
            if target is None:
                continue
            if node_id not in target["o"]:
                target["o"].append(node_id)

    classes: list[dict] = []
    for index, row in enumerate(classes_raw):
        if not isinstance(row, dict):
            continue
        classes.append({
            "name": row.get("name") or "",
            "start": start_by_index.get(index, ""),
            "ascendancies": [a.get("name") for a in (row.get("ascendancies") or []) if isinstance(a, dict)],
        })
    return {
        "version": version,
        "source": "PathOfBuilding TreeData/3_30/tree.lua",
        "classes": classes,
        "nodes": nodes,
    }


# ---------------------------------------------------------------------------
# 2. 젬 색
# ---------------------------------------------------------------------------

def build_gem_colors(gems_lua: Path) -> dict:
    raw = parse_lua(gems_lua.read_text(encoding="utf-8"))
    table: dict[str, list[str]] = {}
    for gem in raw.values():
        if not isinstance(gem, dict):
            continue
        name = gem.get("name")
        if not name:
            continue
        colors: list[str] = []
        tags = gem.get("tags") or {}
        if isinstance(tags, dict):
            for tag, short in ATTR_KEYS:
                if tags.get(tag):
                    colors.append(short)
        if not colors:
            for field, short in (("reqStr", "str"), ("reqDex", "dex"), ("reqInt", "int")):
                if (gem.get(field) or 0) > 0:
                    colors.append(short)
        base = str(name)
        if base not in table or (not table[base] and colors):
            table[base] = colors
    return {"source": "PathOfBuilding Data/Gems.lua", "gems": table}


def main() -> int:
    parser = argparse.ArgumentParser(description="PoB Lua → 트리/젬 JSON")
    parser.add_argument("--tree", default="work/poe1_tree_3_30.lua")
    parser.add_argument("--gems", default="work/pob_gems.lua")
    parser.add_argument("--version", default="3_30")
    args = parser.parse_args()

    tree_path = Path(args.tree)
    if tree_path.exists():
        payload = build_tree(tree_path, args.version)
        out = DATA / f"tree_{args.version}.json"
        out.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"tree  {out}  nodes={len(payload['nodes'])} classes={len(payload['classes'])} "
              f"{out.stat().st_size/1024:.0f}KB")
    else:
        print(f"건너뜀(트리 원본 없음): {tree_path}")

    gems_path = Path(args.gems)
    if gems_path.exists():
        colors = build_gem_colors(gems_path)
        out = DATA / "gem_colors.json"
        out.write_text(json.dumps(colors, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"gems  {out}  gems={len(colors['gems'])} {out.stat().st_size/1024:.0f}KB")
    else:
        print(f"건너뜀(젬 원본 없음): {gems_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
