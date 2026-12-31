#!/usr/bin/env python3
"""기사 속 기업명 앞에 붙일 작은 로고(assets/corp/)를 만든다.

로고는 이미 우리 저장소(media 브랜치 ent/)에 보관한 위키미디어 공용 파일만 쓴다. 새로 받거나 그리지 않는다.
CORPS 에 회사를 더하고 다시 실행하면 된다. 보관한 로고가 없으면 화면에서 이름 첫 글자 원으로 보인다.
  python3 scripts/corp_logos.py [--insu ../insu]   # --insu: 렛츠인슈 보험사 심볼도 함께 가져온다
"""
import argparse, hashlib, io, json, os, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
OUT = os.path.join(ROOT, 'assets', 'corp')
RAW = 'https://raw.githubusercontent.com/pyw31337/news/media/'
CDN = 'https://newsboard-sync.pyw213.workers.dev/m/'
# 공용 파일 이름: 화면에 나오는 이름들(긴 이름은 자동으로 먼저 찾는다)
CORPS = {
    'Samsung wordmark.svg': '삼성전자 삼성그룹 삼성디스플레이 삼성SDI 삼성물산 삼성중공업 삼성',
    'Samsung Electro-Mechanics logo (english).svg': '삼성전기', 'Samsung Securities.png': '삼성증권',
    '330px-Samsung_Biologics_Logo.svg.png': '삼성바이오로직스',
    'SK Hynix.svg': 'SK하이닉스 하이닉스', 'SK Telecom Logo.svg': 'SK텔레콤 SKT', 'SK logo.svg': 'SK그룹 SK이노베이션 SK온 SK스퀘어 SK',
    'LG Electronics logo 2015 (english).svg': 'LG전자', 'LG Energy Solution logo EN.svg': 'LG에너지솔루션 LG엔솔',
    'LG Household & Health Care logo (english).svg': 'LG생활건강', 'LG logo (2008–2014).svg': 'LG그룹 LG화학 LG디스플레이 LG유플러스 LG이노텍 LG CNS LG',
    'Hyundai Motor Company logo.svg': '현대자동차 현대차', 'Hyundai Motor Group CI.svg': '현대차그룹 현대자동차그룹',
    'Hyundai Steel logo.svg': '현대제철', 'Hyundai Wia logo.svg': '현대위아', 'Hyundai Card logo.svg': '현대카드',
    'HD Hyundai logo.svg': 'HD현대 HD현대중공업 HD한국조선해양', 'HDC Hyundai Development Company logo.svg': 'HDC현대산업개발',
    'Hanwha logo.svg': '한화그룹 한화에어로스페이스 한화시스템 한화솔루션 한화', 'Hanwha Ocean Logo.svg': '한화오션',
    'POSCO logo.svg': '포스코 포스코홀딩스 포스코퓨처엠 포스코이앤씨', 'KT Corp 2D logo.svg': 'KT', 'Kepco logo ko-en.svg': '한국전력공사 한국전력 한전',
    'KHNP Logo.svg': '한국수력원자력 한수원', 'Korail logo.svg': '코레일 한국철도공사', 'Seoul Metro.svg': '서울교통공사',
    'Korea Exchange Logo.svg': '한국거래소', 'Bank of Korea Logo.svg': '한국은행 한은', 'Coupang logo.svg': '쿠팡', 'KakaoTalk logo.svg': '카카오톡',
    'Hybe Corporation logo.svg': '하이브', 'NCSOFT logo.svg': '엔씨소프트', 'Logo of NHN Corporation (2024).svg': 'NHN', 'AhnLab.svg': '안랩',
    'DearU Logo.svg': '디어유', '330px-Upstage_Logo_Purple.svg.png': '업스테이지', 'Lotte logo.svg': '롯데그룹 롯데쇼핑 롯데백화점 롯데건설 롯데',
    'Lotte Chemical Logo.svg': '롯데케미칼', 'Lotteria logo (2024).svg': '롯데리아', 'Lotte chilsung beverage.png': '롯데칠성음료 롯데칠성',
    'Shinsegae logo.svg': '신세계그룹 신세계백화점', 'Emart Logo.svg': '이마트', 'Homeplus BI.png': '홈플러스', 'Nongshim Logo.svg': '농심',
    'Pulmuone logo 2018.jpg': '풀무원', 'Samyang Corporation 2024.svg': '삼양사', 'AMOREPACIFIC logo.svg': '아모레퍼시픽',
    'Celltrion logo.png': '셀트리온', 'Green Cross logo.jpg': 'GC녹십자 녹십자', '330px-Hanmi_Pharm_Logo.svg.png': '한미약품', '코웨이 로고.svg': '코웨이',
    '330px-Woongjin_logo.png': '웅진그룹', 'DL Logo.svg': 'DL이앤씨 DL그룹', 'GS logo (South Korean company).svg': 'GS그룹 GS건설 GS칼텍스 GS리테일 GS',
    'LS Cable & System logo.svg': 'LS전선', 'Korean Air 2025.svg': '대한항공', 'Hanjin Group 2025.svg': '한진그룹', 'Korea Aerospace Industries logo.svg': '한국항공우주산업 KAI',
    'Nexen Tire Logo.png': '넥센타이어', 'Kumho Tire wordmark (2006).svg': '금호타이어', 'KT SkyLife logo.svg': 'KT스카이라이프',
    '330px-KB_logo.svg.png': 'KB금융그룹 KB금융지주 KB금융 KB국민은행 국민은행 KB증권', 'Logo of Woori Bank.svg': '우리은행 우리금융지주 우리금융그룹 우리금융',
    'Hana Financial Group Logo (eng).svg': '하나은행 하나금융지주 하나금융그룹 하나금융 하나증권', 'NACF (NongHyup) Logo with wordmark.svg': 'NH농협은행 농협은행 NH농협 농협중앙회 농협 NH투자증권',
    'BNK Financial Group logo 01.png': 'BNK금융그룹 BNK금융지주 BNK금융', 'Mirae Asset Logo.svg': '미래에셋증권 미래에셋자산운용 미래에셋',
    '330px-Korea_Investment_&_Securities_Logo_KR.png': '한국투자증권', 'Meritz Logo.svg': '메리츠금융지주 메리츠증권 메리츠금융',
    'NVIDIA logo.svg': '엔비디아', 'OpenAI logo 2025 (wordmark).svg': '오픈AI', 'Anthropic logo.svg': '앤트로픽 앤스로픽', 'Google Favicon 2025.svg': '구글 알파벳',
    'Microsoft icon.svg': '마이크로소프트', 'Apple logo black.svg': '애플', '2023 Facebook icon.svg': '페이스북', 'Instagram logo 2022.svg': '인스타그램',
    'YouTube full-color icon (2024).svg': '유튜브', 'Netflix icon.svg': '넷플릭스', 'TSMC wordmark.svg': 'TSMC', 'AMD Logo.svg': 'AMD', 'IBM logo.svg': 'IBM',
    'Broadcom logo (2016-present).svg': '브로드컴', 'SanDisk Logo 2007.svg': '샌디스크', 'Huawei wordmark.svg': '화웨이', 'IonQ corp logo.svg': '아이온큐',
    'Cloudflare textlogo.svg': '클라우드플레어', 'SpaceX logo black.svg': '스페이스X', 'Airbnb Logo Bélo.svg': '에어비앤비', 'Contemporary Amperex Technology 2020 logo.svg': 'CATL',
    'Saudi aramco logo.svg': '아람코', 'Eli Lilly and Company.svg': '일라이 릴리 일라이릴리', 'BMW logo (gray).svg': 'BMW', 'Ferrari wordmark.svg': '페라리', 'Porsche Schriftzug.svg': '포르쉐',
    'Polestar logo 2020.svg': '폴스타', 'Starbucks coffee wordmark.png': '스타벅스', 'Logo NIKE.svg': '나이키', 'UNIQLO logo.svg': '유니클로', 'ダイソー.svg': '다이소',
    'Hermes wordmark.svg': '에르메스', 'Cartier logo.svg': '까르띠에', 'Goldman Sachs logo.svg': '골드만삭스', 'Morgan Stanley Logo 1.svg': '모건스탠리',
    'Logo of JPMorganChase 2024.svg': 'JP모건', 'BNP Paribas.svg': 'BNP파리바', 'Wells Fargo Bank.svg': '웰스파고', "Moody's new logo.png": '무디스',
    'Berkshire-Hathaway-Logo.svg': '버크셔해서웨이', 'Logo of KOMSCO.svg': '한국조폐공사 조폐공사',
}
# 왼쪽 심볼과 글자가 나란한 로고 — 이름을 옆에 쓰므로 심볼만 잘라 쓴다
SYMBOL = {'Bank of Korea Logo.svg', 'Kepco logo ko-en.svg', 'Shinsegae logo.svg', 'KHNP Logo.svg', 'Seoul Metro.svg', 'LG Electronics logo 2015 (english).svg',
          'LG Energy Solution logo EN.svg', 'LG Household & Health Care logo (english).svg', 'LG logo (2008–2014).svg', 'Korean Air 2025.svg', 'Hanjin Group 2025.svg',
          'Hyundai Motor Company logo.svg', 'Hyundai Steel logo.svg', 'Hana Financial Group Logo (eng).svg', 'Logo of Woori Bank.svg', 'NVIDIA logo.svg', 'Lotte Chemical Logo.svg',
          'NACF (NongHyup) Logo with wordmark.svg', '330px-KB_logo.svg.png', 'HD Hyundai logo.svg', 'GS logo (South Korean company).svg', 'Nongshim Logo.svg', 'Airbnb Logo Bélo.svg',
          'Broadcom logo (2016-present).svg', 'Lotte chilsung beverage.png', 'IonQ corp logo.svg'}
