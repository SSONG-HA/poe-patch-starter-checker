"""전체 액티브 스킬 DB · 플레이 스타일 · 의존성 맵 (v3.0.0).

Step 1 의 「전체 스킬 목록」과 Step 2 의 「플레이 스타일 카드」가 쓰는 자료다.
패치노트에 한 줄도 언급되지 않은 스킬도 여기서는 빠지지 않는다.

의존성(코어 고유 장비·보조 젬·전직·키스톤)은 두 층으로 만든다.

1. **검증 데이터** — `data/skill_deps.json`. 이 프로그램에 들어 있는 스타터 37종의
   실제 PoB 를 링크 단위로 읽어 만든 것(`tools/gen_skill_deps.py`). 추측이 아니다.
2. **규칙 추론** — 검증 스타터가 없는 스킬은 젬 태그(근접/투사체/소환수/토템/함정 …)로
   전직 후보와 조작감을 추론한다. 추론한 값은 화면에서 「추론」으로 표시한다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache

from . import datafiles, korean, naming

# ---------------------------------------------------------------------------
# 분류
# ---------------------------------------------------------------------------

CATEGORY_LABELS = {
    "melee": "근접 공격",
    "bow": "활·투척 공격",
    "spell": "주문",
    "minion": "소환수",
    "totem": "토템",
    "trap": "함정·지뢰",
    "dot": "지속 피해",
    "utility": "오라·저주·버프",
    "movement": "이동기",
    "other": "기타",
}

CATEGORY_ORDER = ["melee", "bow", "spell", "minion", "totem", "trap", "dot", "utility", "movement", "other"]

_DAMAGE_TYPES = {
    "fire": "화염", "cold": "냉기", "lightning": "번개", "chaos": "카오스",
    "physical": "물리", "poison": "중독", "bleed": "출혈", "ignite": "점화",
}

_UTILITY_TAGS = {
    "aura", "herald", "curse", "hex", "golem", "movement", "travel", "blink",
    "warcry", "trigger", "banner", "guard", "link", "stance", "offering",
}

STYLE_LABELS = {"one": "원버튼", "two": "투버튼", "combo": "콤보형"}

# 검증 스타터가 없는 스킬의 유틸 판별(태그로 걸러지지 않는 것들)
_UTILITY_NAMES = {
    "tempest shield", "blood rage", "berserk", "petrified blood", "arctic armour",
    "frost shield", "sigil of power", "arcane cloak", "plague bearer", "convocation",
    "assassins mark", "desecrate", "bone offering", "flesh offering", "spirit offering",
    "wave of conviction", "flame wall", "punishment", "enduring cry", "intimidating cry",
    "rallying cry", "seismic cry", "ancestral cry", "battlemages cry", "generals cry",
}


@dataclass
class Style:
    control: str = ""          # 원버튼 / 투버튼 / 콤보형
    mapping: str = ""
    bossing: str = ""
    difficulty: str = "보통"   # 쉬움 / 보통 / 어려움
    cost: str = "중자본"       # 저자본 / 중자본 / 고자본
    summary: str = ""
    red_flags: list[str] = field(default_factory=list)
    basis: str = "추론"        # 검증 / 추론


@dataclass
class AscendancyPick:
    name: str
    name_ko: str
    reason: str
    basis: str = "추론"


@dataclass
class Dependency:
    kind: str      # unique / support / ascendancy / keystone
    name: str
    name_ko: str
    count: int = 0
    total: int = 0
    core: bool = False
    basis: str = ""

    @property
    def kind_label(self) -> str:
        return {"unique": "고유 장비", "support": "보조 젬", "ascendancy": "전직", "keystone": "키스톤"}.get(
            self.kind, self.kind
        )


@dataclass
class Skill:
    name: str
    name_ko: str
    game: str
    tags: tuple[str, ...]
    category: str
    category_label: str
    damage_types: list[str]
    attribute: str
    style: Style
    ascendancies: list[AscendancyPick]
    dependencies: list[Dependency]
    builds: list[dict] = field(default_factory=list)
    has_verified_build: bool = False

    @property
    def key(self) -> str:
        return naming.norm(self.name)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "name_ko": self.name_ko,
            "game": self.game,
            "tags": list(self.tags),
            "category": self.category,
            "category_label": self.category_label,
            "damage_types": self.damage_types,
            "style": {
                "control": self.style.control,
                "mapping": self.style.mapping,
                "bossing": self.style.bossing,
                "difficulty": self.style.difficulty,
                "cost": self.style.cost,
                "summary": self.style.summary,
                "red_flags": list(self.style.red_flags),
                "basis": self.style.basis,
            },
            "ascendancies": [
                {"name": a.name, "name_ko": a.name_ko, "reason": a.reason, "basis": a.basis}
                for a in self.ascendancies
            ],
            "dependencies": [
                {"kind": d.kind, "kind_label": d.kind_label, "name": d.name, "name_ko": d.name_ko,
                 "count": d.count, "total": d.total, "core": d.core, "basis": d.basis}
                for d in self.dependencies
            ],
            "builds": list(self.builds),
            "has_verified_build": self.has_verified_build,
        }


# ---------------------------------------------------------------------------
# 손으로 정리한 스타일 카드(널리 쓰이는 스킬)
#   - control / mapping / bossing / difficulty / cost / summary / red_flags
#   - asc: [(전직 영문, 추천 이유)]  ← 검증 스타터가 있으면 그것이 우선
# ---------------------------------------------------------------------------

_CURATED: dict[str, dict] = {
    "Righteous Fire": {
        "category": "dot",
        "control": "원버튼",
        "mapping": "켜 두고 걸어 다니며 주변 적을 태웁니다. 이동기·저주·방어기만 곁들이면 됩니다.",
        "bossing": "단일 딜이 낮아 보스는 「제물의 작열 광선」 같은 보조 딜 젬을 함께 씁니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "생명력을 태워 지속 화염 피해를 내는 오라형 스킬. 방어와 재생을 올리면 그대로 딜이 됩니다.",
        "red_flags": [
            "화염 저항 90%와 생명력 재생이 갖춰지기 전에 켜면 자해로 죽습니다(액트 3~4 이후 권장).",
            "최대 생명력이 낮으면 자해가 재생보다 커집니다.",
        ],
        "asc": [("Chieftain", "화염 피해·생명력 재생·토템 지원이 지속 화염과 그대로 맞습니다."),
                ("Juggernaut", "방어도·생명력·재생으로 자해를 견디기 가장 편합니다."),
                ("Inquisitor", "원소 저항 무시와 생명력 재생으로 딜·유지력을 함께 가져갑니다.")],
    },
    "Scorching Ray of Immolation": {
        "control": "원버튼",
        "mapping": "채널링으로 화염 노출을 쌓고 주변을 태웁니다. 토템에 넣어 두면 자동으로 깔립니다.",
        "bossing": "보스전 주력. 정의의 화염의 단일 딜을 대신 채워 줍니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "채널링 화염 지속 피해. 정의의 화염과 함께 쓰면 맵핑은 RF, 보스는 이 스킬이 맡습니다.",
        "red_flags": ["채널링 중에는 이동이 느려집니다(토템에 넣으면 해결)."],
        "asc": [("Chieftain", "화염 피해와 토템 지원이 채널링 토템과 맞습니다.")],
    },
    "Summon Holy Relic of Conviction": {
        "control": "투버튼",
        "mapping": "소환수를 유지하고, 공격 젬(관통 강철 등)으로 신성한 유물이 신념의 파동을 쏘게 만듭니다.",
        "bossing": "소환수 딜이 자동으로 들어가 보스전이 편합니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "공격 젬으로 소환수를 발동시키는 미니언 빌드. 손이 적고 보스전이 안정적입니다.",
        "red_flags": ["소환수 젬 레벨과 유지(소환수 생명력)에 투자가 필요합니다.", "공격 젬을 따로 맞춰야 해서 링크가 두 벌 필요합니다."],
        "asc": [("Necromancer", "소환수 피해·생명력 지원이 신성한 유물에 그대로 붙습니다.")],
    },
    "Poisonous Concoction": {
        "category": "bow",
        "control": "원버튼",
        "mapping": "플라스크를 비우며 투척해 광역 중독을 남깁니다. 이동하며 던지기만 하면 됩니다.",
        "bossing": "중독 중첩으로 보스도 무난하지만, 플라스크 관리가 필요합니다.",
        "difficulty": "쉬움", "cost": "저자본",
        "summary": "무기 없이 플라스크로 싸우는 중독 투척. 장비 요구가 낮아 리그 초에 강합니다.",
        "red_flags": ["플라스크 충전을 계속 관리해야 합니다.", "무기 피해를 쓰지 않아 무기 업그레이드가 의미 없습니다."],
        "asc": [("Pathfinder", "플라스크 충전·중독 확률이 스킬 구조와 정확히 맞습니다.")],
    },
    "Explosive Arrow": {
        "control": "투버튼",
        "mapping": "발리스타(쇠뇌)를 설치하고 화살을 꽂아 두면 알아서 폭발합니다.",
        "bossing": "폭발 중첩이 쌓이면 보스 단일 딜이 매우 강합니다.",
        "difficulty": "보통", "cost": "저자본",
        "summary": "화살을 꽂아 두고 폭발을 기다리는 설치형 활 빌드. 저자본 보스용으로 유명합니다.",
        "red_flags": ["폭발까지 시간이 걸려 즉발 딜이 약합니다.", "발리스타 위치 선정이 필요합니다."],
        "asc": [("Hierophant", "토템(발리스타) 설치 수·피해 지원이 가장 직접적입니다."),
                ("Elementalist", "원소 피해·점화 확산으로 폭발 딜을 올립니다.")],
    },
    "Boneshatter of Complex Trauma": {
        "control": "원버튼",
        "mapping": "때릴수록 중첩이 쌓여 강해지고, 그만큼 자해가 들어옵니다. 방어도로 버팁니다.",
        "bossing": "중첩을 유지하면 단일 딜이 좋습니다.",
        "difficulty": "어려움", "cost": "중자본",
        "summary": "자해를 방어도로 상쇄하며 중첩을 쌓는 근접 타격. 튼튼하지만 관리가 필요합니다.",
        "red_flags": ["중첩이 쌓이면 자해로 죽을 수 있습니다 — 방어도·재생·생명력이 필수입니다."],
        "asc": [("Juggernaut", "방어도와 재생으로 자해를 가장 안정적으로 견딥니다.")],
    },
    "Spark": {
        "control": "원버튼",
        "mapping": "번개 구체를 뿌려 벽·좁은 통로에서 튕기게 합니다. 실내 맵에서 특히 강합니다.",
        "bossing": "넓은 보스방에서는 딜이 흩어져 약해집니다.",
        "difficulty": "쉬움", "cost": "중자본",
        "summary": "번개 투사체를 계속 뿌리는 주문. 좁은 맵 맵핑이 매우 편합니다.",
        "red_flags": ["탁 트인 맵에서는 투사체가 허공으로 날아갑니다."],
        "asc": [("Inquisitor", "원소 저항 무시·시전 속도로 딜을 안정적으로 올립니다."),
                ("Elementalist", "번개 피해·원소 상태 이상 지원이 좋습니다.")],
    },
    "Arc": {
        "control": "원버튼",
        "mapping": "적 사이를 자동으로 연쇄하는 번개. 조준이 필요 없어 초보가 쓰기 좋습니다.",
        "bossing": "연쇄가 끊기면 단일 딜이 떨어집니다.",
        "difficulty": "쉬움", "cost": "저자본",
        "summary": "자동 연쇄 번개 주문. 조작이 가장 편한 축에 듭니다.",
        "red_flags": ["보스 단일 딜은 연쇄 조건을 맞춰야 합니다."],
        "asc": [("Hierophant", "토템·마나 지원으로 안정적인 딜을 냅니다."),
                ("Inquisitor", "원소 저항 무시로 딜 상한을 올립니다.")],
    },
    "Dominating Blow of Inspiring": {
        "control": "투버튼",
        "mapping": "적을 때려 소환수를 만들고, 소환수를 유지하며 전진합니다.",
        "bossing": "소환수가 쌓이면 보스도 안정적입니다.",
        "difficulty": "보통", "cost": "저자본",
        "summary": "타격으로 소환수를 모으는 근접 미니언 빌드. 장비 요구가 낮습니다.",
        "red_flags": ["소환수 유지 시간을 계속 관리해야 합니다."],
        "asc": [("Guardian", "소환수·오라·방어 지원이 지배의 일격과 맞습니다.")],
    },
    "Static Strike": {
        "control": "원버튼",
        "mapping": "한 번 때리면 몸에 번개가 붙어 이동하며 주변을 때립니다.",
        "bossing": "붙은 번개가 보스에게도 들어가 무난합니다.",
        "difficulty": "쉬움", "cost": "저자본",
        "summary": "때리고 이동하며 번개를 묻히는 근접 타격. 손이 적습니다.",
        "red_flags": ["번개 지속 시간이 끝나면 다시 때려야 합니다."],
        "asc": [("Slayer", "근접 피해·흡수로 안정적으로 딜합니다."),
                ("Guardian", "방어·오라 지원으로 튼튼하게 갑니다.")],
    },
    "Lightning Strike": {
        "control": "원버튼",
        "mapping": "근접 타격과 동시에 번개 투사체가 나갑니다.",
        "bossing": "근접+투사체가 겹쳐 단일 딜이 강합니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "근접과 투사체를 동시에 때리는 번개 타격.",
        "red_flags": ["투사체가 벽에 막히면 딜이 반토막 납니다."],
        "asc": [("Raider", "이동·공격 속도로 타격 회전을 올립니다."),
                ("Slayer", "근접 피해·흡수로 단일 딜을 올립니다.")],
    },
    "Tornado Shot": {
        "control": "원버튼",
        "mapping": "화살이 터지며 사방으로 퍼져 넓게 정리합니다.",
        "bossing": "화살이 보스에 집중되도록 위치를 잡아야 합니다.",
        "difficulty": "보통", "cost": "고자본",
        "summary": "활의 대표 맵핑 스킬. 장비 투자가 많이 필요합니다.",
        "red_flags": ["활·화살통·주얼 투자가 커서 리그 초 스타터로는 비쌉니다."],
        "asc": [("Deadeye", "투사체 수·속도가 토네이도 샷과 정확히 맞습니다."),
                ("Pathfinder", "플라스크·이동으로 맵핑 속도를 올립니다.")],
    },
    "Detonate Dead": {
        "control": "콤보형",
        "mapping": "시체를 만들고(강령술·시체 소환) 폭발시킵니다. 두 스킬을 번갈아 씁니다.",
        "bossing": "시체 생명력 기반이라 보스에서도 강합니다.",
        "difficulty": "보통", "cost": "저자본",
        "summary": "시체를 터뜨리는 콤보 주문. 시체 생성 수단이 세트로 필요합니다.",
        "red_flags": ["시체가 없으면 아무것도 못 합니다 — 생성 스킬이 필수입니다."],
        "asc": [("Necromancer", "시체·소환수 지원이 시체 폭발과 맞습니다.")],
    },
    "Toxic Rain": {
        "control": "원버튼",
        "mapping": "화살비를 뿌려 지속 카오스 피해를 남깁니다.",
        "bossing": "지속 피해가 안정적입니다.",
        "difficulty": "쉬움", "cost": "저자본",
        "summary": "활 지속 피해 스타터의 고전. 장비 요구가 낮습니다.",
        "red_flags": ["즉발 폭딜이 아니라 지속 피해라 타격감이 약합니다."],
        "asc": [("Pathfinder", "플라스크·카오스 피해 지원이 좋습니다.")],
    },
    "Lightning Arrow": {
        "control": "원버튼",
        "mapping": "번개 화살이 주변으로 튀며 광역 정리합니다.",
        "bossing": "단일 딜은 보조 젬·장비에 크게 의존합니다.",
        "difficulty": "쉬움", "cost": "중자본",
        "summary": "활 맵핑의 대표 저변 스킬.",
        "red_flags": ["보스 단일 딜은 약한 편입니다."],
        "asc": [("Deadeye", "투사체 지원이 번개 화살과 맞습니다.")],
    },
    "Explosive Trap": {
        "control": "투버튼",
        "mapping": "함정을 깔고 유인해 터뜨립니다.",
        "bossing": "함정을 미리 깔아 두면 폭딜이 가능합니다.",
        "difficulty": "보통", "cost": "저자본",
        "summary": "함정을 설치해 폭발시키는 함정 빌드.",
        "red_flags": ["함정 투척 속도와 재사용 대기시간 관리가 필요합니다."],
        "asc": [("Saboteur", "함정·지뢰 지원이 가장 직접적입니다.")],
    },
    "Seismic Trap": {
        "control": "투버튼",
        "mapping": "함정을 깔면 지진 파동이 보스를 때립니다.",
        "bossing": "보스전 단일 딜이 매우 강합니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "보스용 지진 함정. 설치 후 유인하는 방식입니다.",
        "red_flags": ["보스가 함정 범위를 벗어나면 딜이 빠집니다."],
        "asc": [("Saboteur", "함정 피해·재사용 대기시간 지원이 핵심입니다.")],
    },
    "Blade Vortex": {
        "control": "원버튼",
        "mapping": "칼날을 몸에 두르고 돌진·이동으로 적을 갈아냅니다.",
        "bossing": "중첩을 유지하면 단일 딜도 좋습니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "몸에 칼날을 두르는 근접 주문.",
        "red_flags": ["중첩 유지 시간이 짧아 계속 시전해야 합니다."],
        "asc": [("Assassin", "치명타·독 지원이 칼날 소용돌이와 맞습니다.")],
    },
    "Winter Orb": {
        "control": "원버튼",
        "mapping": "채널링으로 구체를 키운 뒤 놓아 자동으로 쏘게 합니다.",
        "bossing": "구체를 유지하며 딜합니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "냉기 구체를 띄워 두는 주문.",
        "red_flags": ["구체가 적을 따라가지 않아 위치 관리가 필요합니다."],
        "asc": [("Elementalist", "냉기·원소 피해 지원이 좋습니다.")],
    },
    "Essence Drain": {
        "control": "콤보형",
        "mapping": "전염(Contagion)으로 퍼뜨리고 정수를 빨아들입니다. 두 스킬 세트입니다.",
        "bossing": "지속 피해로 안정적입니다.",
        "difficulty": "쉬움", "cost": "저자본",
        "summary": "전염+정수 흡수 콤보 지속 피해.",
        "red_flags": ["두 스킬을 모두 굴려야 해서 콤보가 필요합니다."],
        "asc": [("Trickster", "지속 피해·회피·에너지 보호막이 잘 맞습니다."),
                ("Occultist", "카오스·저주 지원이 강합니다.")],
    },
    "Corrupting Fever": {
        "control": "콤보형",
        "mapping": "생명력을 소모해 지속 피해를 켜고, 다른 공격으로 주변을 정리합니다.",
        "bossing": "지속 피해가 깔려 있어 안정적입니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "생명력을 태워 지속 피해를 켜는 보조형 주문.",
        "red_flags": ["생명력 소모 관리가 필요합니다."],
        "asc": [("Gladiator", "막기·출혈 지원이 물리 지속 피해와 맞습니다.")],
    },
    "Summon Raging Spirit": {
        "control": "원버튼",
        "mapping": "정신을 소환해 적을 쫓게 합니다.",
        "bossing": "소환수 수가 많아 단일 딜이 좋습니다.",
        "difficulty": "쉬움", "cost": "저자본",
        "summary": "불꽃 정령을 계속 뽑아 보내는 소환 빌드.",
        "red_flags": ["소환수가 사라지므로 계속 소환해야 합니다."],
        "asc": [("Necromancer", "소환수 피해·생명력 지원이 핵심입니다.")],
    },
    "Absolution": {
        "control": "투버튼",
        "mapping": "적을 때려 소환수를 만들고, 소환수가 번개를 쏩니다.",
        "bossing": "소환수가 쌓이면 안정적입니다.",
        "difficulty": "보통", "cost": "저자본",
        "summary": "번개 소환수를 만드는 주문.",
        "red_flags": ["소환수 생성 조건(적 처치·타격)을 맞춰야 합니다."],
        "asc": [("Guardian", "소환수·오라 지원이 사면과 맞습니다."),
                ("Hierophant", "주문·토템 지원으로 안정적입니다.")],
    },
    "Animate Weapon": {
        "control": "투버튼",
        "mapping": "바닥의 무기를 소환해 휘두르게 합니다. 무기 생성 수단이 필요합니다.",
        "bossing": "무기가 많아지면 딜이 좋습니다.",
        "difficulty": "보통", "cost": "저자본",
        "summary": "무기를 소환해 싸우는 미니언 빌드.",
        "red_flags": ["무기가 없으면 소환할 수 없습니다."],
        "asc": [("Necromancer", "소환수 지원이 무기 소환과 맞습니다.")],
    },
    "Raise Spectre": {
        "control": "투버튼",
        "mapping": "망령을 소환해 유지하며 함께 싸웁니다.",
        "bossing": "망령 종류에 따라 딜이 크게 달라집니다.",
        "difficulty": "어려움", "cost": "중자본",
        "summary": "망령을 데려오는 소환 빌드. 어떤 망령을 쓰느냐가 전부입니다.",
        "red_flags": ["망령은 리그마다 확보 경로가 달라 초보에게 어렵습니다."],
        "asc": [("Necromancer", "망령 수·피해 지원이 가장 직접적입니다.")],
    },
    "Vortex": {
        "control": "콤보형",
        "mapping": "서리 구체를 깔고 소용돌이로 터뜨려 지속 냉기 피해를 남깁니다.",
        "bossing": "지속 피해가 안정적입니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "냉기 지속 피해 콤보.",
        "red_flags": ["서리 구체 없이 쓰면 딜이 크게 떨어집니다."],
        "asc": [("Elementalist", "냉기·원소 지속 피해 지원이 맞습니다.")],
    },
    "Bladefall": {
        "control": "원버튼",
        "mapping": "칼날을 떨어뜨려 광역 물리 피해를 줍니다.",
        "bossing": "단일 딜은 보조 젬에 의존합니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "물리 광역 주문.",
        "red_flags": ["시전 위치가 고정이라 이동이 많으면 빗나갑니다."],
        "asc": [("Pathfinder", "플라스크·독 지원으로 딜을 올립니다.")],
    },
}


# PoE2 스킬은 카테고리·전직 이름이 달라 따로 적는다.
_CURATED_POE2: dict[str, dict] = {
    "Ice Strike": {
        "control": "원버튼",
        "mapping": "얼음 타격으로 냉기 중첩을 쌓고, 폭풍의 종으로 터뜨립니다.",
        "bossing": "냉기 중첩과 종 연계로 단일 딜이 강합니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "PoE2 몽크의 대표 근접 빌드. 타격과 종을 번갈아 씁니다.",
        "red_flags": ["콤보 순서를 익혀야 딜이 나옵니다."],
        "asc": [("Invoker", "냉기·근접 피해 지원이 얼음 타격과 맞습니다.")],
    },
    "Falling Thunder": {
        "control": "투버튼",
        "mapping": "파워 차지를 모아 내려찍습니다. 차지 생성 기술이 함께 필요합니다.",
        "bossing": "차지가 모이면 폭딜이 나옵니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "번개 내려찍기. 차지 수급과 함께 굴립니다.",
        "red_flags": ["파워 차지가 없으면 딜이 크게 떨어집니다."],
        "asc": [("Invoker", "원소·근접 지원으로 번개 딜을 올립니다.")],
    },
    "Tempest Bell": {
        "control": "투버튼",
        "mapping": "종을 세우고 때려서 충격파를 냅니다. 다른 기술로 종을 때리는 구조입니다.",
        "bossing": "보스 옆에 종을 세우고 연타하면 단일 딜이 크게 오릅니다.",
        "difficulty": "보통", "cost": "저자본",
        "summary": "PoE2 근접 빌드의 보조 딜 종. 단독 주력보다는 연계용입니다.",
        "red_flags": ["종 위치와 타격 각도를 맞춰야 합니다."],
        "asc": [("Invoker", "근접·원소 지원이 종 딜과 맞습니다.")],
    },
    "Spark": {
        "control": "원버튼",
        "mapping": "번개 구체를 계속 뿌려 좁은 공간에서 튕기게 합니다.",
        "bossing": "넓은 방에서는 약합니다.",
        "difficulty": "쉬움", "cost": "저자본",
        "summary": "PoE2 초반부터 쓰는 번개 투사체 주문.",
        "red_flags": ["탁 트인 곳에서는 투사체가 흩어집니다."],
        "asc": [("Stormweaver", "번개·원소 피해와 마나 회복 지원이 맞습니다.")],
    },
    "Comet": {
        "control": "투버튼",
        "mapping": "얼린 뒤 혜성을 떨어뜨리는 식으로 냉기 콤보를 만듭니다.",
        "bossing": "혜성 적중 시 폭딜이 나옵니다.",
        "difficulty": "보통", "cost": "중자본",
        "summary": "냉기 폭딜 주문.",
        "red_flags": ["시전 시간이 길어 이동 중에는 맞추기 어렵습니다."],
        "asc": [("Stormweaver", "원소 피해·시전 지원이 좋습니다.")],
    },
    "Explosive Grenade": {
        "control": "투버튼",
        "mapping": "수류탄을 던지고 터질 때까지 기다리는 설치형.",
        "bossing": "여러 발을 미리 깔면 폭딜이 가능합니다.",
        "difficulty": "보통", "cost": "저자본",
        "summary": "PoE2 석궁 수류탄 빌드.",
        "red_flags": ["폭발 지연이 있어 즉발 대응이 어렵습니다."],
        "asc": [("Witchhunter", "수류탄·원소 지원이 맞습니다.")],
    },
    "Fragmentation Rounds": {
        "control": "원버튼",
        "mapping": "석궁으로 산탄을 쏘아 근거리에서 강합니다.",
        "bossing": "붙어서 쏘면 강합니다.",
        "difficulty": "쉬움", "cost": "저자본",
        "summary": "PoE2 석궁 산탄 사격.",
        "red_flags": ["거리가 벌어지면 딜이 급격히 떨어집니다."],
        "asc": [("Witchhunter", "석궁·원소 지원이 맞습니다.")],
    },
    "Whirling Assault": {
        "control": "원버튼",
        "mapping": "회전 공격으로 주변을 정리합니다.",
        "bossing": "근접 유지가 필요합니다.",
        "difficulty": "쉬움", "cost": "저자본",
        "summary": "PoE2 근접 회전 공격.",
        "red_flags": ["근접이라 생존 관리가 필요합니다."],
        "asc": [("Martial Artist", "근접·회피 지원이 맞습니다.")],
    },
}


# ---------------------------------------------------------------------------
# 전직 추론
# ---------------------------------------------------------------------------

_CLASS_OF_ASCENDANCY = {
    "Chieftain": "Marauder", "Juggernaut": "Marauder", "Berserker": "Marauder",
    "Deadeye": "Ranger", "Pathfinder": "Ranger", "Raider": "Ranger", "Warden": "Ranger",
    "Necromancer": "Witch", "Occultist": "Witch", "Elementalist": "Witch",
    "Slayer": "Duelist", "Gladiator": "Duelist", "Champion": "Duelist",
    "Inquisitor": "Templar", "Hierophant": "Templar", "Guardian": "Templar",
    "Assassin": "Shadow", "Saboteur": "Shadow", "Trickster": "Shadow",
    "Ascendant": "Scion", "Reliquarian": "Scion", "Luminary": "Scion",
}

_ASCENDANCY_REASON = {
    "Chieftain": "화염 피해·생명력 재생·토템 지원",
    "Juggernaut": "방어도·생명력·재생으로 안정적",
    "Berserker": "공격 속도·피해 폭발(방어는 낮음)",
    "Deadeye": "투사체 수·속도·활 지원",
    "Pathfinder": "플라스크·중독·이동 지원",
    "Raider": "이동·공격 속도·회피",
    "Warden": "원소 주입·계절 버프",
    "Necromancer": "소환수 피해·생명력 지원",
    "Occultist": "카오스·저주·에너지 보호막",
    "Elementalist": "원소 피해·점화·골렘",
    "Slayer": "근접 피해·생명력 흡수",
    "Gladiator": "막기·출혈",
    "Champion": "방어·타격·파티 지원",
    "Inquisitor": "원소 저항 무시·재생",
    "Hierophant": "토템·마나·주문 피해",
    "Guardian": "소환수·오라·방어 지원",
    "Assassin": "치명타·독",
    "Saboteur": "함정·지뢰",
    "Trickster": "회피·에너지 보호막·지속 피해",
    "Ascendant": "전직 두 개 조합",
    "Reliquarian": "유물·소환수 지원",
    "Luminary": "오라·용병·파티 지원",
    # PoE2
    "Stormweaver": "원소 피해·마나 회복",
    "Invoker": "근접·원소 피해",
    "Witchhunter": "석궁·원소·폭발",
    "Martial Artist": "근접·회피·연계",
    "Amazon": "투창·원소 상태 이상",
    "Acolyte of Chayula": "카오스·에너지 보호막",
    "Gemling Legionnaire": "젬 품질·능력치",
    "Infernalist": "소환수·화염",
    "Tactician": "투창·지원·파티 버프",
    "Chronomancer": "시간 정지·주문 가속",
    "Blood Mage": "생명력 대가·주문 피해",
    "Ritualist": "제물·지속 피해",
    "Gemling Legionnaire": "젬 품질·능력치",
    "Invoker": "근접·원소 피해",
    "Martial Artist": "근접 연계·회피",
    "Amazon": "투창·원소 상태 이상",
    "Acolyte of Chayula": "카오스·에너지 보호막",
    "Infernalist": "소환수·화염",
    "Witchhunter": "석궁·폭발·원소",
    "Stormweaver": "번개·원소 피해·마나 회복",
}

_ATTR_CLASSES = {
    "strength": ["Marauder", "Duelist", "Templar"],
    "dexterity": ["Ranger", "Shadow", "Duelist"],
    "intelligence": ["Witch", "Templar", "Shadow"],
}

_ATTR_ASCENDANCIES = {
    "strength": ["Chieftain", "Juggernaut", "Slayer", "Champion"],
    "dexterity": ["Deadeye", "Pathfinder", "Raider", "Assassin"],
    "intelligence": ["Necromancer", "Elementalist", "Inquisitor", "Occultist"],
}

_RULE_ASCENDANCIES = [
    ({"minion"}, ["Necromancer", "Guardian", "Reliquarian"]),
    ({"totem"}, ["Hierophant", "Chieftain", "Guardian"]),
    ({"trap", "mine"}, ["Saboteur", "Trickster"]),
    ({"bow"}, ["Deadeye", "Pathfinder", "Warden"]),
    ({"channelling"}, ["Elementalist", "Inquisitor", "Chieftain"]),
    ({"link"}, ["Luminary", "Guardian", "Champion"]),
    ({"aura"}, ["Guardian", "Luminary", "Champion"]),
]

_SPELL_ASCENDANCIES = {
    "fire": ["Elementalist", "Inquisitor"],
    "cold": ["Elementalist", "Occultist"],
    "lightning": ["Inquisitor", "Elementalist"],
    "chaos": ["Occultist", "Assassin"],
    "physical": ["Assassin", "Occultist"],
}

_MELEE_ASCENDANCIES = ["Slayer", "Chieftain", "Juggernaut"]


# ---------------------------------------------------------------------------
# 보조 젬 추론(검증 링크가 없는 스킬용) — 피해 유형별 '흔히 쓰는 보조'
# ---------------------------------------------------------------------------

_SUPPORT_HINTS = {
    "fire": ["Burning Damage", "Elemental Focus", "Swift Affliction", "Efficacy", "Lifetap"],
    "cold": ["Controlled Destruction", "Elemental Focus", "Swift Affliction", "Hypothermia", "Efficacy"],
    "lightning": ["Elemental Focus", "Controlled Destruction", "Lightning Penetration", "Added Lightning Damage"],
    "chaos": ["Void Manipulation", "Unbound Ailments", "Deadly Ailments", "Swift Affliction"],
    "poison": ["Unbound Ailments", "Void Manipulation", "Deadly Ailments", "Withering Touch"],
    "bleed": ["Brutality", "Chance to Bleed", "Melee Physical Damage", "Swift Affliction"],
    "physical": ["Brutality", "Melee Physical Damage", "Impale", "Pulverise"],
    "attack": ["Elemental Damage with Attacks", "Faster Attacks", "Trinity", "Close Combat"],
    "melee": ["Melee Physical Damage", "Close Combat", "Faster Attacks", "Fortify"],
    "bow": ["Elemental Damage with Attacks", "Greater Multiple Projectiles", "Faster Attacks"],
    "minion": ["Minion Damage", "Minion Life", "Feeding Frenzy", "Meat Shield"],
    "totem": ["Elemental Focus", "Controlled Destruction", "Multiple Totems", "Spell Totem"],
    "projectile": ["Greater Multiple Projectiles", "Pierce", "Faster Projectiles"],
    "spell": ["Controlled Destruction", "Efficacy", "Arcane Surge", "Spell Echo"],
    "channelling": ["Infused Channelling", "Focused Channelling", "Controlled Destruction"],
    "critical": ["Increased Critical Strikes", "Increased Critical Damage"],
    "area": ["Concentrated Effect", "Increased Area of Effect"],
    "duration": ["More Duration", "Swift Affliction"],
}


# ---------------------------------------------------------------------------
# DB
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _deps_payload() -> dict:
    path = datafiles.DATA_DIR / "skill_deps.json"
    if not path.exists():
        return {"skills": {}}
    try:
        return json.loads(path.read_text(encoding="utf-8")) or {"skills": {}}
    except (OSError, json.JSONDecodeError):
        return {"skills": {}}


@lru_cache(maxsize=4)
def _gem_data(game: str) -> dict:
    key = datafiles.normalize_game(game)
    name = "gems_3_30.json" if key == datafiles.GAME_POE1 else "gems_poe2.json"
    path = datafiles.DATA_DIR / name
    if not path.exists():
        return {"actives": {}, "supports": {}}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"actives": {}, "supports": {}}


def _attribute(tags: tuple[str, ...]) -> str:
    for attr in ("strength", "dexterity", "intelligence"):
        if attr in tags:
            return attr
    return ""


def _category(tags: tuple[str, ...], name: str) -> str:
    tagset = set(tags)
    if tagset & _UTILITY_TAGS or naming.norm(name) in _UTILITY_NAMES:
        if tagset & {"movement", "travel", "blink"}:
            return "movement"
        return "utility"
    if tagset & {"minion", "golem"}:
        return "minion"
    if "totem" in tagset:
        return "totem"
    if tagset & {"trap", "mine"}:
        return "trap"
    if tagset & {"duration"} and tagset & {"fire", "cold", "chaos", "physical", "dot"}:
        return "dot"
    if "bow" in tagset or ("projectile" in tagset and "attack" in tagset):
        return "bow"
    if "attack" in tagset:
        return "melee"
    if "spell" in tagset:
        return "spell"
    return "other"


def _damage_types(tags: tuple[str, ...]) -> list[str]:
    out = []
    for tag in tags:
        if tag in _DAMAGE_TYPES and _DAMAGE_TYPES[tag] not in out:
            out.append(_DAMAGE_TYPES[tag])
    return out


def _infer_style(name: str, name_ko: str, tags: tuple[str, ...], category: str,
                 deps: dict, game: str) -> Style:
    tagset = set(tags)
    if category == "totem" or category == "trap":
        control = "투버튼"
        mapping = "설치한 뒤 위치를 잡아 딜합니다. 설치·유인이 한 번 더 필요합니다."
        bossing = "미리 설치해 두면 보스전 단일 딜이 강합니다."
    elif category == "minion":
        control = "투버튼"
        mapping = "소환수를 유지하면서 함께 이동합니다."
        bossing = "소환수 딜이 자동으로 들어가 편합니다."
    elif tagset & {"channelling"}:
        control = "콤보형"
        mapping = "채널링으로 딜을 쌓고, 이동·보조 기술을 번갈아 씁니다."
        bossing = "채널링을 유지할 수 있는 자리를 잡아야 합니다."
    elif tagset & {"trigger"} or "duration" in tagset and tagset & {"area", "projectile"}:
        control = "콤보형"
        mapping = "먼저 깔아 두는 기술과 함께 굴립니다."
        bossing = "설치·폭발 순서를 지키면 딜이 나옵니다."
    else:
        control = "원버튼"
        mapping = "주력 기술 하나로 정리하고 이동기·방어기만 곁들입니다."
        bossing = "보스에게 붙어(또는 사거리를 맞춰) 계속 넣습니다."

    types = _damage_types(tags)
    if category == "utility":
        difficulty, cost = "쉬움", "저자본"
    elif category in {"minion", "totem", "trap"}:
        difficulty, cost = "보통", "중자본"
    else:
        difficulty, cost = "쉬움" if tagset & {"projectile", "spell", "area"} else "보통", "중자본"

    summary_bits = [f"{name_ko}"]
    if types:
        summary_bits.append(f"{'/'.join(types)} 피해")
    summary_bits.append(CATEGORY_LABELS.get(category, "기타").lower())
    summary = " · ".join(summary_bits) + (" — 검증 스타터 데이터가 없어 젬 태그로 정리한 추론입니다."
                                         if not deps else "")

    red_flags: list[str] = []
    if "channelling" in tagset:
        red_flags.append("채널링 중에는 이동이 느려집니다.")
    if "vaal" in tagset:
        red_flags.append("바알 스킬은 영혼 충전이 필요해 아무 때나 쓸 수 없습니다.")
    if category == "minion":
        red_flags.append("소환수 젬 레벨과 생명력 유지에 투자가 필요합니다.")
    if category in {"totem", "trap"}:
        red_flags.append("설치물이 파괴되면 다시 깔아야 합니다.")
    if not red_flags:
        red_flags.append("검증 스타터가 없어 실제 난이도·비용은 플레이해 봐야 확인됩니다.")

    return Style(control=control, mapping=mapping, bossing=bossing, difficulty=difficulty,
                 cost=cost, summary=summary, red_flags=red_flags, basis="추론")


def _mk_deps(game: str, skill_name: str) -> tuple[list[Dependency], list[dict], bool]:
    payload = _deps_payload().get("skills", {})
    row = payload.get(f"{game}:{skill_name}") or {}
    builds = row.get("builds") or []
    total = max(1, len(builds))
    deps: list[Dependency] = []

    def add(kind: str, name: str, count: int, core: bool, basis: str) -> None:
        if not name:
            return
        deps.append(Dependency(kind=kind, name=name,
                               name_ko=korean.translate_name(game, name) or name,
                               count=count, total=len(builds) or 0, core=core, basis=basis))

    for name, count in (row.get("supports") or {}).items():
        add("support", name, count, count >= max(2, total), "검증 스타터 링크")
    for name, count in (row.get("uniques") or {}).items():
        core = count >= max(2, total)
        add("unique", name, count, core, "검증 스타터 장비")
    for name, count in (row.get("keystones") or {}).items():
        add("keystone", name, count, count >= max(2, total), "검증 스타터 패시브")
    return deps, builds, bool(builds)


_TAG_KO = {
    "melee": "근접", "strike": "타격", "projectile": "투사체", "bow": "활",
    "minion": "소환수", "totem": "토템", "trap": "함정", "mine": "지뢰",
    "spell": "주문", "channelling": "채널링", "aura": "오라", "link": "연결",
    "attack": "공격", "area": "광역", "duration": "지속시간", "critical": "치명타",
}


def _rule_ascendancies(tags: tuple[str, ...], category: str,
                       game: str = datafiles.GAME_POE1) -> tuple[list[str], str]:
    """젬 태그로 전직 후보를 고른다. 태그만으로 부족하면 분류로 보완한다."""
    tagset = set(tags)
    if game == datafiles.GAME_POE2:
        if "minion" in tagset:
            return ["Infernalist", "Blood Mage"], "소환수"
        if category == "spell" or "spell" in tagset:
            return ["Stormweaver", "Chronomancer"], "주문"
        if category in {"bow", "trap", "other"} and tagset & {"projectile", "ammunition"}:
            return ["Witchhunter", "Deadeye"], "투사체·석궁"
        if category == "melee" or tagset & {"melee", "strike"}:
            return ["Martial Artist", "Invoker"], "근접"
        return [], ""
    for wanted, cands in _RULE_ASCENDANCIES:
        if tagset & wanted:
            labels = ", ".join(_TAG_KO.get(t, t) for t in sorted(tagset & wanted))
            return cands, f"젬 태그({labels})"
    if category == "spell" or "spell" in tagset:
        for dmg in ("fire", "cold", "lightning", "chaos", "physical"):
            if dmg in tagset:
                return _SPELL_ASCENDANCIES[dmg], f"주문·{_DAMAGE_TYPES.get(dmg, dmg)} 피해"
        return ["Inquisitor", "Elementalist"], "주문"
    if category == "melee" or tagset & {"melee", "strike"}:
        return _MELEE_ASCENDANCIES, "근접 공격"
    if category == "bow":
        return ["Deadeye", "Pathfinder"], "활·투척 공격"
    return _ATTR_ASCENDANCIES.get(_attribute(tags), []), "기본 능력치"


def _curated_for(game: str, name: str) -> dict:
    table = _CURATED_POE2 if game == datafiles.GAME_POE2 else _CURATED
    if name in table:
        return table[name]
    key = naming.norm(name)
    for raw, value in table.items():
        if naming.norm(raw) == key:
            return value
    return {}


def get_skill(game: str, name: str) -> Skill | None:
    """영문·한글 이름 어느 쪽으로도 스킬을 찾는다."""
    key_game = datafiles.normalize_game(game)
    target = naming.norm(name)
    for skill in all_skills(key_game):
        if skill.key == target or naming.norm(skill.name_ko) == target:
            return skill
    return None


@lru_cache(maxsize=4)
def all_skills(game: str) -> list[Skill]:
    key_game = datafiles.normalize_game(game)
    actives: dict[str, list[str]] = (_gem_data(key_game).get("actives") or {})
    payload = _deps_payload().get("skills", {})
    out: list[Skill] = []
    for name, tag_list in actives.items():
        tags = tuple(tag_list or [])
        curated = _curated_for(key_game, name)
        category = curated.get("category") or _category(tags, name)
        name_ko = korean.translate_name(key_game, name) or name
        deps_row = payload.get(f"{key_game}:{name}") or {}
        deps, builds, verified = _mk_deps(key_game, name)

        if curated:
            style = Style(
                control=curated.get("control", ""),
                mapping=curated.get("mapping", ""),
                bossing=curated.get("bossing", ""),
                difficulty=curated.get("difficulty", "보통"),
                cost=curated.get("cost", "중자본"),
                summary=curated.get("summary", ""),
                red_flags=list(curated.get("red_flags") or []),
                basis="검증" if verified else "정리",
            )
        else:
            style = _infer_style(name, name_ko, tags, category, deps_row, key_game)

        # 전직 추천: ① 검증 스타터 ② 손으로 정리한 추천 ③ 젬 태그 추론
        seen_asc: set[str] = set()
        asc_picks: list[AscendancyPick] = []
        rule_names, rule_basis = _rule_ascendancies(tags, category, key_game)

        def pick(raw: str, reason: str, basis: str) -> None:
            name_ = raw.removesuffix("P2")
            if not name_ or name_ in seen_asc:
                return
            seen_asc.add(name_)
            asc_picks.append(AscendancyPick(
                name=name_,
                name_ko=korean.translate_name(key_game, name_) or name_,
                reason=reason, basis=basis,
            ))

        if key_game == datafiles.GAME_POE1:
            for asc, count in (deps_row.get("ascendancies") or {}).items():
                pick(asc, f"검증 스타터 {count}종이 이 전직으로 이 스킬을 굴립니다.", "검증")
        for raw_asc, reason in curated.get("asc") or []:
            pick(raw_asc, reason, "정리")
        for asc in rule_names:
            reason = _ASCENDANCY_REASON.get(asc, "")
            pick(asc, f"{rule_basis} 기준 추천" + (f" — {reason}" if reason else ""), "추론")
        asc_picks = asc_picks[:2]

        # 검증 링크가 없는 스킬은 피해 유형별 보조 젬 후보를 '추천'으로 붙인다(의존성 아님).
        if not deps:
            hints: list[str] = []
            for tag in tags:
                for candidate in _SUPPORT_HINTS.get(tag, []):
                    if candidate not in hints:
                        hints.append(candidate)
            for candidate in hints[:4]:
                deps.append(Dependency(kind="support", name=candidate,
                                       name_ko=korean.translate_name(key_game, candidate) or candidate,
                                       count=0, total=0, core=False, basis="일반 추천"))

        out.append(Skill(
            name=name, name_ko=name_ko, game=key_game, tags=tags,
            category=category, category_label=CATEGORY_LABELS.get(category, "기타"),
            damage_types=_damage_types(tags), attribute=_attribute(tags),
            style=style, ascendancies=asc_picks, dependencies=deps,
            builds=builds, has_verified_build=verified,
        ))
    out.sort(key=lambda s: (CATEGORY_ORDER.index(s.category) if s.category in CATEGORY_ORDER else 99,
                            s.name_ko))
    return out


def similar(game: str, name: str, limit: int = 4) -> list[dict]:
    """같은 분류·같은 피해 유형의 다른 스킬(2단계 카드의 '비슷한 대안')."""
    me = get_skill(game, name)
    if me is None:
        return []
    scored: list[tuple[int, Skill]] = []
    for other in all_skills(datafiles.normalize_game(game)):
        if other.key == me.key:
            continue
        score = 0
        if other.category == me.category:
            score += 3
        score += 2 * len(set(other.damage_types) & set(me.damage_types))
        if other.has_verified_build:
            score += 1
        if score:
            scored.append((score, other))
    scored.sort(key=lambda item: (-item[0], item[1].name_ko))
    return [{"name": s.name, "name_ko": s.name_ko, "category_label": s.category_label,
             "control": s.style.control, "verified": s.has_verified_build}
            for _, s in scored[:limit]]


def stats(game: str) -> dict:
    rows = all_skills(datafiles.normalize_game(game))
    by_category: dict[str, int] = {}
    for row in rows:
        by_category[row.category] = by_category.get(row.category, 0) + 1
    return {
        "total": len(rows),
        "verified": len([r for r in rows if r.has_verified_build]),
        "by_category": [
            {"key": key, "label": CATEGORY_LABELS[key], "count": by_category.get(key, 0)}
            for key in CATEGORY_ORDER if by_category.get(key)
        ],
    }
