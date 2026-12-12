# v4_archive — 말 바꾸기 · 끝까지 추적 · 프레임 대조 누적 기록

홈(`/news/`)은 매 수집 회차 하루치로 다시 조립된다. 이 폴더는 그 화면에 실린 세 분석을
**날짜별로 쌓아** 두는 정본이다. 화면은 `/news/archive/`이고 `index.json` 하나를 읽는다.

- `index.json` — 누적 정본(말 바꾸기 `flip` · 추적 `track` · 프레임 `frame`, `range`·`counts`).
- `YYYY-MM-DD.json` — 그날 새로 잡히거나 갱신된 기록. 정본은 이 파일들을 병합해 다시 만들 수 있다.

쓰는 코드: `scripts/v4/archive_store.py`(병합) · `scripts/v4/archive_backfill.py`(과거 적재) ·
`scripts/build_pages.py`(배포 때 오늘치 반영). 수집 워크플로가 매 회차 이 폴더를 data 브랜치에 커밋한다.
