import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts', 'people'))
from name_guard import not_a_person

NOT_PERSON = ['원주시', '고양시', '금천구', '전북대', '남편과', '민지는', '한마디', '선거법', '공수처', '반도체', '강화에']
PERSON = ['유승훈', '한혜선', '손성애', '곽수헌', '차학경', '최원일', '강성은', '김민성', '이지한']


def test_not_person():
    for w in NOT_PERSON:
        assert not_a_person(w), w


def test_real_names_pass():
    for n in PERSON:
        assert not not_a_person(n), n


if __name__ == '__main__':
    test_not_person(); test_real_names_pass(); print('ok')
