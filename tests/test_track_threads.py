"""누적 추적 묶기와 묶음 사진 선택 검사."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts', 'v4'))
import track_threads as tt
import story_groups as sg


def _row(day, i, title, ents, kws, mentions=10):
    return (day, {'id': i, 'title': title, 'entities': ents, 'keywords': kws, 'mentions': mentions, 'presses': 5, 'url': 'https://x/' + i}, False)


def test_이어지는_사건은_하나로_묶인다():
    rows = [_row('2026-12-01', 'a', '조희대 탄핵 추진', ['조희대'], ['탄핵', '대법원장', '추진']),
            _row('2026-12-03', 'b', '조희대 탄핵안 발의', ['조희대'], ['탄핵', '대법원장', '발의']),
            _row('2026-12-02', 'c', '환율 급등', ['외환'], ['환율', '급등', '달러'])]
    rows += [_row('2025-%02d-%02d' % (1 + d % 12, 1 + d % 28), 'z%d' % d, '잡다한 기사 %d' % d, ['E%d' % d], ['K%da' % d, 'K%db' % d, 'K%dc' % d]) for d in range(1, 400)]
    th = tt.build(rows)['threads']
    jo = [t for t in th if '조희대' in t['title']]
    assert len(jo) == 1 and jo[0]['days'] == 2


def test_대표기사와_무관한_기사_사진은_쓰지_않는다():
    deny = {'contains': [], 'fingerprints': []}
    arts = [{'img': 'https://i/lead.jpg', 'press': 'A', 'title': '2040년 온실가스 80% 감축한다는 정부', 'q': 1},
            {'img': 'https://i/other.jpg', 'press': 'B', 'title': '글로벌 101개 기업 저탄소 제품 구매', 'q': 90}]
    out = sg.pick_photos(arts, deny, {}, {}, 'g1', '2040년 온실가스 80% 감축한다는 정부')
    assert [p['url'] for p in out] == ['https://i/lead.jpg']


def test_일반어만으로는_사건이_합쳐지지_않는다():
    rows = [_row('2026-12-01', 'a', '뉴욕증시 AI 랠리', ['뉴욕증시'], ['AI', '뉴욕증시']),
            _row('2026-12-03', 'b', '뉴욕증시 AI 조정', ['뉴욕증시'], ['AI', '뉴욕증시'])]
    rows += [_row('2025-%02d-%02d' % (1 + d % 12, 1 + d % 28), 'z%d' % d, '잡다한 기사 %d' % d, ['E%d' % d], ['K%da' % d, 'K%db' % d, 'K%dc' % d]) for d in range(1, 400)]
    th = tt.build(rows)['threads']
    assert not [t for t in th if '뉴욕증시' in t['title'] and t['days'] >= 2]

def test_same_event_grouped_by_title_tokens():
    rows = [('2026-12-15', {'id': 'a', 'title': '정청래 조희대 탄핵 촉구', 'entities': ['정청래'], 'keywords': ['정청래'], 'category': '정치', 'mentions': 5}, None), ('2026-12-16', {'id': 'b', 'title': '최민희 조희대 탄핵 추진', 'entities': ['최민희'], 'keywords': ['최민희'], 'category': '정치', 'mentions': 4}, None)]
    rows += [('2026-12-16', {'id': str(i), 'title': '개별소식%d' % i, 'entities': ['인물%d' % i], 'keywords': ['주제%d' % i], 'category': '사회', 'mentions': 1}, None) for i in range(220)]
    th = tt.build(rows)['threads']
    hit = [t for t in th if '조희대' in t['title']]
    assert len(hit) == 1 and hit[0]['days'] == 2 and hit[0]['cat'] == '정치'
def test_classify_topic():
    assert tt.classify_topic('교육부 수능 출제 오류 사과', '경제') == '사회'
    assert tt.classify_topic('젠슨황 엔비디아 GPU 발표', '') == '과학'
    assert tt.classify_topic('김혜경 영부인 일정', '') == '정치'
