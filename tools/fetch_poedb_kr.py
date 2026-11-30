"""poedb(한국어) ↔ poedb(영문) 아이템 옵션 줄을 줄 단위로 맞춰 보충 사전을 만든다.

kor-patch 사전은 poedb 표를 한 칸씩 통째로 옮겨서, 한 줄짜리 모드가 두 줄로 나뉘어
있는 경우(`Seething` 접두어 = "66% reduced Amount Recovered" + "Instant Recovery")
영문 두 줄이 한 덩어리 키로만 들어 있다. PoB 는 그 두 줄을 따로 그리므로 번역이 빠진다.

poedb 의 `ModsView` JSON 은 같은 모드를 `<br>` 로 줄을 나눠 두고, 영문/한국어 페이지의
행 순서가 같다. 그래서 행을 짝지어 줄 단위로 쪼개면 1:1 대응을 얻을 수 있다.

사용:
    python tools/fetch_poedb_kr.py --game poe1 [--classes Life_Flasks,Utility_Flasks ...]

결과: poe_checker/data/kr_extra_poe1.json  (templates: 숫자를 #/%n 로 바꾼 키)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "poe_checker" / "data"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125 Safari/537.36"

POE1_CLASSES = [
    "Claws", "Daggers", "Wands", "One_Hand_Swords", "One_Hand_Axes", "One_Hand_Maces",
    "Sceptres", "Rune_Daggers", "Thrusting_One_Hand_Swords", "Bows", "Staves",
    "Two_Hand_Swords", "Two_Hand_Axes", "Two_Hand_Maces", "Warstaves",
    "Amulets", "Rings", "Belts", "Trinkets",
    "Gloves_str", "Gloves_dex", "Gloves_int", "Gloves_str_dex", "Gloves_str_int",
    "Gloves_dex_int", "Boots_str", "Boots_dex", "Boots_int", "Boots_str_dex",
    "Boots_str_int", "Boots_dex_int", "Body_Armours_str", "Body_Armours_dex",
    "Body_Armours_int", "Body_Armours_str_dex", "Body_Armours_str_int",
    "Body_Armours_dex_int", "Helmets_str", "Helmets_dex", "Helmets_int",
    "Helmets_str_dex", "Helmets_str_int", "Helmets_dex_int", "Quivers",
    "Shields_str", "Shields_dex", "Shields_int", "Shields_str_dex", "Shields_str_int",
    "Shields_dex_int", "Crimson_Jewel", "Viridian_Jewel", "Cobalt_Jewel",
    "Prismatic_Jewel", "Murderous_Eye_Jewel", "Searching_Eye_Jewel",
    "Hypnotic_Eye_Jewel", "Ghastly_Eye_Jewel", "Life_Flasks", "Mana_Flasks",
    "Utility_Flasks", "Tinctures", "Small_Cluster_Jewel", "Medium_Cluster_Jewel",
    "Large_Cluster_Jewel",
]

POE2_CLASSES = [
    "Claws", "Daggers", "Wands", "One_Hand_Swords", "One_Hand_Axes", "One_Hand_Maces",
    "Bows", "Staves", "Two_Hand_Swords", "Two_Hand_Axes", "Two_Hand_Maces",
    "Crossbows", "Quarterstaves", "Spears", "Flails",
    "Amulets", "Rings", "Belts", "Gloves", "Boots", "Body_Armours", "Helmets",
    "Quivers", "Shields", "Bucklers", "Foci",
    "Life_Flasks", "Mana_Flasks", "Charms", "Jewels",
]

_DIGITS = r"(?:\d{1,3}(?:,\d{3})+|\d+)"
NUM_TOKEN_RE = re.compile(r"[+-]?\(?%s(?:\.\d+)?(?:-%s(?:\.\d+)?)?\)?" % (_DIGITS, _DIGITS))


def shape(text: str) -> tuple[str, list[str]]:
    s = text.replace("\u2014", "-").replace("\u2013", "-")
    s = re.sub(r"(?<=\d)\s+to\s+(?=\d)", "-", s)
    s = re.sub(r"(?<=\d),(?=\d{2}(?!\d))", ".", s)
    out: list[str] = []
    nums: list[str] = []
    i, n = 0, len(s)
    while i < n:
        m = NUM_TOKEN_RE.match(s, i)
        if m and m.end() > i:
            out.append("#")
            nums.append(m.group(0))
            i = m.end()
            continue
        out.append(s[i])
        i += 1
    return "".join(out).replace(" ", "").replace("\u00a0", ""), nums


def fetch(url: str, retries: int = 2) -> str:
    last: Exception | None = None
    for _ in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read().decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(2.0)
    raise RuntimeError(f"{url}: {last}")


def mods_view(html: str) -> dict | None:
    match = re.search(r"new ModsView\(", html)
    if not match:
        return None
    start = html.find("{", match.end())
    depth = 0
    in_string = escaped = False
    for i in range(start, len(html)):
        char = html[i]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(html[start:i + 1])
                except json.JSONDecodeError:
                    return None
    return None


_TAG_RE = re.compile(r"<[^>]+>")
_NDASH_RE = re.compile(r'<span class="ndash">[\u2014\u2013-]</span>')


def segments(raw: str) -> list[tuple[str, str]]:
    """`<span class='mod-value'>…</span>` 를 값 조각으로 분리한다."""
    raw = _NDASH_RE.sub("\u2014", raw)
    parts = re.split(r"(<span class='mod-value'>.*?</span>)", raw, flags=re.S)
    out: list[tuple[str, str]] = []
    for part in parts:
        if not part:
            continue
        match = re.fullmatch(r"<span class='mod-value'>(.*?)</span>", part, flags=re.S)
        if match:
            out.append(("v", _TAG_RE.sub("", match.group(1))))
        else:
            out.append(("t", _TAG_RE.sub("", part)))
    return out


def split_lines(raw: str) -> list[str]:
    return [line for line in re.split(r"<br\s*/?>", raw or "") if line.strip()]


def plain(raw: str) -> str:
    return _TAG_RE.sub("", _NDASH_RE.sub("\u2014", raw or "")).strip()


def line_pair(en_raw: str, kr_raw: str) -> tuple[str, str] | None:
    """영문/한국어 '<br>' 조각 하나 → (모양 키, 한국어 템플릿). 숫자 수가 같아야 한다."""
    en = plain(en_raw).replace("\u00a0", " ").strip()
    if not en:
        return None
    segs = segments(kr_raw)
    if not segs:
        return None
    numbers = 0
    korean: list[str] = []
    for kind, text in segs:
        if kind == "v":
            numbers += 1
            korean.append(f"%{numbers}")
        else:
            korean.append(text.replace("\u00a0", " "))
    key, nums = shape(en)
    if len(nums) != numbers:
        return None
    if not re.search(r"[\uac00-\ud7a3]", "".join(korean)):
        return None
    return key, "".join(korean).strip()


def harvest(game: str, classes: list[str]) -> dict:
    base = "https://poedb.tw" if game == "poe1" else "https://poe2db.tw"
    templates: dict[str, str] = {}
    bases: dict[str, str] = {}
    stats = {"classes": 0, "pairs": 0, "skipped": 0, "bases": 0, "failed": []}
    for name in classes:
        try:
            en_html = fetch(f"{base}/us/{name}")
            kr_html = fetch(f"{base}/kr/{name}")
        except RuntimeError as exc:
            stats["failed"].append(f"{name}: {exc}")
            continue
        stats["bases"] += len(pair_names(en_html, kr_html, bases))
        en_view = mods_view(en_html)
        kr_view = mods_view(kr_html)
        if not en_view or not kr_view:
            stats["failed"].append(f"{name}: ModsView 없음")
            continue
        stats["classes"] += 1
        for group, rows in en_view.items():
            if not isinstance(rows, list):
                continue
            kr_rows = kr_view.get(group) or []
            if not isinstance(kr_rows, list):
                continue
            for index, row in enumerate(rows):
                if not isinstance(row, dict) or index >= len(kr_rows):
                    continue
                kr_row = kr_rows[index]
                if not isinstance(kr_row, dict):
                    continue
                en_lines = split_lines(row.get("str", ""))
                kr_lines = split_lines(kr_row.get("str", ""))
                if len(en_lines) != len(kr_lines) or len(en_lines) > 4:
                    stats["skipped"] += 1
                    continue
                for en_line, kr_line in zip(en_lines, kr_lines):
                    pair = line_pair(en_line, kr_line)
                    if not pair:
                        stats["skipped"] += 1
                        continue
                    key, korean = pair
                    if key and korean and key not in templates:
                        templates[key] = korean
                        stats["pairs"] += 1
        print(f"  {name}: {stats['pairs']}개 누적", flush=True)
    return {"templates": templates, "bases": bases, "stats": stats}


_BASE_LINK_RE = re.compile(
    r'<a class="(?:whiteitem|itemname)[^"]*"[^>]*href="([^"]+)"[^>]*>([^<]{1,80})</a>'
)
_GEM_LINK_RE = re.compile(
    r'<a class="(?:gem_[a-z]+|gemname)[^"]*"[^>]*href="(?:/[a-z]{2})?/([^"/]+)"[^>]*>([^<]{1,80})</a>'
)


def pair_links(en_html: str, kr_html: str, pattern: re.Pattern, table: dict[str, str]) -> int:
    """같은 슬러그(href)를 가진 링크끼리 짝지어 영문→한국어 이름을 모은다.

    같은 슬러그가 페이지에 여러 번 나오므로(링크+툴팁) **한글이 있는 이름**을 고른다.
    """
    def collect(html: str) -> dict[str, list[str]]:
        rows: dict[str, list[str]] = {}
        for slug, name in pattern.findall(html):
            rows.setdefault(slug, []).append(name.strip())
        return rows

    en = collect(en_html)
    kr = collect(kr_html)
    added = 0
    for slug, english_names in en.items():
        korean = next((n for n in kr.get(slug, []) if re.search(r"[\uac00-\ud7a3]", n)), "")
        english = next((n for n in english_names if re.search(r"[A-Za-z]", n)), "")
        if not korean or not english:
            continue
        if english not in table:
            table[english] = korean
            added += 1
    return added


def pair_names(en_html: str, kr_html: str, table: dict[str, str]) -> dict[str, str]:
    pair_links(en_html, kr_html, _BASE_LINK_RE, table)
    return table


def harvest_gems(game: str) -> dict[str, str]:
    """스킬 젬 이름 표(영문 슬러그로 짝짓기)."""
    base = "https://poedb.tw" if game == "poe1" else "https://poe2db.tw"
    names: dict[str, str] = {}
    for page in ("Skill_Gems", "Support_Gems"):
        try:
            en_html = fetch(f"{base}/us/{page}")
            kr_html = fetch(f"{base}/kr/{page}")
        except RuntimeError:
            continue
        pair_links(en_html, kr_html, _GEM_LINK_RE, names)
    return names


_MOD_DIV_RE = re.compile(r'<div class="(explicitMod|implicitMod)">(.*?)</div>', re.S)


def mod_lines(html: str, kind: str) -> list[str]:
    """아이템 페이지의 옵션 줄(설명 문구 제외)."""
    out: list[str] = []
    for match in _MOD_DIV_RE.finditer(html):
        if match.group(1) != kind:
            continue
        body = match.group(2)
        if 'class="item_description"' in body:
            continue
        out.append(body.strip())
    return out


def harvest_uniques(game: str, names: list[str]) -> dict[str, str]:
    """고유 아이템 페이지끼리 옵션 줄을 짝짓는다(1:1)."""
    base = "https://poedb.tw" if game == "poe1" else "https://poe2db.tw"
    templates: dict[str, str] = {}
    for index, name in enumerate(names, start=1):
        slug = name.replace(" ", "_")
        try:
            en_html = fetch(f"{base}/us/{slug}", retries=1)
            kr_html = fetch(f"{base}/kr/{slug}", retries=1)
        except RuntimeError:
            continue
        for kind in ("explicitMod", "implicitMod"):
            en_lines = mod_lines(en_html, kind)
            kr_lines = mod_lines(kr_html, kind)
            if not en_lines or len(en_lines) != len(kr_lines):
                continue
            for en_raw, kr_raw in zip(en_lines, kr_lines):
                pair = line_pair(en_raw, kr_raw)
                if not pair:
                    continue
                key, korean = pair
                if key and korean and key not in templates:
                    templates[key] = korean
        if index % 25 == 0:
            print(f"  고유 {index}/{len(names)} · {len(templates)}개", flush=True)
    return templates


_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)


def harvest_pages(game: str, names: list[str], extra_pages: list[str] | None = None) -> dict[str, str]:
    """이름 하나씩 poedb 페이지를 열어 영문 제목과 한국어 제목을 짝짓는다(같은 문서임을 확인)."""
    base = "https://poedb.tw" if game == "poe1" else "https://poe2db.tw"
    out: dict[str, str] = {}
    for name in names:
        variants = [name.replace(" ", "_")]
        plain = name.replace("'", "").replace(" ", "_")
        if plain not in variants:
            variants.append(plain)
        for slug in variants:
            try:
                en_html = fetch(f"{base}/us/{slug}", retries=0)
                kr_html = fetch(f"{base}/kr/{slug}", retries=0)
            except RuntimeError:
                continue
            en_title = _TITLE_RE.search(en_html)
            kr_title = _TITLE_RE.search(kr_html)
            if not en_title or not kr_title:
                continue
            en_name = en_title.group(1).split(" - PoEDB")[0].strip()
            ko_name = kr_title.group(1).split(" - PoEDB")[0].strip()
            if en_name.casefold() != name.casefold():
                continue
            if not re.search(r"[\uac00-\ud7a3]", ko_name):
                continue
            out[name] = ko_name
            break
    # 추가 페이지(예: 제웅 부품이 모인 Wickerman)의 아이템 이름 링크도 짝짓는다.
    for page in extra_pages or []:
        try:
            en_html = fetch(f"{base}/us/{page}", retries=0)
            kr_html = fetch(f"{base}/kr/{page}", retries=0)
        except RuntimeError:
            continue
        pair_links(en_html, kr_html, _BASE_LINK_RE, out)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", choices=["poe1", "poe2"], default="poe1")
    parser.add_argument("--classes", help="쉼표로 구분한 클래스 페이지 이름(기본: 전체)")
    parser.add_argument("--with-gems", action="store_true", help="스킬 젬 이름 표도 함께 받기")
    parser.add_argument("--uniques", help="고유 아이템 이름 JSON 목록 파일(옵션 줄 짝짓기)")
    parser.add_argument("--names-file", help="이름 JSON 목록 — poedb 페이지 제목끼리 대조해 한국어 이름을 얻기")
    parser.add_argument("--pages", help="이름 링크를 함께 짝지을 추가 페이지(쉼표 구분)")
    args = parser.parse_args(argv)

    classes = (args.classes.split(",") if args.classes
               else (POE1_CLASSES if args.game == "poe1" else POE2_CLASSES))
    target = OUT_DIR / f"kr_extra_{args.game}.json"
    existing: dict = {}
    if target.exists():
        try:
            existing = json.loads(target.read_text(encoding="utf-8")) or {}
        except json.JSONDecodeError:
            existing = {}
    result = harvest(args.game, classes)
    merged_templates = dict(existing.get("templates") or {})
    for key, value in result["templates"].items():
        merged_templates.setdefault(key, value)
    merged_bases = dict(existing.get("bases") or {})
    for key, value in result["bases"].items():
        merged_bases.setdefault(key, value)
    gems = dict(existing.get("gems") or {})
    if args.with_gems:
        for key, value in harvest_gems(args.game).items():
            gems.setdefault(key, value)
    if args.uniques:
        try:
            names = json.loads(Path(args.uniques).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            names = []
        for key, value in harvest_uniques(args.game, list(names)).items():
            merged_templates.setdefault(key, value)
    if args.names_file:
        try:
            wanted = json.loads(Path(args.names_file).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            wanted = []
        for key, value in harvest_pages(args.game, list(wanted),
                                        (args.pages.split(",") if args.pages else None)).items():
            gems.setdefault(key, value)
    payload = {
        "schema": 1,
        "source": "poedb.tw/kr · poedb.tw/us (ModsView·아이템·젬 줄 단위 대조)",
        "game": args.game,
        "templates": merged_templates,
        "bases": merged_bases,
        "gems": gems,
        "stats": result["stats"],
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{target.name}: 템플릿 {len(merged_templates)} · 베이스 {len(merged_bases)} · "
          f"젬 {len(gems)} · {target.stat().st_size/1024:.0f} KB")
    if result["stats"]["failed"]:
        print("실패:", result["stats"]["failed"][:5], file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
