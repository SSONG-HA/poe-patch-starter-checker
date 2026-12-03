"""초보 함정 경고 배지 — 스타터 카드 겉면에 바로 보이는 한 줄짜리 경고·장점 표시.

데이터 근거
  · `data/starter_profiles.json`  : ease(편한 조작)·budget(저자본)·tankiness(탱킹) 1~5
  · `ceiling.PLANS` (ceiling.json): mode(same/keep/swap/respec/reroll)와 필수 고유템(plan.core)

카드 겉면에 그대로 붙는다 — 대시보드 추천 카드·시즌 아카이브 카드·가이드 목록.
배지 문장은 전부 한국어로 쓴다(도구 이름 약어 PoB 등은 예외).
"""
from __future__ import annotations

# 고정 배지 정의 — label/tone/tip 은 화면에 그대로 나간다.
_EASY = {
    "key": "easy", "label": "원버튼·쉬움", "tone": "good",
    "tip": "편한 조작 4점 이상 — 주력기를 누르고 있거나 소환수·토템처럼 손이 거의 필요 없는 스타터입니다.",
}
_HARD = {
    "key": "hard", "label": "조작 어려움", "tone": "warn",
    "tip": "편한 조작 2점 이하 — 이동·재배치·스킬 전환이 잦아 초보가 손이 바쁜 스타터입니다.",
}
_TANK = {
    "key": "tank", "label": "튼튼함", "tone": "good",
    "tip": "탱킹 4점 이상 — 생존력이 두터워 패치나 맵에서 갑자기 죽을 일이 적습니다.",
}
_SWAP = {
    "key": "swap", "label": "스왑 필요", "tone": "info",
    "tip": "같은 전직에서 주력 스킬·장비를 갈아타야 하는 전환형 — 중간에 젬을 다시 사고 홈을 다시 맞춥니다.",
}
_CHANGE = {
    "key": "change", "label": "전직 변경 필요", "tone": "info",
    "tip": "고점까지 가려면 전직(랩)을 바꿔야 합니다 — 같은 캐릭터 재수행 또는 새 캐릭터 경로.",
}
_CORE = {
    "key": "core", "label": "필수 고유템 있음", "tone": "warn",
    "tip": "전환·완성에 필수인 고유 아이템이 있습니다 — 가격이 오르면 자본 계획이 달라집니다.",
}


def badges_for(*, ease: int = 3, tankiness: int = 3, plan: dict | None = None) -> list[dict]:
    """적합도 점수와 고점 플랜에서 카드 겉면 배지 목록을 만든다."""
    mode = (plan or {}).get("mode") or ""
    core = (plan or {}).get("core") or []
    out: list[dict] = []
    if ease >= 4:
        out.append(dict(_EASY))
    if ease <= 2:
        out.append(dict(_HARD))
    if tankiness >= 4:
        out.append(dict(_TANK))
    if mode == "swap":
        out.append(dict(_SWAP))
    elif mode in ("respec", "reroll"):
        out.append(dict(_CHANGE))
    if core:
        out.append(dict(_CORE))
    return out


def badges_for_build(build_id: str, *, plan: dict | None = None) -> list[dict]:
    """빌드 id 로 배지를 만든다 — 큐레이션 프로필 + (없으면) 전달받은 플랜을 근거로."""
    from . import recommend  # 순환 import 방지

    fit = recommend.load_profiles().get(build_id)
    plan = plan or (fit.plan if fit else {})
    if fit is not None:
        return badges_for(ease=fit.ease, tankiness=fit.tankiness, plan=plan)
    return badges_for(plan=plan)
