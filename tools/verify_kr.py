"""한국어화 실측 — 내장 빌드 전부를 실제로 파싱·렌더링해 남은 영문을 센다(모킹 없음).

사용:
    python tools/verify_kr.py [--json 경로] [--text 경로]

집계 대상은 화면에 실제로 그려지는 글자다.
  · 빌드 목록의 직업·전직
  · 스킬 젬 이름
  · 키스톤
  · 장비 카드: 제목·베이스·속성(방어도·에너지 보호막·퀄리티·홈)·옵션·상태(타락 등)
숫자·기호만 있는 줄은 집계에서 뺀다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from poe_checker import __version__, guide, korean, library  # noqa: E402

_ALPHA = re.compile(r"[A-Za-z]")


def is_english(text: str) -> bool:
    return bool(text) and not korean.has_hangul(text) and bool(_ALPHA.search(text))


class Counter2:
    def __init__(self) -> None:
        self.total = 0
        self.korean = 0
        self.english = Counter()
        self.per_build: list[dict] = []

    def add(self, text: str, where: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        self.total += 1
        if korean.has_hangul(text):
            self.korean += 1
        elif is_english(text):
            self.english[(where, text)] += 1

    @property
    def rate(self) -> float:
        return (self.korean / self.total * 100.0) if self.total else 100.0


def scan(limit: int | None = None) -> tuple[Counter2, list[dict]]:
    lib = library.BuildLibrary.load()
    counter = Counter2()
    rows: list[dict] = []
    builds = lib.builds[:limit] if limit else lib.builds
    for entry in builds:
        before_total, before_ko = counter.total, counter.korean
        try:
            made = guide.build_guide(entry)
        except Exception as exc:  # noqa: BLE001
            rows.append({"id": entry.id, "name": entry.name, "error": str(exc)})
            continue
        game = made.game
        counter.add(korean.class_label(game, made.class_name), "class")
        counter.add(korean.class_label(game, made.ascendancy), "ascendancy")
        for key in made.keystones:
            counter.add(korean.translate(game, key) or key, "keystone")
        for skill_set in made.skill_sets:
            for link in skill_set.links:
                for gem in link.gems:
                    counter.add(gem.korean or gem.name, "gem")
        for item_set in made.item_sets:
            for item in item_set.items:
                counter.add(item.title, "item-title")
                counter.add(item.subtitle, "item-base")
                for line in item.properties_ko_display:
                    counter.add(line, "item-property")
                for mod in item.key_mods:
                    counter.add(mod, "item-mod")
                for flag in item.flags_ko_display:
                    counter.add(flag, "item-flag")
        rows.append(
            {
                "id": entry.id,
                "name": entry.name,
                "game": game,
                "total": counter.total - before_total,
                "korean": counter.korean - before_ko,
            }
        )
    return counter, rows


def report_text(counter: Counter2, rows: list[dict]) -> str:
    out = []
    out.append("=" * 88)
    out.append(f" PoE 패치노트 스타터 검증기 v{__version__} — 게임 용어 한국어화 실측")
    out.append("=" * 88)
    out.append(f"대상 빌드: {len(rows)}개 · 표시 문자열 {counter.total}줄")
    out.append(f"한국어 표기: {counter.korean}줄 ({counter.rate:.2f}%)")
    residual = sum(counter.english.values())
    out.append(f"영문 잔여: {residual}줄 / 서로 다른 문장 {len(counter.english)}개")
    out.append("")
    per_build_fail = [r for r in rows if r.get("error")]
    if per_build_fail:
        out.append("[읽기 실패]")
        for row in per_build_fail:
            out.append(f"  · {row['id']}: {row['error']}")
        out.append("")
    worst = sorted([r for r in rows if not r.get("error")],
                   key=lambda r: (r["korean"] / r["total"]) if r["total"] else 1.0)[:10]
    out.append("[번역률 낮은 빌드 10]")
    for row in worst:
        rate = (row["korean"] / row["total"] * 100) if row["total"] else 100.0
        out.append(f"  {rate:6.2f}%  {row['korean']:4}/{row['total']:<4}  {row['name']} ({row['game']})")
    out.append("")
    out.append("[영문 잔여 상위 60]")
    for (where, text), count in counter.english.most_common(60):
        out.append(f"  {count:4}× [{where}] {text}")
    out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", default=str(ROOT / "verification" / "v1.5.1-korean-verification.json"))
    parser.add_argument("--text", default=str(ROOT / "verification" / "v1.5.1-korean-verification.txt"))
    parser.add_argument("--limit", type=int, default=None, help="빌드 수 제한(빠른 확인용)")
    args = parser.parse_args(argv)

    counter, rows = scan(args.limit)
    text = report_text(counter, rows)
    print(text)
    Path(args.text).write_text(text, encoding="utf-8")
    Path(args.json).write_text(
        json.dumps(
            {
                "tool": "PoE-Patch-Starter-Checker",
                "version": __import__("poe_checker").__version__,
                "builds": rows,
                "total": counter.total,
                "korean": counter.korean,
                "rate": round(counter.rate, 3),
                "residual": [
                    {"where": where, "text": text, "count": count}
                    for (where, text), count in counter.english.most_common()
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"저장: {args.text} · {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
