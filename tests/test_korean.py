"""게임 용어 한국어화(korean.py · guide 아이템 번역) 테스트.

사전은 kor-patch v2.0.3 표시 문자열(exact/templates)과 poedb 줄 단위 대조분을 쓴다.
번역이 없으면 영문을 그대로 두고, 없는 이름을 지어내지 않는지까지 확인한다.
"""
from __future__ import annotations

from poe_checker import datafiles, guide, korean, library


def test_shape_turns_numbers_into_placeholders():
    key, numbers = korean.shape("+125 to maximum Life")
    assert key == "#tomaximumLife"
    assert numbers == ["+125"]
    # 범위·소수(로캘 쉼표)도 한 토큰으로 본다
    key, numbers = korean.shape("Minions deal 18 to 25 additional Chaos Damage")
    assert key == "Minionsdeal#additionalChaosDamage"
    assert numbers == ["18-25"]
    key, numbers = korean.shape("Recovers 1176 Life over 1,50 Seconds")
    assert numbers == ["1176", "1.50"]


def test_mods_translate_from_kor_patch_dictionary():
    assert korean.translate("poe1", "+125 to maximum Life") == "생명력 최대치 +125"
    assert korean.translate("poe1", "+36% to Fire Resistance") == "화염 저항 +36%"
    assert korean.translate("poe1", "Minions deal 18 to 25 additional Chaos Damage") == (
        "소환수가 주는 카오스 피해 18-25 추가"
    )
    assert korean.translate("poe1", "Has 1 Abyssal Socket") == "심연 홈 1개 보유"
    # v2.0.3 에서 교정된 정식 명칭을 그대로 쓴다
    assert korean.translate("poe1", "Enfeeble") == "쇠약화"
    assert korean.translate("poe1", "Arcane Surge") == "비전 쇄도 보조"


def test_item_properties_and_flags():
    assert korean.translate("poe1", "Energy Shield: 107") == "에너지 보호막: 107"
    assert korean.translate("poe1", "Armour: 296") == "방어도: 296"
    assert korean.translate("poe1", "Sockets: B-B-B") == "홈: B-B-B"
    assert korean.translate("poe1", "Corrupted") == "타락"
    assert korean.translate("poe1", "Allocates Disciple of the Unyielding") == "완고한 신봉자 할당"


def test_slot_labels():
    assert korean.slot_label("Body Armour") == "갑옷"
    assert korean.slot_label("Belt Abyssal Socket 1") == "허리띠 심연 소켓 1"
    assert korean.slot_label("Weapon 1 Swap") == "무기 1(교체)"


def test_unknown_text_returns_empty_instead_of_inventing():
    assert korean.translate("poe1", "Comet of the New Season") == ""
    assert korean.translate_name("poe1", "Comet of the New Season") == ""
    # 이미 한국어면 그대로 둔다
    assert korean.translate("poe1", "내가 쓴 메모") == "내가 쓴 메모"


def test_poe2_names_fall_back_to_poe1_dictionary():
    # PoE2 빌드에 들어온 PoE1 이름(사전이 한쪽에만 있어도 영문으로 두지 않는다)
    assert korean.translate_name("poe2", "Convocation") == korean.translate("poe1", "Convocation")
    assert korean.translate_name("poe1", "Convocation") == "소집"


def test_find_base_inside_magic_item_name():
    base, korean_name = korean.find_base("poe1", "Seething Divine Life Flask of Alleviation")
    assert base == "Divine Life Flask"
    assert korean_name == "신성한 생명력 플라스크"