# 공용 심볼 풀(lets/assets/shared/brands)에 있는 회사
POOL = {'naver': '네이버', 'amazon': '아마존'}
SPACED = ['LG CNS', '일라이 릴리']                     # 이름 안에 빈칸이 있는 회사
# 보관한 로고가 아직 없는 회사 — 첫 글자 원으로 보인다
PLAIN = ('카카오 카카오뱅크 카카오페이 기아자동차 테슬라 메타플랫폼스 팔란티어 신한은행 신한금융지주 신한금융그룹 신한금융 신한투자증권 IBK기업은행 토스뱅크 케이뱅크 '
         '두산에너빌리티 두산그룹 두산로보틱스 효성중공업 LIG넥스원 현대로템 현대건설 대우건설 현대모비스 아시아나항공 제주항공 넥슨 크래프톤 넷마블 펄어비스 유한양행 에코프로비엠 에코프로 고려아연 '
         '영풍 CJ제일제당 CJ대한통운 CJ그룹 CJ올리브영 삼양식품 오뚜기 BBQ 무신사 야놀자 우아한형제들 틱톡 알리바바 텐센트 샤오미 소프트뱅크 퀄컴 마이크론 오라클 화이자 노보노디스크 보잉').split()


def img(blob, symbol=False):
    im = Image.open(io.BytesIO(blob)).convert('RGBA')
    box = im.getchannel('A').getbbox()
    if box: im = im.crop(box)                         # 투명 여백을 잘라 작은 크기에서도 보이게
    if symbol:
        al = im.getchannel('A').point(lambda v: 255 if v > 40 else 0)
        for x in range(im.size[1] // 2, min(im.size[0], im.size[1] * 5 // 2)):   # 심볼 뒤 첫 빈 세로줄
            if not al.crop((x, 0, x + 1, im.size[1])).getbbox():
                im = im.crop((0, 0, x, im.size[1])); im = im.crop(im.getchannel('A').getbbox()); break
    im.thumbnail((192, 48), Image.LANCZOS)
    return im


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--insu'); a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    idx = json.load(urllib.request.urlopen(RAW + 'ent/index.json', timeout=60))
    have = {urllib.parse.unquote(k.split('/')[-1].split('?')[0]).replace('langko-', ''): v['f'] for k, v in idx.items() if v.get('f')}
    names, miss = {}, []

    def one(t):
        src, words = t; f = have.get(src)
        if not f: return src, words, None
        for base in (RAW, CDN):
            try: return src, words, urllib.request.urlopen(urllib.request.Request(base + f, headers={'User-Agent': 'NewsBoard/1.0'}), timeout=30).read()
            except Exception: pass
        return src, words, None
    with ThreadPoolExecutor(8) as ex: got = list(ex.map(one, CORPS.items()))
    for k, words in POOL.items():
        got.append((k, words, urllib.request.urlopen(f'https://pyw31337.github.io/lets-sdk/assets/shared/brands/{k}/symbol.png', timeout=30).read()))
    if a.insu:
        P = json.load(open(os.path.join(a.insu, 'data', 'provider_catalog.json'), encoding='utf-8'))
        P = P.get('providers', P) if isinstance(P, dict) else P
        for p in P:
            f = os.path.join(a.insu, 'assets', 'symbols', p['id'] + '.png')
            if os.path.exists(f): got.append((p['id'], p['insurer'], open(f, 'rb').read()))
    keep = set()
    for src, words, blob in got:
        ws = words
        for s in SPACED: ws = ws.replace(s, s.replace(' ', '_'))
        ws = [w.replace('_', ' ') for w in ws.split()] if not src.startswith('insurer-') else [words]
        fn, w = '', 0
        if blob:
            im = img(blob, src in SYMBOL); fn = hashlib.sha1(src.encode()).hexdigest()[:10] + '.webp'
            im.save(os.path.join(OUT, fn), 'WEBP', quality=88, method=6); w = round(im.size[0] / im.size[1], 2); keep.add(fn)
        else: miss.append(src)
        for n in ws: names[n] = [fn, w] if fn else []
    for n in PLAIN: names.setdefault(n, [])
    for f in os.listdir(OUT):
        if f.endswith('.webp') and f not in keep: os.remove(os.path.join(OUT, f))
    json.dump(names, open(os.path.join(OUT, 'logos.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    print(f'corp_logos: 이름 {len(names)} · 로고 {len(keep)} · 못 찾은 파일 {miss}')


if __name__ == '__main__':
    main()
