"""기업명 로고 병기: 이름 찾기 규칙과 로고 파일 연결."""
import json, os, subprocess, unittest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
NAMES = json.load(open(os.path.join(ROOT, 'assets', 'corp', 'logos.json'), encoding='utf-8'))


def find(texts):
    js = ("const C=require('./assets/v6/corp.js'),re=C.build(require('./assets/corp/logos.json'));"
          "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(t=>C.find(t,re,{}).map(x=>x[1]))))")
    return json.loads(subprocess.run(['node', '-e', js, json.dumps(texts)], cwd=ROOT, capture_output=True, text=True, check=True).stdout)


class CorpLogos(unittest.TestCase):
    def test_files_exist(self):
        for n, v in NAMES.items():
            if v: self.assertTrue(os.path.exists(os.path.join(ROOT, 'assets', 'corp', v[0])), n)

    def test_finds_companies(self):
        self.assertEqual(find(['SK하이닉스, 삼성전자와 협력', 'LG CNS가 구글에 공급', '"네이버" 실적', '삼성화재 약관']),
                         [['SK하이닉스', '삼성전자'], ['LG CNS', '구글'], ['네이버'], ['삼성화재']])

    def test_once_per_block(self):
        self.assertEqual(find(['쿠팡은 쿠팡이다']), [['쿠팡']])

    def test_other_words_are_left_alone(self):
        self.assertEqual(find(['애플리케이션', '하이브리드 차', '삼성동 코엑스', '농협대학교', 'SKY 대학', '한은정', '카카오닙스']), [[]] * 7)


if __name__ == '__main__':
    unittest.main()
