"""데이터 표시 포맷 정제 회귀 검사(2026-12-31) — 뉴스 P1.

`assets/v5/news.js` 의 `data-format-pure` 블록(cleanText·fd)을 실제로 node 로 실행해 검사한다.
- 관련 기사 설명·블로그 인용문의 머리 기호(■)와 연속 공백 제거
- 목록 날짜 표기 LDS §27(약식은 초 없이 HH:MM)과 데이터에 섞여 있던 날짜 형식 4종 해석
외부 호출 없음.
"""
import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = open(os.path.join(ROOT, "assets", "v5", "news.js"), encoding="utf-8").read()
node = pytest.mark.skipif(not shutil.which("node"), reason="node 없음")


def _pure():
    a = JS.rindex("/*", 0, JS.index("data-format-pure:start"))
    b = JS.index("*/", JS.index("data-format-pure:end")) + 2
    return JS[a:b]


def _run(expr):
    src = "var ESC = {'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'};\n" \
          "function esc(v){return String(v==null?'':v).replace(/[&<>\"']/g,function(c){return ESC[c];});}\n" \
          + _pure() + "\nconsole.log(JSON.stringify(%s))" % expr
    out = subprocess.run(["node", "-e", src], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@node
def test_관련기사_설명의_머리기호와_연속공백을_걷어낸다():
    d = _run("cleanText('■ 공정위, 네이버파이낸셜·두나무 결합 불허…  네이버 1.65%↓  공정거래위원회는', { bullets: true })")
    assert d == "공정위, 네이버파이낸셜·두나무 결합 불허… 네이버 1.65%↓ 공정거래위원회는"
    # 머리 기호 제거는 옵션(bullets)일 때만 — 제목·본문의 '-'·'>' 를 지우지 않는다
    assert _run("cleanText('▲  미얀마 군부에 저항하다', { bullets: true })") == "미얀마 군부에 저항하다"
    assert _run("cleanText('- 5% 인하')") == "- 5% 인하"
    assert _run("cleanText('■대통령의 발언', { bullets: true })") == "대통령의 발언"


@node
def test_엔티티_태그_제로폭_문자를_정리한다():
    assert _run("cleanText('동원F&amp;B  라이트')") == "동원F&B 라이트"
    assert _run("cleanText('a\\u00a0\\u200bb')") == "a b"
    assert _run("cleanText('<b>굵게</b> **강조** `코드`')") == "굵게 강조 코드"
    assert _run("cleanText('[[입/퇴실 안내]]')") == "입/퇴실 안내"
    assert _run("cleanText('  ')") == ""
    assert _run("cleanText('없음')") == ""


@node
def test_목록_날짜_형식_4종을_LDS_27로_통일한다():
    # 오늘 데이터에 섞여 있던 표기: 2026-12-30 · 2026/12/30 · 2026.12.30 · 20261230
    for raw in ("2026-12-30", "2026/12/30", "2026.12.30", "20261230", "2026년 12월 30일"):
        assert _run("fd(%s)" % json.dumps(raw)) == "2026.12.30 (수)", raw
    # 약식은 초를 뺀다 — HH:MM (이전에는 26.12.29 (화) 23:07:13 처럼 초까지 붙었다)
    assert _run("fd('2026-12-29T23:07:13+09:00', { short: true })") == "26.12.29 (화) 23:07"
    # 표준은 초까지
    assert _run("fd('2026-12-30T06:50:59Z')") == "2026.12.30 (수) 15:50:59"
    # 시간대 없는 일시는 한국 시각으로 읽는다
    assert _run("fd('2026-12-30T22:14:31')") == "2026.12.30 (수) 22:14:31"
    # 날짜만 아는 값에는 시각을 붙이지 않는다
    assert _run("fd('2026-12-30T00:00:00+09:00')") == "2026.12.30 (수)"
    assert _run("fd('2026-12-30', { time: false })") == "2026.12.30 (수)"
    # 해석 못 하면 빈 문자열 (값을 지어내지 않는다)
    assert _run("fd('nope')") == ""
    assert _run("fd('')") == ""
