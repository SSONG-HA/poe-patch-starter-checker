"""젬 요구 레벨·입수처(퀘스트 보상) 데이터 생성 (개발용, 배포물 아님) — v3.1.2.

액트 빌드업 가이드가 "이 젬을 액트 1에서 구할 수 있나?"에 답하려면
  · 젬 요구 레벨 (Requires Level)
  · 어느 액트·퀘스트에서 보상으로 주는지
가 실제 자료로 있어야 한다. PoB `Gems.lua` 에는 요구 레벨이 없어서 poedb 에서 뽑는다.

사용:
    python tools/gen_gem_requirements.py            # 캐시에 없으면 받아 온다
    python tools/gen_gem_requirements.py --refresh  # 전부 다시 받는다

결과: poe_checker/data/gem_requirements.json
    {"source": ..., "gems": {"Forbidden Rite": {"level": 16, "color": "int",
                                                "quest": [{"act": 2, "quest": "Intruders in Black", "npc": "Yeena"}]}}}
"""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "poe_checker" / "data" / "gem_requirements.json"
CACHE = ROOT / "work" / "gem_pages"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126 Safari/537.36")

INDEX_PAGES = ("Skill_Gems", "Support_Gems", "Transfigured_Gems")

# <tr data-filters="..."> … <a class="gem_blue" href="/us/Forbidden_Rite">Forbidden Rite</a> (16)
_ROW_RE = re.compile(
    r'<tr data-filters="[^"]*"><td>.*?href="/us/(?P<slug>[A-Za-z0-9_]+)">'      # 첫 링크 = 젬 페이지
    r'(?P<name>[^<]+)</a>(?:\s*\((?P<level>\d+)\))?',
    re.S)
_COLOR_RE = re.compile(r'class="gem_(red|green|blue)"[^>]*href="/us/%s"')
_COLOR = {"red": "str", "green": "dex", "blue": "int"}

_QUEST_CARD_RE = re.compile(r'<h5 class="card-header">Quest\s*/\d+\s*</h5>(.*?)</table>', re.S)
# 한 줄 = Act | Quest | NPC | Character. NPC 칸은 두 가지다:
#   · title="Quest Reward"          → 퀘스트 보상 (NPC 링크 없음)
#   · title="Quest Vendor" + NPC 링크 → 그 액트 상인에게서 구매
_QUEST_ROW_RE = re.compile(
    r"<tr><td>(?P<act>\d+)</td><td>.*?>(?P<quest>[^<]+)</a></td>"
    r"<td><i[^>]*title=\"(?P<kind>Quest Reward|Quest Vendor)\"[^>]*></i>"
    r"(?:<a class=\"NPCs\" href=\"/us/(?P<npc>[A-Za-z0-9_]+)\">|)",
    re.S)
_REQ_RE = re.compile(r"Requires Level <span class=\"colourDefault\">\((?P<level>\d+)")


def fetch(url: str, timeout: float = 40.0) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


def cached(slug: str, refresh: bool = False) -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{slug}.html"
    if path.exists() and not refresh:
        return path.read_text(encoding="utf-8", errors="replace")
    body = fetch(f"https://poedb.tw/us/{slug}")
    path.write_text(body, encoding="utf-8")
    return body


def gem_index(refresh: bool = False) -> dict[str, dict]:
    """이름 → {slug, level, color} — 목록 페이지 3장이면 전 젬을 덮는다."""
    gems: dict[str, dict] = {}
    for page in INDEX_PAGES:
        body = cached(page, refresh=refresh)
        for match in _ROW_RE.finditer(body):
            name = match.group("name").strip()
            if not name or name in gems:
                continue
            slug = match.group("slug")
            level = match.group("level")
            color = ""
            color_match = re.search(r'class="gem_(red|green|blue)"[^>]*href="/us/%s"' % re.escape(slug), body)
            if color_match:
                color = _COLOR[color_match.group(1)]
            gems[name] = {"slug": slug, "level": int(level) if level else None, "color": color}
    return gems


def quest_rows(body: str) -> list[dict]:
    card = _QUEST_CARD_RE.search(body)
    if not card:
        return []
    rows: list[dict] = []
    for match in _QUEST_ROW_RE.finditer(card.group(1)):
        rows.append({
            "act": int(match.group("act")),
            "quest": match.group("quest").strip(),
            "npc": (match.group("npc") or "").replace("_", " ").strip(),
            "kind": "vendor" if "Vendor" in match.group("kind") else "reward",
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()

    gems = gem_index(refresh=args.refresh)
    print(f"목록에서 젬 {len(gems)}종")

    def work(item: tuple[str, dict]) -> tuple[str, dict]:
        name, row = item
        try:
            body = cached(row["slug"], refresh=args.refresh)
        except Exception as exc:  # noqa: BLE001 — 한 페이지 실패가 전체를 막지 않는다
            return name, {**row, "error": str(exc), "quest": []}
        level = row["level"]
        if level is None:
            match = _REQ_RE.search(body)
            level = int(match.group("level")) if match else None
        return name, {
            "slug": row["slug"],
            "level": level,
            "color": row["color"],
            "quest": quest_rows(body),
        }

    started = time.time()
    out: dict[str, dict] = {}
    with ThreadPoolExecutor(6) as pool:
        for index, (name, row) in enumerate(pool.map(work, gems.items()), start=1):
            out[name] = row
            if index % 100 == 0:
                print(f"  {index}/{len(gems)} … {time.time() - started:.0f}s")

    payload = {
        "source": "poedb.tw/us (Skill_Gems · Support_Gems · Transfigured_Gems · 젬 페이지 Quest 카드), 3.30",
        "note": ("level = Requires Level(젬 요구 캐릭터 레벨). quest = 입수처 — "
                 "kind=reward 는 퀘스트 보상, kind=vendor 는 그 액트 상인 구매(액트·퀘스트·NPC)."),
        "gems": dict(sorted(out.items())),
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    missing = [k for k, v in out.items() if v.get("level") is None]
    print(f"저장 {OUT} ({OUT.stat().st_size / 1024:.0f} KB, 젬 {len(out)}종, 레벨 미확인 {len(missing)}종)")


if __name__ == "__main__":
    main()
