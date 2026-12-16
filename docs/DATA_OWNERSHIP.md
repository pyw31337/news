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

## 진행 상황·활용 점검 (2026-12-16)
이관만으로는 의미가 없어서, 각 서비스가 실제로 그 자료를 쓰는지 코드를 열어 확인했다.

| 서비스 | 이관한 자료 | 점검 결과 | 조치 |
|---|---|---|---|
| 렛츠에셋 | `market/` SEC 회사 자료(상장사 10,348곳 목록·1,400곳 상세) | 에셋은 SEC 자료를 쓰지 않았다. 있던 `sec_tickers_index.json`은 ‘예전 고정값(가짜)’로 표시된 10종목짜리. | **반영 완료**: 1,394곳을 압축해 `data/intel/sec_profiles.json`으로 넣고, 해외 종목 상세에 ‘회사 개요’(업종·거래소·결산 월일·본사·홈페이지)를 추가. 수집은 에셋 `collect_sec.yml`(하루 150곳)이 이어 받는다(asset#90). |
| 렛츠인슈 | `insu/` 약관·문서 수집분 | 인슈가 이미 상위 자료를 갖고 있다: 문서 색인 8,814건(뉴스 쪽 284건), 약관 DB 11건(뉴스 쪽 3건), 보험사 목록 동일. 문서 본문 325건 중 273건은 인슈 색인에 이미 있다. | 가져올 것 없음. 뉴스 쪽 보험 수집은 중단한 상태 그대로 둔다. 사본은 참고용. |
| 렛츠피플 | `db/entities`·`people_bio`·`ontology_graph` 등 | **방향이 반대였다.** 피플 화면이 뉴스가 배포하는 `data/p/x/<슬롯>.json`(인물별 보도·이력 묶음)을 읽는다(`js/people-nbp.js`, `people-news.js`, 코드 주석에도 ‘원장으로 이전 예정’). 이 묶음은 뉴스의 `person_pages.py`가 `people_bio`·`db/entities`로 만든다. `db/entities`는 기사에서 뽑은 개체별 보도 타임라인이라 성격상 뉴스 소유다. | **뉴스에서 지우지 않는다.** 지우면 피플 인물 페이지의 뉴스·이력이 비게 된다. 피플 쪽 사본(`news-legacy-data`)은 지금 쓰이지 않는다. |

### 남은 과제(렛츠피플)
1. 피플 원장(`data/profiles`, 64개 묶음 120,275명)에는 경력(`positions`) 필드가 없고, 뉴스 `people_bio`는 이름이 겹치는 41,754명 중 41,194명에 경력 이벤트가 있다. 이 이력을 피플 원장으로 옮기면 피플이 뉴스 묶음에 기대지 않아도 된다.
2. 그때까지 `person_pages.py`의 입력(`people_bio`·`db/entities`·`mentions`)은 뉴스에 둔다. 이전은 ① 피플에서 같은 묶음을 만드는 스크립트·워크플로 추가 → ② `js/people-nbp.js` 주소를 피플 자체로 전환 → ③ 뉴스에서 삭제 순서로 한다.
