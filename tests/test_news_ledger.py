"""기사 장부 중복 제거 검사."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts', 'news_ledger'))
import news_ledger as nl


def test_같은_제목은_한_줄로_합쳐진다():
    with tempfile.TemporaryDirectory() as d:
        L = nl.Ledger(d)
        assert L.add('[속보] 금리 동결, 시장 “안도”', '연합뉴스', '2026-12-02')
        assert not L.add('금리 동결 시장 안도', '한겨레', '2026-12-01')     # 태그·구두점이 달라도 같은 기사
        assert L.add('다른 기사', 'KBS', '2026-12-03')
        L.save()
        doc = nl.jl(os.path.join(d, 'n', '2026-12.json'))
        assert len(doc['items']) == 2
        a = [x for x in doc['items'] if '금리' in x['t']][0]
        assert a['d'] == '2026-12-01' and a['n'] == 2


def test_다시_넣어도_늘지_않는다():
    with tempfile.TemporaryDirectory() as d:
        for _ in range(2):
            L = nl.Ledger(d); L.add('같은 기사', 'A', '2026-01-05'); L.save()
        assert len(nl.jl(os.path.join(d, 'n', '2026-01.json'))['items']) == 1
