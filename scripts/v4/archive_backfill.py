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


def load_archive_days(data_dir, only=None):
    """data/archive의 날짜 파일. only가 주어지면 그 날짜(YYYY-MM-DD)만 읽는다."""
    adir = os.path.join(data_dir, "archive")
    if not os.path.isdir(adir):
        return []
    out = []
    for fn in sorted(os.listdir(adir)):
        if not fn.endswith(".json") or fn == "index.json":
            continue
        if only is not None and fn[:-5] not in only:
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


def build(data_dir, store, frame_days=180, today=None, force=False):
    """아카이브 정본을 data/archive·editorial에서 (다시) 만든다.

    force=False면 이미 정본에 있는 날짜의 프레임과 이미 있는 말바꾸기·추적은 건너뛴다.
    그래서 배포·수집 때마다 불러도 비용이 거의 없다(새 날짜 1~2일치만 계산).
    """
    adir = os.path.join(data_dir, "archive")
    day_names = []
    if os.path.isdir(adir):
        day_names = sorted(fn[:-5] for fn in os.listdir(adir)
                           if fn.endswith(".json") and fn != "index.json" and B.d(fn[:-5]))
    today = today or (B.d(day_names[-1]) if day_names else datetime.now(KST).date())

    index = A.load_index(store)
    have_frame_dates = {r.get("date") for r in index.get("frame") or []}
    have_flip = {r.get("id") for r in index.get("flip") or []}
    have_track = {r.get("id") for r in index.get("track") or []}

    window = day_names[-frame_days:] if frame_days else day_names
    need_days = [x for x in window if force or x not in have_frame_dates]

    ed = A.load_json(A.EDITORIAL, {}) or {}
    need_mining = force or any(c.get("id") not in have_track for c in ed.get("cases") or [])
    items = B.archive_items(load_archive_days(data_dir)) if need_mining else []

    updated = today.isoformat()
    flip = []
    for st in ed.get("storylines") or []:
        until = B.d(st.get("until"))
        if until and today > until:
            continue
        if not force and st.get("id") in have_flip:
            continue
        try:
            flip.append(A.flip_from_editorial(st, updated))
        except Exception as ex:
            print(f"  [backfill] 말바꾸기 실패({st.get('id')}): {ex}", file=sys.stderr)

    track = []
    for c in ed.get("cases") or []:
        if not force and c.get("id") in have_track:
            continue
        try:
            extra = mined_events(c, items, today)
            track.append(A.track_from_editorial(c, extra, updated))
        except Exception as ex:
            print(f"  [backfill] 추적 실패({c.get('id')}): {ex}", file=sys.stderr)

    frames = []
    if need_days:
        parsed = dict((dt.isoformat(), (dt, rec)) for dt, rec in load_archive_days(data_dir, only=set(need_days)))
        for day in need_days:
            pair = parsed.get(day)
            if not pair:
                continue
            try:
                fr = B.auto_frames(pair[1], pair[0])
                if not fr:
                    continue
                rec2 = A.frame_record_from(fr, day)
                if rec2:
                    frames.append(rec2)
            except Exception as ex:
                print(f"  [backfill] 프레임 실패({day}): {ex}", file=sys.stderr)

    if not (flip or track or frames):
        A.recalc(index, datetime.now(KST).isoformat(timespec="seconds"), len(A.day_files(store)))
        A.write_json(A.store_paths(store), index)
        print(f"[backfill] 새로 쌓을 기록 없음 · 말바꾸기 {index['counts']['flip']} · 추적 {index['counts']['track']} · 프레임 {index['counts']['frame']}")
        return index

    print(f"[backfill] 새 날짜 {len(need_days)}일 · 말바꾸기 {len(flip)} · 추적 {len(track)} · 프레임 {len(frames)}")

    # 프레임은 날짜별 파일로, 말바꾸기·추적은 오늘 파일(이번에 적재한 날)로 남긴다.
    by_day = {}
    for fr in frames:
        by_day.setdefault(fr["date"], {"flip": [], "track": [], "frame": []})["frame"].append(fr)
    for day, recs in by_day.items():
        A.save_changes(store, day, recs, day)
    if flip or track:
        A.save_changes(store, updated, {"flip": flip, "track": track, "frame": []}, updated)

    A.merge_into(index, {"flip": flip, "track": track, "frame": frames}, updated)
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
    ap.add_argument("--force", action="store_true", help="이미 있는 기록도 다시 만든다(과거 재적재)")
    a = ap.parse_args()
    build(a.data, a.store, a.frame_days, B.d(a.today) if a.today else None, a.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
