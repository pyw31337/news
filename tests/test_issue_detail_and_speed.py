"""2순위 개선 회귀 검사(2026-12-22): 이슈 상세 목록 통합 · 새로 나온 내용 · 사진 축소본 · 하루치 데이터 · 캐시 누적. 외부 호출 없음."""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "news_ledger"))
import analyze  # noqa: E402

JS = open(os.path.join(ROOT, "assets", "v5", "news.js"), encoding="utf-8").read()
node = pytest.mark.skipif(not shutil.which("node"), reason="node 없음")


def _fn(name):
    i = JS.index("function %s(" % name)
    j = k = JS.index("{", i)
    depth = 0
    while True:
        depth += {"{": 1, "}": -1}.get(JS[j], 0)
        j += 1
        if depth == 0 and j > k:
            return JS[i:j]


def _block(a, b):
    return JS[JS.index(a):JS.index(b)]


def _run(expr):
    pure = JS[JS.rindex("/*", 0, JS.index("data-format-pure:start")):JS.index("*/", JS.index("data-format-pure:end")) + 2]
    src = "\n".join([re.search(r"var ESC = .*?;\n", JS, re.S).group(0), pure, _fn("arr"), _fn("esc"), _fn("url"), _fn("coreToks"), _fn("fitSrc"),
                     _block("  var STORY_GENERIC", "  function factsHTML("), _fn("pressDiff"), _fn("markWords")])
    out = subprocess.run(["node", "-e", src + ";console.log(JSON.stringify(%s))" % expr], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _j(x):
    return json.dumps(x, ensure_ascii=False)


ISSUE = {"title": "지방 산업용 전기료 최대 16.4원 인하 확정", "entities": ["한전"], "keywords": ["전기료", "산업용", "차등"], "summary": []}


@node
def test_같은_기사는_출처가_달라도_한_번만_나오고_원문_주소와_사진을_남긴다():
    t = "산업용 전기료 지역별 차등 인하"
    it = dict(ISSUE, timeline=[{"title": t, "press": "가나일보", "url": "https://news.google.com/x", "t": "2026-12-22T09:00:00+09:00"}],
              sources=[{"title": "[속보] " + t, "press": "가나일보", "url": "https://gana.example/1", "img": "https://i/1.jpg"}],
              flow=[{"date": "2026-12-22", "items": [{"title": t, "press": "가나일보", "url": "https://news.google.com/x"}]}])
    rows = _run("issueRows(%s)" % _j(it))
    assert len(rows) == 1
    assert rows[0]["url"] == "https://gana.example/1" and rows[0]["img"] and rows[0]["day"] == "2026-12-22"


@node
@pytest.mark.parametrize("title,ents,kws,other,same", [
    ("에일리, '3살 연하남편' 최시훈과 이혼", ["에일리", "최시훈"], ["이혼"], "노희영 이혼 심경 고백", False),
    ("에일리, '3살 연하남편' 최시훈과 이혼", ["에일리", "최시훈"], ["이혼"], "에일리·최시훈 직접 밝힌 이혼 심경", True),
    ("함께 살던 70대 지인 흉기로 찔러 살해…징역 30년 구형", [], ["흉기", "살해", "징역"], "40년 같이 산 아내 흉기로 찔러…70대, 징역 18년 확정", False),
    ("‘함정 문항’ 넣은 교수…고려대생 120명 딱 걸렸다", ["고려대"], ["고려대생", "교수"], "밤새 광장 지킨 고대생 2000명", False),
])
def test_다른_사건_기사는_상세에_섞지_않는다(title, ents, kws, other, same):
    assert _run("sameStory(%s,%s)" % (_j({"title": title, "entities": ents, "keywords": kws}), _j(other))) is same


@node
def test_새로_나온_내용은_앞선_제목에_없던_숫자만_세고_요구나_부정은_세지_않는다():
    def r(h, t):
        return {"title": t, "press": "가", "url": "https://x/%d" % h, "t": "2026-12-22T%02d:00:00+09:00" % h}
    it = dict(ISSUE, timeline=[r(9, "산업용 전기료 최대 16.4원 인하"), r(10, "산업용 전기료 차등, 포항 15.4원 인하"),
                               r(11, "산업용 전기료 인하 포항 15.4원"), r(12, "산업용 전기료 \"장관 사퇴\" 촉구"), r(13, "산업용 전기료 장관 해임은 없다")])
    out = _run("newFacts(%s, issueRows(%s))" % (_j(it), _j(it)))
    assert [o["k"] for o in out] == ["15.4원"]


@node
def test_제목_강조는_이스케이프를_깨지_않는다():
    out = _run("markWords('<b>국힘 \"가르치려 들어\"', ['국힘','가르치려'])")
    assert "<b>" not in out and out.count('<em class="uq">') == 2


@node
def test_포털_사진은_축소본을_쓰고_다른_사진은_그대로_둔다():
    d = "https://t1.daumcdn.net/news/202612/22/a/b.jpg"
    assert _run("fitSrc(%s)" % _j(d)).startswith("https://img1.daumcdn.net/thumb/R640x0")
    assert _run("fitSrc('https://mimgnews.pstatic.net/image/origin/1.jpg')").endswith("?type=w647")
    r2 = "https://newsboard-sync.pyw213.workers.dev/m/img/a.webp"
    assert _run("fitSrc(%s)" % _j(r2)) == r2
    assert "data-src0" in JS


def test_지난_오늘은_하루치_8줄만_낸다(tmp_path):
    otd = {"12-22": [[y, "제목%d" % y, "가", ""] for y in range(2005, 2027)]}
    analyze.write_onthisday(str(tmp_path), otd, dt.date(2026, 12, 22))
    rows = json.load(open(tmp_path / "onthisday" / "12-22.json", encoding="utf-8"))
    assert [r[0] for r in rows] == list(range(2025, 2017, -1))
    assert (tmp_path / "onthisday" / "12-30.json").exists()
    assert len(os.listdir(tmp_path / "onthisday")) == 11
    assert "analysis/onthisday/' + today()" in JS


@node
def test_서비스워커는_시각_쿼리가_달라도_한_벌만_저장한다():
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    harness = r"""
const importScripts=()=>{},H={},m=new Map(),c={addAll(){},add:async()=>{},put:async(k,r)=>{m.set(k,r)},delete:async k=>m.delete(k.url||k),keys:async()=>[...m.keys()].map(url=>({url}))};
global.self={addEventListener:(t,f)=>H[t]=f,skipWaiting(){},clients:{claim(){}}};global.location={origin:'https://a.b'};
global.caches={open:async()=>c,match:async k=>m.get(k.url||k)};
let up=true;global.fetch=async()=>{if(!up)throw 1;return{ok:true,redirected:false,clone(){return{n:1}}}};
const go=async u=>{const w=[];let r;H.fetch({request:{url:u,method:'GET',mode:'cors'},waitUntil:p=>w.push(p),respondWith:p=>r=p});r=await r;await Promise.all(w);return r};
(async()=>{for(let i=0;i<5;i++)await go('https://a.b/data/today.json?ts='+i);const one=m.size;
for(let i=0;i<90;i++)await go('https://a.b/data/x'+i+'.json');const cap=m.size;up=false;const off=await go('https://a.b/data/x89.json?ts=9');
console.log(JSON.stringify([one,cap,!!(off&&off.n)]))})()"""
    pre, post = harness.split("let up=true", 1)
    out = subprocess.run(["node", "-e", pre + sw + "\nlet up=true" + post], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [1, 60, True]


def test_밀림_방지_자리를_지우지_않는다():
    css = open(os.path.join(ROOT, "assets", "v6", "news6.css"), encoding="utf-8").read()
    assert re.search(r"#gh\{min-height:65px\}", css) and "main{display:flow-root" in css


def test_섹션_화면_하단_메뉴가_홈_메뉴와_같다():
    rd = lambda *a: open(os.path.join(ROOT, "assets", *a), encoding="utf-8").read()  # noqa: E731
    home = re.findall(r"\['\w+', '([^']+)', (ROOT[^,]*),", rd("v6", "shell.js"))
    assert len(home) >= 4 and home == re.findall(r"^    \['([^']+)', (ROOT[^,]*),", rd("nb-secnav.js"), re.M)
