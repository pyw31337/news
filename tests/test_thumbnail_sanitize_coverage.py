"""같은 사건 중복 표본으로 clean_images 전후와 커버리지 분해 계측을 검증한다."""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import sanitize_today as ST
import measure_thumbnail_coverage as MTC

TITLE = '정부, 새 대책 발표'
IMG = 'https://img.example.com/press-photo.webp'


def _same_event_dup():
    # 같은 사건이 1·2위 이슈로 중복되고 정확한 보도사진을 공유하는 표본
    return {'date': '2026-12-23', 'issues': [
        {'id': 'rank1', 'title': TITLE, 'image': IMG, 'img_via': 'og',
         'gallery': [{'img': IMG, 'title': TITLE}],
         'sources': [{'title': TITLE, 'url': 'https://a.example.com/1',
                      'img': IMG, 'img_via': 'og'}]},
        {'id': 'rank2', 'title': TITLE, 'image': IMG, 'img_via': 'og',
         'gallery': [{'img': IMG, 'title': TITLE}],
         'sources': [{'title': TITLE, 'url': 'https://b.example.com/2',
                      'img': IMG, 'img_via': 'og'}]},
    ]}


def test_clean_images_keeps_same_title_shared_photo():
    d = _same_event_dup()
    before = copy.deepcopy(d)
    stats = ST.clean_images(d, deny=[])
    assert d == before  # 같은 제목 행끼리 겹치는 공유 사진은 지우지 않는다
    assert stats == {'cleared': 0, 'shared': 0, 'denylist': 0, 'placeholder': 0,
                     'kept_shared_same_title_urls': 1}


def test_clean_images_clears_unrelated_shared_and_img_via():
    d = _same_event_dup()
    d['issues'][1]['title'] = '전혀 다른 사건'
    for row in d['issues'][1]['gallery'] + d['issues'][1]['sources']:
        row['title'] = '전혀 다른 사건'
    stats = ST.clean_images(d, deny=[])
    assert stats['shared'] == stats['cleared'] == 6
    assert stats['kept_shared_same_title_urls'] == 0
    for iss in d['issues']:
        assert iss['image'] == '' and 'img_via' not in iss
        assert iss['gallery'] == []
        assert iss['sources'][0]['img'] == ''
        assert 'img_via' not in iss['sources'][0]


def test_clean_images_denylist_and_placeholder_beat_same_title():
    d = {'issues': [
        {'id': 'a', 'title': TITLE, 'sources': [
            {'title': TITLE, 'url': 'https://a.example.com/1',
             'img': 'https://img.example.com/deniedhash.webp', 'img_via': 'og'},
            {'title': TITLE, 'url': 'https://a.example.com/2',
             'img': 'https://img.example.com/ogtag/navernews.png', 'img_via': 'og'},
        ]},
        {'id': 'b', 'title': TITLE, 'sources': [
            {'title': TITLE, 'url': 'https://b.example.com/1',
             'img': 'https://img.example.com/deniedhash.webp', 'img_via': 'og'},
        ]},
    ]}
    stats = ST.clean_images(d, deny=['deniedhash'])
    assert stats['denylist'] == 2 and stats['placeholder'] == 1
    assert stats['shared'] == 0 and stats['cleared'] == 3
    for iss in d['issues']:
        for s in iss['sources']:
            assert s['img'] == '' and 'img_via' not in s


def _coverage_sample():
    return {
        'date': '2026-12-23',
        'issues': [{
            'id': 'rank1', 'title': TITLE,
            'sources': [
                {'title': TITLE, 'url': 'https://a.example.com/1', 'img': IMG},
                {'title': '사진 없음', 'url': 'https://a.example.com/2',
                 'img': '', 'img_via': 'og'},
            ],
            'timeline': [{'title': TITLE, 'url': 'https://a.example.com/1', 'img': IMG}],
            'flow': [{'date': '2026-12-23', 'items': [
                {'title': '흐름', 'url': 'https://a.example.com/3', 'img': ''}]}],
            'past': [{'title': '과거', 'url': 'https://a.example.com/4', 'img': IMG}],
        }],
        'entities': [{'name': '정부', 'timeline': [
            {'title': '인물', 'url': 'https://a.example.com/5', 'img': IMG}]}],
        'sections': {'politics': [
            {'title': '섹션', 'url': 'https://a.example.com/6', 'img': ''}]},
        'more': [{'title': '더보기', 'url': 'https://a.example.com/7', 'img': IMG}],
    }


def test_measure_detail_breakdown():
    d = MTC.measure_detail(_coverage_sample())
    # 기존 필드는 중복 포함 재귀 행 기준 유지
    assert (d['articles'], d['with_thumbnail']) == (8, 5)
    assert d['coverage_pct'] == 62.5
    assert MTC.measure(_coverage_sample()) == (8, 5)
    # 고유 URL 기준: a.example.com/1 중복 행은 한 번만
    assert d['unique_url'] == {'articles': 7, 'with_thumbnail': 4, 'coverage_pct': 57.14}
    assert d['empty_img_with_img_via'] == 1
    by = d['by_path']
    assert by['issues.sources']['articles'] == 2
    assert by['issues.sources']['with_thumbnail'] == 1
    assert by['issues.sources']['empty_img_with_img_via'] == 1
    for path in ('issues.timeline', 'issues.flow', 'issues.past',
                 'entities.timeline', 'sections', 'more'):
        assert by[path]['articles'] == 1, path
    assert by['issues.flow']['with_thumbnail'] == 0
    assert by['sections']['with_thumbnail'] == 0
    assert sum(v['articles'] for v in by.values()) == d['articles']
    assert sum(v['with_thumbnail'] for v in by.values()) == d['with_thumbnail']


def test_measure_main_appends_history_and_sanitize_stats(tmp_path, monkeypatch):
    today = tmp_path / 'today.json'
    today.write_text(json.dumps(_coverage_sample(), ensure_ascii=False), encoding='utf-8')
    (tmp_path / 'sanitize_images.json').write_text(
        json.dumps({'cleared': 3, 'shared': 1, 'denylist': 1, 'placeholder': 1,
                    'kept_shared_same_title_urls': 2}), encoding='utf-8')
    out = tmp_path / 'thumbnail_coverage.json'
    monkeypatch.setattr(sys, 'argv', ['measure_thumbnail_coverage.py',
                                      str(today), '--out', str(out)])
    MTC.main()
    MTC.main()  # 두 번째 측정은 이력에 append돼야 한다
    result = json.loads(out.read_text(encoding='utf-8'))
    assert result['articles'] == 8 and result['with_thumbnail'] == 5
    assert result['coverage_pct'] == 62.5
    assert result['by_path']['issues.sources']['articles'] == 2
    assert result['unique_url']['articles'] == 7
    assert result['empty_img_with_img_via'] == 1
    assert result['sanitize_images']['shared'] == 1
    assert result['sanitize_images']['kept_shared_same_title_urls'] == 2
    hist = tmp_path / 'thumbnail_coverage_history.jsonl'
    lines = hist.read_text(encoding='utf-8').strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[-1])['articles'] == 8


def test_thin_history_keeps_recent_and_one_per_old_day():
    rows = [json.dumps({'measured_at': f'2026-12-{d:02d}T{h:02d}:00:00', 'n': h})
            for d in (1, 2, 3) for h in range(24)]
    out = [json.loads(x) for x in MTC.thin_history(rows, recent=24)]
    assert [x['n'] for x in out[:2]] == [23, 23] and len(out) == 26
    assert out[2]['measured_at'].startswith('2026-12-03T00')
    assert MTC.thin_history(rows[:5]) == rows[:5]
