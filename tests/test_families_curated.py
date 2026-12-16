import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CuratedFamiliesTest(unittest.TestCase):
    def test_families_json_is_single_source(self):
        with open(os.path.join(ROOT, 'scripts', 'people', 'curated', 'families.json'), encoding='utf-8') as f:
            families = json.load(f)
        self.assertEqual(list(families), ['이재명', '윤석열', '문재인', '한동훈', '오세훈', '김동연', '조국'])
        members = [m for group in families.values() for m in group]
        self.assertEqual(len(members), 45)
        self.assertEqual(len({m['id'] for m in members}), 45)
        for member in members:
            self.assertTrue(member['name'] and member['sub'] and member['role'] and member['summary'])
            self.assertTrue(member['points'])
            self.assertFalse(str(member.get('photo') or '').startswith('data:'))

    def test_person_js_has_no_hardcoded_registry(self):
        with open(os.path.join(ROOT, 'assets', 'nbp', 'person.js'), encoding='utf-8') as f:
            source = f.read()
        self.assertNotIn('FAMILY_REGISTRY', source)
        self.assertIn('B.fam', source)

    def test_person_pages_reads_curated_families(self):
        with open(os.path.join(ROOT, 'scripts', 'people', 'person_pages.py'), encoding='utf-8') as f:
            source = f.read()
        self.assertIn("'curated', 'families.json'", source)
        self.assertIn("'fam':", source)


if __name__ == '__main__':
    unittest.main()
