# 데이터 소유 점검 (2026-12-16)

원칙: 인물·기관 = 렛츠피플, 시세·부동산 = 렛츠에셋, 보험 = 렛츠인슈, 법령 = 렛츠로. 뉴스는 **기사 아카이브**와 그 분석만 소유하고, 다른 서비스 자료는 읽기 전용으로 가져다 쓴다.
아래는 `data` 브랜치(905MB)의 실측이다(`git ls-tree -l origin/data`).

| 파일·폴더 | 크기 | 만드는 곳(워크플로) | 쓰는 곳(이 저장소) | 소유 서비스 | 상태 |
|---|---|---|---|---|---|
| `db/entities/` | 215MB | ontology·people | `assets/nbp/entity.js`, `/e/` 페이지 | 렛츠피플 | 옮길 것 |
| `people_bio.json`(+`.gz`) | 70MB | people.yml | `build_v2_people.py` → `/person/`·`/persons/` | 렛츠피플 | 옮길 것 |
| `entity_pool.json.gz` | 46MB | collect·people | collect.py 개체 인식·portrait_audit | 렛츠피플(뉴스는 읽기) | 뉴스가 읽으므로 **읽기 전용 가져오기**로 전환 |
| `db/dupes/`, `db/people/`(29MB) | 46MB·29MB | people·elite-split | `assets/app.js`(그래프·엘리트) | 렛츠피플 | 옮길 것 |
| `ontology_graph.json`, `elite_network.json`, `reporter_history.json` | 8MB·6MB·6MB | ontology·elite-split | `assets/nbp/entity.js`, `v2/v2-home.js`, `assets/app.js` | 렛츠피플 | 옮길 것 |
| `market/` | 209MB | sec-market 등 | 시세 화면 | 렛츠에셋 | 옮길 것 |
| `insu/` | 140MB | 보험 수집 | 보험 화면 | 렛츠인슈 | 옮길 것 |
| `archive/`(413일), `v4_archive/`, `story_photos.json` | 약 16MB | collect | 홈·검색·추적 | **뉴스** | 유지 |
| `observability/`, `briefs.json`, `global*.json`, `fun*` | 소량 | collect | 홈 | **뉴스** | 유지 |

## 바로 옮기지 못한 이유
1. 아직 이 저장소 안에 소비처가 있다: `person/`·`persons/`·`e/`·`v2/` 화면과 `assets/app.js`가 위 파일을 직접 읽고, `collect.py`는 `entity_pool`로 기사 속 개체를 인식한다. 파일만 지우면 수집 30분 주기와 사이트가 깨진다.
2. 생산 워크플로(`people`·`ontology`·`corporate`·`elite-split`·`politicians`·`people-*`·`sec-market` 등 12개)가 이 저장소 Actions 비밀·브랜치에 묶여 있어 옮기려면 대상 저장소에서 다시 돌려 확인해야 한다(여기서는 CI를 실행해 볼 수 없다).
3. 렛츠피플(`pyw31337/people`)은 이미 자체 `data/profiles`(69MB)·`evidence`·`photos`를 갖고 있어, 이 저장소의 사본과 **같은 스키마인지** 먼저 대조해야 한다.

## 절차(안전한 순서)
1. 렛츠피플에서 같은 자료를 만드는지 대조 → 같은 것만 이 저장소 사본 삭제 후보로 확정.
2. 뉴스가 필요한 부분(개체 이름 목록, 인물 사진 190명)만 렛츠피플이 내는 경량 JSON을 읽기 전용으로 가져오게 바꾼다.
3. 소비 화면(`/person/`, `/e/`, `/persons/`)은 렛츠피플 주소로 넘김(이미 `/persons/`는 안내 화면).
4. 워크플로를 해당 저장소로 옮기고 이 저장소에서 제거, 마지막에 `data` 브랜치에서 파일 삭제(이력 정리 포함).
