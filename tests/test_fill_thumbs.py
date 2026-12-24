"""흐름·타임라인 썸네일 보강 규칙 검사(네트워크 없음)."""
import datetime as dt, json, os, re, sys, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts', 'v4'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import fill_thumbs as F
import measure_thumbnail_coverage as MTC
import story_photos as REAL_SP


def _doc():
    return {'issues': [{
        'title': '삼성전자 임원 연봉 동결', 'image': '',
        'sources': [{'title': '삼성전자 DX부문 임원 전원 연봉 동결', 'press': '경향신문', 'img': 'https://r2/a.webp'},
                    {'title': '삼성 임원 성과급 대박', 'press': '머니투데이', 'img': 'https://r2/b.webp'}],
        'flow': [{'date': '2026-12-16', 'items': [
            {'title': '[속보] 삼성전자 DX부문 임원 전원 연봉 동결', 'press': '인더뉴스'},      # 같은 제목(태그만 다름)
            {'title': '전혀 다른 소식입니다 오늘', 'press': '뉴시안'}]}],
        'timeline': [{'title': '삼성전자 DX부문 임원 전원 내년 연봉 동결', 'press': '머니투데이'}],      # 비슷한 제목 → near
    }]}


def test_같은제목과_비슷한제목_보강하고_무관한_기사는_비운다():
    d = _doc()
    F.fill(d)
    f = d['issues'][0]['flow'][0]['items']
    assert f[0]['img'] == 'https://r2/a.webp' and f[0]['img_via'] == 'title'
    assert 'img' not in f[1]                    # 이슈 대표 사진을 아무 기사에나 붙이지 않는다
    t = d['issues'][0]['timeline'][0]
    assert t['img'] and t['img_via'] in ('near', 'press')


def test_기존_이미지는_덮어쓰지_않는다():
    d = _doc()
    d['issues'][0]['timeline'][0]['img'] = 'https://keep/x.webp'
    F.fill(d)
    assert d['issues'][0]['timeline'][0]['img'] == 'https://keep/x.webp'


def test_캐시와_아카이브_이미지를_쓴다():
    d = {'issues': [{'title': 't', 'flow': [{'items': [{'title': '대법원장 탄핵 소추안 가결', 'press': 'A'}]}], 'timeline': []}]}
    F.fill(d, extra={F.key('대법원장 탄핵 소추안 가결'): 'https://arch/z.webp'})
    assert d['issues'][0]['flow'][0]['items'][0]['img'] == 'https://arch/z.webp'


def test_언론사만_같은_무관한_기사의_사진은_붙이지_않는다():
    d = {'issues': [{
        'sources': [{'title': '삼성전자 임원 연봉 동결', 'press': '한빛신문', 'img': 'https://r2/unrelated.webp'}],
        'flow': [{'items': [{'title': '한빛신문, 지방선거 후보 공천 발표', 'press': '한빛신문'}]}],
        'timeline': [],
    }]}
    F.fill(d)
    article = d['issues'][0]['flow'][0]['items'][0]
    assert 'img' not in article
    assert article in d['_thumb_todo']


def test_아카이브_timeline_flow와_엔티티_timeline을_학습한다(tmp_path):
    arch = tmp_path / 'archive'
    arch.mkdir()
    (arch / '2026-12-22.json').write_text(json.dumps({'issues': [{
        'timeline': [{'title': '아카이브 타임라인 기사', 'img': 'https://r2/tl.webp'}],
        'flow': [{'items': [{'title': '아카이브 흐름 기사', 'img': 'https://r2/fl.webp'}]}],
    }], 'entities': [{'timeline': [{'title': '아카이브 엔티티 기사', 'img': 'https://r2/en.webp'}]}]}), encoding='utf-8')
    idx = F.archive_index(str(arch))
    assert idx[F.key('아카이브 타임라인 기사')] == 'https://r2/tl.webp'
    assert idx[F.key('아카이브 흐름 기사')] == 'https://r2/fl.webp'
    assert idx[F.key('아카이브 엔티티 기사')] == 'https://r2/en.webp'


