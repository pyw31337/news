# 다른 컴퓨터로 옮기기 (맥미니 → 다른 맥 / 윈도 / 리눅스)

사이트 운영(매시간 수집·배포)은 **GitHub Actions**가 하므로 컴퓨터가 없어도 계속 돌아갑니다.
로컬 컴퓨터는 새벽 03:30 **추가 AI 분석**(overlay)만 맡습니다. 이 단계가 멈춰도 사이트는 그대로 보입니다.

## 구성
| 위치 | 역할 |
|---|---|
| `main` 브랜치 | 사이트·스크립트 전체(여기가 원본) |
| `data` 브랜치 | 누적 데이터(아카이브·자체 DB `db/`·overlay) |
| `media` 브랜치 | 자체 저장 썸네일 WebP (`img/`, `map.json`) |
| `local/` | 로컬 분석 스크립트: `run.sh`(맥·리눅스), `run.ps1`(윈도), `nbai.swift`(애플 AI), 설치 스크립트, launchd 템플릿 |

## 맥 / 리눅스
```bash
git clone https://github.com/pyw31337/news.git && cd news
bash local/install.sh          # venv·nbai 빌드(맥)·배포 키·매일 03:30 예약(맥 launchd / 리눅스 cron)
```
화면에 나온 공개키를 GitHub → 저장소 **Settings → Deploy keys → Add deploy key**에 붙여넣고 **Allow write access**를 체크합니다.

## 윈도
Git for Windows, Python 3.11+, (권장) [Ollama](https://ollama.com) 설치 → `ollama pull qwen2.5:3b`
```powershell
git clone https://github.com/pyw31337/news.git; cd news
powershell -ExecutionPolicy Bypass -File local\install-windows.ps1
```

## AI 백엔드 (`~/Developer/newsboard-local/local.env`, 윈도는 `%USERPROFILE%\newsboard-local\local.env`)
- `auto`(기본): 애플 온디바이스 → Ollama → API 키 순서로 자동 선택. 아무것도 없으면 AI 없이 수집만 합니다.
- Apple Intelligence가 없는 PC에서는 **Ollama + qwen2.5:3b**(무료, 4GB 정도 메모리)를 권장. 문맥창이 작은 모델이라 작업별로 나눠 호출합니다(`LLM_SMALL=1` 자동).
- 클라우드 키(Gemini 등)를 쓸 때는 `local.env`의 `LLM_API_KEY`에만 적으세요. 이 파일은 git에 올라가지 않습니다.

## 기존 맥미니 정리(옮긴 뒤)
`launchctl unload ~/Library/LaunchAgents/com.pyw31337.newsboard-ai.plist` 후 GitHub Deploy keys에서 예전 키를 삭제.

## 회사 맥미니 → 집 아이맥 통째로 옮기기 (외장하드 볼트, RULE #78)

뉴스보드 새벽 분석뿐 아니라 맥미니의 `~/Developer` 전체를 옮깁니다. 렛츠피플·뉴스보드·정치·공공기관·기자 수집과 로컬 전용 데이터, 예약 작업, 키가 모두 대상입니다.

### 1단계 — 맥미니에서 외장하드로 내보내기
맥미니 디스크가 꽉 차 있어도 되도록, 스크립트를 외장하드에 내려받아 실행합니다. 맥미니 디스크에는 아무것도 쓰지 않습니다.
```bash
V="/Volumes/My Passport for Mac/LETS_DATA_VAULT"
curl -fsSL https://raw.githubusercontent.com/pyw31337/news/main/scripts/migration/sync_to_external_vault.py -o "$V/sync_to_external_vault.py"
python3 "$V/sync_to_external_vault.py" --dry-run   # 무엇을 할지 확인
python3 "$V/sync_to_external_vault.py"             # 실제 실행(다시 실행하면 바뀐 것만 이어서 복사)
```
- `com.pyw31337.*` 예약 작업을 먼저 멈춥니다. 두 컴퓨터가 동시에 data 브랜치에 올리지 않게 하기 위해서이며, 아이맥에서 다시 켭니다.
- `~/Developer`를 `.git`째로 `LETS_DATA_VAULT/machines/macmini-m2/Developer`에 복사합니다. venv·node_modules·캐시처럼 다시 만들 수 있는 것은 뺍니다.
- `~/.ssh`(배포 키), `~/.lets-people-*`(비공개 API 키), `~/.config/gh`는 암호화 DMG(AES-256)로 보관합니다. 실행 중에 DMG 암호를 묻습니다.
- 다음도 `environment/`에 기록합니다: LaunchAgents, crontab, Homebrew 목록(Brewfile), Ollama 모델 목록, venv 패키지 목록
- 끝나면 원본과 사본의 폴더별 파일 수·용량을 비교하고, `LETS_DATA_VAULT/manifests/`에 매니페스트를 남깁니다.
- 맥미니의 파일은 지우지 않습니다. 정리는 아이맥 복원이 확인된 뒤에 합니다.

### 2단계 — 아이맥에서 복원
아이맥에 외장하드를 연결하고 실행합니다. 아이맥도 같은 사용자 이름(`pyw31337`)과 `~/Developer` 경로를 씁니다.
```bash
V="/Volumes/My Passport for Mac/LETS_DATA_VAULT"
curl -fsSL https://raw.githubusercontent.com/pyw31337/news/main/scripts/migration/import_ecosystem_backup.py -o "$V/import_ecosystem_backup.py"
python3 "$V/import_ecosystem_backup.py" --dry-run    # 무엇을 할지 확인
python3 "$V/import_ecosystem_backup.py" --brew       # 실제 복원(Homebrew 패키지 포함)
```
- 최신 내보내기 매니페스트를 읽습니다. 검증에서 차이가 남아 있으면 멈추고, 맥미니에서 1단계를 다시 실행하라고 안내합니다.
- 작업 폴더: `~/Developer`에 최상위 폴더 단위로 복원합니다. **이미 있는 폴더는 덮어쓰지 않고** 목록으로 알려 줍니다.
  - 맥미니 사본으로 바꾸려면 `--replace 이름`을 씁니다. 기존 폴더는 지우지 않고 `이름.before-import-시각`으로 옮겨 둡니다.
- 비밀값: DMG 암호를 묻고 엽니다.
  - `~/.ssh`, `~/.lets-people-*`, `~/.config/gh` 중 없는 파일만 추가합니다.
  - `~/.ssh/config`는 빠진 Host 블록만 덧붙이고, 권한을 600/700으로 맞춥니다.
- 개발 환경: venv를 다시 만들고 패키지를 설치하며, Apple 온디바이스 AI(nbai)를 다시 빌드합니다. Ollama 모델은 `--ollama`를 붙이면 다시 받습니다.
- 예약 작업: LaunchAgents를 복사해 등록합니다. 실행 파일이 없으면 등록을 보류합니다. `--no-agents`로 등록만 미룰 수 있습니다.
- 점검: 저장소마다 `git fetch`, 뉴스보드 배포 키 접속을 확인하고, 결과를 `manifests/import-…json`에 남깁니다.

### 3단계 — 확인 후 맥미니 정리
아이맥에서 하루 정상 동작(새벽 분석, 정치·공공기관·기자 수집)을 확인한 뒤 맥미니를 정리합니다. 1단계가 예약 작업을 이미 멈췄으므로 두 컴퓨터가 겹쳐 돌지는 않습니다.
