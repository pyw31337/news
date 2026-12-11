#!/usr/bin/env python3
"""요약 게이트: data/today.json 최종 점검 (collect.yml, quality.py 뒤에 실행).

- 요약이 빈 이슈는 타임라인 제목으로 폴백 요약을 채운다 (collect.py 폴백의 2차 방어).
- ai.deep 문장 중복을 제거한다 (overlay 병합 지점의 2차 방어).
- 결과를 data/summary_gate.json에 기록하고, 그래도 빈 요약이 남으면 exit 1.
- 워크플로우에서는 continue-on-error로 실행한다: 게이트 실패가 배포를 막지 않고,
  다음 수집에서 고칠 수 있게 기록만 남긴다.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from summary_util import dedup_sentences, timeline_summary


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else 'data/today.json'
    with open(path, encoding='utf-8') as f:
        D = json.load(f)
    report = {'date': D.get('date'), 'empty_before': [], 'filled': [],
              'still_empty': [], 'deep_deduped': []}
    for iss in D.get('issues', []):
        if not iss.get('summary'):
            report['empty_before'].append(iss.get('id'))
            fb = timeline_summary(iss)
            if fb:
                iss['summary'] = fb
                if not iss.get('lead'):
                    iss['lead'] = fb[0]
                iss['summary_src'] = 'timeline-gate'
                report['filled'].append(iss.get('id'))
            else:
                report['still_empty'].append(iss.get('id'))
        ai = iss.get('ai') or {}
        deep = ai.get('deep') or ''
        if isinstance(deep, str) and deep:
            dd = dedup_sentences(deep)
            if dd != deep:
                ai['deep'] = dd
                report['deep_deduped'].append(iss.get('id'))
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(D, f, ensure_ascii=False, separators=(',', ':'))
    out = os.path.join(os.path.dirname(path) or '.', 'summary_gate.json')
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print('summary-gate:', json.dumps(report, ensure_ascii=False))
    return 1 if report['still_empty'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
