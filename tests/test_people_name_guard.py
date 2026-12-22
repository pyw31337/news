import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts', 'people'))
from name_guard import not_a_person
ok = True
def check(label, cond):
    global ok; print(('PASS' if cond else 'FAIL') + ' - ' + label); ok = ok and cond
for w in ['원주시', '고양시', '금천구', '전북대', '남편과', '민지는', '한마디', '선거법', '공수처', '반도체', '강화에']:
    check('사람 이름 아님: ' + w, not_a_person(w))
for n in ['유승훈', '한혜선', '손성애', '곽수헌', '차학경', '최원일', '강성은', '김민성', '이지한']:
    check('실제 이름은 통과: ' + n, not not_a_person(n))
sys.exit(0 if ok else 1)
