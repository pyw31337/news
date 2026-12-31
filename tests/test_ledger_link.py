#!/usr/bin/env python3
"""렛츠뉴스 원장 연결기·누락 큐·스토리라인 인물 보정 단위 테스트."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import ledger_link as L

ALLOWED_ITEM_KEYS = {
    "id", "name", "entity_kind", "owner", "source_service",
    "context_url", "context_snippet", "raw_id", "count",
    "status", "reason", "candidates", "first_seen", "last_seen", "ext",
}


class FakeFetcher:
    def __init__(self, responses):
        self.responses = responses

    def __call__(self, url):
        for suffix, val in self.responses.items():
            if url.endswith(suffix):
                return val
        return (404, None)


class TestLedgerLink(unittest.TestCase):
    def test_normalization_and_shard(self):
        self.assertEqual(L.base_name("  ＳＫ  하이닉스\u3000"), "sk 하이닉스")
        # lets-entity.js 와 동일한 2자리 소문자 16진수
        sh = L.shard_of("삼성전자")
        self.assertRegex(sh, r"^[0-9a-f]{2}$")
        self.assertEqual(len(L.queue_id("news", "org", "삼성전자")), 12)

    def test_retired_id_redirect_person_and_org(self):
        p_sh = L.shard_of("홍길동")
        o_sh = L.shard_of("구기관")
        a_sh = L.alias_shard_of("p-old000000001", 64)
        fetcher = FakeFetcher({
            "people/ledger/index.json": (200, {
                "kinds": {
                    "person": {"shard_template": "data/search/exact/{shard}.json"},
                    "org": {"shard_template": "ledger/name-shards/org/{shard}.json"},
                }
            }),
            f"people/data/search/exact/{p_sh}.json": (200, {
                "홍길동": [["p-old000000001", "홍길동", "politics", "", "정치인", "", "", "", ""]]
            }),
            f"people/data/profile-aliases/{a_sh}.json": (200, {
                "p-old000000001": "wd-Q999999"
            }),
            f"people/ledger/name-shards/org/{o_sh}.json": (200, {
                "구기관": [{"id": "org-old000000001", "name": "구기관", "description": "기관"}]
            }),
            "people/data/orgs/redirects.json": (200, {
                "org-old000000001": "org-new000000002"
            }),
        })
        c = L.StaticLedgerClient(fetcher=fetcher)
        pr = c.resolve("person", "홍길동", category="정치")
        self.assertEqual(pr["status"], "resolved")
        self.assertEqual(pr["id"], "wd-Q999999")
        self.assertEqual(pr["redirected_from"], "p-old000000001")
        self.assertIn("person.html?id=wd-Q999999", pr["url"])

        orr = c.resolve("org", "구기관")
        self.assertEqual(orr["status"], "resolved")
        self.assertEqual(orr["id"], "org-new000000002")
        self.assertEqual(orr["redirected_from"], "org-old000000001")
        self.assertIn("org.html?id=org-new000000002", orr["url"])

    def test_pr46_to_51_contract_compliance(self):
        p_sh = L.shard_of("김민석")
        s_sh = L.shard_of("상법")
        m_sh = L.shard_of("미수록특별법")
        fetcher = FakeFetcher({
            "people/ledger/index.json": (200, {
                "kinds": {
                    "person": {"shard_template": "data/search/exact/{shard}.json"},
                    "org": {"shard_template": "ledger/name-shards/org/{shard}.json"},
                }
            }),
            "law/ledger/index.json": (200, {
                "kinds": {
                    "statute": {"shard_template": "ledger/name-shards/statute/{shard}.json"},
                    "precedent": {"shard_template": "ledger/name-shards/precedent/{shard}.json"},
                    "bill": {"shard_template": "ledger/name-shards/bill/{shard}.json"},
                }
            }),
            # PR #49: 정치 기사인데 sports 인물 단일 일치 -> occupation_mismatch ambiguous
            f"people/data/search/exact/{p_sh}.json": (200, {
                "김민석": [["wd-Q777", "김민석", "sports", "", "선수", "", "", "", ""]]
            }),
            # PR #47: 기존 raw_id != 대표 id -> stale
            f"law/ledger/name-shards/statute/{s_sh}.json": (200, {
                "상법": [{"id": "001702", "name": "상법"}]
            }),
            # 미구축 샤드 404 -> not_found + ext.cause = owner_shard_unavailable
            f"law/ledger/name-shards/statute/{m_sh}.json": (404, None),
        })
        today_doc = {
            "issues": [
                {"id": "i1", "title": "김민석 상법 개정 논의", "category": "정치", "entities": ["김민석"], "summary": [], "sources": []}
            ],
            "entities": [{"name": "김민석", "type": "person"}],
        }
        law_cases = {
            "laws": [
                {"law": "상법", "links": {"statutes": "https://pyw31337.github.io/law/statutes.html?law=000001"}},
                {"law": "미수록특별법", "links": {}},
            ]
        }
        prev_q = {
            "schema": "lets.missing_queue.v1",
            "service": "news",
            "items": [
                {
                    "id": L.queue_id("news", "statute", "상법"),
                    "name": "상법",
                    "entity_kind": "statute",
                    "owner": "law",
                    "source_service": "news",
                    "context_url": "https://pyw31337.github.io/news/",
                    "count": 1,
                    "status": "open",
                    "reason": "not_found",
                    "first_seen": "2026-12-30",
                    "last_seen": "2026-12-30",
                    "ext": {},
                }
            ],
        }
        c = L.StaticLedgerClient(fetcher=fetcher)
        mq, ll, stats = L.run_link(today_doc, None, law_cases, prev_q, None, c)

        self.assertEqual(mq["schema"], "lets.missing_queue.v1")
        self.assertEqual(mq["ext"]["people_sync"]["status"], "ok")
        self.assertEqual(mq["ext"]["law_sync"]["status"], "ok")
        by_name = {it["name"]: it for it in mq["items"]}
        for it in mq["items"]:
            self.assertTrue(set(it.keys()).issubset(ALLOWED_ITEM_KEYS), f"unexpected keys: {set(it.keys()) - ALLOWED_ITEM_KEYS}")

        # PR #49: occupation_mismatch
        self.assertEqual(by_name["김민석"]["status"], "ambiguous")
        self.assertEqual(by_name["김민석"]["reason"], "ambiguous")
        self.assertEqual(by_name["김민석"]["ext"]["cause"], "occupation_mismatch")
        self.assertEqual(len(by_name["김민석"]["candidates"]), 1)

        # PR #47: stale
        self.assertEqual(by_name["상법"]["status"], "open")
        self.assertEqual(by_name["상법"]["reason"], "stale")
        self.assertEqual(by_name["상법"]["ext"]["target_id"], "001702")

        # 404 shard -> not_found + ext.cause
        self.assertEqual(by_name["미수록특별법"]["status"], "open")
        self.assertEqual(by_name["미수록특별법"]["reason"], "not_found")
        self.assertEqual(by_name["미수록특별법"]["ext"]["cause"], "owner_shard_unavailable")

    def test_pr50_51_owner_outage_preserves_state(self):
        fetcher = FakeFetcher({
            "people/ledger/index.json": (503, None),
            "law/ledger/index.json": (503, None),
        })
        prev_links = {
            "kinds": {
                "person": {"조희대": {"id": "wd-Q18733656", "name": "조희대", "url": "https://pyw31337.github.io/people/person.html?id=wd-Q18733656"}},
                "org": {}, "statute": {}, "precedent": {}, "bill": {},
            }
        }
        prev_q = {
            "schema": "lets.missing_queue.v1",
            "service": "news",
            "items": [
                {
                    "id": L.queue_id("news", "person", "곽광섭"),
                    "name": "곽광섭",
                    "entity_kind": "person",
                    "owner": "people",
                    "source_service": "news",
                    "context_url": "https://pyw31337.github.io/news/",
                    "count": 1,
                    "status": "open",
                    "reason": "not_found",
                    "first_seen": "2026-12-30",
                    "last_seen": "2026-12-30",
                    "ext": {},
                }
            ],
            "ext": {
                "people_sync": {"status": "ok", "last_successful_at": "2026-12-31T10:00:00+09:00"},
                "law_sync": {"status": "ok", "last_successful_at": "2026-12-31T10:00:00+09:00"},
            },
        }
        today_doc = {"issues": [], "entities": [{"name": "조희대", "type": "person"}]}
        c = L.StaticLedgerClient(fetcher=fetcher)
        mq, ll, _ = L.run_link(today_doc, None, None, prev_q, prev_links, c)
        self.assertEqual(mq["ext"]["people_sync"]["status"], "preserved")
        self.assertEqual(mq["ext"]["people_sync"]["last_successful_at"], "2026-12-31T10:00:00+09:00")
        self.assertEqual(mq["ext"]["people_sync"]["warnings"][0]["code"], "owner_ledger_or_redirects_unavailable")
        self.assertIn("조희대", ll["kinds"]["person"])
        self.assertEqual(len(mq["items"]), 1)

    def test_committed_missing_queue_schema(self):
        qpath = L.SEED_QUEUE
        self.assertTrue(os.path.exists(qpath))
        with open(qpath, encoding="utf-8") as f:
            doc = json.load(f)
        self.assertEqual(doc["schema"], "lets.missing_queue.v1")
        self.assertEqual(doc["service"], "news")
        self.assertIn("people_sync", doc["ext"])
        self.assertIn("law_sync", doc["ext"])
        for it in doc["items"]:
            self.assertTrue(set(it.keys()).issubset(ALLOWED_ITEM_KEYS))
            self.assertEqual(it["id"], L.queue_id("news", it["entity_kind"], it["name"]))
            if it["status"] == "ambiguous" or it["reason"] == "ambiguous":
                self.assertIsInstance(it.get("candidates"), list)


    def test_main_branch_does_not_track_data_directory(self):
        import subprocess
        tracked = subprocess.check_output(["git", "ls-files", "--", "data"], cwd=ROOT, text=True)
        self.assertEqual(tracked.strip(), "", "main의 data/는 data 브랜치 체크아웃 경로이므로 추적 파일을 두지 않는다")
        for wf in ("pages.yml", "collect.yml"):
            with open(os.path.join(ROOT, ".github", "workflows", wf), encoding="utf-8") as f:
                content = f.read()
            self.assertIn("--restore-published", content)
            self.assertIn("cp scripts/ledger_missing_queue_seed.json _site/data/missing-queue.json", content)
            self.assertNotIn("cp data/missing-queue.json", content)

if __name__ == "__main__":
    unittest.main()
