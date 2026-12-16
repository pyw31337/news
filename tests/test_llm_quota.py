"""llm_quota 402 처리 단위 테스트 (네트워크 불필요).

실행: python3 tests/test_llm_quota.py
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import llm_quota  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, extra=''):
    (PASS if cond else FAIL).append(name)
    print(('PASS ' if cond else 'FAIL ') + name + ((' — ' + str(extra)) if extra else ''))



def main():
    PASS.clear(); FAIL.clear()
    tmp = tempfile.mkdtemp(prefix='llm_quota_test_')
    try:
        llm_quota.setup(tmp)
        MODELS = ['gemini-3.8-flash', 'gemini-3.5-flash-lite']

        check('c0 초기에는 prepaid 아님', llm_quota.prepaid_out() is False)
        check('c1 초기 order는 모델 반환', llm_quota.order(MODELS, 'deep') == MODELS)

        # 402 한 번 맞으면 그날은 전부 멈춘다
        msg402 = 'Your prepayment credits are depleted. Add funds to continue.'
        check('c2 limited(402) True', llm_quota.limited('gemini-3.8-flash', 402, msg402) is True)
        check('c3 prepaid_out True', llm_quota.prepaid_out() is True)
        check('c4 order 빈 목록', llm_quota.order(MODELS, 'deep') == [])
        check('c5 order 가벼운 작업도 빈 목록', llm_quota.order(MODELS, 'cat') == [])
        check('c6 402 모델 out 기록', llm_quota.today()['gemini-3.8-flash']['out'] is True)
        check('c7 402 모델 prepaid 기록', llm_quota.today()['gemini-3.8-flash'].get('prepaid') is True)
        check('c8 llm_quota.json에 prepaid 날짜 기록',
              json.load(open(os.path.join(tmp, 'db', 'llm_quota.json')))['prepaid']['date'] == llm_quota._day())

        # 다음 날이면 다시 시도한다(날짜를 어제로 돌려 시뮬레이션)
        llm_quota.S['prepaid']['date'] = '2000-01-01'
        check('c9 날짜가 바뀌면 prepaid 해제', llm_quota.prepaid_out() is False)
        check('c10 다음 날 order 복원(402 모델은 그날 out이라 제외)',
              llm_quota.order(MODELS, 'deep') == ['gemini-3.5-flash-lite'], llm_quota.order(MODELS, 'deep'))
        llm_quota.S['prepaid']['date'] = llm_quota._day()

        # 429 하루 한도 동작은 그대로 (다른 모델)
        check('c11 429 PerDay limited True',
              llm_quota.limited('gemini-3.5-flash-lite', 429, 'Quota exceeded for quota metric PerDay') is True)
        check('c12 429 분당 한도는 False',
              llm_quota.limited('gemini-3.5-flash-lite', 429, 'Quota exceeded for quota metric PerMinute') is False)
        # 402와 무관한 500은 False
        llm_quota.S['prepaid'] = {}
        check('c13 500은 False', llm_quota.limited('gemini-3.5-flash-lite', 500, 'Internal error') is False)
        check('c14 is_prepaid_out는 코드만 본다',
              llm_quota.is_prepaid_out(402, '') is True and llm_quota.is_prepaid_out(429, '') is False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\n%d passed, %d failed' % (len(PASS), len(FAIL)))
    return 1 if FAIL else 0


def test_llm_quota():
    assert main() == 0


if __name__ == '__main__':
    sys.exit(main())
