"""v3.1.1 — 한국어 카드 · 적 디버프 판정 · 빈 카드 필터.

송정우 님 피드백(2026-12-04 실제 사용 스크린샷):
1. 카드가 영문 원문만 보여 읽기 어렵다 → 패치 변경을 한국어로 먼저 보여 준다.
2. `Void Beacon -8% → -15%`(적 저항)를 ⚠️ 너프로 오판한다 → 🔥 버프.
"""
from __future__ import annotations

import pytest

from poe_checker import deltas, korean, patchnotes, patch_ko, wizard

OCCULTIST_TEXT = """Content Update 3.30.0 Patch Notes
=================================

Ascendancy
- The Occultist's Withering Presence Notable Passive Skill now grants Nearby Hindered Enemies deal 15% reduced Damage over Time.
- The Occultist's Profane Bloom Notable Passive Skill now grants Cursed Enemies you or your Minions Kill have a 50% chance to Explode, dealing a quarter of their maximum Life as Chaos Damage (previously 20%).
- The Occultist's Void Beacon Notable Passive Skill now grants Nearby Enemies have -15% to Cold and Chaos Resistance (previously -8%).

Skills
Righteous Fire
- Now deals 39.7 base Fire Damage per second at gem level 1 (previously 49.4).
- Mana Cost reduced from 14 to 11.
"""


def _scan(text: str = OCCULTIST_TEXT) -> wizard.PatchScan:
    notes = patchnotes.parse_patch_notes(text, title="Content Update 3.30.0", game="poe1")
    return wizard.scan_patch(notes, game="poe1")


def _change(scan: wizard.PatchScan, name: str) -> wizard.Change:
    for change in scan.changes:
        if change.name == name:
            return change
    raise AssertionError(f"{name} 변경을 찾지 못했습니다: {[c.name for c in scan.changes]}")


# ---------------------------------------------------------------- 판정 정확도

def test_void_beacon_is_buff_not_nerf():
    scan = _scan()
    change = _change(scan, "Void Beacon")
    assert change.badge == wizard.BADGE_BUFF
    assert change.direction == "buff"
    assert any("저항" in line and "-15" in line for line in change.summary_ko)


def test_profane_bloom_stays_buff():
    change = _change(_scan(), "Profane Bloom")
    assert change.badge == wizard.BADGE_BUFF


def test_enemy_resistance_smaller_debuff_is_nerf():
    (delta,) = deltas.deltas_from_line(
        "Nearby Enemies have -20% to all Elemental Resistances (previously -25%)."
    )
    assert delta.enemies is True
    assert delta.direction == "nerf"


def test_enemies_take_more_damage_is_buff():
    (delta,) = deltas.deltas_from_line("Enemies take 20% increased Damage (previously 15%).")
    assert delta.metric == "damage taken"
    assert delta.direction == "buff"


def test_enemy_damage_reduction_is_buff():
    (delta,) = deltas.deltas_from_line(
        "Nearby Hindered Enemies deal 15% reduced Damage over Time (previously 10%)."
    )
    assert delta.enemies is True
    assert delta.direction == "buff"


@pytest.mark.parametrize("line,metric", [
    ("Mana Cost reduced from 12 to 9.", "mana cost"),
    ("Now has a cooldown of 0.3 seconds (previously 0.4 seconds).", "cooldown"),
    ("Now grants 25% increased Mana Reservation Efficiency (previously 20%).",
     "reservation efficiency"),
])
def test_lower_is_better_metrics_are_buff(line: str, metric: str):
    (delta,) = deltas.deltas_from_line(line)
    assert delta.metric == metric
    assert delta.direction == "buff"


def test_increased_reservation_is_nerf():
    (delta,) = deltas.deltas_from_line("Now grants 20% increased Mana Reservation (previously 15%).")
    assert delta.metric == "reservation"
    assert delta.direction == "nerf"


def test_self_damage_taken_down_is_buff():
    (delta,) = deltas.deltas_from_line(
        "The Saboteur's Born in the Shadows Notable Passive Skill now grants "
        "15% reduced Damage taken from Blinded Enemies (previously 10%)."
    )
    assert delta.direction == "buff"


# ---------------------------------------------------------------- 한국어 카드

def test_korean_summary_of_void_beacon():
    scan = _scan()
    change = _change(scan, "Void Beacon")
    assert change.summary_ko == ["주변 적 냉기·카오스 저항 -8% → -15%"]


def test_korean_sentence_of_void_beacon():
    line = ("The Occultist's Void Beacon Notable Passive Skill now grants "
            "Nearby Enemies have -15% to Cold and Chaos Resistance (previously -8%).")
    text = patch_ko.translate(line)
    assert text and korean.has_hangul(text)
    assert "저항" in text and "-15%" in text
    assert "The Occultist" not in text


