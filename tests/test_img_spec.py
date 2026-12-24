"""뉴스 썸네일 서빙본 규격(img_spec)과 재압축 종료 판정(r2_recompress.verdict) 검사."""
import datetime as dt
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

from img_spec import LADDER, MAX_BYTES, MAX_SIDE, QUALITY, RECOLLECT_BELOW, encode_webp
import r2_recompress as rc


def test_spec_constants():
    assert (MAX_SIDE, QUALITY, MAX_BYTES, RECOLLECT_BELOW) == (720, 82, 200 * 1024, 720)
    assert LADDER == ((720, 82), (720, 76), (720, 70), (640, 70))


def test_encode_caps_long_side_and_bytes():
    from PIL import Image
    rnd = random.Random(7)
    im = Image.frombytes('RGB', (1600, 1200), bytes(rnd.randrange(256) for _ in range(1600 * 1200 * 3)))
    data, size = encode_webp(im, method=1)
    assert max(size) <= 720
    assert len(data) <= MAX_BYTES or max(size) <= 640  # 마지막 단계(640)까지 하향했는지


def test_encode_does_not_upscale():
    from PIL import Image
    data, size = encode_webp(Image.new('RGB', (400, 300), (10, 20, 30)), method=1)
    assert size == (400, 300) and len(data) <= MAX_BYTES


def _hist(n, **kw):
    base = {'at': '2026-12-24T10:00:00+09:00', 'remaining': 5000, 'est_saved_mib': 900.0, 'saved_mib': 200.0}
    return [dict(base, **kw) for _ in range(n)]


NOW = dt.datetime(2026, 12, 24, 12, 0, tzinfo=rc.KST)


def test_verdict_continue():
    assert rc.verdict([], NOW)[0] == 'CONTINUE'
    assert rc.verdict(_hist(3), NOW)[0] == 'CONTINUE'


def test_verdict_done_two_batches():
    hist = _hist(1) + _hist(2, remaining=500, est_saved_mib=100.0, saved_mib=50.0)
    assert rc.verdict(hist, NOW)[0] == 'STOP_DONE'
    assert rc.verdict(hist[:-1], NOW)[0] == 'CONTINUE'  # 1배치만으로는 종료 아님


def test_verdict_low_yield_four_batches():
    assert rc.verdict(_hist(4, saved_mib=29.9), NOW)[0] == 'STOP_LOW_YIELD'
    assert rc.verdict(_hist(3, saved_mib=1.0), NOW)[0] == 'CONTINUE'


def test_verdict_hard_sunset():
    assert rc.verdict(_hist(20), NOW)[0] == 'STOP_SUNSET'
    later = dt.datetime(2026, 12, 27, 12, 0, tzinfo=rc.KST)
    assert rc.verdict(_hist(1), later)[0] == 'STOP_SUNSET'
