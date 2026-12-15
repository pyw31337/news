"""가족 관계 방향·관계 클래스 정규화.

입력 관례: edge(a, b, sub)에서 sub는 a를 기준으로 본 b의 역할이다.
  - 윤석열 --father--> 윤기중 : b(윤기중)가 a(윤석열)의 아버지
  - 윤기중 --child--> 윤석열 : b(윤석열)가 a(윤기중)의 자녀
정규형(canonical): 부모-자녀는 a=부모, b=자녀, sub=father/mother/parent.
배우자·형제·일반 가족은 대칭이라 (a, b) 정렬 + sub를 클래스명으로 통일한다.
이렇게 해야 father 행과 child 행이 같은 관계 클래스로 dedup된다.
과거에는 (a, b)를 무조건 정렬해 방향이 소실됐고, 같은 쌍에 father/child
행이 따로 남아 499쌍 이상 중복됐다.
"""

PARENT_SUBS = {'father', 'mother', 'parent'}
CHILD_SUBS = {'child', 'son', 'daughter'}
SPOUSE_SUBS = {'spouse', 'husband', 'wife'}
SIBLING_SUBS = {
    'sibling', 'brother', 'sister',
    'elder_brother', 'elder_sister', 'younger_brother', 'younger_sister',
    'elder_sibling', 'younger_sibling',
}
GENERIC_SUBS = {'relative', 'family', ''}
DIRECTIONAL_SUBS = PARENT_SUBS | CHILD_SUBS

# data 브랜치 families.json(curated)에 잘못 적힌 QID 4건 교정.
# 이름 기준 실제 Wikidata 항목으로 확인한 값이다.
CURATED_QID_FIX = {
    'wd:Q111181878': 'wd:Q107805133',  # 김건희
    'wd:Q121503786': 'wd:Q111175072',  # 윤기중
    'wd:Q29961633': 'wd:Q29881198',    # 김정숙
    'wd:Q30948950': 'wd:Q74499817',    # 문준용
}


def fix_curated_id(pid):
    """curated 가족 id의 잘못된 QID를 교정한다. 그 외 id는 그대로."""
    return CURATED_QID_FIX.get(pid, pid)


def relation_class(sub):
    """dedup 단위인 관계 클래스. father/mother/parent/child는 한 클래스."""
    sub = sub or ''
    if sub in PARENT_SUBS or sub in CHILD_SUBS:
        return 'parent_child'
    if sub in SPOUSE_SUBS:
        return 'spouse'
    if sub in SIBLING_SUBS:
        return 'sibling'
    if sub in GENERIC_SUBS:
        return 'relative'
    return sub


def canonical_edge(a, b, sub):
    """(a, b, sub=b의 역할) -> 방향을 보존한 정규형 (a, b, sub).

    부모-자녀: a=부모, b=자녀, sub=부모 역할(father/mother/parent).
    child 입력은 부모 성별을 모르므로 parent로 두고, father/mother
    증거가 합쳐지면 better_sub가 승격한다(추측 금지).
    대칭 관계: 정렬 + 클래스명. 그 외 방향성 관계: 순서 그대로 보존.
    """
    sub = sub or ''
    if sub in ('father', 'mother', 'parent'):
        return b, a, sub
    if sub in CHILD_SUBS:
        return a, b, 'parent'
    cls = relation_class(sub)
    if cls in ('spouse', 'sibling', 'relative'):
        x, y = sorted((a, b))
        return x, y, cls
    return a, b, sub


def class_key(a, b, t, sub):
    """관계 클래스 단위 dedup 키. 가족은 무순서 쌍+클래스, 그 외는 방향 유지."""
    if t == 'family':
        x, y = sorted((a, b))
        return (x, y, t, relation_class(sub))
    return (a, b, t, sub or '')


_SPECIFICITY = {'father': 4, 'mother': 4, 'parent': 3, 'spouse': 3,
                'sibling': 3, 'relative': 1, '': 0}


def better_sub(old, new):
    """같은 클래스 행을 합칠 때 더 구체적인 sub를 남긴다."""
    if _SPECIFICITY.get(new, 2) > _SPECIFICITY.get(old, 2):
        return new
    return old


def inverse_sub(sub):
    """반대쪽에서 본 역할. 부모 성별은 자녀 쪽 증거만으로 추측하지 않는다."""
    if sub in PARENT_SUBS:
        return 'child'
    if sub in CHILD_SUBS:
        return 'parent'
    if sub in SPOUSE_SUBS:
        return 'spouse'
    if sub in SIBLING_SUBS:
        return 'sibling'
    if sub in GENERIC_SUBS:
        return 'relative'
    return sub


def _src_subject(src):
    if src and 'wikidata.org/wiki/Q' in src:
        return 'wd:' + src.rsplit('/', 1)[-1]
    return None


def viewer_sub(a, b, sub, viewer, src='', canonical=False):
    """번들용 viewer-relative sub: viewer를 기준으로 본 상대의 역할.

    canonical=True인 정규형 행은 끝점 방향(a=부모)이 곧 근거다.
    레거시 행(정렬돼 방향 소실)은 src 주체가 끝점일 때만 방향을
    복원하고, 복원 불가하면 추측하지 않고 generic(relative)으로 강등한다.
    재수집(edges 재생성)되면 정규형 행으로 교체된다.
    """
    sub = sub or ''
    if viewer not in (a, b):
        return 'relative' if relation_class(sub) == 'parent_child' else sub
    if relation_class(sub) != 'parent_child':
        return relation_class(sub) if sub in SPOUSE_SUBS | SIBLING_SUBS | GENERIC_SUBS else sub
    if canonical:
        # 정규형: a=부모, b=자녀, sub=부모 역할
        return sub if viewer == b else 'child'
    subj = _src_subject(src)
    if subj in (a, b):
        # 레거시: sub는 src 주체를 기준으로 본 상대의 역할이었다
        return sub if viewer == subj else inverse_sub(sub)
    return 'relative'


def guard_bundles(bundles):
    """번들 전수 가드(shadow): 가족 행 중복·잘못된 curated QID·미지 sub 집계.

    bundles: {cid: bundle} 또는 bundle iterable. 위반 목록을 반환만 하고
    예외를 던지지 않는다(shadow 연결: 로그로만 남기고 배포는 막지 않음).
    """
    items = bundles.items() if isinstance(bundles, dict) else enumerate(bundles)
    known = PARENT_SUBS | CHILD_SUBS | SPOUSE_SUBS | SIBLING_SUBS | GENERIC_SUBS
    problems = []
    for cid, bundle in items:
        seen = {}
        for row in (bundle or {}).get('rel') or []:
            if len(row) < 3 or row[1] != 'family':
                continue
            other, sub = row[0], row[2] or ''
            if other in CURATED_QID_FIX:
                problems.append((cid, other, 'curated_qid', sub))
            if sub not in known:
                problems.append((cid, other, 'unknown_sub', sub))
            key = (other, relation_class(sub))
            if key in seen:
                problems.append((cid, other, 'dup_class', sub))
            seen[key] = sub
    return problems
