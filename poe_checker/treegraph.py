"""PoE1 패시브 트리 그래프 — 5단계 PoB 자동 생성의 뼈대 (v3.1.0).

PoB 파일에 트리 세트(`<Spec>`)가 하나만 있는 빌드는 「액트 1~3」「액트 4~10」 같은
구간별 PoB 를 열어도 **최종 트리**만 보여 준다. 그래서 이 모듈은

  · `data/tree_3_30.json` (PoB TreeData/3_30/tree.lua 에서 만든 노드 연결 그래프)을 읽고
  · 출발 노드(클래스 시작점)에서 **실제로 이어진 경로**를 따라가며
  · 포인트 예산(35 / 80 / 100 / 112 / 전체)마다 연결이 끊기지 않는 노드 집합을 만든다.

경로는 지어내지 않는다 — 트리에 실제로 있는 노드와 실제 연결만 쓴다.
노드 집합은 「최종 트리에 들어 있는 노드」를 우선 사용하므로, 제작자가 실제로 찍은
패시브 순서에 가깝게 성장한다.

그래프 자료가 없으면(파일 누락) `available() == False` 가 되고, 호출 쪽은
「자동 생성 불가 — 원본 트리만 제공」이라고 정직하게 표시한다.
"""
from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache

from . import datafiles

TREE_FILE = "tree_3_30.json"

# 위자드 5단계의 포인트 예산(액트 1~3 / 4~10 / 초반 맵 / 미드게임 / 하이엔드)
STAGE_BUDGETS = (35, 80, 100, 112, None)

# 시작 직업(영문) → 한국어. korean 사전에도 있지만 전직 패널에서 자주 쓰므로 고정한다.
CLASS_KO = {
    "Scion": "사이온", "Marauder": "야만전사", "Ranger": "레인저", "Witch": "마녀",
    "Duelist": "결투사", "Templar": "템플러", "Shadow": "그림자",
}

# 전직 → 시작 직업 (PoE1)
ASCENDANCY_CLASS = {
    "Chieftain": "Marauder", "Juggernaut": "Marauder", "Berserker": "Marauder",
    "Deadeye": "Ranger", "Pathfinder": "Ranger", "Raider": "Ranger", "Warden": "Ranger",
    "Necromancer": "Witch", "Occultist": "Witch", "Elementalist": "Witch",
    "Slayer": "Duelist", "Gladiator": "Duelist", "Champion": "Duelist",
    "Inquisitor": "Templar", "Hierophant": "Templar", "Guardian": "Templar",
    "Assassin": "Shadow", "Saboteur": "Shadow", "Trickster": "Shadow",
    "Ascendant": "Scion", "Reliquarian": "Scion", "Luminary": "Scion",
}

# PoE2 는 트리 구조가 다르고 전직 이름도 겹치지 않는다 — 자동 생성 대상이 아니다.
POE1_ONLY = "PoE1 패시브 트리(3.30)만 5단계 자동 생성 지원"


@dataclass
class TreeGraph:
    version: str
    classes: list[dict]
    nodes: dict[str, dict]
    source: str = ""

    @property
    def starts(self) -> dict[str, str]:
        return {row["name"]: row.get("start", "") for row in self.classes}

    def start_node(self, class_name: str) -> str:
        return self.starts.get(class_name or "", "")

    def neighbors(self, node_id: str) -> list[str]:
        return list((self.nodes.get(str(node_id)) or {}).get("o") or [])

    def name(self, node_id: str) -> str:
        return (self.nodes.get(str(node_id)) or {}).get("n") or ""

    def is_keystone(self, node_id: str) -> bool:
        return bool((self.nodes.get(str(node_id)) or {}).get("f", 0) & 1)

    def is_notable(self, node_id: str) -> bool:
        return bool((self.nodes.get(str(node_id)) or {}).get("f", 0) & 2)

    def is_socket(self, node_id: str) -> bool:
        """주얼 소켓은 트리 그래프에서 본체와 따로 놀아(PoB out 규칙) 연결 판정에서 뺀다."""
        return "jewel socket" in self.name(node_id).lower()

    def distances(self, start: str) -> dict[str, int]:
        """출발 노드에서 각 노드까지의 최단 거리(BFS)."""
        if start not in self.nodes:
            return {}
        dist = {start: 0}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for nxt in self.neighbors(current):
                if nxt in dist:
                    continue
                dist[nxt] = dist[current] + 1
                queue.append(nxt)
        return dist

    def path(self, start: str, target: str, allowed: set[str] | None = None) -> list[str]:
        """출발 → 목표 최단 경로. `allowed` 를 주면 그 노드 안에서만 지나간다."""
        if start not in self.nodes or target not in self.nodes:
            return []
        if allowed is not None:
            allowed = set(allowed) | {start, target}
        prev = {start: ""}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == target:
                break
            for nxt in self.neighbors(current):
                if nxt in prev:
                    continue
                if allowed is not None and nxt not in allowed:
                    continue
                prev[nxt] = current
                queue.append(nxt)
        if target not in prev:
            return []
        out: list[str] = []
        cursor = target
        while cursor:
            out.append(cursor)
            cursor = prev.get(cursor, "")
        return list(reversed(out))


