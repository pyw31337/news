#!/usr/bin/env python3
"""동명이인 오탐 가드 단위 테스트.

실제 사고(2026-12-04~05 뉴스보드 '김건학')와 정상 사례를 고정한다.
실행: python tests/test_identity_conflict.py
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

from identity_conflict import identity_conflict  # noqa: E402

# 2026-12-05 뉴스보드 today.json에 실제로 붙어 있던 요약
IDO_WIKI = {
    'title': '이도 (가수)',
    'desc': '이도(본명: 김건학, 1997년 7월 26일 ~ )은 대한민국의 가수다.',
    'extract': '이도(본명: 김건학, 1997년 7월 26일 ~ )은 대한민국의 가수다. '
               '보이 그룹 원어스의 일원으로 포지션은 메인래퍼, 서브보컬이다.',
    'thumb': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/0/08/Leedo.png/330px-Leedo.png',
}

MURDER_TITLES = [
    '세종시 중학교 흉기살인 피의자는 35세 김건학…경찰, 신상공개',
    "중학교 흉기살인 '35세 김건학'…49차례 스토킹",
    '세종 한 중학교 칼부림 피의자, 1991년생 35세男 김건학…신상 공개',
    "'세종 중학교 흉기 참극' 전 교육청 공무원 김건학(35) 신상 공개",
]


class IdentityConflictTest(unittest.TestCase):
    def test_leedo_kim_geonhak_alias_is_blocked(self):
        """(a) 이도(가수) 문서는 김건학(35세 피의자)의 신원이 아니다."""
        self.assertTrue(identity_conflict('김건학', IDO_WIKI, MURDER_TITLES, 2026))

    def test_alias_alone_is_blocked_without_title_age(self):
        """나이 표기가 없어도 본명이 다른 활동명이면 막는다."""
        self.assertTrue(identity_conflict('김건학', IDO_WIKI, ['김건학 관련 보도'], 2026))

    def test_same_person_politician_is_kept(self):
        """(b) 이름·문서가 일치하는 정치인은 막지 않는다."""
        wiki = {
            'title': '이재명',
            'desc': '이재명(1963년 12월 22일 ~ )은 대한민국의 정치인이다.',
            'extract': '이재명은 대한민국의 정치인이다.',
        }
        titles = ['이재명 대표, 최고위원회의 주재', '이재명, 민생 행보 이어가']
        self.assertFalse(identity_conflict('이재명', wiki, titles, 2026))

    def test_short_name_against_full_document_title_is_kept(self):
        """이름이 문서 제목의 일부인 정상 사례(트럼프 → 도널드 트럼프)는 막지 않는다."""
        wiki = {'title': '도널드 트럼프', 'desc': '도널드 트럼프(1946년 6월 14일 ~ )는 미국의 정치인이다.'}
        self.assertFalse(identity_conflict('트럼프', wiki, ['트럼프 대통령, 관세 발표'], 2026))

    def test_no_age_in_articles_is_kept(self):
        """(c) 나이를 밝히지 않은 기사만 있으면 나이 규칙은 막지 않는다."""
        wiki = {
            'title': '홍길동',
            'desc': '홍길동(1980년 3월 2일 ~ )은 대한민국의 기업인이다.',
            'extract': '홍길동은 대한민국의 기업인이다.',
        }
        self.assertFalse(identity_conflict('홍길동', wiki, ['홍길동 회장, 신년사 발표'], 2026))

    def test_matching_birth_year_is_kept(self):
        """(d) 기사의 출생연도가 문서와 같으면(1991년생) 막지 않는다."""
        wiki = {
            'title': '김건학',
            'desc': '김건학(1991년 5월 1일 ~ )은 대한민국의 공무원이다.',
            'extract': '김건학은 대한민국의 공무원이다.',
        }
        self.assertFalse(identity_conflict('김건학', wiki, MURDER_TITLES, 2026))

    def test_missing_wiki_is_kept(self):
        self.assertFalse(identity_conflict('김건학', None, MURDER_TITLES, 2026))
        self.assertFalse(identity_conflict('김건학', {}, MURDER_TITLES, 2026))

    def test_historical_age_in_feature_is_kept(self):
        """과거 사건을 회고한 특집의 나이('48세 푸틴')는 지금 나이가 아니다."""
        wiki = {'title': '블라디미르 푸틴', 'desc': '블라디미르 푸틴(1952년 10월 7일 ~ )은 러시아의 정치인이다.'}
        titles = [('[특파원 시선] 48세 푸틴의 독일의회 연설', 2025)]
        self.assertFalse(identity_conflict('푸틴', wiki, titles, 2026))

    def test_relative_age_is_kept(self):
        """'27세 정동영 딸'의 나이는 딸의 나이다."""
        wiki = {'title': '정동영', 'desc': '정동영(1953년 1월 27일 ~ )은 대한민국의 정치인이다.'}
        titles = [('"北에 27세 정동영 딸 있다" 유튜브 급속 확산', 2026)]
        self.assertFalse(identity_conflict('정동영', wiki, titles, 2026))

    def test_honor_article_age_conflict_is_blocked(self):
        """명예 관련 보도에서 나이가 다른 동명이인(배우 남경읍 vs 공범)은 끊는다."""
        wiki = {'title': '남경읍', 'desc': '남경읍(1958년 2월 29일 ~ )은 대한민국의 배우다.'}
        titles = [("'박사방' 또 다른 공범은 29세 남경읍", 2020),
                  ("'조주빈 공범' 29세 남경읍 신상공개 결정…얼굴 공개", 2020)]
        self.assertTrue(identity_conflict('남경읍', wiki, titles, 2026))


if __name__ == '__main__':
    unittest.main(verbosity=2)
