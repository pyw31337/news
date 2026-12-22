#!/usr/bin/env python3
"""말 바꾸기 · 끝까지 추적 · 프레임 대조 — 누적 아카이브 정본 관리.

홈(v4_home.json)은 매 회차 하루치로 덮어써지므로, 화면에 실린 분석을
날짜별 기록으로 떼어 내 data 브랜치의 v4_archive/ 에 쌓는다.

  v4_archive/index.json        누적 정본(화면이 읽는 파일)
  v4_archive/YYYY-MM-DD.json   그날 새로 잡히거나 갱신된 기록(추가 전용)

사용
  python scripts/v4/archive_store.py _site/data/v4_home.json --store data/v4_archive
  python scripts/v4/archive_store.py --store data/v4_archive --rebuild   # 날짜 파일에서 정본 재구성
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EDITORIAL = os.environ.get("V4_EDITORIAL") or os.path.join(ROOT, "scripts", "v4", "editorial.json")

LANE_NAME = {"announce": "발표·공약", "investigate": "수사·청문", "court": "재판·제재", "closed": "유야무야·종결"}
SCHEMA = 1


# ── 유틸 ─────────────────────────────────────────────────────
def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def strip_tags(html):
    t = re.sub(r"<br\s*/?>", " ", str(html or ""))
    t = re.sub(r"<[^>]+>", "", t)
    t = (t.replace("&quot;", '"').replace("&#39;", "'").replace("&lt;", "<")
          .replace("&gt;", ">").replace("&amp;", "&"))
    return re.sub(r"\s+", " ", t).strip()


def one_line(s, n=200):
    t = re.sub(r"\s+", " ", str(s or "")).strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def norm(s):
    return re.sub(r"[^0-9a-z가-힣]+", "", str(s or "").lower())


def iso(day):
    try:
        return date.fromisoformat(str(day)[:10]).isoformat()
    except Exception:
        return ""


def short_to_iso(text):
    """'2018. 03. 19.' → '2018-03-19', '2018. 03.' → '2018-03-01'"""
    m = re.match(r"^(\d{4})\.\s*(\d{1,2})\.(?:\s*(\d{1,2})\.)?", str(text or ""))
    if not m:
        return ""
    y, mo, dd = int(m.group(1)), int(m.group(2)), int(m.group(3) or 1)
    try:
        return date(y, mo, dd).isoformat()
    except Exception:
        return ""


def split_heading(heading):
    """'① 한준호 · 조종사 시험' → ('한준호', '조종사 시험')"""
    h = re.sub(r"^[\s①-⑳0-9.]+", "", str(heading or "")).strip()
    parts = [p.strip() for p in h.split("·") if p.strip()]
    if len(parts) >= 2:
        return parts[0], " · ".join(parts[1:])
    return (parts[0] if parts else ""), ""


def frame_id(day, issue_title):
    h = hashlib.sha1(norm(issue_title).encode("utf-8")).hexdigest()[:8]
    return f"f-{day}-{h}"


# ── 레코드 정규화 ────────────────────────────────────────────
def statements_from_editorial(st):
    """편집 앵커의 진술 목록을 아카이브 문장으로."""
    out = []
    for s in st.get("statements") or []:
        src = s.get("source") or {}
        out.append({
            "date": iso(s.get("date")),
            "step": s.get("step") or s.get("label") or "",
            "who": s.get("who") or s.get("src") or "",
            "src": s.get("src") or "",
            "headline": s.get("headline") or "",
            "quote": strip_tags(s.get("quote")),
            "quote_html": s.get("quote") or "",
            "note": s.get("note") or "",
            "tone": s.get("tone") or "ok",
            "url": src.get("url") or "",
            "source_label": src.get("label") or "",
        })
    for b in st.get("beyond") or []:
        src = b.get("source") or {}
        out.append({
            "date": iso(b.get("date")), "step": b.get("step") or b.get("label") or "",
            "who": b.get("who") or "", "src": "", "headline": b.get("headline") or "",
            "quote": strip_tags(b.get("quote")),
            "quote_html": b.get("quote") or "", "note": b.get("note") or "",
            "tone": b.get("tone") or "", "url": src.get("url") or "",
            "source_label": src.get("label") or "", "next": True,
        })
    for o in (st.get("old"), st.get("new")):
        if not isinstance(o, dict):
            continue
        out.append({
            "date": iso(o.get("date")), "step": "이전" if o is st.get("old") else "지금",
            "who": o.get("src") or "", "src": o.get("src") or "",
            "headline": o.get("headline") or "", "bureau": o.get("bureau") or "",
            "quote": strip_tags(o.get("quote")), "quote_html": o.get("quote") or "",
            "note": o.get("note") or "", "tone": "ok" if o is st.get("old") else "mixed",
            "url": o.get("url") or "", "source_label": o.get("src") or "",
        })
    out.sort(key=lambda x: x["date"])
    return out


def _side_from_stmt(s):
    """아카이브 진술 → 카드 앞·뒤 비교용 문장."""
    return {
        "date": s.get("date") or "", "headline": s.get("headline") or "",
        "bureau": s.get("bureau") or "", "quote": s.get("quote") or "",
        "quote_html": s.get("quote_html") or "", "note": s.get("note") or "",
        "src": s.get("src") or s.get("who") or "", "url": s.get("url") or "",
    }


def build_sides(stmts):
    """처음과 마지막 시점만 골라 나란히 비교할 두 문장으로."""
    dates = sorted({s.get("date") for s in stmts if s.get("date")})
    if len(dates) < 2:
        return []
    first = next(s for s in stmts if s.get("date") == dates[0])
    last = next(s for s in reversed(stmts) if s.get("date") == dates[-1])
    return [_side_from_stmt(first), _side_from_stmt(last)]


def flip_record(*, rid, kind, subject, topic, title, role="", summary="", changes=0,
                statements=None, next_=None, auto=False, updated="", tags=None,
                subject_type="person", issue="", context="", context_url="", context_label="",
                basis="", sides=None, summary_override=""):
    stmts = [s for s in (statements or []) if s.get("date") and not s.get("next")]
    stmts.sort(key=lambda s: (s["date"], s.get("quote", "")))
    upcoming = [s for s in (statements or []) if s.get("date") and s.get("next")]
    dates = [s["date"] for s in stmts]
    if not changes and len(set(dates)) > 1:
        changes = len(set(dates)) - 1
    return {
        "id": rid, "kind": kind, "subject": subject, "role": role, "topic": topic,
        "subject_type": subject_type or "person", "issue": issue or "",
        "title": title or f"{subject} · {topic}".strip(" ·"),
        "summary": summary_override or summary, "changes": changes,
        "first": dates[0] if dates else "", "last": dates[-1] if dates else "",
        "statements": stmts,
        "sides": sides if sides is not None else build_sides(stmts),
        "context": context or "", "context_url": context_url or "", "context_label": context_label or "",
        "basis": basis or ("title" if auto else "editorial"),
        "upcoming": upcoming or None,
        "tags": [t for t in (tags or []) if t],
        "next": next_ or None,
        "auto": bool(auto), "updated": updated,
    }


def flip_from_built(s, ed, updated):
    """v4_home의 storyline(간트·대조) → 아카이브 말바꾸기 레코드."""
    rid = s.get("id") or norm(s.get("heading"))
    seed = ed.get(rid) or {}
    subject, topic = split_heading(s.get("heading"))
    entity = seed.get("entity") or ""
    if entity and entity not in subject:
        subject = entity
    subject = s.get("subject") or subject
    topic = topic or " · ".join(seed.get("topic") or [])
    tags = list(seed.get("topic") or [])
    role = seed.get("role") or s.get("role") or ""
    subject_type = s.get("subject_type") or seed.get("subject_type") or "person"
    issue = s.get("issue") or seed.get("issue") or (tags[0] if tags else "")
    context = seed.get("context") or s.get("context") or ""
    context_url = seed.get("context_url") or s.get("context_url") or ""
    context_label = seed.get("context_label") or s.get("context_label") or ""
    sides = None

    if seed.get("statements") or seed.get("old"):
        stmts = statements_from_editorial(seed)
        summary = (seed.get("changed") or {}).get("sub") or ""
        changes = int((seed.get("changed") or {}).get("value") or 0)
        nxt = seed.get("next")
    else:  # 자동 추출 pair — 제목에 인용된 두 시점
        stmts, summary, changes, nxt = [], "", 0, None
        old, new = s.get("old") or {}, s.get("new") or {}
        for side, step, tone in ((old, "이전", "ok"), (new, "지금", "mixed")):
            if not side:
                continue
            stmts.append({
                "date": iso(side.get("iso")) or short_to_iso(side.get("date")),
                "step": step, "who": side.get("src") or "", "src": side.get("src") or "",
                "headline": side.get("headline") or "", "bureau": side.get("bureau") or "",
                "quote": strip_tags(side.get("quote_html") or side.get("quote")),
                "quote_html": side.get("quote_html") or side.get("quote") or "",
                "note": side.get("note") or "", "tone": tone,
                "url": side.get("url") or "", "source_label": side.get("src") or "",
            })
        sides = [
            {"date": x["date"], "headline": x["headline"], "bureau": x["bureau"],
             "quote": x["quote"], "quote_html": x["quote_html"], "note": x["note"],
             "src": x["src"], "url": x["url"]}
            for x in stmts[:1] + stmts[-1:]
        ] if len(stmts) >= 2 else None
        head = s.get("heading") or ""
        if "제목에 드러난 말 바꾸기" in head:
            subject = head.split("·")[0].strip() or subject
            topic = "제목에 드러난 말 바꾸기"
            title = head
        # 두 시점짜리 자동 카드에 'N회 말 바뀜' 같은 횟수를 붙이지 않는다(판단은 독자가).
        changes = 0 if s.get("kind") != "gantt" else max(0, len({x["date"] for x in stmts}) - 1)

    if s.get("kind") == "gantt":
        k = next((x for x in (s.get("kpis") or []) if x.get("label") == "말 바뀐 횟수"), None)
        if k:
            try:
                changes = int(str(k.get("value", changes)).replace(",", ""))
            except Exception:
                pass
            summary = summary or k.get("sub") or ""

    return flip_record(
        rid=rid, kind=s.get("kind") or "pair", subject=subject, topic=topic,
        title=subject + (" · " + topic if topic else ""),
        role=role, summary=summary, changes=changes, statements=stmts, next_=nxt,
        auto=rid not in ed, updated=updated, tags=tags,
        subject_type=subject_type, issue=issue, context=context,
        context_url=context_url, context_label=context_label,
        basis=s.get("basis") or ("title" if rid not in ed else "editorial"), sides=sides,
        summary_override=s.get("summary") or "",
    )


def flip_from_editorial(st, updated):
    subject, topic = split_heading(st.get("heading"))
    entity = st.get("entity") or ""
    if entity and entity not in subject:
        subject = entity
    subject = st.get("subject") or subject
    tags = list(st.get("topic") or [])
    return flip_record(
        rid=st.get("id") or norm(st.get("heading")), kind=st.get("kind") or "pair",
        subject=subject, topic=topic,
        title=subject + (" · " + topic if topic else ""),
        role=st.get("role") or "",
        summary=(st.get("changed") or {}).get("sub") or "",
        changes=int((st.get("changed") or {}).get("value") or 0),
        statements=statements_from_editorial(st), next_=st.get("next"),
        auto=False, updated=updated, tags=tags,
        subject_type=st.get("subject_type") or "person",
        issue=st.get("issue") or (tags[0] if tags else ""),
        context=st.get("context") or "", context_url=st.get("context_url") or "",
        context_label=st.get("context_label") or "", basis="editorial",
    )


def track_record(*, rid, title, lane, start, events, status="", auto=False, updated=""):
    ev = []
    seen = set()
    for e in events or []:
        dt, ttl = iso(e.get("date")), one_line(e.get("title"), 160)
        if not dt or not ttl:
            continue
        k = (dt, norm(ttl)[:60])
        if k in seen:
            continue
        seen.add(k)
        ev.append({"date": dt, "title": ttl, "url": e.get("url") or ""})
    ev.sort(key=lambda x: x["date"])
    last = max([iso(start)] + [e["date"] for e in ev]) if (start or ev) else ""
    lane = lane or ("" if auto else "announce")   # 자동 사건은 단계 근거가 없으면 비워 둔다
    return {
        "id": rid, "title": title, "lane": lane,
        "lane_name": LANE_NAME.get(lane, ""),
        "start": iso(start) or (ev[0]["date"] if ev else ""), "last": last,
        "status": status or "", "events": ev, "auto": bool(auto), "updated": updated,
    }


def track_from_built(c, updated):
    return track_record(
        rid=c.get("id") or norm(c.get("title")), title=c.get("title") or "",
        lane=c.get("lane"), start=c.get("start"),
        events=[{"date": t.get("iso") or t.get("date"), "title": t.get("title"), "url": t.get("url")}
                for t in (c.get("trail") or [])],
        status=c.get("status") or "", auto=str(c.get("id") or "").startswith("a-"), updated=updated,
    )


def track_from_editorial(c, extra_events, updated):
    seed_events = [{"date": t.get("date"), "title": t.get("title"), "url": t.get("url")}
                   for t in (c.get("trail") or [])]
    return track_record(
        rid=c.get("id") or norm(c.get("title")), title=c.get("title") or "",
        lane=c.get("lane"), start=c.get("start"),
        events=seed_events + list(extra_events or []),
        status=c.get("status") or "", auto=False, updated=updated,
    )


def frame_record_from(f, updated):
    day = iso(f.get("date")) or updated
    presses = [{
        "press": p.get("press") or "", "headline": one_line(p.get("headline"), 160),
        "url": p.get("url") or "", "time": p.get("time") or "",
        "plus": [x for x in (p.get("plus") or []) if x][:3],
        "minus": [x for x in (p.get("minus") or []) if x][:3],
    } for p in (f.get("presses") or []) if p.get("press")]
    presses = [p for p in presses if p["headline"]]
    if len(presses) < 2:
        return None
    issue = one_line(f.get("issue_title") or f.get("issue") or presses[0]["headline"], 180)
    table = [{"issue": r.get("issue") or "", "yes": list(r.get("yes") or [])}
             for r in (f.get("table") or []) if r.get("issue")]
    return {
        "id": frame_id(day, issue), "date": day, "issue": issue,
        "presses": presses, "table": table,
        "verdict": one_line(f.get("verdict"), 300),
        "auto": bool(f.get("auto", True)), "updated": updated,
    }


# ── 병합 ─────────────────────────────────────────────────────
def _merge_statements(a, b):
    out = {}
    for s in list(a or []) + list(b or []):
        if not s.get("date"):
            continue
        k = (s["date"], norm(s.get("quote"))[:80])
        if k not in out:
            out[k] = s
        else:
            cur = out[k]
            for f in ("quote_html", "note", "url", "source_label", "who", "step"):
                if not cur.get(f) and s.get(f):
                    cur[f] = s[f]
    return sorted(out.values(), key=lambda s: (s["date"], s.get("quote", "")))


def merge_flip(old, new):
    stmts = _merge_statements(old.get("statements"), new.get("statements"))
    dates = [s["date"] for s in stmts]
    merged = dict(new)
    merged["statements"] = stmts
    merged["first"] = dates[0] if dates else min(filter(None, [old.get("first"), new.get("first")]), default="")
    merged["last"] = dates[-1] if dates else max(filter(None, [old.get("last"), new.get("last")]), default="")
    merged["changes"] = max(int(old.get("changes") or 0), int(new.get("changes") or 0))
    merged["summary"] = new.get("summary") or old.get("summary") or ""
    merged["role"] = new.get("role") or old.get("role") or ""
    merged["title"] = new.get("title") or old.get("title") or ""
    merged["topic"] = new.get("topic") or old.get("topic") or ""
    merged["next"] = new.get("next") or old.get("next")
    merged["auto"] = bool(old.get("auto") and new.get("auto"))
    merged["updated"] = new.get("updated") or old.get("updated")
    # 주체 유형·쟁점·맥락은 한 번 정해지면 유지한다(필터가 흔들리지 않게).
    for f in ("subject_type", "subject", "issue", "role", "context", "context_url", "context_label", "basis", "kind"):
        merged[f] = new.get(f) or old.get(f) or ""
    if merged.get("subject_type") == "" and old.get("subject_type"):
        merged["subject_type"] = old["subject_type"]
    merged["sides"] = build_sides(stmts)
    return merged


def merge_track(old, new):
    ev = {}
    for e in list(old.get("events") or []) + list(new.get("events") or []):
        k = (e.get("date", ""), norm(e.get("title"))[:60])
        if k not in ev:
            ev[k] = e
        elif not ev[k].get("url") and e.get("url"):
            ev[k]["url"] = e["url"]
    events = sorted(ev.values(), key=lambda e: e.get("date", ""))
    merged = dict(new)
    merged["events"] = events
    merged["start"] = min([x for x in [old.get("start"), new.get("start")] if x], default="")
    merged["last"] = max([x for x in [old.get("last"), new.get("last")] if x], default="")
    # 더 최근 상태를 남긴다
    if (old.get("last") or "") > (new.get("last") or ""):
        merged["status"] = old.get("status") or new.get("status") or ""
    else:
        merged["status"] = new.get("status") or old.get("status") or ""
    merged["title"] = new.get("title") or old.get("title") or ""
    merged["lane"] = (new.get("lane") or "") if new.get("auto") else (new.get("lane") or old.get("lane") or "announce")
    merged["lane_name"] = LANE_NAME.get(merged["lane"], "")
    merged["auto"] = bool(old.get("auto") and new.get("auto"))
    merged["updated"] = new.get("updated") or old.get("updated")
    return merged


def merge_into(index, recs, updated):
    """index(dict)에 레코드를 병합하고, 실제로 추가·갱신된 레코드만 돌려준다."""
    changed = {"flip": [], "track": [], "frame": []}
    for cat in ("flip", "track", "frame"):
        pool = {r["id"]: r for r in index.get(cat) or [] if r.get("id")}
        for rec in recs.get(cat) or []:
            if not rec or not rec.get("id"):
                continue
            old = pool.get(rec["id"])
            if not old:
                pool[rec["id"]] = rec
                changed[cat].append(rec)
                continue
            if cat == "flip":
                new = merge_flip(old, rec)
            elif cat == "track":
                new = merge_track(old, rec)
            else:
                new = rec
            if json.dumps(new, ensure_ascii=False, sort_keys=True) != json.dumps(old, ensure_ascii=False, sort_keys=True):
                pool[rec["id"]] = new
                changed[cat].append(new)
        index[cat] = sorted(pool.values(), key=lambda r: (r.get("last") or r.get("date") or "", r["id"]), reverse=True)
    return changed


def recalc(index, updated, days=0):
    index["schema"] = SCHEMA
    index["updated"] = updated
    index["counts"] = {c: len(index.get(c) or []) for c in ("flip", "track", "frame")}
    all_dates = []
    for c in ("flip", "track"):
        for r in index.get(c) or []:
            all_dates += [r.get("first"), r.get("last")]
    all_dates += [r.get("date") for r in index.get("frame") or []]
    all_dates = [x for x in all_dates if x]
    index["range"] = {"from": min(all_dates) if all_dates else "", "to": max(all_dates) if all_dates else "",
                      "days": days}
    return index


# ── 저장/읽기 ────────────────────────────────────────────────
def store_paths(store):
    return os.path.join(store, "index.json")


def load_index(store):
    idx = load_json(store_paths(store), None)
    if not isinstance(idx, dict):
        idx = {"schema": SCHEMA, "flip": [], "track": [], "frame": []}
    for c in ("flip", "track", "frame"):
        idx.setdefault(c, [])
    return idx


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def day_files(store):
    if not os.path.isdir(store):
        return []
    return sorted(f[:-5] for f in os.listdir(store)
                  if re.match(r"^\d{4}-\d{2}-\d{2}\.json$", f))


def save_changes(store, day, changed, updated):
    """그날의 변경분을 날짜 파일에 남기고 정본(index)을 갱신한다."""
    if not any(changed.get(c) for c in ("flip", "track", "frame")):
        return 0
    path = os.path.join(store, f"{day}.json")
    prev = load_json(path, None) or {"date": day, "flip": [], "track": [], "frame": []}
    merged_msgs = {"flip": {}, "track": {}, "frame": {}}
    for cat in ("flip", "track", "frame"):
        for r in (prev.get(cat) or []):
            merged_msgs[cat][r["id"]] = r
        for r in changed.get(cat) or []:
            if r["id"] in merged_msgs[cat]:
                base = merged_msgs[cat][r["id"]]
                merged_msgs[cat][r["id"]] = merge_flip(base, r) if cat == "flip" else (
                    merge_track(base, r) if cat == "track" else r)
            else:
                merged_msgs[cat][r["id"]] = r
    daydoc = {"date": day, "updated": updated,
              "counts": {c: len(merged_msgs[c]) for c in merged_msgs},
              "flip": list(merged_msgs["flip"].values()),
              "track": list(merged_msgs["track"].values()),
              "frame": list(merged_msgs["frame"].values())}
    write_json(path, daydoc)
    return len(daydoc["flip"]) + len(daydoc["track"]) + len(daydoc["frame"])


def rebuild(store, updated=None):
    """날짜 파일 전체를 다시 병합해 index.json을 만든다."""
    index = {"schema": SCHEMA, "flip": [], "track": [], "frame": []}
    days = day_files(store)
    for day in days:
        rec = load_json(os.path.join(store, f"{day}.json"), {}) or {}
        merge_into(index, rec, rec.get("updated") or day)
    recalc(index, updated or datetime.now(KST).isoformat(timespec="seconds"), len(days))
    write_json(store_paths(store), index)
    return index


def load_editorial():
    ed = load_json(EDITORIAL, {}) or {}
    return {s.get("id"): s for s in (ed.get("storylines") or []) if s.get("id")}


def records_from_home(home, updated=None):
    """v4_home.json → {flip, track, frame} 레코드."""
    updated = updated or iso(home.get("date")) or datetime.now(KST).date().isoformat()
    ed = load_editorial()
    flip = []
    for s in home.get("storylines") or []:
        try:
            flip.append(flip_from_built(s, ed, updated))
        except Exception as ex:  # 레코드 하나가 전체 적재를 막지 않게
            print(f"  [archive] 말바꾸기 변환 실패({s.get('id')}): {ex}", file=sys.stderr)
    track = []
    for c in (home.get("tracked") or {}).get("cases") or []:
        try:
            track.append(track_from_built(c, updated))
        except Exception as ex:
            print(f"  [archive] 추적 변환 실패({c.get('id')}): {ex}", file=sys.stderr)
    frame = []
    if home.get("frames"):
        try:
            fr = frame_record_from(home["frames"], updated)
            if fr:
                frame.append(fr)
        except Exception as ex:
            print(f"  [archive] 프레임 변환 실패: {ex}", file=sys.stderr)
    return {"flip": flip, "track": track, "frame": frame}


def ingest(home_path, store, quiet=False):
    home = load_json(home_path, None)
    if not isinstance(home, dict):
        print(f"[archive] v4_home.json 없음: {home_path}", file=sys.stderr)
        return 0
    updated = iso(home.get("date")) or datetime.now(KST).date().isoformat()
    recs = records_from_home(home, updated)
    index = load_index(store)
    changed = merge_into(index, recs, updated)
    n = save_changes(store, iso(home.get("date")) or updated, changed, updated)
    recalc(index, datetime.now(KST).isoformat(timespec="seconds"), len(day_files(store)))
    write_json(store_paths(store), index)
    if not quiet:
        print(f"[archive] {store} · {updated} · 말바꾸기 {index['counts']['flip']} · 추적 {index['counts']['track']}"
              f" · 프레임 {index['counts']['frame']} (이번 갱신 {n})")
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("home", nargs="?", help="v4_home.json 경로")
    ap.add_argument("--store", required=True, help="v4_archive 디렉터리")
    ap.add_argument("--rebuild", action="store_true", help="날짜 파일에서 정본 재구성")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    if a.rebuild:
        idx = rebuild(a.store)
        print(f"[archive] rebuild · 말바꾸기 {idx['counts']['flip']} · 추적 {idx['counts']['track']} · 프레임 {idx['counts']['frame']}")
        return 0
    if not a.home:
        ap.error("v4_home.json 경로가 필요합니다")
    ingest(a.home, a.store, a.quiet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