def test_story_캐시와_오늘_엔티티_timeline을_정확제목으로_학습한다(tmp_path):
    p = tmp_path / 'story_photos.json'
    p.write_text(json.dumps({'ok': {'x': {'title': '스토리 캐시 기사 제목', 'url': 'https://r2/story.webp'}}}), encoding='utf-8')
    assert F.story_index(str(p)) == {F.key('스토리 캐시 기사 제목'): 'https://r2/story.webp'}
    d = {'issues': [{'title': 'i', 'flow': [{'items': [{'title': '엔티티에서 온 기사'}]}],
                     'timeline': [{'title': '스토리 캐시 기사 제목'}]}],
         'entities': [{'timeline': [{'title': '엔티티에서 온 기사', 'img': 'https://r2/ent.webp'}]}]}
    stat = F.fill(d, extra=F.story_index(str(p)))
    assert d['issues'][0]['flow'][0]['items'][0]['img'] == 'https://r2/ent.webp'
    assert d['issues'][0]['timeline'][0]['img'] == 'https://r2/story.webp'
    assert stat['title'] == 2 and stat['todo'] == 0


def test_todo는_이슈_라운드로빈에_flow_최신_우선이다():
    def issue(n):
        return {'title': '이슈%d' % n, 'sources': [],
                'flow': [{'items': [{'title': '흐름 옛기사 %d' % n, 't': '2026-12-20'},
                                   {'title': '흐름 새기사 %d' % n, 't': '2026-12-23'}]}],
                'timeline': [{'title': '타임라인 기사 %d' % n, 't': '2026-12-23'}]}
    d = {'issues': [issue(0), issue(1)]}
    stat = F.fill(d)
    assert [x['title'] for x in d['_thumb_todo']] == [
        '흐름 새기사 0', '흐름 새기사 1', '흐름 옛기사 0', '흐름 옛기사 1',
        '타임라인 기사 0', '타임라인 기사 1']
    assert stat['remaining_by_path'] == {'flow': 4, 'timeline': 2}


def _fake_sp(candidates, page_image):
    """실제 story_photos 에서 외부 호출만 바꾼다. 빈 가짜 모듈로 검사하면 없는 이름을 불러도 통과한다(#197 SP.clean)."""
    sp = types.ModuleType('story_photos')
    sp.__dict__.update({k: v for k, v in vars(REAL_SP).items() if not k.startswith('__')})
    sp.naver_search = lambda q, usage_path=None, n=10: candidates
    sp.page_image = page_image
    sp.store = lambda img, *a: ('https://r2/net.webp', None, 'net.webp') if img else None
    return sp


def test_net은_실제_모듈_이름으로_사진을_붙이고_오류를_사진없음으로_적지_않는다(tmp_path, monkeypatch):
    title = '정부 새 대책 발표'
    sp = _fake_sp([{'title': '<b>정부</b> 새 대책 발표', 'originallink': 'https://press.example/1'}],
                  lambda link: 'https://img.example/x.jpg')
    monkeypatch.setitem(sys.modules, 'story_photos', sp)
    # 옛 판(v 없음)이 오류 때문에 쌓은 '사진 없음' 기록은 비우고 다시 찾는다
    today = str(dt.datetime.now(sp.KST).date())
    (tmp_path / 'thumb_cache.json').write_text(json.dumps({'ok': {}, 'skip': {F.key(title): today}}), encoding='utf-8')
    x = {'title': title}
    st = F.net_fill({'_thumb_todo': [x]}, str(tmp_path), 200)
    assert x['img'] == 'https://r2/net.webp' and st['ok'] == 1 and st['errors'] == 0

    def broken(link):
        raise AttributeError('없는 이름')
    sp.page_image = broken
    y = {'title': title}
    (tmp_path / 'thumb_cache.json').unlink()
    st = F.net_fill({'_thumb_todo': [y]}, str(tmp_path), 200)
    assert st['errors'] == 1 and '없는 이름' in st['last_error']
    assert json.loads((tmp_path / 'thumb_cache.json').read_text(encoding='utf-8'))['skip'] == {}


