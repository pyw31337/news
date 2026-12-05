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