def test_guide_item_card_is_korean(tmp_path):
    lib = library.BuildLibrary.load(tmp_path / "library.json")
    build = lib.get("poison-holy-relic-necro")
    made = guide.build_guide(build)
    items = [item for item_set in made.item_sets for item in item_set.items]
    dialla = next(item for item in items if item.name == "Dialla's Malefaction")
    assert dialla.name_ko == "디알라의 악행"
    assert dialla.base_ko == "현자의 로브"
    assert dialla.title == "디알라의 악행"
    assert dialla.subtitle == "현자의 로브"
    assert any("빨간 홈에 장착된 젬 레벨" in mod for mod in dialla.key_mods)
    payload = dialla.to_dict()
    for key in ("name_ko", "base_ko", "slot_ko", "properties_ko", "key_mods_ko", "flags_ko"):
        assert key in payload
    # 방어도·에너지 보호막 같은 속성도 한국어로
    assert any(line.startswith("에너지 보호막") for line in dialla.properties_ko_display)


def test_magic_flask_names_use_korean_base(tmp_path):
    lib = library.BuildLibrary.load(tmp_path / "library.json")
    made = guide.build_guide(lib.get("rf-chieftain-current"))
    flasks = [item for item_set in made.item_sets for item in item_set.items if item.kind == "flask"]
    assert flasks
    for flask in flasks:
        if flask.name.lower().startswith(("seething", "saturated", "bubbling")):
            assert korean.has_hangul(flask.title), flask.name


def test_guide_payload_has_korean_class_and_gems(tmp_path):
    lib = library.BuildLibrary.load(tmp_path / "library.json")
    made = guide.build_guide(lib.get("rf-chieftain-current"))
    payload = made.to_dict()
    assert payload["class_ko"] == "머라우더"
    assert payload["ascendancy_ko"] == "치프틴"
    link = payload["skill_sets"][0]["links"][0]
    assert link["slot_ko"]  # 갑옷·장화 같은 한국어 슬롯 이름
    assert all(gem["korean"] for gem in link["gems"] if gem["name"])


def test_export_html_is_korean(tmp_path):
    lib = library.BuildLibrary.load(tmp_path / "library.json")
    made = guide.build_guide(lib.get("rf-chieftain-current"))
    html = guide.render_html(made)
    assert "정의의 화염" in html or "제물의 작열 광선" in html
    assert "디알라의" not in html  # 이 빌드에는 없다
    text = guide.render_text(made)
    assert "[장비 세트]" in text
    assert "갑옷" in text


def test_shape_handles_signed_ranges_and_decimal_comma():
    # 범위 앞에 부호가 붙은 표기(`+(-15-15)%`)도 숫자 한 토큰으로 본다
    key, numbers = korean.shape("+(-15-15)% to all Elemental Resistances")
    assert key == "#%toallElementalResistances"
    assert numbers == ["+(-15-15)"]
    key, numbers = korean.shape("(27-30)% increased Attack Speed while a Rare or Unique Enemy is Nearby")
    assert numbers == ["(27-30)"]
    # 로캘 쉼표 소수는 마침표로 되돌려 넣는다
    key, numbers = korean.shape("Inflicts Mana Burn every 0,96 Seconds")
    assert numbers == ["0.96"]


def test_verified_dictionary_fills_kor_patch_gaps():
    # poedb/poe2db 페이지와 대조해 넣은 보충 표기
    assert korean.translate("poe1", "Recovers 612 Mana over 7 Seconds") == "7초 동안 612 마나 회복"
    assert korean.translate("poe1", "+48% lightning resistance") == "번개 저항 +48%"
    assert korean.translate("poe1", "Grants Level 10 Enduring Cry Skill") == "10레벨 인내의 함성 부여"
    assert korean.translate("poe1", "Maelstrom Staff") == "마엘스트롬 지팡이"
    assert korean.translate("poe2", "Oisin's Oath") == "오이신의 서약"
    assert korean.translate("poe2", "Verisium Cuffs") == "베리시움 수갑"
    # 부호가 겹치지 않는다(`+%1` 자리에 `+40` 이 들어와도 `++40` 이 아니다)
    assert korean.translate("poe2", "+10% to all Elemental Resistances per Socket filled") == (
        "채운 홈 하나당 모든 원소 저항 +10%"
    )
    assert korean.translate("poe1", "+(-15-15)% to all Elemental Resistances") == (
        "모든 원소 저항 +(-15-15)%"
    )
