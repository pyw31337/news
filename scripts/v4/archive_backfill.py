#!/usr/bin/env python3
"""말 바꾸기 · 끝까지 추적 · 프레임 대조 아카이브 초기 적재(백필).

이 저장소의 data 브랜치에 남아 있는 과거 자료를 훑어 아카이브를 채운다.

  · 말 바꾸기   : 편집 앵커(scripts/v4/editorial.json)의 진술 이력 전체
  · 끝까지 추적 : 편집 앵커 사건의 연표 + data/archive의 과거 기사에서 찾은 후속 보도
  · 프레임 대조 : data/archive의 지난 날짜별 주요 이슈를 그날의 자동 프레임 대조로 재구성

사용
  python scripts/v4/archive_backfill.py --data data --store data/v4_archive --frame-days 180
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_home as B  # noqa: E402
import archive_store as A  # noqa: E402

KST = timezone(timedelta(hours=9))


def load_archive_days(data_dir):
    adir = os.path.join(data_dir, "archive")
    if not os.path.isdir(adir):
        return []
    out = []
    for fn in sorted(os.listdir(adir)):
        if not fn.endswith(".json") or fn == "index.json":
            continue
        dt = B.d(fn[:-5])
        if not dt:
            continue
        rec = A.load_json(os.path.join(adir, fn), {}) or {}
        if rec:
            out.append((dt, rec))
    return out


def mined_events(case, items, today):
    """편집 사건의 match 토큰으로 과거 기사에서 후속 보도를 찾는다(추정 없이 제목 근거만)."""
    start = B.d(case.get("start"))
    hits = []
    for it in items:
        if not it.get("date") or not it.get("title"):
            continue
        if start and it["date"] < start:
            continue
        if (today - it["date"]).days < 0:
            continue
        if not B.matches_case(case, it):
            continue
        hits.append({"date": it["date"].isoformat(), "title": B.one_line(it["title"], 110), "url": it.get("url") or ""})
    return hits


def build(data_dir, store, frame_days=180, today=None):
    ed = A.load_json(A.EDITORIAL, {}) or {}
    days = load_archive_days(data_dir)
    today = today or (days[-1][0] if days else datetime.now(KST).date())
    items = B.archive_items(days)

    updated = today.isoformat()
    flip = []
    for st in ed.get("storylines") or []:
        until = B.d(st.get("until"))
        if until and today > until:
            continue
        try:
            flip.append(A.flip_from_editorial(st, updated))
        except Exception as ex:
            print(f"  [backfill] 말바꾸기 실패({st.get('id')}): {ex}", file=sys.stderr)

    track = []
    for c in ed.get("cases") or []:
        try:
            extra = mined_events(c, items, today)
            track.append(A.track_from_editorial(c, extra, updated))
        except Exception as ex:
            print(f"  [backfill] 추적 실패({c.get('id')}): {ex}", file=sys.stderr)

    frames = []
    window = days[-frame_days:] if frame_days else days
    for dt, rec in window:
        try:
            fr = B.auto_frames(rec, dt)
            if not fr:
                continue
            rec2 = A.frame_record_from(fr, dt.isoformat())
            if rec2:
                frames.append(rec2)
        except Exception as ex:
            print(f"  [backfill] 프레임 실패({dt}): {ex}", file=sys.stderr)

    print(f"[backfill] 날짜 {len(days)}일 · 기사 {len(items)}건 · 말바꾸기 {len(flip)} · 추적 {len(track)} · 프레임 {len(frames)}")

    index = A.load_index(store)
    # 프레임은 날짜별 파일로, 말바꾸기·추적은 오늘 파일(이번에 적재한 날)로 남긴다.
    by_day = {}
    for fr in frames:
        by_day.setdefault(fr["date"], {"flip": [], "track": [], "frame": []})["frame"].append(fr)
    for day, recs in by_day.items():
        A.save_changes(store, day, recs, day)
    A.save_changes(store, updated, {"flip": flip, "track": track, "frame": []}, updated)

    merged = {"flip": flip, "track": track, "frame": frames}
    A.merge_into(index, merged, updated)
    A.recalc(index, datetime.now(KST).isoformat(timespec="seconds"), len(A.day_files(store)))
    A.write_json(A.store_paths(store), index)
    print(f"[backfill] 정본 {store} · 말바꾸기 {index['counts']['flip']} · 추적 {index['counts']['track']} · 프레임 {index['counts']['frame']}")
    return index


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data", help="data 브랜치 체크아웃 경로")
    ap.add_argument("--store", default="data/v4_archive")
    ap.add_argument("--frame-days", type=int, default=180)
    ap.add_argument("--today", default="")
    a = ap.parse_args()
    build(a.data, a.store, a.frame_days, B.d(a.today) if a.today else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
