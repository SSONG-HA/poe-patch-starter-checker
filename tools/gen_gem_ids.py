"""PoB `Gems.lua` → 젬 메타데이터(gemId·variantId) 표 (개발용, 배포물 아님) — v3.1.2.

5단계 PoB 코드에 **빌드업 스킬 세트**를 넣으려면 `<Gem>` 요소에 PoB 가 아는
`gemId`(Metadata/Items/Gems/...) 와 `variantId` 가 있어야 한다. PoB 설치 폴더의
`Data/Gems.lua` 를 `work/pob_gems.lua` 로 복사해 두고 이 스크립트를 돌린다.

사용:
    python tools/gen_gem_ids.py            # work/pob_gems.lua → data/gem_ids.json

결과: poe_checker/data/gem_ids.json
    {"source": ..., "gems": {"Absolution": {"gemId": "...", "variantId": "Absolution"}}}
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "work" / "pob_gems.lua"
OUT = ROOT / "poe_checker" / "data" / "gem_ids.json"

_ENTRY_RE = re.compile(r'\["(?P<key>[^"]+)"\]\s*=\s*\{(?P<body>.*?)\n\t\}', re.S)


def main() -> None:
    text = SRC.read_text(encoding="utf-8", errors="replace")
    gems: dict[str, dict] = {}
    for match in _ENTRY_RE.finditer(text):
        body = match.group("body")
        name = re.search(r'\bname\s*=\s*"([^"]+)"', body)
        variant = re.search(r'\bvariantId\s*=\s*"([^"]+)"', body)
        if not name:
            continue
        gems.setdefault(name.group(1), {
            "gemId": match.group("key"),
            "variantId": variant.group(1) if variant else name.group(1),
        })
    payload = {
        "source": "Path of Building Data/Gems.lua (PoE1)",
        "gems": dict(sorted(gems.items())),
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장 {OUT} — 젬 {len(gems)}종")


if __name__ == "__main__":
    main()