@lru_cache(maxsize=1)
def graph() -> TreeGraph | None:
    path = datafiles.DATA_DIR / TREE_FILE
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    nodes = payload.get("nodes") or {}
    if not nodes:
        return None
    return TreeGraph(
        version=str(payload.get("version") or ""),
        classes=list(payload.get("classes") or []),
        nodes={str(k): v for k, v in nodes.items()},
        source=str(payload.get("source") or ""),
    )


def available() -> bool:
    return graph() is not None


def class_of(ascendancy: str, game: str = datafiles.GAME_POE1) -> str:
    """전직 이름 → 시작 직업. 모르면 빈 문자열(지어내지 않는다)."""
    name = (ascendancy or "").removesuffix("P2")
    if name in ASCENDANCY_CLASS:
        return ASCENDANCY_CLASS[name]
    key_game = datafiles.normalize_game(game)
    for cls, rows in (datafiles.ascendancies(key_game) or {}).items():
        if name in (rows or []):
            return cls
    if key_game == datafiles.GAME_POE2:
        return ""
    for cls, rows in datafiles.ascendancies(datafiles.GAME_POE1).items():
        if name in (rows or []):
            return cls
    return ""


def class_label(class_name: str, game: str = datafiles.GAME_POE1) -> str:
    if not class_name:
        return ""
    if class_name in CLASS_KO:
        return CLASS_KO[class_name]
    from . import korean

    return korean.translate_name(game, class_name) or class_name


def ascendancy_class_label(ascendancy: str, game: str = datafiles.GAME_POE1) -> str:
    cls = class_of(ascendancy, game)
    if not cls:
        return ""
    from . import korean  # 순환 없음(korean 은 datafiles 만 본다)

    asc_ko = korean.translate_name(game, ascendancy) or ascendancy
    return f"{class_label(cls, game)} → {asc_ko}"



def class_id(class_name: str) -> int | None:
    """PoB `<Spec classId>` — 트리 자료의 직업 순서(0부터). 모르면 None."""
    tree = graph()
    if not tree or not class_name:
        return None
    for index, row in enumerate(tree.classes):
        if row.get("name") == class_name:
            return index
    return None


def ascend_class_id(ascendancy: str) -> int | None:
    """PoB `<Spec ascendClassId>` — 그 직업 안에서의 전직 순서 + 1(1부터). 모르면 None."""
    tree = graph()
    name = (ascendancy or "").removesuffix("P2")
    if not tree or not name:
        return None
    for row in tree.classes:
        rows = list(row.get("ascendancies") or [])
        if name in rows:
            return rows.index(name) + 1
    return None


# ---------------------------------------------------------------------------
# 연결성 · 단계별 노드 집합
# ---------------------------------------------------------------------------

def is_connected(nodes: list[str] | set[str], start: str, tree: TreeGraph | None = None) -> bool:
    """노드 집합이 출발 노드에서 모두 이어져 있는지(그래프 안에서)."""
    tree = tree or graph()
    if tree is None or not start:
        return False
    wanted = {str(n) for n in nodes if not tree.is_socket(str(n))}
    if start not in wanted:
        return False
    seen = {start}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for nxt in tree.neighbors(current):
            if nxt in wanted and nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen == wanted


def progressive_nodes(final_nodes: list[str], start: str,
                      budget: int | None, tree: TreeGraph | None = None) -> list[str]:
    """최종 트리 → 예산에 맞는 **연결된** 노드 집합.

    · 예산이 없으면(None) 최종 트리를 그대로 돌려준다.
    · 최종 트리에 있는 노드로 먼저 경로를 찾고, 그래프에서 끊긴 노드는
      전체 트리 기준 최단 경로로 보완한다(그래도 없으면 건너뛴다).
    """
    tree = tree or graph()
    if tree is None:
        return []
    final = [str(n) for n in final_nodes
             if str(n) in tree.nodes and not tree.is_socket(str(n))]
    if not start or start not in tree.nodes:
        return []
    if budget is None:
        return final if start in final else [start, *final]

    wanted = set(final) | {start}
    dist = tree.distances(start)
    targets = [n for n in dict.fromkeys(final) if n != start]
    # 가까운 노드부터 채운다 — 같은 거리면 키스톤·주요 노드를 먼저.
    targets.sort(key=lambda n: (dist.get(n, 999), 0 if tree.is_keystone(n) else 1,
                                0 if tree.is_notable(n) else 1))

    allocated: list[str] = [start]
    seen = {start}
    points = 0
    for target in targets:
        if points >= budget:
            break
        path = tree.path(start, target, allowed=wanted) or tree.path(start, target)
        if not path:
            continue
        for node in path[1:]:
            if node in seen:
                continue
            seen.add(node)
            allocated.append(node)
            points += 1
            if points >= budget:
                break
    return _prune_sockets(allocated, start, tree)


def _prune_sockets(nodes: list[str], start: str, tree: TreeGraph) -> list[str]:
    """주얼 소켓을 거쳐야 닿는 노드는 떼어 낸다 — PoB 에서 끊긴 트리로 보이던 원인."""
    wanted = {str(n) for n in nodes if not tree.is_socket(str(n))}
    if start not in wanted:
        return list(nodes)
    reached = {start}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for nxt in tree.neighbors(current):
            if nxt in wanted and nxt not in reached:
                reached.add(nxt)
                queue.append(nxt)
    if reached == wanted:
        return list(nodes)
    return [n for n in nodes if n in reached or tree.is_socket(str(n))]


def budgets() -> tuple[int | None, ...]:
    return STAGE_BUDGETS
