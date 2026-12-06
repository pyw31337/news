# Workflow handoff

- Canonical handoff: https://github.com/pyw31337/macmini-workflow-handoff
- Read the canonical repository `AGENTS.md` and latest `inventory/workflows.json` before changing automated jobs.
- Any change to `.github/workflows/`, collection cadence, deployment triggers, secrets names, or local scheduler replacements must update this file and the canonical handoff repository in the same change.
- Never commit secret values, `.env` files, tokens, cookies, or machine-specific paths.

The authoritative workflow files remain in this repository under `.github/workflows/`. GitHub-hosted Actions do not depend on the old Mac.


## 뉴스보드 백업 비용 점검

- backup.yml은 월요일 04:41 KST에 최신 전체 복제를 시도합니다. 예약 실행은 뉴스보드 R2 측정량이 8 GB 미만일 때만 진행합니다. 수동 실행은 보관 목적을 확인한 뒤 사용합니다.
- 예전 월별 사본의 자동 삭제 호출을 제거했습니다. 보존본 정리는 아이맥 외장 볼트에서 원본 목록·해시·복원 검증을 마친 뒤 별도 작업으로 다룹니다.
- 롤백은 해당 워크플로 변경을 되돌립니다. 원본 수집과 원장 발행 경로는 각 담당 워크플로에서 관리합니다.

## 법률 원장과 판결 보도

- 국가법령정보센터·공공데이터포털·공식 법원 발표 수집은 렛츠로의 legal 브랜치에서 관리한다. 뉴스보드는 기사 원장과 뉴스 검색에서 판결 보도를 구조화한다.
- legal.yml은 01:55·04:55·07:55·10:55·13:55·16:55·19:55·22:55 UTC에 실행한다. 렛츠로 legal 커밋의 공개 현황과 재판관 명부를 같은 SHA로 읽는다. 정상화한 작은 스냅숏을 법률 브랜치에 남겨 다음 실행에서 이어 쓴다.
- 뉴스 법률 브랜치의 과거 소스 데이터는 이관 증거로 보존한다. 롤백은 먼저 렛츠로의 해당 원천 수집을 중지하고 기존 뉴스 수집 옵션으로 돌아간다.

- R2 사용량은 동일 버킷에서 이어지는 커서를 따라 분할 집계한다. quota.yml은 전체 순회를 마친 합계를 기록한다. backup.yml은 8 GB에 먼저 도달하면 조회를 종료하고 예약 복제를 보류한다.

## 바이라인 수집 단일 발행자

- The local byline collector publishes `reporters_local.json` on the `data` branch. Assign its publication to one local scheduler at a time. Confirm the previous scheduler has stopped before enabling a replacement. Record the assignment and rollback in the canonical handoff.

## 2026-12-06 기사 이미지 보강 예산

- 뉴스보드 R2에서 `pub/img`가 약 12.97 GB로 실측됐다. `collect.yml`의 기사 수집과 DB 작성은 기존 예약을 유지하고 신규 이미지 후보를 기본 12개, 대표 사진을 찾을 기사 후보를 기본 18개로 제한한다. 필요하면 저장소 변수 `NEWS_MEDIA_NEW_MAX`, `NEWS_MEDIA_PAGE_MAX`로 조정한다.
- 과거 기사 이미지 보강 `og-thumbs.yml`은 매일 07:35 KST에 250개 후보·10분으로 실행한다. 수동 실행에는 최대 2,500건을 지정할 수 있다. 수집 시각과 원문 링크는 기사 DB에서 유지한다.
- 저장량 절감은 R2 실측과 기존 발행본 복원 검증 뒤 진행한다. 수집 정책은 개별 저장소 변수와 워크플로우에서 되돌릴 수 있다.

## 2026-12-06 iMac 기사 이미지 복구

- `image-vault-inventory.yml`은 월요일 02:13 KST에 OIDC로 R2의 기사 이미지 공개본만 목록으로 만들어 gzip 아티팩트를 남깁니다. 전체 페이지 검증이 끝나야 새 목록을 발행합니다.
- iMac의 `com.pyw31337.news-image-vault`는 매일 03:23 KST에 외장 볼트 UUID를 확인하고 복구를 이어갑니다. 새 목록의 해시 또는 기존 저장량을 검증하고, 내용을 SHA-256으로 주소화해 외장에 저장합니다. 기본 예산은 실행당 1,000개입니다.
- 마지막 정상 목록으로 재개할 수 있으며, 검증 실패나 공개 주소 오류는 다음 실행으로 미룹니다. 복구본은 기존 이미지의 공개 파생본입니다. 출처의 촬영·제작 원본과 구분합니다.

- iMac의 `com.pyw31337.news-ledger-vault`는 매일 04:21 KST에 NewsBoard의 압축 원장 `ledger/raw/`, `ledger/ana/`, `ledger/manifest/`를 외장 볼트로 먼저 복구·검증합니다. REST 요청은 기존 Wrangler 계정의 읽기 작업만 사용합니다. 기존 파일과 공급자 SHA-256이 일치하면 재전송을 생략합니다. 읽기에 실패하면 이전 복구본과 영수증을 유지합니다.

- 이미지 복구는 iMac의 인증된 R2 REST 경로를 우선 사용합니다. 0.4초당 한 요청, 하루 최대 5,000개를 복구하며 이 모드에서는 공개 Worker를 호출하지 않습니다. REST 접근이 불가능하면 공개 주소 경로의 상한은 1,000개입니다.
- 외장 압축 원장 작업은 계정의 실제 일별 D1 읽기·쓰기와 최근 6시간 R2 버킷별 저장량도 외장 `manifests/ops/cloudflare`에 남깁니다. 계측 조회의 오류는 원장 검증 결과와 별도로 기록합니다.
