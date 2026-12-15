import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts', 'people'))

from family_rel import (  # noqa: E402
    canonical_edge, class_key, fix_curated_id, guard_bundles, viewer_sub,
)

YOON = 'wd:Q16090635'      # 윤석열
YOON_FATHER = 'wd:Q111175072'  # 윤기중
MOON = 'wd:Q21001'         # 문재인
MOON_SON = 'wd:Q74499817'  # 문준용


def test_father_and_child_dedup_to_one_class():
    # 윤석열의 아버지 윤기중 / 윤기중의 자녀 윤석열 = 같은 관계 클래스 1행
    a = canonical_edge(YOON, YOON_FATHER, 'father')
    b = canonical_edge(YOON_FATHER, YOON, 'child')
    assert a == (YOON_FATHER, YOON, 'father')
    assert b == (YOON_FATHER, YOON, 'parent')
    assert class_key(a[0], a[1], 'family', a[2]) == class_key(b[0], b[1], 'family', b[2])


def test_viewer_relative_canonical():
    assert viewer_sub(YOON_FATHER, YOON, 'father', YOON, canonical=True) == 'father'
    assert viewer_sub(YOON_FATHER, YOON, 'father', YOON_FATHER, canonical=True) == 'child'
    assert viewer_sub(MOON, MOON_SON, 'parent', MOON, canonical=True) == 'child'
    assert viewer_sub(MOON, MOON_SON, 'parent', MOON_SON, canonical=True) == 'parent'


def test_legacy_direction_restored_from_src_or_demoted():
    src = 'https://www.wikidata.org/wiki/Q16090635'
    # 레거시 정렬 행 + src 주체(윤석열)면 방향 복원
    assert viewer_sub(YOON, YOON_FATHER, 'father', YOON, src) == 'father'
    assert viewer_sub(YOON, YOON_FATHER, 'father', YOON_FATHER, src) == 'child'
    # src로 복원 불가하면 추측하지 않고 generic 강등
    assert viewer_sub(YOON, YOON_FATHER, 'father', YOON, '') == 'relative'
    assert viewer_sub(YOON, YOON_FATHER, 'child', YOON, 'https://example.com/x') == 'relative'


def test_symmetric_and_curated_qid_fix():
    assert canonical_edge('wd:Q2', 'wd:Q1', 'wife') == ('wd:Q1', 'wd:Q2', 'spouse')
    assert fix_curated_id('wd:Q111181878') == 'wd:Q107805133'  # 김건희
    assert fix_curated_id('wd:Q121503786') == 'wd:Q111175072'  # 윤기중
    assert fix_curated_id('wd:Q29961633') == 'wd:Q29881198'    # 김정숙
    assert fix_curated_id('wd:Q30948950') == 'wd:Q74499817'    # 문준용


def test_guard_bundles_shadow():
    bundles = {YOON: {'rel': [
        [YOON_FATHER, 'family', 'father', 0.9, '', 1],
        [YOON_FATHER, 'family', 'child', 0.9, '', 1],
        ['wd:Q111181878', 'family', 'spouse', 0.9, '', 1],
    ]}}
    kinds = {p[2] for p in guard_bundles(bundles)}
    assert kinds == {'dup_class', 'curated_qid'}
    assert guard_bundles({YOON: {'rel': [[YOON_FATHER, 'family', 'father', 0.9, '', 1]]}}) == []
