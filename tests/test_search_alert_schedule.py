"""3순위(2026-12-22): 앞으로 일정 · 유의어 검색 · 하루 한 번 알림 · 검색엔진 산출물."""
import json
import os
import re
import subprocess
import sys
import xml.dom.minidom
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "v4"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import seo_pages  # noqa: E402
import upcoming as U  # noqa: E402

PUB = date(2026, 12, 20)


def when(title, pub=PUB):
    r = U.parse(title, pub)
    return r and r["date"].isoformat()


def test_reads_dates_relative_to_report_day():
    assert when("비대면 진료 24일부터 정식 시행…초진 약 처방 7일 제한") == "2026-12-24"
    assert when("'내란선동 혐의' 황교안에 징역 10년 구형…내년 1월 28일 선고", date(2026, 11, 27)) == "2027-01-28"
    assert when("다큐 ‘대통령 김대중’…내년 1월 6일 개봉") == "2027-01-06"
    assert when("항소심 다음 달 3일 선고") == "2027-01-03"


def test_never_moves_past_days_into_the_future():
    assert when("조희대 대법원장 11일 취임…첫 본회의 표결") is None      # 이미 지난 11일
    assert when("5월 27일 시행된 단일종목 레버리지 ETF") is None
    assert when("실종 28일 만에 첫 공판") is None
    assert when("윤 대통령 탄핵 선고 90일째") is None


def test_skips_forecasts_and_cancellations():
    for t in ("24일 본회의 표결 무산", "금통위 24일 기준금리 결정 전망", "24일 개막 특가 할인"):
        assert when(t) is None, t


def rows(*xs):
    return [(t, p, d, "https://e.com/%d" % i) for i, (t, p, d) in enumerate(xs)]


def test_solo_reports_only_for_fixed_dates_and_moved_events_drop():
    t = date(2026, 12, 21)
    ev = U.collect(rows(("최태원·노소영 재산분할 재상고심 24일 선고", "가", PUB), ("전자회사 24일 성과급 지급", "나", PUB)), t)
    assert [e["title"] for e in ev] == ["최태원·노소영 재산분할 재상고심 24일 선고"]
    ev = U.collect(rows(("최태원·노소영 재산분할 재상고심 24일 선고", "가", PUB), ("최태원·노소영 재산분할 재상고심 선고 연기", "나", t)), t)
    assert ev == []


def test_seed_kept_and_not_duplicated():
    t = date(2026, 12, 22)
    ev = U.collect(rows(("황교안에 징역 10년 구형…내년 1월 28일 선고", "가", date(2026, 11, 27))), t)
    out = U.pick(ev, [{"date": "2027-01-28", "title": "황교안 내란선동 1심 선고", "note": "n"}, {"date": "2026-12-10", "title": "지난 일정"}], t)
    assert [e["title"] for e in out] == ["황교안 내란선동 1심 선고"]


def node(js):
    pre = "require('%s/assets/v6/syn.js');require('%s/assets/v6/alert.js');" % (ROOT, ROOT)
    # node 의 모듈 this 대신 전역에 붙도록 self 를 준다
    r = subprocess.run(["node", "-e", "globalThis.self=globalThis;" + pre + js], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_synonyms_match_headline_words_but_not_accidental_substrings():
    got = node("""const f=(q,t,x)=>NBSyn.all(NBSyn.tokens(q,x),t);console.log(JSON.stringify([
      f('전기요금 인하','산업용 전기료 내린다'), f('전기 요금','전기료 개편'), f('전기요금이','전기료 개편'), f('한국은행','한은 금통위'),
      f('한국은행','신한은행 채용'), f('기름값','유가족 오열'), f('중국','中企 지원'), f('일본','3日'), f('검찰','공소청 출범'),
      f('전기요금','전기료 개편',true)]))""")
    assert got == [True, True, True, True, False, False, False, False, False, False]


def test_digest_only_when_there_is_news_today():
    got = node("""const v={date:'2026-12-22',tracked:{cases:[{id:'a',title:'가 사건',last_date:'2026-12-22'},{id:'b',title:'나 사건',last_date:'2026-12-20'}]},
      story_groups:{groups:[{title:'전기료 내린다',items:[]}]}},l={date:'2026-12-22',today:{t1:'자동 사건'}},D='2026-12-22';
      const g=(s,d)=>NBAlert.digest(s,v,l,d||D);console.log(JSON.stringify([
      g({follows:['a','b','t1']}).title, g({follows:['b']}), g({follows:['a','t1']},'2026-12-23'), g({follows:[],kw:true,keywords:['전기요금']}).body,
      g({follows:['a'],track:false}),
      NBAlert.due({on:true},new Date('2026-12-22T05:00:00Z')), NBAlert.due({on:true,last:D},new Date('2026-12-22T05:00:00Z')),
      NBAlert.due({on:true},new Date('2026-12-22T00:00:00Z')), NBAlert.due({on:false},new Date('2026-12-22T05:00:00Z'))]))""")
    assert "2건" in got[0]
    assert got[1:3] == [None, None]
    assert got[3] == "관심 키워드: 전기요금"
    assert got[4] is None
    assert got[5:] == [True, False, False, False]


def test_service_worker_keeps_alert_box():
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    assert "assets/v6/alert.js" in sw and "periodicsync" in sw and "notificationclick" in sw
    # 배포 때 지우는 캐시는 'nb-' 로 시작하는 것뿐이라 알림 설정(nbalert)은 남는다
    assert "startsWith('nb-')" in sw
    assert "BOX = 'nbalert'" in open(os.path.join(ROOT, "assets/v6/alert.js"), encoding="utf-8").read()


def test_sitemap_feed_and_escaping(tmp_path):
    i = {"id": "i1", "title": '<b>"A&B"</b></script>', "summary": ["요약"], "sources": [{"title": "기사", "url": "https://e.com/1", "press": "가"}, {"title": "나쁜 주소", "url": "javascript:x"}]}
    assert seo_pages.write(str(tmp_path), "https://x.kr/news/", [(i, "2026-12-22")], "2026-12-22T19:00:00+09:00") == (2, 1)
    for f in ("sitemap.xml", "feed.xml"):
        xml.dom.minidom.parse(str(tmp_path / f))
    assert "issue/i1/" in (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    body, ld = seo_pages.body(i, "2026-12-22", "/"), seo_pages.jsonld(i, "2026-12-22", "https://x.kr/news/issue/i1/")
    assert "<b>" not in body and "javascript:" not in body and "2026.12.22 (화)" in body
    assert ld.count("</script>") == 1
    assert json.loads(re.search(r">(.*)</script>", ld).group(1))["name"] == i["title"]