def test_korean_sentence_uses_poedb_dictionary():
    line = "Nearby Hindered Enemies deal 15% reduced Damage over Time"
    text = patch_ko.translate(line)
    assert text and "지속 피해" in text


def test_delta_line_labels_enemy_resistance():
    (delta,) = deltas.deltas_from_line(
        "Nearby Enemies have -15% to Cold and Chaos Resistance (previously -8%)."
    )
    assert patch_ko.delta_line(delta) == "주변 적 냉기·카오스 저항 -8% → -15%"


def test_delta_line_keeps_seconds_and_percent_units():
    (cooldown,) = deltas.deltas_from_line(
        "Now has a cooldown of 0.3 seconds (previously 0.4 seconds).")
    assert "초" in patch_ko.delta_line(cooldown)
    (damage,) = deltas.deltas_from_line("Now grants 20% more Spell Damage (previously 30%).")
    text = patch_ko.delta_line(damage)
    assert "주문 피해" in text and "%" in text


def test_translate_refuses_unknown_sentence():
    # 구조를 모르는 문장은 반쯤 영어로 만들지 않고 빈 문자열을 돌려준다.
    assert patch_ko.translate("Zzz qqq wwww xxxx yyyy.") == ""


# ---------------------------------------------------------------- 카드 필터/배지

def test_all_ascendancy_hits_have_korean_summary():
    scan = _scan()
    for change in scan.changes:
        if change.kind == "ascendancy":
            assert change.summary_ko, f"{change.name} 한국어 요약 없음"
            assert any(korean.has_hangul(line) for line in change.summary_ko)


def test_indirect_hits_never_render_empty_cards():
    scan = _scan()
    skill = next(s for s in __import__("poe_checker.skilldb", fromlist=["x"]).all_skills("poe1")
                 if any(p.name == "Occultist" for p in s.ascendancies))
    payload = wizard.indirect_check(scan, skill)
    for hit in payload["hits"]:
        assert hit["summary_ko"] or hit["evidence"], f"빈 카드: {hit}"


def test_step1_payload_carries_evidence_ko():
    scan = _scan()
    payload = wizard.step1_payload(scan, "poe1")
    rows = [row for row in payload["groups"]["ascendancy"]]
    void = next(row for row in rows if "공허의 등불" in row["name_ko"])
    assert void["badge"] == wizard.BADGE_BUFF
    assert void["evidence_ko"] and korean.has_hangul(void["evidence_ko"][0])


# ------------------------------------------------ 실제 3.30.0 문장 회귀(오판 방지)

@pytest.mark.parametrize("line,metric,direction", [
    # 내가 받는 피해가 줄면 버프
    ("Take 75% less Damage over Time for 5 seconds (previously 50%).", "damage taken", "buff"),
    # 마나 연소율은 낮을수록 좋다
    ("Now has 50% less Mana Burn Rate (previously 30%).", "mana burn rate", "buff"),
    # 단어 중간의 `rate`(Penetrate)를 속도로 오인하지 않는다
    ("Penetrate 30% Elemental Resistances (previously 25%).", "resistance", "buff"),
    # 주문 피해 억제량은 높을수록 좋다
    ("Now has +20% to amount of Suppressed Spell Damage Prevented (previously +15%).",
     "suppressed spell damage prevented", "buff"),
])
def test_real_patch_lines_are_judged_right(line: str, metric: str, direction: str):
    (delta,) = deltas.deltas_from_line(line)
    assert delta.metric == metric
    assert delta.direction == direction


def test_multi_number_parenthetical_pairs_by_position():
    (delta,) = deltas.deltas_from_line(
        "Flasks gain 3 Charges every 3 seconds (previously 1 every 3 seconds).")
    assert delta.metric == "charges"
    assert (delta.old, delta.new) == (1.0, 3.0)
    assert delta.direction == "buff"


def test_unchanged_numbers_make_no_delta():
    # 문구만 바뀌고 숫자가 같으면 `50% → 50%` 같은 줄을 만들지 않는다
    assert deltas.deltas_from_line(
        "Now has 50% less Life Flask Recovery Rate (previously 50% less Life Recovery from Flasks)."
    ) == []


def test_no_longer_plus_now_grants_is_mixed():
    text = ("Ascendancy\n- The Pathfinder's Nature's Reprisal Notable Passive Skill no longer "
            "grants 35% increased Effect of Withered. It now grants 25% chance to inflict "
            "Withered for 2 seconds on Hit.\n")
    scan = _scan(text)
    change = _change(scan, "Nature's Reprisal")
    assert change.badge == wizard.BADGE_MIXED
    assert change.summary_ko and "위축" in change.summary_ko[0]
