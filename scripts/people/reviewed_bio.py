"""Biographical facts reviewed against public records, keyed by verified person ID."""

ASSEMBLY_LINKS = {
    "pol:MB17923Y": "wd:Q28699292",
    "pol:IUD9392R": "wd:Q12612463",
}

PRESIDENT = "https://president21.go.kr/api/files/pdfs/202603kor.pdf#page=5"
GONGGAM = "https://gonggam.korea.kr/newsContentView.es?mid=a12505000000&nPage=1&news_id=d80764a7-89e9-4c8c-9ea3-a83f27b4e8ee&section_id=NCCD_SPECIAL"
ASSEMBLY = "https://raw.githubusercontent.com/pyw31337/news/politicians/people/MB17923Y.json"


def event(period, title, kind, stage, publisher, url):
    return {"d": period, "title": title, "typ": kind, "stage": stage,
            "status": "fact", "src": publisher, "url": url}


REVIEWED_EVENTS = {
    "wd:Q12612463": [
        event("1976", "삼계국민학교 졸업", "edu", "학업", "정부 정책주간지 K-공감", GONGGAM),
        event("1976", "성남으로 이주해 소년공으로 일하기 시작", "career", "출생·성장", "정부 정책주간지 K-공감", GONGGAM),
        event("", "대양실업 재직 중 프레스 사고", "career", "출생·성장", "정부 정책주간지 K-공감", GONGGAM),
        event("1978", "중학교 졸업학력 검정고시 합격", "edu", "학업", "정부 정책주간지 K-공감", GONGGAM),
        event("1980", "오리엔트시계공장 소년공 근무", "career", "출생·성장", "정부 정책주간지 K-공감", GONGGAM),
        event("1980", "고등학교 졸업학력 검정고시 합격", "edu", "학업", "정부 정책주간지 K-공감", GONGGAM),
        event("1986", "중앙대학교 법학 학사", "edu", "학업", "대한민국 대통령 공식 약력", PRESIDENT),
        event("1986", "제28회 사법시험 합격", "career", "사회 경력", "대한민국 대통령 공식 약력", PRESIDENT),
        event("1989", "사법연수원 제18기 수료", "edu", "학업", "대한민국 대통령 공식 약력", PRESIDENT),
        event("2010~2018", "성남시장", "office", "공직", "대한민국 대통령 공식 약력", PRESIDENT),
        event("2018~2021", "경기도지사", "office", "공직", "대한민국 대통령 공식 약력", PRESIDENT),
        event("2022~2025", "제21·22대 국회의원 · 인천 계양구을", "office", "공직", "대한민국 대통령 공식 약력", PRESIDENT),
        event("2025", "제21대 대통령 취임", "office", "공직", "대한민국 대통령 공식 약력", PRESIDENT),
    ],
    "wd:Q28699292": [
        event("1992~1996", "제14대 국회의원 · 전국구", "office", "공직", "대한민국 국회 인물 기록", ASSEMBLY),
        event("1996~2000", "제15대 국회의원 · 인천 부평구을", "office", "공직", "대한민국 국회 인물 기록", ASSEMBLY),
    ],
}

# 제목에서 해당 이름과 바로 이어지는, 재임 기간이 확인된 직함만 사용한다.
ARTICLE_ROLES = {
    "wd:Q12612463": [
        ["대통령", "2025-06-04", None],
        ["경기도지사", "2018-07-01", "2021-10-25"],
        ["성남시장", "2010-07-01", "2018-03-15"],
    ],
}
