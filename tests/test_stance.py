#!/usr/bin/env python3
"""언론사·단체 '바뀐 말' 자동 후보 추출 규칙 검사.

수집 데이터에 의존하지 않고, 실제 사례의 제목으로 규칙이 동작하는지 본다.
  · 같은 언론사가 같은 사안을 다르게 쓴 두 제목은 후보가 된다.
  · 제목이 다른 사안이거나 시세·증시 일일 기사면 후보가 되지 않는다.
  · 화면에 올리는 후보(high)와 검수용 후보(mid)를 구분한다.

실행: python3 tests/test_stance.py
"""
import os
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "v4"))

import stance as S  # noqa: E402


def item(day, title, press):
    return {"date": date.fromisoformat(day), "title": title, "press": press, "url": "https://example.test/" + day}


# (설명, 아이템, 화면(high) 기대, 검수(mid 포함) 기대)
CASES = [
    (
        "헤럴드경제 종부세 — 같은 기자가 2년 뒤 반대 평가(쟁점 이름만 공유 → mid)",
        [
            item("2024-11-26", "“너 종부세 내? 성공했구나 축하해!”…집값 폭등 환호한 종부세 대상자들 4.8만명 늘었다", "헤럴드경제"),
            item("2026-12-03", "“대통령님 제발 집값 좀 폭락시켜 주세요” 강남 집주인의 절규…무슨 일?", "biz.heraldcorp.com"),
        ],
        1, 1,
    ),
    (
        "같은 신문이 다른 사안을 다룬 두 기사",
        [
            item("2026-07-11", "오세훈 \"부동산 국민대토론회 환영…핵심은 공급·전월세 안정\"", "yna.co.kr"),
            item("2026-10-11", "국세청 \"부동산 탈세 등 국감 2회 이상 지적사항 개선 조치\"", "yna.co.kr"),
        ],
        0, 1,
    ),
    (
        "시세·증시 일일 기사는 후보가 아니다",
        [
            item("2026-05-21", "유가·금리 진정에 뉴욕증시 반등…나스닥 1.5%↑", "yna.co.kr"),
            item("2026-08-19", "뉴욕증시, 중동불안·미 국채금리 급등에 하락…나스닥 1.3%↓", "yna.co.kr"),
        ],
        0, 0,
    ),
    (
        "단체 — 같은 기관이 같은 수단을 반대로(high)",
        [
            item("2025-05-29", "한국은행 “성장률이 크게 낮아질 것으로 전망…기준금리 인하가 적절”", "연합뉴스"),
            item("2026-08-27", "한국은행 “물가 오름세 확산 방지…기준금리 인상이 적절”", "연합뉴스"),
        ],
        1, 1,
    ),
    (
        "같은 언론사가 같은 주제어를 두고 다르게 쓴 제목(high)",
        [
            item("2026-06-24", "환율 1540원 넘었다…금융위기 이후 최고", "chosun.com"),
            item("2026-09-07", "환율 1330원대…수출기업은 울상", "chosun.com"),
        ],
        0, 1,
    ),
]


def main():
    failed = 0
    for name, items, want_high, want_all in CASES:
        today = max(i["date"] for i in items)
        high = S.detect_stance_stories(items, today, limit_press=5, limit_org=5)
        everything = S.detect_stance_stories(items, today, limit_press=5, limit_org=5, min_confidence="mid")
        ok = len(high) == want_high and len(everything) == want_all
        failed += 0 if ok else 1
        print(("PASS " if ok else "FAIL ") + name +
              f" → 화면 {len(high)}건(기대 {want_high}) · 검수 {len(everything)}건(기대 {want_all})")
        for r in everything:
            print(f"      [{r['confidence']}] {r['subject_type']} {r['subject']} · {r['issue']}:"
                  f" {r['old']['date']} → {r['new']['date']}")
    print("실패", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
