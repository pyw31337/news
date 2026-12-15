"""리뉴얼 1단계 홈 검사. 실행: python3 tests/test_home_renewal.py (표준 스크립트 방식)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = open(os.path.join(ROOT, "assets", "v5", "news.js"), encoding="utf-8").read()


def t_order():
    seq = "homeToday() + homeCompare() + homeTrack()"
    heads = [JS.index(x) for x in ("오늘의 사건", "제목 비교", "추적 움직임")]
    return seq in JS and heads == sorted(heads), heads


def t_no_story_branch():
    bad = [x for x in ("sgHome", "if (SG)", "!SG", "SG ?") if x in JS]
    return not bad, bad


def t_compare_promoted():
    ok = all(x in JS for x in ("function homeCompare()", "fr.presses", "pressRows(it, 4)", "fr.verdict"))
    return ok, ""


def t_track_movement():
    ok = all(x in JS for x in ("function homeTrack()", "V.upcoming", "last_today", "slice(-2)"))
    return ok, ""


def t_concept_line():
    line = "오늘 무슨 일이 있었고, 신문마다 어떻게 다르게 말했고, 아직 끝나지 않은 건 무엇인가"
    return line not in JS and "이 순서로 읽습니다" not in JS, ""


t_thumb_fallback = lambda: ("it0.img" in JS and "arr(it.gallery)" in JS, ""); CASES = [
    ("홈 순서: 오늘의 사건 → 제목 비교 → 추적 움직임", t_order),
    ("스토리 그룹 유무 분기 없음", t_no_story_branch),
    ("제목 비교 승격: 실제 신문별 제목·판정 노출", t_compare_promoted),
    ("추적 움직임: 일정·최근 기록 노출", t_track_movement),
    ("컨셉 문장 없음", t_concept_line), ("카드 썸네일 폴백", t_thumb_fallback),
]


def main():
    bad = 0
    for name, fn in CASES:
        try:
            ok, info = fn()
        except Exception as e:  # noqa: BLE001
            ok, info = False, repr(e)
        print(("PASS" if ok else "FAIL"), "-", name, f"({info})" if info != "" else "")
        bad += 0 if ok else 1
    print(f"{len(CASES) - bad}/{len(CASES)} 통과")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