def test_net은_정확제목만_채택하고_og_시도를_제한한다(tmp_path, monkeypatch):
    tried_links = []
    cands = [{'title': '정부 새 대책 발표 임박', 'originallink': 'https://sim.example/'}] + [
        {'title': '<b>정부</b> 새 대책 발표', 'originallink': 'https://exact%d.example/' % i} for i in range(5)]
    def page_image(link):
        tried_links.append(link)
        return 'https://img.example/x.jpg' if 'sim' in link else None
    monkeypatch.setitem(sys.modules, 'story_photos', _fake_sp(cands, page_image))
    x = {'title': '정부 새 대책 발표'}
    d = {'issues': [], '_thumb_todo': [x]}
    progress = []
    st = F.net_fill(d, str(tmp_path), 200, progress=lambda s: progress.append(dict(s)))
    assert 'img' not in x                                  # 비슷한 제목 사진은 붙이지 않는다
    assert tried_links == ['https://exact%d.example/' % i for i in range(F.OG_TRIES)]
    assert st['tried'] == 1 and st['failed'] == 1 and st['og_tries'] == F.OG_TRIES
    assert progress and progress[-1]['failed'] == 1         # 증분 저장 콜백
    cache = json.loads((tmp_path / 'thumb_cache.json').read_text(encoding='utf-8'))
    assert F.key(x['title']) in cache['skip']


def test_net_실패_재시도는_1일_뒤부터다(tmp_path, monkeypatch):
    cands = [{'title': '정부 새 대책 발표', 'originallink': 'https://exact.example/'}]
    monkeypatch.setitem(sys.modules, 'story_photos',
                        _fake_sp(cands, lambda link: 'https://img.example/x.jpg'))
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
    for skip_day, expect_tried in ((today, 0), (today - dt.timedelta(days=1), 1)):
        x = {'title': '정부 새 대책 발표'}
        (tmp_path / 'thumb_cache.json').write_text(
            json.dumps({'v': F.CACHE_V, 'ok': {}, 'skip': {F.key(x['title']): str(skip_day)}}), encoding='utf-8')
        st = F.net_fill({'issues': [], '_thumb_todo': [x]}, str(tmp_path), 200)
        assert st['tried'] == expect_tried
        assert bool(x.get('img')) == bool(expect_tried)
    assert F.DEFAULT_BUDGET == 200 and F.RETRY_DAYS == 1


def test_main은_결정적_채움을_먼저_저장하고_통계를_남긴다(tmp_path, monkeypatch):
    d = {'issues': [{
        'title': '이슈', 'sources': [{'title': '결정적 채움 기사', 'img': 'https://r2/det.webp'}],
        'flow': [{'items': [{'title': '결정적 채움 기사'}, {'title': '네트워크 실패 기사'}]}],
        'timeline': [{'title': '스토리 캐시 기사'}]}]}
    today = tmp_path / 'today.json'
    today.write_text(json.dumps(d), encoding='utf-8')
    (tmp_path / 'story_photos.json').write_text(json.dumps(
        {'ok': {'x': {'title': '스토리 캐시 기사', 'url': 'https://r2/story.webp'}}}), encoding='utf-8')
    sp = _fake_sp([], lambda link: None)
    sp.naver_search = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('검색 실패'))
    monkeypatch.setitem(sys.modules, 'story_photos', sp)
    monkeypatch.setattr(sys, 'argv', ['fill_thumbs.py', str(today), '--net', str(tmp_path), '--budget', '200'])
    F.main()
    saved = json.loads(today.read_text(encoding='utf-8'))
    assert '_thumb_todo' not in saved
    assert saved['issues'][0]['flow'][0]['items'][0]['img'] == 'https://r2/det.webp'
    assert saved['issues'][0]['timeline'][0]['img'] == 'https://r2/story.webp'
    stats = json.loads((tmp_path / 'thumbnail_fill.json').read_text(encoding='utf-8'))
    assert stats['filled']['title'] == 2 and stats['filled_total'] == 2
    assert stats['net']['failed'] == 1 and stats['remaining_by_path'] == {'flow': 1, 'timeline': 0}
    assert MTC._fill_stats(str(today)) == stats            # thumbnail_coverage 병합 대상
    out = tmp_path / 'thumbnail_coverage.json'
    monkeypatch.setattr(sys, 'argv', ['measure', str(today), '--out', str(out), '--no-history'])
    MTC.main()
    merged = json.loads(out.read_text(encoding='utf-8'))
    assert merged['thumbnail_fill']['filled_total'] == 2
    assert merged['thumbnail_fill']['remaining_by_path'] == {'flow': 1, 'timeline': 0}


def test_net_fill이_부르는_이름은_실제_story_photos에_있다():
    """실행되지 않는 갈래에서 없는 이름을 불러도 잡는다(#197 SP.clean)."""
    src = open(F.__file__, encoding='utf-8').read()
    names = set(re.findall(r'\bSP\.([A-Za-z_]+)', src))
    assert names and not [n for n in names if not hasattr(REAL_SP, n)]
