"""국회 자료(열린국회정보)를 읽는 스크립트가 함께 쓰는 총선 연도표와 생일 보정."""

# 제N대 국회의원 총선거가 치러진 해. 4년 간격이 아니어서 식으로 계산하면 틀린다(1948+4N-4 는 22대를 2032년으로 적었다).
ELECTION_YEAR = {1: 1948, 2: 1950, 3: 1954, 4: 1958, 5: 1960, 6: 1963, 7: 1967, 8: 1971, 9: 1973, 10: 1978, 11: 1981,
                 12: 1985, 13: 1988, 14: 1992, 15: 1996, 16: 2000, 17: 2004, 18: 2008, 19: 2012, 20: 2016, 21: 2020, 22: 2024}


def with_century(birth, terms):
    """국회 자료가 1800년대생을 100년 뒤로 적은 생일을 되돌린다(조소앙 1887 → 1987).

    첫 당선 때 만 25세가 안 되고, 100년을 빼면 25~80세가 되는 경우만 고친다. 대수를 모르면 그대로 둔다.
    """
    year = str(birth or "")[:4]
    known = [ELECTION_YEAR[t] for t in terms or [] if t in ELECTION_YEAR]
    if not known or len(year) != 4 or not year.isdigit():
        return birth
    age = min(known) - int(year)
    return f"{int(year) - 100}{str(birth)[4:]}" if age < 25 <= age + 100 <= 80 else birth
