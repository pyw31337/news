#!/usr/bin/env python3
"""렛츠뉴스 원장 연결기 및 누락 큐 생성기 (Wave 1 · 정적 샤드 전용).

규격: pyw31337/all/docs/ledger-link-contract.md (lets.missing_queue.v1, PR #46~#51)
원칙:
  - D1 교차 조회 전면 금지. GitHub Pages 정적 샤드와 리다이렉트 파일만 사용한다.
  - 렛츠피플(person, org) 및 렛츠로(statute, precedent, bill)만 연결한다.
  - 렛츠피플의 은퇴 ID(profile-aliases / orgs/redirects.json)를 대표 ID로 자동 추적한다.
  - 소유 원장이나 샤드를 읽지 못해도 배포를 멈추지 않고 기존 연결·큐를 보존하며
    ext.<owner>_sync에 상태와 경고를 기록한다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

KST = timezone(timedelta(hours=9))
SERVICE = "news"
BASE_URL = "https://pyw31337.github.io/"
NEWS_HOME = "https://pyw31337.github.io/news/"

# lets-entity.js / gap_queue.py 와 동일한 JavaScript 공백 집합 (U+FEFF 포함, U+0085 제외)
WS_RE = re.compile(
    "[\t\n\u000b\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+"
)

KIND_OWNER = {
    "person": "people",
    "org": "people",
    "statute": "law",
    "precedent": "law",
    "bill": "law",
}

ORG_NAME_RE = re.compile(
    r"(?:당|총학|총학생회|대학교?|위원회|위|협회|재단|노조|연합|연대|청|처|부처|법원|검찰|경찰|은행|그룹|전자|증권|건설|방송|신문|일보|뉴스|회담|구단|병원|연구원|연구소|공사|공단|센터|캠퍼스)$"
    r"|^(?:국힘|민주|여당|야당|정부|국회|청와대|대통령실|공수처|국정원|합참|헌재|대법|금감원|한전|한은|기재부|문체부|행안부|국방부|외교부|법무부|복지부|국토부|산업부|과기부|교육부|노동부|여가부|환경부|농식품부|해수부|중기부|방통위|방미통위|공정위|금융위|선관위|감사원|SBS|KBS|MBC|JTBC|YTN|TV조선|채널A|KDI|SK|LG|KT|CJ|GS|HD|POSCO)$"
)
PLACE_SKIP_RE = re.compile(
    r"^(?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주|북항|김해|쿠바|미국|중국|일본|북한|러시아|유럽|한국|대한민국|국내|해외|전국|수도권)$"
)
NON_ENTITY_RE = re.compile(
    r"^(?:속보|단독|종합|영상|사진|날씨|해넘이|해돋이|눈비|강추위|뉴스UP|대기록|유느님|돔구장|문학경기장|미래캠|우주의학|코스피|코스닥|다우|나스닥|비트코인|환율|금리|집값|부동산|여당서|야당서|전남광주)$"
    r"|(?:연예대상|연기대상|가요대전|시상식|올림픽|월드컵)$"
)

# 기사·이슈 본문에서 법령·판례·의안 후보를 추출하는 보수적 정규식
STATUTE_RE = re.compile(
    r"(?<![가-힣A-Za-z0-9])([가-힣][가-힣A-Za-z0-9·]{1,28}(?:특별조치법|특례법|특별법|기본법|시행령|시행규칙|법률|법))(?![가-힣A-Za-z0-9])"
)
STATUTE_STOP = {
    "방법", "기법", "화법", "해법", "수법", "전법", "비법", "문법", "어법", "용법", "작법",
    "요법", "처법", "불법", "합법", "적법", "위법", "사법", "입법", "헌법재판", "건강법",
    "공부법", "투자법", "관리법", "사용법", "활용법", "대응법", "해결법", "예방법", "치료법",
    "식사법", "운동법", "호흡법", "수면법", "계산법", "표기법", "발음법", "정리법", "생존법",
    "일몰법", "개정법", "현행법", "관련법", "해당법", "상위법", "하위법", "국내법", "국제법",
    "실정법", "자연법", "성문법", "불문법", "일반법", "특별법", "기본법", "시행령", "시행규칙",
}
PRECEDENT_RE = re.compile(r"(?<![0-9])((?:19|20)\d{2}[가-힣]{1,3}\d{2,6})(?![0-9])")
BILL_RE = re.compile(
    r"(?<![가-힣A-Za-z0-9])([가-힣][가-힣A-Za-z0-9·\s]{2,36}(?:일부개정법률안|전부개정법률안|제정법률안|특별법안|개정법률안|법률안))(?![가-힣A-Za-z0-9])"
)

POLITICAL_OCC_RE = re.compile(r"^(?:politics|legal|public|social|business|economy)$")


def now_kst() -> datetime:
    return datetime.now(KST)


def now_iso() -> str:
    return now_kst().isoformat(timespec="seconds")


def today_str() -> str:
    return now_kst().strftime("%Y-%m-%d")


def base_name(s: Any) -> str:
    t = unicodedata.normalize("NFKC", "" if s is None else str(s)).lower()
    return WS_RE.sub(" ", t).strip(" ")


def shard_of(name: str) -> str:
    q = base_name(name)
    h = 0
    for ch in q:
        h = (h * 31 + ord(ch)) % 256
    return f"{h:02x}"


def alias_shard_of(entity_id: str, buckets: int = 64) -> str:
    s = sum(ord(ch) for ch in str(entity_id))
    return f"{s % buckets:02x}"


def queue_id(service: str, kind: str, name: str) -> str:
    raw = f"{service}|{kind}|{base_name(name)}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


class StaticLedgerClient:
    """GitHub Pages 정적 원장 샤드 및 리다이렉트 조회 클라이언트 (D1 미사용)."""

    def __init__(self, base_url: str = BASE_URL, timeout: int = 12, fetcher=None):
        self.base_url = base_url.rstrip("/") + "/"
        self.timeout = timeout
        self._fetcher = fetcher or self._http_get_json
        self._cache: dict[str, Any] = {}
        self.indexes: dict[str, dict[str, Any] | None] = {}
        self.warnings: dict[str, list[dict[str, str]]] = {"people": [], "law": []}
        self.owner_ok: dict[str, bool] = {"people": True, "law": True}
        self._org_redirects: dict[str, str] | None = None
        self._org_redirects_loaded = False

    def _http_get_json(self, url: str) -> tuple[int, Any]:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "LetsNews-LedgerLinker/1.0 (+https://pyw31337.github.io/news/)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, None
        except Exception:
            return 0, None

    def _get_cached(self, rel_path: str) -> tuple[int, Any]:
        if rel_path not in self._cache:
            self._cache[rel_path] = self._fetcher(self.base_url + rel_path.lstrip("/"))
        return self._cache[rel_path]

    def _warn(self, owner: str, code: str, message: str):
        if not any(w["code"] == code and w["message"] == message for w in self.warnings[owner]):
            self.warnings[owner].append({"code": code, "message": message})

    def load_owner_index(self, owner: str) -> dict[str, Any] | None:
        if owner in self.indexes:
            return self.indexes[owner]
        status, data = self._get_cached(f"{owner}/ledger/index.json")
        if status == 200 and isinstance(data, dict) and isinstance(data.get("kinds"), dict):
            self.indexes[owner] = data
            return data
        self.indexes[owner] = None
        self.owner_ok[owner] = False
        self._warn(owner, "owner_ledger_or_redirects_unavailable", f"{owner}/ledger/index.json HTTP {status}")
        return None

    def _load_org_redirects(self) -> dict[str, str]:
        if self._org_redirects_loaded:
            return self._org_redirects or {}
        self._org_redirects_loaded = True
        status, data = self._get_cached("people/data/orgs/redirects.json")
        if status == 200 and isinstance(data, dict):
            raw_map = data.get("redirects") if isinstance(data.get("redirects"), dict) else data
            cleaned: dict[str, str] = {}
            for k, v in raw_map.items():
                if isinstance(k, str) and isinstance(v, str):
                    cleaned[k] = v
                elif isinstance(k, str) and isinstance(v, dict) and isinstance(v.get("to") or v.get("id"), str):
                    cleaned[k] = v.get("to") or v.get("id")
            self._org_redirects = cleaned
            return cleaned
        if status == 200:
            self.owner_ok["people"] = False
            self._warn("people", "owner_redirects_invalid", "people/data/orgs/redirects.json invalid schema")
        elif status != 404:
            self.owner_ok["people"] = False
            self._warn("people", "owner_ledger_or_redirects_unavailable", f"people/data/orgs/redirects.json HTTP {status}")
        self._org_redirects = {}
        return {}

    def canonical_id(self, kind: str, raw_id: str) -> str:
        """은퇴 ID(retired ID)를 리다이렉트 테이블에 따라 대표 ID로 추적한다."""
        cur = str(raw_id or "").strip()
        if not cur:
            return cur
        seen = {cur}
        if kind == "org":
            redir = self._load_org_redirects()
            for _ in range(5):
                nxt = redir.get(cur)
                if not nxt or nxt in seen:
                    break
                seen.add(nxt)
                cur = nxt
            return cur
        if kind == "person":
            for _ in range(5):
                sh = alias_shard_of(cur, 64)
                status, data = self._get_cached(f"people/data/profile-aliases/{sh}.json")
                if status != 200 or not isinstance(data, dict):
                    break
                table = data.get("aliases") if isinstance(data.get("aliases"), dict) else data
                val = table.get(cur)
                nxt = val if isinstance(val, str) else (val.get("to") or val.get("id") if isinstance(val, dict) else None)
                if not nxt or nxt in seen:
                    break
                seen.add(nxt)
                cur = nxt
            return cur
        return cur

    def canonical_url(self, kind: str, cand: dict[str, Any]) -> str | None:
        cid = str(cand.get("id") or "").strip()
        if not cid:
            return None
        if kind == "person":
            return f"{self.base_url}people/person.html?id={urllib.parse.quote(cid, safe='')}"
        if kind == "org":
            return f"{self.base_url}people/org.html?id={urllib.parse.quote(cid, safe='')}"
        if kind == "statute":
            if re.fullmatch(r"\d{1,6}", cid):
                cid = cid.zfill(6)
            return f"{self.base_url}law/statutes.html?law={urllib.parse.quote(cid, safe='')}"
        if kind == "precedent":
            t = str(cand.get("t") or "prec").strip()
            y = str(cand.get("y") or "").strip()
            if not re.fullmatch(r"\d{4}", y):
                return None
            return f"{self.base_url}law/cases.html?t={urllib.parse.quote(t, safe='')}&id={urllib.parse.quote(cid, safe='')}&y={y}"
        if kind == "bill":
            return f"{self.base_url}law/bills.html?no={urllib.parse.quote(cid, safe='')}"
        return None

    def fallback_url(self, kind: str, name: str) -> str | None:
        q = urllib.parse.quote(name, safe="")
        if kind == "person":
            return f"{self.base_url}people/people.html?q={q}"
        if kind == "org":
            return f"{self.base_url}people/orgs.html?q={q}"
        if kind == "precedent":
            return f"{self.base_url}law/cases.html?q={q}"
        if kind == "bill":
            return f"{self.base_url}law/bills.html?q={q}"
        return None  # statute는 ?q= 미지원

    def resolve(self, kind: str, name: str, category: str = "") -> dict[str, Any]:
        """이름을 정적 샤드로 해석하고 은퇴 ID를 추적한다."""
        owner = KIND_OWNER[kind]
        idx = self.load_owner_index(owner)
        norm = base_name(name)
        if not norm:
            return {"status": "invalid", "candidates": [], "url": None, "id": None}
        if idx is None:
            return {"status": "unavailable", "cause": "owner_ledger_or_redirects_unavailable", "candidates": [], "url": None, "id": None}

        kind_meta = (idx.get("kinds") or {}).get(kind)
        if not isinstance(kind_meta, dict) or not kind_meta.get("shard_template"):
            return {"status": "not_found", "cause": "owner_shard_unavailable", "candidates": [], "url": None, "id": None}

        sh = shard_of(norm)
        tpl = str(kind_meta["shard_template"]).replace("{shard}", sh)
        rel = tpl if tpl.startswith(f"{owner}/") else f"{owner}/{tpl.lstrip('/')}"
        status, table = self._get_cached(rel)
        if status == 404:
            return {"status": "not_found", "cause": "owner_shard_unavailable", "candidates": [], "url": None, "id": None}
        if status != 200 or not isinstance(table, dict):
            self.owner_ok[owner] = False
            self._warn(owner, "owner_name_shards_unavailable", f"{rel} HTTP {status}")
            return {"status": "unavailable", "cause": "owner_name_shards_unavailable", "candidates": [], "url": None, "id": None}

        raw_rows = table.get(norm)
        if not isinstance(raw_rows, list) or not raw_rows:
            return {"status": "not_found", "candidates": [], "url": None, "id": None}

        # 후보 정규화 + 은퇴 ID 리다이렉트 추적 + 대표 ID 기준 중복 제거
        dedup: dict[str, dict[str, Any]] = {}
        for row in raw_rows:
            if isinstance(row, list) and row:
                # people_exact_v1: [id, name, domain, ..., role/hint, ..., photo]
                rid = str(row[0])
                cid = self.canonical_id(kind, rid)
                c = {
                    "id": cid,
                    "name": str(row[1]) if len(row) > 1 and row[1] else name,
                    "description": str(row[4]) if len(row) > 4 and row[4] else "",
                    "domain": str(row[2]) if len(row) > 2 and row[2] else "",
                    "redirected_from": rid if rid != cid else None,
                }
            elif isinstance(row, dict) and row.get("id") is not None:
                rid = str(row["id"])
                cid = self.canonical_id(kind, rid)
                c = {
                    "id": cid,
                    "name": str(row.get("name") or row.get("label") or name),
                    "description": str(row.get("description") or row.get("hint") or ""),
                    "t": row.get("t"),
                    "y": row.get("y"),
                    "redirected_from": rid if rid != cid else None,
                }
            else:
                continue
            dedup.setdefault(c["id"], c)

        cands = list(dedup.values())
        if len(cands) == 1:
            c0 = cands[0]
            # PR #49: 정치 기사에서 인물 분야가 명백히 불일치하면 자동 연결하지 않고 ambiguous(occupation_mismatch)
            if kind == "person" and category == "정치" and c0.get("domain") and not POLITICAL_OCC_RE.match(c0["domain"]):
                return {
                    "status": "ambiguous",
                    "cause": "occupation_mismatch",
                    "candidates": [{"id": c0["id"], "name": c0["name"], "description": c0.get("description") or c0["domain"]}],
                    "url": self.fallback_url(kind, name),
                    "id": None,
                }
            curl = self.canonical_url(kind, c0)
            if curl:
                return {
                    "status": "resolved",
                    "id": c0["id"],
                    "url": curl,
                    "redirected_from": c0.get("redirected_from"),
                    "candidates": [{"id": c0["id"], "name": c0["name"], "description": c0.get("description") or ""}],
                }
            return {"status": "not_found", "candidates": [], "url": None, "id": None}

        if len(cands) > 1:
            return {
                "status": "ambiguous",
                "candidates": [
                    {"id": c["id"], "name": c["name"], "description": c.get("description") or ""}
                    for c in cands[:10]
                ],
                "url": self.fallback_url(kind, name),
                "id": None,
            }

        return {"status": "not_found", "candidates": [], "url": None, "id": None}


def classify_entity_kind(name: str, declared_type: str | None) -> str | None:
    n = str(name or "").strip()
    if len(n) < 2 or len(n) > 60:
        return None
    if PLACE_SKIP_RE.match(n) or NON_ENTITY_RE.match(n):
        return None
    if declared_type == "place":
        return None
    if ORG_NAME_RE.search(n):
        return "org"
    if declared_type == "org":
        # 수집기가 인물(예: 정청래)을 org로 잘못 표기하는 경우가 있어, org를 먼저 보되 3글자 한글명은 person도 확인
        if re.fullmatch(r"[가-힣]{3}", n) and not ORG_NAME_RE.search(n) and not n.endswith("대"):
            return "org_or_person"
        return "org"
    if declared_type == "person":
        return "person"
    if re.fullmatch(r"[가-힣]{2,4}", n):
        return "person_or_org"
    return None


def extract_mentions(today_doc: dict, v4_home: dict | None, law_cases: dict | None) -> list[dict[str, Any]]:
    """today.json, v4_home.json, law_cases.json에서 원장 연결 대상 후보를 추출한다."""
    mentions: dict[tuple[str, str], dict[str, Any]] = {}

    def add(kind: str, name: str, url: str, snippet: str, category: str = "", raw_id: str | None = None):
        n = str(name or "").strip()
        norm = base_name(n)
        if not norm or len(norm) < 2:
            return
        key = (kind, norm)
        rec = mentions.get(key)
        if not rec:
            rec = {
                "kind": kind,
                "name": n,
                "count": 0,
                "context_url": url,
                "context_snippet": snippet[:140],
                "category": category,
                "raw_id": raw_id,
            }
            mentions[key] = rec
        rec["count"] += 1

    ent_types = {str(e.get("name") or ""): str(e.get("type") or "") for e in (today_doc.get("entities") or []) if isinstance(e, dict)}

    # 1. today.json issues (person / org / statute / precedent / bill)
    for it in today_doc.get("issues") or []:
        iid = str(it.get("id") or "")
        iurl = f"{NEWS_HOME}#issue/{urllib.parse.quote(iid, safe='')}" if iid else NEWS_HOME
        title = str(it.get("title") or "")
        cat = str(it.get("category") or "")
        for ename in it.get("entities") or []:
            ck = classify_entity_kind(ename, ent_types.get(ename))
            if ck == "org_or_person":
                add("org", ename, iurl, title, cat)
                mentions[("org", base_name(ename))]["try_person"] = True
            elif ck == "person_or_org":
                add("person", ename, iurl, title, cat)
            elif ck in ("person", "org"):
                add(ck, ename, iurl, title, cat)
        blob = " ".join([title, str(it.get("lead") or "")] + [str(s) for s in (it.get("summary") or [])] + [str(a.get("title") or "") for a in (it.get("sources") or [])[:8]])
        for m in STATUTE_RE.findall(blob):
            if m not in STATUTE_STOP and len(m) >= 3:
                add("statute", m, iurl, title, cat)
        for m in PRECEDENT_RE.findall(blob):
            add("precedent", m, iurl, title, cat)
        for m in BILL_RE.findall(blob):
            clean = WS_RE.sub(" ", m).strip()
            if len(clean) >= 5:
                add("bill", clean, iurl, title, cat)

    # 2. today.json top-level entities
    for e in today_doc.get("entities") or []:
        if not isinstance(e, dict):
            continue
        ename = str(e.get("name") or "").strip()
        ck = classify_entity_kind(ename, e.get("type"))
        if ck == "org_or_person":
            add("org", ename, NEWS_HOME, f"오늘 주요 엔티티: {ename}")
            mentions[("org", base_name(ename))]["try_person"] = True
        elif ck == "person_or_org":
            add("person", ename, NEWS_HOME, f"오늘 주요 엔티티: {ename}")
        elif ck in ("person", "org"):
            add(ck, ename, NEWS_HOME, f"오늘 주요 엔티티: {ename}")

    # 3. today.json sections & more (법령·판례·의안 언급)
    sec_items = []
    for sec, arr in (today_doc.get("sections") or {}).items():
        if isinstance(arr, list):
            sec_items.extend(arr)
    sec_items.extend(today_doc.get("more") or [])
    for a in sec_items:
        if not isinstance(a, dict):
            continue
        title = str(a.get("title") or "")
        desc = str(a.get("desc") or "")
        blob = f"{title} {desc}"
        for m in STATUTE_RE.findall(blob):
            if m not in STATUTE_STOP and len(m) >= 3:
                add("statute", m, NEWS_HOME, title)
        for m in PRECEDENT_RE.findall(blob):
            add("precedent", m, NEWS_HOME, title)
        for m in BILL_RE.findall(blob):
            clean = WS_RE.sub(" ", m).strip()
            if len(clean) >= 5:
                add("bill", clean, NEWS_HOME, title)

    # 4. v4_home.json storylines (person / org)
    if isinstance(v4_home, dict):
        for s in v4_home.get("storylines") or []:
            st = s.get("subject_type")
            subj = s.get("subject")
            if isinstance(subj, dict):
                subj = subj.get("name")
            if st == "person" and subj:
                add("person", str(subj), NEWS_HOME, str(s.get("heading") or subj))
            elif st in ("org", "press") and subj:
                # 괄호 약칭 제거한 기본 기관명도 함께 해석
                clean = re.sub(r"\([^)]*\)", "", str(subj)).strip()
                if clean:
                    add("org", clean, NEWS_HOME, str(s.get("heading") or subj))

    # 5. law_cases.json (법령 원장 연계 — 렛츠로 statute 샤드로 검증)
    if isinstance(law_cases, dict):
        for lw in law_cases.get("laws") or []:
            if not isinstance(lw, dict) or not lw.get("law"):
                continue
            raw_id = None
            st_url = str((lw.get("links") or {}).get("statutes") or "")
            m = re.search(r"[?&]law=(\d{6})", st_url)
            if m:
                raw_id = m.group(1)
            add("statute", str(lw["law"]), f"{NEWS_HOME}lawcases/", f"법률 사건 원장: {lw['law']}", raw_id=raw_id)

    return list(mentions.values())


def load_json_safe(path: str | None, default: Any = None) -> Any:
    if not path or not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def build_sync_meta(owner: str, client: StaticLedgerClient, checked_at: str, prev_sync: dict | None) -> dict[str, Any]:
    ok = client.owner_ok.get(owner, True)
    last_ok = checked_at if ok else (prev_sync or {}).get("last_successful_at") or ""
    return {
        "status": "ok" if ok else "preserved",
        "checked_at": checked_at,
        "last_successful_at": last_ok,
        "warnings": list(client.warnings.get(owner) or []),
    }


def run_link(
    today_doc: dict,
    v4_home: dict | None,
    law_cases: dict | None,
    prev_queue: dict | None,
    prev_links: dict | None,
    client: StaticLedgerClient,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    checked_at = now_iso()
    today_d = today_str()
    mentions = extract_mentions(today_doc, v4_home, law_cases)

    prev_items_by_id: dict[str, dict[str, Any]] = {}
    for it in (prev_queue or {}).get("items") or []:
        if isinstance(it, dict) and it.get("id"):
            prev_items_by_id[str(it["id"])] = it

    links_map: dict[str, dict[str, dict[str, Any]]] = {k: {} for k in KIND_OWNER}
    prev_links_kinds = (prev_links or {}).get("kinds") if isinstance(prev_links, dict) else {}

    new_queue_items: dict[str, dict[str, Any]] = {}
    stats = {k: {"total": 0, "resolved": 0, "ambiguous": 0, "not_found": 0, "redirected": 0} for k in KIND_OWNER}

    for m in mentions:
        kind = m["kind"]
        name = m["name"]
        owner = KIND_OWNER[kind]
        res = client.resolve(kind, name, category=m.get("category") or "")

        # org로 분류됐으나 수집기 오분류 가능성이 있는 3글자 한글명은 person 샤드도 확인 (예: 정청래)
        if kind == "org" and res["status"] == "not_found" and m.get("try_person"):
            p_res = client.resolve("person", name, category=m.get("category") or "")
            if p_res["status"] in ("resolved", "ambiguous"):
                kind = "person"
                owner = "people"
                res = p_res
        elif kind == "person" and res["status"] == "not_found" and not re.fullmatch(r"[가-힣]{3}", name):
            org_res = client.resolve("org", name)
            if org_res["status"] == "resolved":
                kind = "org"
                owner = "people"
                res = org_res

        stats[kind]["total"] += 1
        norm = base_name(name)
        qid = queue_id(SERVICE, kind, name)
        prev_it = prev_items_by_id.get(qid)

        if res["status"] == "unavailable":
            if prev_it:
                new_queue_items[qid] = prev_it
            continue

        if res["status"] == "resolved":
            stats[kind]["resolved"] += 1
            if res.get("redirected_from"):
                stats[kind]["redirected"] += 1
            entry: dict[str, Any] = {
                "id": res["id"],
                "name": name,
                "url": res["url"],
            }
            if res.get("redirected_from"):
                entry["redirected_from"] = res["redirected_from"]
            links_map[kind][norm] = entry

            # PR #47: raw_id가 있고 대표 ID와 다르면 stale로 보고
            if m.get("raw_id") and m["raw_id"] != res["id"]:
                new_queue_items[qid] = {
                    "id": qid,
                    "name": name,
                    "entity_kind": kind,
                    "owner": owner,
                    "source_service": SERVICE,
                    "context_url": m["context_url"],
                    "context_snippet": m["context_snippet"],
                    "raw_id": m["raw_id"],
                    "count": m["count"],
                    "status": "open",
                    "reason": "stale",
                    "candidates": res["candidates"],
                    "first_seen": (prev_it or {}).get("first_seen") or today_d,
                    "last_seen": today_d,
                    "ext": {"target_id": res["id"]},
                }
            # PR #50: 기존 open/ambiguous 항목이 해결되면 status=resolved로 남긴다
            elif prev_it and prev_it.get("status") in ("open", "ambiguous"):
                ext = dict(prev_it.get("ext") or {})
                ext["target_id"] = res["id"]
                ext["resolved_at"] = checked_at
                resolved_item = dict(prev_it)
                resolved_item["status"] = "resolved"
                resolved_item["last_seen"] = today_d
                resolved_item["ext"] = ext
                new_queue_items[qid] = resolved_item
            continue

        if res["status"] == "ambiguous":
            stats[kind]["ambiguous"] += 1
            ext: dict[str, Any] = {"candidates_count": len(res.get("candidates") or [])}
            if res.get("cause"):
                ext["cause"] = res["cause"]
            new_queue_items[qid] = {
                "id": qid,
                "name": name,
                "entity_kind": kind,
                "owner": owner,
                "source_service": SERVICE,
                "context_url": m["context_url"],
                "context_snippet": m["context_snippet"],
                "count": m["count"],
                "status": "ambiguous",
                "reason": "ambiguous",
                "candidates": res.get("candidates") or [],
                "first_seen": (prev_it or {}).get("first_seen") or today_d,
                "last_seen": today_d,
                "ext": ext,
            }
            if m.get("raw_id"):
                new_queue_items[qid]["raw_id"] = m["raw_id"]
            if res.get("url"):
                links_map[kind][norm] = {
                    "id": None,
                    "name": name,
                    "url": res["url"],
                    "ambiguous": True,
                    "candidates_count": len(res.get("candidates") or []),
                }
            continue

        # not_found
        stats[kind]["not_found"] += 1
        ext = {}
        if res.get("cause"):
            ext["cause"] = res["cause"]
        item: dict[str, Any] = {
            "id": qid,
            "name": name,
            "entity_kind": kind,
            "owner": owner,
            "source_service": SERVICE,
            "context_url": m["context_url"],
            "context_snippet": m["context_snippet"],
            "count": m["count"],
            "status": "open",
            "reason": "not_found",
            "first_seen": (prev_it or {}).get("first_seen") or today_d,
            "last_seen": today_d,
            "ext": ext,
        }
        if m.get("raw_id"):
            item["raw_id"] = m["raw_id"]
        new_queue_items[qid] = item

    # PR #50: 소유 원장 장애 시 마지막 성공 연결 보존 및 resolved 정리 보류
    for owner in ("people", "law"):
        if not client.owner_ok.get(owner, True):
            for kind, k_owner in KIND_OWNER.items():
                if k_owner == owner and isinstance(prev_links_kinds, dict) and isinstance(prev_links_kinds.get(kind), dict):
                    links_map[kind] = prev_links_kinds[kind]
            for qid, pit in prev_items_by_id.items():
                if pit.get("owner") == owner and qid not in new_queue_items:
                    new_queue_items[qid] = pit
            for w in client.warnings.get(owner) or []:
                print(f"::warning::[ledger_link] {owner} {w['code']}: {w['message']}", file=sys.stderr)

    # 기존 resolved 항목 보존 (정상 동기화 중이고 30일 초과한 항목만 정리)
    cutoff = (now_kst() - timedelta(days=30)).isoformat(timespec="seconds")
    for qid, pit in prev_items_by_id.items():
        if qid in new_queue_items:
            continue
        if pit.get("status") == "resolved":
            owner = pit.get("owner") or ""
            resolved_at = str((pit.get("ext") or {}).get("resolved_at") or "")
            if not client.owner_ok.get(owner, True) or not resolved_at or resolved_at >= cutoff:
                new_queue_items[qid] = pit

    prev_q_ext = (prev_queue or {}).get("ext") if isinstance(prev_queue, dict) else {}
    people_sync = build_sync_meta("people", client, checked_at, (prev_q_ext or {}).get("people_sync"))
    law_sync = build_sync_meta("law", client, checked_at, (prev_q_ext or {}).get("law_sync"))

    sorted_items = sorted(
        new_queue_items.values(),
        key=lambda x: (0 if x.get("status") != "resolved" else 1, -int(x.get("count") or 0), x.get("entity_kind") or "", x.get("name") or ""),
    )

    missing_queue = {
        "schema": "lets.missing_queue.v1",
        "service": SERVICE,
        "updated_at": checked_at,
        "items": sorted_items,
        "ext": {
            "people_sync": people_sync,
            "law_sync": law_sync,
        },
    }

    ledger_links = {
        "schema": "lets.news_ledger_links.v1",
        "service": SERVICE,
        "updated_at": checked_at,
        "kinds": links_map,
        "stats": stats,
        "ext": {
            "people_sync": people_sync,
            "law_sync": law_sync,
        },
    }

    return missing_queue, ledger_links, stats


SEED_QUEUE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ledger_missing_queue_seed.json")


def fetch_published_json(name: str, fetcher) -> dict | None:
    status, doc = fetcher(NEWS_HOME + "data/" + name)
    if status == 200 and isinstance(doc, dict):
        return doc
    if status != 404:
        print(f"::warning::[ledger_link] previous published {name} unavailable (HTTP {status})")
    return None


def main():
    ap = argparse.ArgumentParser(description="렛츠뉴스 원장 정적 샤드 연결 및 누락 큐 생성")
    ap.add_argument("--today", required=True, help="today.json 경로")
    ap.add_argument("--v4-home", default="", help="v4_home.json 경로")
    ap.add_argument("--law-cases", default="", help="law_cases.json 경로")
    ap.add_argument("--queue-out", default="data/missing-queue.json", help="missing-queue.json 출력 경로")
    ap.add_argument("--links-out", default="data/ledger_links.json", help="ledger_links.json 출력 경로")
    ap.add_argument("--restore-published", action="store_true", help="이전 발행본의 연결·누락 큐를 이어받는다")
    args = ap.parse_args()

    today_doc = load_json_safe(args.today, {}) or {}
    v4_home = load_json_safe(args.v4_home) if args.v4_home else None
    law_cases = load_json_safe(args.law_cases) if args.law_cases else None
    client = StaticLedgerClient()
    prev_queue = load_json_safe(args.queue_out)
    prev_links = load_json_safe(args.links_out)
    if args.restore_published:
        q = fetch_published_json("missing-queue.json", client._http_get_json)
        if q and q.get("schema") == "lets.missing_queue.v1" and isinstance(q.get("items"), list):
            prev_queue = q
        elif prev_queue is None:
            prev_queue = load_json_safe(SEED_QUEUE)
        links = fetch_published_json("ledger_links.json", client._http_get_json)
        if links and links.get("schema") == "lets.news_ledger_links.v1" and isinstance(links.get("kinds"), dict):
            prev_links = links
    mq, ll, stats = run_link(today_doc, v4_home, law_cases, prev_queue, prev_links, client)

    for path, payload in ((args.queue_out, mq), (args.links_out, ll)):
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
                f.write("\n")

    print(f"[ledger_link] queue items: {len(mq['items'])} (open={sum(1 for i in mq['items'] if i['status']=='open')}, ambiguous={sum(1 for i in mq['items'] if i['status']=='ambiguous')}, resolved={sum(1 for i in mq['items'] if i['status']=='resolved')})")
    for k, s in stats.items():
        print(f"  {k:10}: total={s['total']} resolved={s['resolved']} ambiguous={s['ambiguous']} not_found={s['not_found']} redirected={s['redirected']}")


if __name__ == "__main__":
    main()
