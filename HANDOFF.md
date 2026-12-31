# NewsBoard 인수인계 (HANDOFF)

> **자동화 공동 인수인계 정본:** [docs/AGENT_AUTOMATION_HANDOFF.md](docs/AGENT_AUTOMATION_HANDOFF.md) — Codex·Claude·Gemini·Grok·로컬 에이전트가 공유하는 수집·분석·품질 실행 계약입니다.
> **데이터 카탈로그 & 저장소 분기 정본:** [docs/DATA_CATALOG.md](docs/DATA_CATALOG.md) — 7대 핵심 데이터셋 스키마, 저장소 분기 원칙, 무료 티어 잔여 한도 및 런웨이 시뮬레이션입니다.

> **현재 공동 작업 정본:** [docs/AGENT_HANDOFF.md](docs/AGENT_HANDOFF.md) — 2026-11-11 현재 수집량, 분야별 방향, 검증 규칙, 실행 순서와 미해결 항목을 먼저 읽으세요. 이 문서의 오래된 수치와 과거 계획은 역사 기록으로만 사용합니다.
>
> 최종 갱신: **2026-11-11 14:51 KST 데이터 스냅샷 / 2026-11-11 코드 기준**. 다음 에이전트는 **HANDOFF_PROMPT.md → docs/AGENT_HANDOFF.md → docs/PEOPLE.md → 이 문서 10·11절 → 관련 설계 문서** 순서로 읽으세요.
> 사이트: https://pyw31337.github.io/news/ · 저장소: `pyw31337/news`

## 0. 지금 상태 한눈에 (2026-10-29 15:50 KST, 인물·데이터 층·사진 행 2026-11-11 13:20 KST 갱신)
| 항목 | 상태 | 다음 할 일 |
|---|---|---|
| **인물·분류 페이지 v2(11.11, M1)** | 승인 시안 D를 실사이트로: `/news/person/?id=<id>`(1계층 전원), `/news/e/?k=<키>`(학교·기관·직위·정당·소속·수상·직업·지역·위원회·분야). 디자인 시스템 `assets/nbp/`(`docs/design-system.md` 8장), 묶음 `scripts/people/person_pages.py`(배포 때 생성), 사진·위키데이터 사실 `people-photos.yml` → R2 `people/pt/`. `entity/<이름>`은 유일한 1계층 이름이면 인물 페이지로 넘김(`assets/app.js` route) | M2 직군별 섹션 스키마(언론인 기사·법조 판결·연예 작품·유튜버 채널), M3 고정 id 관계 그래프. 규칙 `docs/PEOPLE.md` 10장 |
| **인물 3계층·관계·링크 점검(11.11)** | 규칙 `docs/PEOPLE.md`. `people-tiers`(일 05:10) → `db/people/tiers/`·`edges/`·`people_public.json`, `people-links`(매일 04:40) → `db/links/`. 인물 10.9만 명. 화면 관계도는 `peoplePrivacyGate`가 3계층·근거 없는 가족을 가림 | 현재(11.11 12:32 판정) 1계층 5,582 · 2계층 66,581 · 3계층 36,582. '150만'은 사람이 아니라 history 브랜치 과거 기사 수(1,501,308건)로 보임 |
| 다른 에이전트(제미나이, 11.04~) | 같은 GitHub 계정으로 커밋(구분: `feat(entity)…`·한국어 긴 커밋). 맥미니 `~/Developer/newsboard-local`에서 `collect_bio.py`·`extract_elite_network.py`·`enrich_crime_creators.py` 실행, 결과 `people_bio.json`·`elite_network.json`을 data·politicians 브랜치에 올림 | 제미나이 자료는 지우지 말고 읽기만. 겹치는 작업 전 `git log --since` 확인 |
| 무손실 데이터 층(t85u) | **11.11 완료**(`docs/DATA.md`). `ledger.yml`: 원본 스냅샷 매시 :50 → R2 `ledger/raw/`(추가 전용, sha256 검증, 실패분 `pending/` 재시도), 분석 층 매일 03:30 → `ledger/ana/`, 무결성 점검 매주 월 04:40(`state/verify.jsonl`, 첫 점검 5/5 일치). 맥미니 LaunchAgent `com.pyw31337.newsboard-analyze`(매시 :45, 체크포인트 `analyze/state.json`) → ledger 브랜치 `analysis/` 푸시 후 스냅샷 요청. `people_bio.json` 원본은 git에서 빼고(`.gz`만) 판본은 R2 `ledger/raw/people-bio/` | 맥미니 `~/Developer/newsboard-local/ledger`가 1.7GB(ledger 브랜치가 main 이력을 품음) → 필요하면 얕은 복제로 |
| 사진 → R2(11.11) | Worker `/m/<키>`(R2 `pub/`, CDN 1년 캐시), `collect.yml` "사진 → Cloudflare R2"가 새 파일만 올리고 media 브랜치에서 뺌(`media/r2.json`이 목록). 사이트 묶을 때 `scripts/media_r2.py rewrite`가 JSON 주소를 R2로. Worker는 main에 `worker/` 바뀌면 **Cloudflare Workers Builds가 자동 배포**(박스 wrangler 로그인은 만료) | 첫 이전은 collect 회당 7분씩 이어감. 정치인 사진(`pub/pol/`)은 올라가지만 화면은 아직 `data/pol/photos/` 사용 → 다 올라간 뒤 `profilePhoto`를 `NB_MEDIA+'pol/'`로 |
| 화면 관계도(11.11) | 고정 id 관계 조각 `data/graph/`(`scripts/people/graph.py`, `people-tiers`가 매주 갱신). 중심은 국회 id 또는 유일한 이름일 때만, pol↔wd 1,170명 합침 | 학연·지연 카드 설명문(`CATEGORIES.desc`)이 이재명 전용 문구로 고정돼 다른 인물에도 보임(제미나이 UI) |
| 지어낸 보도 목록(11.11 제거) | 사용자 결정으로 `getOrSynthesizeDossier`·`MASTER_PEOPLE_DOSSIER`의 보도·유튜브·블로그·공적기록 템플릿 18곳 삭제. '관련 보도'는 수집 기사(원문 링크)만, 없으면 숨김 | 관계·이력 카드의 확인 안 된 출처 문구(제미나이)는 남아 있음 |
| 수집 멈춤(11.11 수정) | `collect.yml` 데이터 커밋 단계가 수정/삭제 충돌에서 무한 반복 → 07:12~12:50 KST 수집 중단. 반복 30회 상한·단계 15분·작업 80분 제한 | — |
| news-history | 11.05 첫 백필 끝난 뒤 '남은 대상 0'이라 이어 실행이 멈춰 예약 실행(하루 3회)만 돌던 문제 → 24시간 넘은 대상이 있으면 계속 이어 실행(약 35분 간격) | — |
| 기자 수집(Mac mini) | 11.04~ 영우 님 Mac mini(한국 IP)가 매시 :20·로그인 시 `scripts/local/journalists.py` 실행 → `data` 브랜치 `reporters_local.json`. `collect.py`는 6시간 안의 이 파일을 우선 사용. 로그 `~/Library/Logs/newsboard-journalists.log` | 멈추기: `launchctl bootout gui/$(id -u)/com.pyw31337.newsboard-journalists` 후 plist 삭제. 상세 `scripts/local/README.md` |
| 화제 '기자' 탭 | 11.04 수정: 홈 화제가 `entities`만 읽어 기자(`reporters`, 별도 배열)는 항상 비었음 → `D.reporters` 사용, 수집 8→20명·오늘 기사 수/이슈 수 순 정렬, 빈 탭은 숨김. sw 캐시 버전은 이제 `inject_cache_version.py`가 자동 주입(수동 nb-vNN 불필요) | **남은 원인:** 10.30부터 네이버가 GitHub 러너(해외 IP)에 기자 영역 없는 기사 HTML을 줌(60/60건 기자 링크 0). 그래서 매번 10.30 스냅샷 8명(`scripts/reporters_fallback.json`)만 노출. 한국 IP에서 돌릴 경로 필요(박스/로컬 루틴 또는 KR 프록시) |
| Google 로그인 | 버튼 켜짐, 계정 선택까지 확인. 앱은 **테스트 중**(테스트 사용자만) | GCP 프로젝트는 옛 '메트로라이브'를 재사용 → 브랜딩에서 이름 NewsBoard로. `/news/privacy/`·`/news/terms/` 배포(커밋 3a7aa216)는 됐지만 **15:50 현재 404, Pages 반영 대기** → 열리면 사용자에게 알림 → 사용자가 브랜딩 저장(앱 이름·지원 이메일·홈 `https://pyw31337.github.io/news/`·개인정보 `/news/privacy/`·약관 `/news/terms/`·승인 도메인 `pyw31337.github.io`, `pyw213.workers.dev`) → 대상 메뉴에서 '앱 게시'. **로고는 올리지 말 것**(올리면 인증 심사 수주) |
| **로그인·동기화 서버(2026-10-30)** | Worker 정상. 로그인 키(Google·Kakao·Naver)는 사용자가 다시 등록함. `ID_SALT`는 이제 **필요 없음**: 없으면 처음 로그인 때 무작위로 만들어 D1 `config` 표에 고정 보관. `ARCHIVE_KEY`도 **필요 없음**: 인물 아카이브 업로드는 GitHub Actions OIDC 토큰(저장소 `pyw31337/news`, 대상 `newsboard-sync`)을 서버가 검증. D1 표는 처음 쓸 때 자동 생성(`ensureSchema`) | `/health`의 `keys`로 확인(값은 노출 안 함) |
| 게임·배지 v3 | 배포 준비(docs/GAME_DESIGN.md): 배지 41종×최대 10등급(이터널까지)·등급 보너스 XP·Lv.100 커리어, 2048 사다리 4종(01~11 표시), 머지 3세트(태양계·공·과일), 팩트 새총 12레벨(matter.js), 배경음 6곡·효과음 19종, 리더보드(Worker `/lb`) | 그림 재생성: `node scripts/game_art/build.mjs && python3 scripts/game_art/webp.py`, 소리: `python3 scripts/game_art/audio.py` |
| Kakao 로그인 | 켜짐, 사용자 미테스트 | 사용자에게 내 서재에서 테스트 요청. 리디렉트 URI는 `https://newsboard-sync.pyw213.workers.dev/auth/kakao/callback`(앱 > 플랫폼 키 > REST API 키). 간편가입 아님 → 비즈 심사 불필요 |
| 배지 v3 | 일러스트 WebP 메달(7티어 프레임 × 21 엠블럼, 512/128px, `assets/badges/` 175파일), nb-v37 | SVG 메탈 v2는 사용자가 "구리다"고 거절. 레퍼런스(게임풍 날개·왕관·보석·입체 상징) 수준 유지. 사용자 피드백 대기 |
| 법제처(law.go.kr) | 동작: 판례 93·법령해석례 300 첫 실행 | **헌재결정례(detc) 0건, 원인 불명**(오류 없이 0) → target/파라미터 확인. 요청에 `Referer: https://pyw31337.github.io/` 필수, www 호스트 사용 |
| 인물 아카이브 | 진행 | 정치인 전원 11.04경, 연예인 블랙박스 11.05경 |
| D1 | 오늘 한도 소진 → 10.30 09:00 KST 초기화, 11:00 자동 점검 예약 | 대량 쓰기 금지 |
| 미결 질문 | `data`·`media` 브랜치 이력 정리 여부(사용자 무응답), BigKinds 신청(선택) | 다시 묻지 말고 사용자가 답하면 처리 |

## 1. 제품 목표와 방향
- **한 줄 정의:** "오늘의 이슈 TOP10 + 그 이슈가 어디서 왔는지(사건 흐름·인물·과거 연결)"를 초보자도 한눈에 보는 뉴스 보드.
- **핵심 가치:** ① 이슈의 **타임라인(흐름)** 이 서비스의 심장 ② **인물 아카이브**(평생 타임라인·관계도) 장기 핵심 축 ③ 여론(민심)·영상·시장 데이터로 맥락 보강 ④ 내 서재(개인화·알림).
- **원칙:** 리스트보다 **차트·인포그래픽**. 정보 종류마다 다른 시각 형식(타입별 시각 체계). 사진은 선명한 것만.

## 2. 사용자(영우 님) 고정 선호 — 반드시 지킬 것
| 항목 | 규칙 |
|---|---|
| 사용자 | **디자이너**(개발자 아님). 답변은 한국어, 따뜻하고 간결하게. 기술 작업은 끝까지 대신 처리. 사용자가 직접 등록할 일은 단계별 상세 가이드 제공 |
| 비용 | **무료 티어만** 사용 |
| 공개 화면 | 시스템·기술 문구 노출 금지. 진단·로그는 `/admin`에만 |
| 사진 | **해상도 = 신뢰도.** 원본이 표시 크기의 2배(≥2x DPR) 미만이면 표시하지 않음. 선명한 원본을 받아 **WebP(q82)** 로 저장 (`assets/sharp.js`가 화면에서 강제) |
| 아이콘 | **Tabler** 아이콘(국회만 Lucide `landmark`). **외곽선 = 꺼짐, 채움 = 켜짐.** 공통 규격(크기·굵기·색) 유지. 좋아요/싫어요 등은 라인 아이콘 위주. 이모지 금지. 부족하면 https://tabler.io/icons 에서 찾기 (`docs/icons.md`, `assets/icons.json`, `/assets/icons.html` 갤러리) |
| 글꼴 | **Pretendard** 하나로 굵기·크기 대비. 세리프(바탕체 계열)는 **인용문·발언·의견 강조에만** |
| UI | 기본 시스템 UI(브라우저 기본 select·checkbox 등) 금지 → **디자인 시스템 컴포넌트**(`assets/ds.css`, `assets/ds.js`) 사용. 새 색·크기 임의 생성 금지 |
| 뱃지 | 공통 규격. 캡슐 안 요소는 **원형**(캡슐 안 라운드 사각 금지). 메뉴 탭은 뱃지가 아니라 **가로 균등분배 탭** |
| 내비 | 모바일 하단: 타임라인 · 마켓 · **오늘(가운데 강조, 날짜+실시간 HH:MM, 변형 A "live")** · 내 서재 · 메뉴. PC 상단 헤더: 오늘 · 타임라인 · 마켓 · 내 서재, 메뉴는 알림 종 오른쪽 끝 |
| 개인 데이터 | **Cloudflare D1**(Supabase 아님: 7일 비활성 시 정지). 백업은 **온라인 2중**(D1 Time Travel 7일 + R2 일일 내보내기 30일). **Mac mini 백업 사용 안 함.** 사용자 100명 미만 가정, 이전(마이그레이션)은 추후 검토 |
| 인물 아카이브 | 장기 핵심 축. 정치인 → 이후 연예인·인플루언서로 확장 |

## 3. 아키텍처
- **프런트:** 정적 사이트(GitHub Pages, `main`). `index.html` + `assets/*` (app.js 본체, nb2 상세, ds 디자인 시스템, deck 카드덱, comic2 만화, econ/gov 마켓·정부, my 내 서재·내비·동기화, fun 퀴즈/만화/카드뉴스, icons 스프라이트, sharp 사진 규칙). `persons/` 인물 아카이브 화면, `politicians/` 정치인, `admin/` 진단.
- **서비스워커 `sw.js` (캐시 버스팅 자동화 완료):** 과거에는 수동으로 `nb-vNN` 번호를 올렸으나, 이제 **GitHub Actions 배포 단계에서 git commit hash 기반(`nb-<hash>`)으로 자동 주입**됩니다 (`scripts/inject_cache_version.py`). `index.html`과 `sw.js` `SHELL` 목록의 `?v=` 파라미터도 빌드 시 동일한 commit hash로 100% 자동 일치되므로, **더 이상 작업자가 번호를 수동으로 올리거나 동기화할 필요가 없습니다.** 로컬 확인은 `npm run cache:inject` 및 `npm run validate`.
- **수집 파이프라인 (`scripts/`):** `collect.py`(네이버 랭킹·구글뉴스·트렌드 → 이슈 TOP10) → `enrich.py`(흐름·여론·시장·단어·과거 연결·AI 해석) → `db.py`(기사 DB·엔티티·사진 WebP 백필) → `fun.py`(퀴즈·만화·카드뉴스) 등. `classify.py` 카테고리 분류, `press_logos.py` 언론사 로고, `kr_gov.py`/`ecos_series.py` 시장·경제, `politicians/` 국회 DB, `archive/build.py` 인물 아카이브.
- **Cloudflare Worker** `newsboard-sync` (https://newsboard-sync.pyw213.workers.dev, 소스 `worker/`): 로그인·동기화 API, 아카이브 API. 계정 pyw213@naver.com (박스에 wrangler 로그인됨).

### 브랜치
| 브랜치 | 내용 |
|---|---|
| `main` | 코드·화면만 (Pages 배포 원본) |
| `data` | 누적 데이터: `archive/날짜.json`(일별 TOP10), `db/articles/날짜/*.json.gz`, `db/entities/`, `overlay/`, `gov/`, `fun.json`, `runlog.json`, 각종 캐시 |
| `media` | 사진 WebP `img/xx/*.webp` + `map.json`(원본→파일 매핑), 상한 900MB |
| `politicians` | 국회의원 3,296명 `people/`, `photos/`, 법안 `bills_17~22`, 표결 `votes_21~22` |
| `legal` | 법조 데이터 `legal/v1/`(판례·결정·해석·보도자료·재판관·양형기준, 사건 해시 ID). 3시간마다 `legal-archive`가 추가만 함, D1에는 안 넣음. 규칙: `docs/LEGAL_ARCHIVE.md` |
| `history` | **과거 뉴스 히스토리(정적, D1 미사용)**: `h/p/<id>.json.gz` 인물 블랙박스, `h/i/<id>.json.gz` 이슈 연표, `h/y/<YYYY>.json` 연도별 사건(1948~), `h/index.json` 현황, `h/targets.json` 대상, `h/state.json` 진행, `h/runs.json` 실측 로그, `h/market_extra.json` 세계 지표. 화면은 raw.githubusercontent.com에서 직접 읽음 |
| `backup-grok-v1` | 과거 백업, 건드리지 말 것 |

### 워크플로 (`.github/workflows/`)
| 이름 | 주기(KST) | 하는 일 |
|---|---|---|
| `collect.yml` (collect-news) | 매시 07·37분(30분마다) + 06:40 심층 | 수집 → 분석 → 데이터·사진 저장 → Pages 배포. 수동: `gh workflow run collect-news` |
| `politicians.yml` | 6시간마다(03:20·09:20·15:20·21:20) | 국회 DB 갱신 |
| `archive.yml` | 매일 02:40 | 인물 아카이브 400명(7일 주기 재방문) → D1 |
| `history.yml` (news-history) | 매시 15분, 회당 42분 | 인물·이슈 과거 기사 백필(구글뉴스 기간 검색), 주 1회 대상 갱신(Wikidata), 매일 연도별 사건, 3시간마다 세계 지표(FRED) → `history` 브랜치 |
| Worker cron | 매일 04:10 | D1(개인+아카이브) → R2 내보내기, 30일 보관 |

### Cloudflare 자원
- D1 `newsboard-sync`(개인 데이터, 바인딩 `DB`), D1 `newsboard-archive`(인물 아카이브, `AR`; 표 persons/events/edges/nodes/runs), R2 `newsboard-backup`(`BK`).
- **무료 한도:** D1 쓰기 하루 10만 줄(계정 전체). 2026-10-29 아카이브 재적재 3회로 약 19.8만 줄을 써서 한도 초과 → 수정 완료: 바뀐 줄만 쓰기, 한 요청 한 트랜잭션, **아카이브 하루 4만 줄 예산(UTC 기준 = 09:00 KST 초기화)**(나머지는 회원 데이터 몫). 10.30(금) 09:00 KST 초기화.

### 비밀값 위치 (이름만)
- GitHub Actions secrets: `ARCHIVE_KEY`, `ASSEMBLY_KEY`, `DART_API_KEY`, `ECOS_API_KEY`, `LLM_API_KEY`, `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` / variables: `LLM_ENDPOINT`, `LLM_MODEL`
- GitHub Actions secrets 추가분(등록 완료): `LAW_OC`(법제처), `KAKAO_REST_KEY`, `YOUTUBE_API_KEY`, `DATA_GO_KR_KEY`, `NAVER_CLIENT_ID/SECRET`. (`LLM_API_KEY`=Gemini, `ECOS_API_KEY`=한국은행, `DART_API_KEY`=DART, `ASSEMBLY_KEY`=국회)
- Worker secrets(`wrangler secret`): `ID_SALT`, `ARCHIVE_KEY`, `KAKAO_REST_KEY`, `KAKAO_CLIENT_SECRET`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` (모두 등록 완료). vars: `SITE`, `ORIGINS`, `ARCHIVE_DAILY_ROWS`. 바인딩: `DB`, `AR`, `BK`.
- **값은 절대 채팅·커밋에 쓰지 말 것.** 새 키는 사용자에게 비밀값 요청 카드로 받기.

## 4. 데이터 현황과 목표 (2026-10-29 11:50 KST 실측)
아래 표는 docs/ROADMAP.md 의 계산 근거와 같습니다.

| 데이터 | 현재 | "지금 모을 수 있는" 목표 | 달성률 | 목표까지 |
|---|---|---|---|---|
| 기사 DB(고유 기사) | 3,818건 (10.28 15시~, 언론사 209곳) | 최근 30일 롤링 ≈ 75,000건 (하루 신규 ≈2,500) | 5% | 약 29일 (과거분은 랭킹 특성상 소급 불가, 구글뉴스 검색 소급 시 3~5일) |
| 일별 이슈 TOP10 | 2일치(20개) | 최근 1년 365일 | 0.5% | 자연 누적 363일 / 구글뉴스 `before:` 소급 시 약 7~10일 |
| 이슈 대표 사진 | 10/10 (100%) | 100% | 100% | 완료 |
| 이슈 출처 기사 썸네일 | 69/205 (34%) | 90% | 38% | 1~2일 (백필 100장/회 × 48회 = 하루 4,800장 여력; 병목은 구글뉴스 링크 원문 해석·저해상도 거름) |
| 사진 저장소(WebP) | 1,090장 성공 / 153건 실패·보류 (media 약 1,018파일) | 900MB 상한 ≈ 3만 장 | 4% | 상한까지 약 7일(하루 최대 4,800장) |
| 언론사 로고 | 42개 | 등장 언론사 209곳(상위 노출 100곳 우선) | 20% (상위 100 기준 42%) | 1회 작업으로 수일 내 |
| 정치인(국회 DB) | 3,296 / 3,296명, 사진 3,261장, 법안 20,168건 | 3,296명 | 100% (사진 99%) | 완료, 6시간마다 갱신 |
| 인물 아카이브 인물 | 1,200 / 3,296명 | 3,296명(정치인 전원) | 36% | 400명/일 기준 **6일**(11.04경). 900명/일로 올리면 3일 |
| 아카이브 사건(events) | 14,122건 (1인 평균 11.8) | ≈ 38,900건 | 36% | 인물과 동일 |
| 아카이브 관계(edges) | 8,977건 / 노드 2,632 | ≈ 24,700건 | 36% | 인물과 동일 |
| 화제 엔티티 추적 | 74명/곳 | 이슈 등장 인물 자연 누적 | – | 계속 |
| 재미 콘텐츠 | 오늘 퀴즈 3·만화 2·카드뉴스 4 | 매일 같은 양 생성(누적 보관 필요) | 일일 100% | 매일 |
| 시장(ECOS) | 21개 시계열 | 21개 | 100% | 완료 |
| 시장(주식 일별) | `gov/stocks.json` 날짜 0개 | 주요 종목 일별 | 0% | **점검 필요(알려진 문제)** |

**계산 근거와 병목**
- 수집 1회당 원천 ≈ 네이버 790 + 구글 365 + 검색 98건, 중복 제거 후 하루 신규 ≈ 2,500건(10.28 15시~10.29 11시 실측 3,818건).
- 아카이브: 1명당 D1 약 22줄(인물1+사건11.8+관계7.5+노드) → 남은 2,096명 ≈ 4.6만 줄. **하루 6만 줄 예산 안에 들어가므로** 900명/일까지 안전(≈2만 줄/일). 단 Wikidata 요청 속도 제한 고려해 단계적으로 올릴 것.
- 무료 범위 가속 방법: ① 아카이브 하루 400→900명 ② 구글뉴스 `before:` 검색으로 과거 TOP10 소급 ③ 썸네일 백필 `MEDIA_NEW_MAX` 100→200(GitHub Actions 무료 분량 내) ④ 로고는 상위 노출 언론사부터 일괄 확보.


## 4-1. 과거 히스토리·인물 확장·지표판 (2026-10-29 추가, 사용자 요청 t56u)
**요청 요지:** 30일치로는 타임라인이 아님 → 수년~수십 년 데이터. 인물 아카이브에 연예인·배우·가수·인플루언서까지, 과거 발언·행적 '블랙박스'. 시장 지표는 다양한 시각 형식 + 개인이 직접 구성하는 지표판.

| 항목 | 구현 | 출처(무료·합법) | 저장 |
|---|---|---|---|
| 인물 블랙박스 | `scripts/history/hist.py run` — 인물별 연 단위 구글뉴스 기간 검색(`after:/before:`, 100건 넘치면 분기로 쪼갬), 제목에 이름이 든 기사만, 발언·논란·법적·수상·활동·보도 분류, 발언은 인용문 추출, '보도'는 연 40건 상한 | 구글뉴스 RSS(메타데이터만: 제목·언론사·날짜) | `history` 브랜치 gz |
| 대상 목록 | `hist.py seed` — 정치인 3,296 + Wikidata 한국 국적·한국어 위키 문서 있는 배우·가수·방송인·코미디언·모델·유튜버·DJ 12,401명(생존, 미성년 제외, 위키 언어 수로 우선순위). 동명이인·짧은 이름은 직업어를 붙여 검색 | Wikidata(CC0) | `h/targets.json` |
| 이슈 연표 | 반복 이슈 50개(의대 증원·부동산 대책·최저임금·탄핵 등) 2005년~ | 구글뉴스 RSS | `h/i/` |
| 연도별 사건 | 1948~올해, 위키백과 'YYYY년' 사건 절, 한국 관련 표시(kr=1) | 한국어 위키백과(CC BY-SA, 출처 표기) | `h/y/` |
| 세계 지표 14종 | 미국 금리·장단기 금리차·주택대출금리·S&P500·나스닥·VIX·WTI·브렌트·비트코인·달러지수·엔달러·미국 CPI·실업률 | FRED(키 불필요) | `h/market_extra.json` |
| 화면 | `/history/` 기록 보관소(탭: 인물 블랙박스·이슈 연표·연도별 사건), 연도별 누적 막대, 분류 KPI, 최근 남긴 말(세리프 인용), 이슈 노드 타임라인(1개월/6개월/1년/5년/전체, 선이 그려지며 노드가 켜짐), 1948~ 연대별 히트맵. 마켓 상단 **내 지표판**: 지표 고르기·모양(숫자/추이/막대/위치 게이지/미니)·크기·순서·빼기, `NBMy` 상태 `dash`로 저장 → 로그인 시 D1 동기화(한 줄) | | `history/`, `assets/econ.js`, `assets/dash.css` |

**검토했지만 안 쓴 출처:** 빅카인즈(BigKinds) — 1990년~ 기사 검색이 가장 좋지만 API는 신청·승인 필요(사용자 직접 신청 가능, 추후). 네이버 뉴스 검색 API — 날짜 지정 불가·최대 1,100건이라 과거 백필 불가. GDELT — 2017년~·5초당 1회 제한·한국 언론 적음(보조용으로만 가능). 나무위키 — 약관상 자동 수집 금지. 언론사 사이트맵 — 언론사별 형식이 달라 2단계 과제.

**실측 속도(2026-10-29 박스에서 측정):** 요청 1회 약 1.2초, 실패 0건(약 840회). 인물 1명 평균 26회 요청·23.6초(정치인·연예인 16명 표본), 1명당 저장 약 14KB(gz). 이슈 1개 평균 39회·47초. 표본 16명 결과: 기사 7,503건 → 이름 필터 후 4,348건, 평균 기록 시작 2009년(가장 이른 2005년).
**일정(실측 기준 추정):** 회당 42분 × 하루 24회 ≈ 하루 2,400~2,500명 → 남은 약 15,700명 **약 6~7일(11.05경)**, 이슈 50개는 첫 회차들에서 완료. 구글 속도 제한이 걸리면 연속 5회 실패 시 회차를 멈추고 다음 시간에 이어감 → `h/runs.json`으로 실제 속도 확인 후 이 표를 갱신할 것.
**저장 예상:** 인물 약 15,700명 × 14KB ≈ 220MB(gz). 이력이 커지면 `history` 브랜치를 한 커밋으로 정리(squash) 검토.
**한계와 다음 단계:** ① 구글뉴스 기간 검색은 2005~2008년 이전 기사가 거의 없음 → 그 이전은 위키백과 연도 사건으로 보완, 1990년대 기사는 빅카인즈 승인 후 ② 분류는 제목 규칙 기반(오분류 있음) → LLM 분류 2단계 ③ 링크는 원문 URL 대신 제목 검색 링크(저장 용량 절약) ④ 이슈 상세 화면의 흐름 타임라인(다른 작업자 담당)에 `h/i/` 데이터 연결 ⑤ 인물 아카이브(`persons/`)와 블랙박스 연결(정치인 id `a<id>`, 연예인 Wikidata QID) ⑥ Wikidata 라벨이 활동명이 아닌 경우(예: '제니 김') 별칭 매칭 보완.

## 4-2. 법률 데이터 지속 수집 (2026-10-29, 사용자 요청 t58u·t59u)
- **목표:** 판결·사건·법조인 데이터를 충분히 쌓아 나중에 **독립 법률 서비스로 분리**. 그래서 저장소를 따로 둠: `legal` 브랜치 `legal/v1/` (스키마 `scripts/legal/SCHEMA.md`). **D1 사용 안 함.** 화면은 `/admin/legal/`(noindex)만, 공개 링크 없음.
- **워크플로:** `.github/workflows/legal.yml` (legal-archive), 3시간마다 :50, 수동 `gh workflow run legal-archive`. 코드 `scripts/legal/collect.py` (+ 기존 `legal_resolve.py`, `legal_extract.mjs` 재사용).
- **출처별 상태(첫 실행 10.29 13:25 KST):** 뉴스 판결 보도(구글뉴스 판결 키워드 12종 + 뉴스보드 기사) → 사건 93건·판사 11명 / Wikidata 대법관·헌법재판관 70명(주 1회) / 헌재 보도자료 목록(첫 회는 메뉴 문구가 섞여 필터 추가, 남은 38줄 정리 필요) / 대법원 보도자료 목록(접속 OK, 파서가 0건 → 페이지 구조 맞춤 필요) / **law.go.kr 판례·헌재결정례·법령해석례: `LAW_OC` 비밀값 등록 시 자동 시작** / data.go.kr: 키는 있음, 헌재 API 활용신청 승인 후 `state.json`의 `dgk_endpoints`에 엔드포인트 등록 필요.
- **접속:** law.go.kr·scourt·ccourt·data.go.kr은 박스에서 막히지만 **GitHub Actions에서는 열림**(테스트는 Actions로).
- **안전장치(docs/LEGAL_ARCHIVE.md):** 기사 제목·당사자 이름 저장 안 함, 성범죄 사건은 날짜·법원·심급·출처만, 판사는 이름+법원이 같을 때만 동일인, 순위·승소율 없음.
- **다음:** OC 수령 후 판례 백필 속도 실측, 대법원 보도자료 파서, 법원별 선고 공지, 판사 경력(Wikidata) ↔ 보도 판결 연결, 사람 검수 화면.

## 4-4. 인물 타임라인·무손실 보관 (2026-10-30, 사용자 요청: "모든 자료를 우리 서버에, 개별 타임라인, 유실 금지")
- 인물 명부 `data/db/people/registry.json.gz`: 국회의원 역대 3,296 + 위키데이터 한국(남·북) 국적 인물 전체(약 5.6만) + 주요 25개국 이름난 인물 + 연표 대상 1.57만 + 뉴스에서 찾은 새 인물. people.yml 매주 일요일 재생성(위키데이터 막히면 지난 명부 유지)
- `scripts/people/mentions.py`: 30분마다(collect) 새 기사 파일만 읽어 인물별 월별 파일 `db/people/t/<2>/<id>/<YYYY-MM>.json.gz`에 추가(삭제 없음). 동명이인은 제목 단서→유명도, 후보 수를 남김. '배우 ○○○', '○○○ 의원' 3건 이상이면 discovered.json → 다음 명부
- 해외 기사 원문도 `db/articles_global/`에 날짜별 보관(archive_extra.py). 엔티티 타임라인 3,000건 초과분은 버리지 않고 `db/entities/old/`로
- backup.yml: 매주 data·politicians·history·legal·media 브랜치를 통째로 R2(newsboard-backup `branches/latest/`, 매달 첫 주 `branches/YYYY-MM/`)에. Worker `/backup/put`(GitHub OIDC)

## 4-5. 기기 기록 보존·계정 인계·용량 알림 (2026-10-30)
- my.js: nb-로 시작하는 모든 localStorage 값(게임 점수·학습·설정·취향 등, 인증 키 제외)을 변경 시각(nb-lsat)과 함께 IndexedDB 'ls'에 사본 → 지워지면 다음 방문 때 복구. 로그인하면 /sync 문서의 `ls`로 전부 올리고 기기 간 합침(최근 값 우선, nb-scores는 최고점·기록 합침, nb-game은 NBGameMerge). 삭제는 퍼뜨리지 않음
- games/board.js: 로그인 전 최고 기록도 로그인 후 리더보드에 한 번 올림
- quota.yml(매일): 저장소·Pages 묶음(1GB)·media(900MB 상한)·data·D1·R2·네이버 API 사용량 → 80% 넘으면 '[용량 알림]' 이슈. Worker `/usage`(OIDC)
- 썸네일 표시 기준 완화(sharp.js·deck.js): 칸의 60% 이상이거나 가로 480px 이상이면 표시. 대표 카드는 기사 대표 사진 우선

## 4-6. 공통 스타일 모듈·상세 화면 (2026-10-30)
- `assets/common.css`: 모든 페이지 마지막에 불러오는 공통 모듈(글꼴 Pretendard 단일, 카테고리 글자색, 지표 줄, 해시태그, 아이콘 버튼·메모, 말풍선 data-tip, 인용, 섹션 메뉴, 상세 머리, 사진 격자, 언론사·관련 기사, 흐름). 반복 요소 스타일은 여기서만 고칠 것
- 상세: 사진 격자(큰 1 + 작은 4/3, +N) → 라이트박스(끌어 넘김). 흐름은 날짜별 한 줄 요약(접힘) → 매체별 헤드라인. 관련 기사는 같은 내용 묶기(ds.js NBDedupe, 60% 2글자 조각 겹침)
- `scripts/dedupe.py`(collect): 같은 내용 기사 묶음과 요약을 data/db/dupes/YYYY-MM-DD.json에 보관
- 민심 출처는 assets/platforms/*.webp 공식 아이콘 + 말풍선

## 4-7. 관리자 데이터 수집 현황판 (2026-10-30)
- `scripts/stats.py`(collect 끝, `if: always()`) → `data/stats.json`. 화면: `admin/data.js`(`renderDash`) + `admin/admin.css`. 비밀번호 잠긴 /admin 맨 위.
- 문제 목록·핵심 숫자 → 일자별 추이(7일·30일 전환) → 수집처별 작은 차트 → 분류별(섹션·출처·TOP10·해외) 누적 막대와 섹션별 작은 차트 → AI 분석 → 수집처별 표 → 품질(날짜별 추이) → 분포.
- 이상 신호: 어제 수집량이 그 전 7일 중앙값의 절반 아래면 문제 목록에 올라가고 막대가 빨갛게 됨. 첫 기록 전 날짜는 '기록 시작 전'으로 비움.
- 하루치 기록이 없는 수집처는 `data/db/stats_hist.json`(날짜별 그날 마지막 값, 400일)로 추이를 그림.
- AI 분석 장부: `scripts/ai_usage.py` → `data/db/ai_usage/<실행처>-<엔진>.json`(actions-gemini, macmini-apple, macmini-ollama…). enrich·voice·fun의 AI 호출마다 새 분석/다시 씀/실패, 작업별·모델별로 셈. 기계마다 파일이 따로라 동시 저장해도 안 겹침. 장부 전 날짜는 runlog의 `ai` 값으로 보충.
- Gemini 한도 관리: `scripts/llm_quota.py` → `data/db/llm_quota.json`. 하루 한도 429(PerDay)를 맞은 모델은 미국 서부 자정까지 건너뜀, 가벼운 작업(cat·trend·words·a-flow·a-bias·wx)은 lite 모델 먼저, 지난 한도 기록(cap) 기준으로 주력 모델을 하루 시간 흐름만큼만 사용. enrich·voice·fun 공용. 현황판 'AI 분석'에 모델별 오늘 사용량 표.
- collect의 data 커밋: 중간 파일 `_arts.json`은 저장 제외, 수정/삭제 충돌은 자동 해결(2026-10-30 실패 원인).

## 4-8. 관리자 메뉴형 현황판·독자 반응 (2026-10-30)
- /admin 상단 메뉴: 개요 · 뉴스 기사 · 인물 · 장소·기업·사건 · 카드뉴스·놀이·민심 · AI·봇 · 수집 일정 · 독자 반응 · 시스템·도구(예전 화면). `#news`처럼 주소로 바로 열림.
- 데이터: `scripts/stats_detail.py`(collect, `GH_TOKEN`으로 워크플로 실행 기록) → `data/stats_detail.json`. 화면: `admin/tabs.js`(그래프 부품은 data.js의 `window.NBD`).
- 봇 목록(누가·어디서·언제·무엇을·저장)은 stats_detail.py의 `BOTS`에 손으로 적음 → 새 자동 작업을 만들면 여기에 한 줄 추가.
- 독자 반응: `assets/ev.js`(index·persons·politicians)가 조회(30분 1회)·원문 클릭(하루 1회)·좋아요/스크랩(my.js `nb:save` 신호)·공유를 익명으로 Worker `POST /ev`에 묶어 보냄. D1 표 `ev`(날짜·항목·종류 합계)·`evm`(제목)·`evb`(하루 쓰기 수, 15,000행 상한). 관리자는 `GET /ev/stats`(2분 캐시). 개인정보처리방침 1절에 한 줄 추가.

## 4-9. 해외 탭·영어 모드·오늘의 OX(2026-10-31)
- 해외 수집(`global_news.py`): 구글 뉴스 중계 주소를 원문 주소로 풀고(`data/gn_cache.json`), 원문 대표 사진(og:image) 우선, 미국·세계 증시 17개·미국 대표 종목 16개(야후 일봉), 분야별 최신 헤드라인. 화면은 app.js `gtoday`.
- 영어 모드 = 해외 + '영어 원문 보기'(S.region==='en'&&S.orig, body.en). 머리줄·하단 탭·국내/해외 전환·바닥글·오늘의 도전(game.js `T`)·OX 덱·놀면서 배우기(fun.js `pick`)가 영어로. 원문/번역 전환 버튼은 해외 화면 머리줄 오른쪽 끝.
- 해외 이슈 상세(app.js `gissue`): 사진 모음 → 제목·숫자·목차 → 요약(AI) → 기사 내용(원문 첫 문단, `global_news.py` `page()`) → 깊게 보기 → 핵심 용어 → 보도 흐름(날짜별) → 관련 기사(공통 보도 묶음). AI 해설은 `scripts/global_ai.py`(이슈별 캐시 `data/gai_cache.json`, 실행당 새 이슈 최대 6개 한 번에).
- 해외 화제도(`global_news.py` `score`): 주요 언론사(MAJOR)·주요 헤드라인 피드 가중, 주제 검색 피드(과학·건강·기후·문화 검색)·지역 매체만 있는 묶음은 낮게. 같은 사건 판정은 흔하지 않은 낱말 2개 이상 공유(2026-10-31: 지역 방송 'Spooky Science' 4건이 1위로 묶이던 문제).
- 해외 SNS: `scripts/social.py` → `data/social.json`(트럼프=trumpstruth.org 공개 아카이브 RSS, 블루스카이 공개 API 계정 목록 `BSKY`). X(머스크 등)는 API 유료·무료 미러 차단이라 미수집. 화면은 해외 탭 '지금 SNS에서'.
- 나에게 맞춤(설정 '연령대·읽기 수준', app.js `AGEP`): 연령대 → 읽기 수준(쉽게/보통/자세히)·관심 분야 순서(TOP10 카드 순서만, 숨기지 않음)·퀴즈 시작 단계(nb-oxlv)·글자 크기 기본값. 쉬운 말 요약은 `scripts/easy.py`(이슈별 캐시 `data/easy_cache.json`, today.json `easy`), 용어 풀이 `gloss`는 검수 사전. 상세 '쉽게 풀어 보기'·'이 기사 속 용어'.
- **v2 리뉴얼 시안(2026-10-31)**: `/news/v2/`(v2/index.html·v2.js·v2.css, 검색 제외, 서비스 워커 미등록, 저장 형식 v1과 동일). 첫 화면은 `data/today_v2.json`(split_today.py, 약 23KB)만 받음. 시안 1(글 위주 목록)은 '텍스트 위주·차별점 없음'으로 반려 → 시안 2 '보고·넘기고·만지는 뉴스': 스토리 고리+스토리 뷰어(표지→무슨 일→왜 중요→여론→OX), 버블 지도(화제도=크기), 얼굴로 보는 오늘, 여론 온도계(공감/비공감·입장·성별·연령·단어·공감 1위 댓글), 숫자 카운트업, 시세, 검색어, 더 즐기기. 확정되면 v2를 루트에 덮고 v1은 `/news/v1/`에 2~4주 보관. 관리자 메뉴에 'v2 미리보기' 링크.
- **v2 시안 3 · 실험실(2026-10-31)**: 사용자 피드백 — 스토리 고리·스토리 내용 매우 좋음, 얼굴로 보는 오늘 좋음(유지). 버블 지도는 '만지는 UI' 관점은 좋지만 스토리 고리와 모양이 겹쳐 제거. 여론 온도계는 너무 복잡(강조/힘 빼기 구분 필요) → 제거하고 대안을 실험실로. `v2/lab.js`(v2.js가 `window.NB2`로 데이터·story()를 넘긴 뒤 불러옴)에 번호 붙은 후보 18개: A1 사진 모자이크(트리맵) A2 화제도 레이스 A3 이야기의 나이 / B1 나라면?(먼저 투표→결과) B2 한눈 온도(숫자 하나+펼침) B3 내 또래는?(연령 칩) B4 뉴스 날씨 B5 댓글 수다방 / C1 OX 스와이프 C2 어느 쪽이 더 뜨거웠을까 C3 흐린 사진 맞히기 C4 긁어서 보는 1위 C5 숫자 카드 C6 용어 카드 / D1 오늘의 한 장(더블탭 하트) D2 쉬운 말 스위치 / E1 시장 온도판 E2 검색어 왜 떴지. 각 모듈 ♥ → 하단에 '고른 번호'+복사(nb-v2-pick). 다음: 사용자가 고른 번호끼리 합쳐 고도화.
- **실험실 시안 4(2026-10-31)**: 사용자 선택 B1·B2·B3·B5·C1·C2·C4·C5·C6·D1·D2·E1·E2. 운영 방식 확정: v2 실험실에서 모듈을 만들어 확정되면 v1에 옮김. '만지는 뉴스'가 핵심 차별점. 피드백 반영: B4(날씨, 올드)·C3(흐린 사진) 제거 / A1 분야 모자이크+칸마다 비주기 두근두근 / A2·A3 두꺼운 막대가 둔하다 → 3px 막대+큰 숫자(B2 스타일 호평) / C6 C5와 디자인 겹침 → 형광펜 단어장 / D2 스위치로 줄바꿈 흔들림 싫음 → 꾹 누르는 동안만 쉬운 말(두 글 겹쳐 높이 고정) / E1 온도 개념이 약함 → 유리관 온도계(사용자는 v1의 하단 그래프형도 더 직관적이라 봄) / 새 후보 F1 얼굴↔제목 짝꿍, F2 공감률 맞히기 슬라이더, F3 꾹 눌러 뉴스 뽑기, F4 댓글 순서대로 톡톡. 손끝 진동 `hz()`(navigator.vibrate, 아이폰 사파리 미지원). D1(오늘의 한 장)은 v1 메인 카드덱을 세로형으로 키워 대체할 예정. 각 모듈 '고침/새로' 표시.
- **v1 적용 1차(2026-10-31, nb-v86)**: `assets/touch.js`·`touch.css`(실험실 확정 모듈의 v1판, app.js today()/issue()가 호출). 홈: 오늘의 이슈 TOP 10 = 사진 모자이크(점수^0.7 트리맵, 비주기 두근두근, 작은 칸은 순위만) · 나라면?(nb-v2-vote 공유) · 실시간 검색어 톡(말풍선) · 찬반 한 판(C2를 '한 사안 두 입장'으로 재설계: ai.opinion.stances 2개 → 고르면 비율 막대·입장 설명·연령·성별, nb-debate) · 오늘의 단어 스크래치(예문 빈칸+힌트, 힌트 속 정답도 □□) · 내 또래는? · 댓글 수다방(욕설·혐오어 BAD, 부고·참사 SAD 제외) · 얼굴로 보는 오늘(화제의 인물 대체, 지수 이름 제외). 이슈 상세: 요약을 꾹 누르면 쉬운 말(톡=고정). OX 덱(game2.js): 안 푼 OX는 밀어서 답(오른쪽 O/왼쪽 X, 도장), 4지선다·푼 카드는 밀면 넘김. 카드뉴스(fun.js skin/order): 같은 날 순서대로 표지 6종(사진·큰 숫자·위사진·글자만·동그란 사진·색 입힌 사진+스티커)과 구성 3종(질문→눌러서 답 / 흐름 먼저 / 숫자 먼저+한 줄 인용), 회차 색. my.css 사진 품질 검사(sq-low)에도 표지 유지. easy.py: 원문에 없는 숫자 문장만 빼고 채택(쉬운 말 10/10 목표).
- **v1 2차(nb-v87) + 사이트맵 제안**: 상단 오른쪽 = 검색(#hsrch → `NBT.search()`, Ctrl/⌘+K, 다른 페이지에선 `/news/#search`) · 알림(#bell) · 마이페이지(ui4 .acct, 로그인 전에도 `my`로; 로그인 후 메뉴에 '마이페이지 · 내 서재'·알림·로그아웃). 하단 탭 '내 서재' → '배우기'(learn), PC 상단 메뉴도 동일. 마이페이지 상단에 바로가기(내 서재·알림·배지·복습·설정). 홈 추가: 지난 방문 이후(nb-visit, 20분 이상 지나면 새로 오른 이슈 칩), 한눈 온도(B2), 숫자 카드(C5), 어려운 말 형광펜(C6). 메인 카드덱 모바일 세로형 큰 사진(D1). 민감 기사 거름망 `scripts/sensitive.py`(부고·범죄·재난, 한/영) → quiz.py·fun.py(만화·카드뉴스). collect.py etype: 지수·거래소 이름은 org. 사이트맵 제안: `/news/v2/map/`(탭 5 = 오늘·흐름·마켓·배우기·전체 / 위 도구 3 = 검색·알림·마이, 지금→제안 매핑), v2 첫 화면에 같은 머리·탭과 간단 검색 적용. 확정되면 v1 하단 탭 '타임라인'→'흐름'(타임라인·관계도·아카이브·인물 아카이브 묶음), '화제' 메뉴는 오늘·흐름으로 분해 예정. 대표 댓글(op.top)은 원문 그대로라 부적절 표현 거름 필요할 수 있음.
- 오늘의 OX: `scripts/quiz.py` → `data/quiz.json` + 날짜별 누적 `data/fun/quiz/YYYY-MM-DD.json`·`index.json`. 레벨 1~3, OX·4지선다, 해설, 한·영. AI는 오전·오후 2번(캐시), 자료에 없는 숫자가 든 문제는 버림. 규칙 문제(시세·기준금리·검수 사전)는 AI 없이도 매일. 영어가 덜 번역된 문제(`en_ok:false`)는 영어 모드에서 뺌.
- (2026-10-31 수정) 영어 모드는 '국내 콘텐츠를 영어로 번역'이 아니라 **해외 영어 원문 기반**(뉴욕타임스형 영어 학습). 해외 탭 기본=한국어(번역), '영어 원문 보기'=영어 원문. `fun.py`의 `world`(영어 헤드라인 단어 `vocab`·해외 카드뉴스·해외 4컷 ko/en), `quiz.py`의 `scope:'global'` 문제(영어 원문으로 출제+한국어 번역). 국내 탭은 `scope:'kr'`.
- 그래프 말풍선: `assets/tip.js`(data-tip · SVG <title> · data-series). 새 그래프를 만들면 이 세 가지 중 하나를 붙일 것.
- 배지 난이도: `docs/GAMIFICATION.md` '배지 획득 난이도 설계'.

## 4-3. 자동 운영 (2026-10-29 16:50 KST 기준, 사람·AI 개입 없이 동작)
모든 수집은 GitHub Actions cron으로 돕니다(공개 저장소라 무료). 각 수집기는 자기 브랜치에 state(체크포인트)를 커밋해 다음 회차가 이어받고, 이미 넣은 ID는 건너뛰어 중복이 없습니다. D1은 하루 4만 줄 상한·차분 업서트(09:00 KST 리셋). LLM 단계는 secrets의 무료 Gemini 키만 사용하고, 실패·한도 초과 시 건너뛰고 다음 회차로 미룹니다(`continue-on-error`).

| 워크플로 | 주기(KST) | 하는 일 | 결과 브랜치 |
|---|---|---|---|
| collect.yml | 매시 07·37분 + 매일 06:40 심층 | 네이버·구글 뉴스, 썸네일 백필(원문 해석), 시장(ECOS·주식), 민심·영상(카카오·유튜브), 재미 콘텐츠, D1 적재, 품질 점수 | data, media |
| history.yml | 매시 15분 | 이슈 연대기·인물(연예인 포함) 히스토리 단계 확장(7일/30일 → 1·3·5년) | history |
| archive.yml | 매일 02:40 | 인물 아카이브(정치인·연예인·판사) 1일 400명, D1 차분 반영 | data(D1) |
| legal.yml | 3시간마다 50분 | 법제처 판례(prec)·헌재결정례(detc)·법령해석례(expc), 대법원·헌재 보도자료, 뉴스 속 판사·변호사 | legal |
| politicians.yml | 6시간마다 20분 | 국회 의원·법안, 뉴스 연결 | politicians |
| selfcheck.yml | 매주 월 09:00 | 연속 3회 실패, 브랜치 장시간 무갱신, 법제처 대상 0건이면 GitHub 이슈 자동 생성 | – |

**건강 확인 방법**: ① 저장소 Issues에 `[자가점검]` 이슈가 있는지 ② Actions 탭에서 각 워크플로 최근 실행이 초록색인지 ③ `legal` 브랜치 `legal/v1/index.json`의 `last.sources`(대상별 `_added`, 0건이면 `_keys`에 응답 구조 기록) ④ `data` 브랜치 `runlog.json`.
**비상용 로컬 실행**: Actions가 멈추면 `scripts/local/run_all.sh` (설명: `scripts/local/README.md`). 재시도(3회, 백오프) 후 각 브랜치에 커밋합니다. Ollama용 `LLM_BASE_URL` 변수는 준비돼 있지만, 기존 스크립트는 아직 Gemini만 호출하므로 로컬 LLM을 쓰려면 enrich.py·voice.py·fun.py에 연결 작업이 필요합니다.
**헌재결정례 0건 수정(10.29)**: 법제처 detc 응답 목록 키가 소문자 `detc`가 아니라 대문자 `Detc`여서 0건으로 끝나던 문제를 대소문자 무시로 고쳤습니다. ID는 `…일련번호` 키 아무거나, 연도는 선고·종국·회신일자로 저장합니다.

**최신 수치(10.29 16:40 KST)**: 기사 DB 약 5,700건(10.28~29) · 사진 저장소 약 3,100파일 · 정치인 3,296명/법안 20,238건 · 법제처 판례 93·법령해석례 300·헌재 0(수정 반영 대기) · 뉴스 속 법률 사건 154건 · 뉴스 판사 18명·대법관/재판관 70명.

## 5. 진행 중 작업 (2026-10-29 기준)
| 작업 | 상태 | 비고 |
|---|---|---|
| 디자인 시스템 v1 + 이슈 상세 재설계 | 배포됨(nb-v27) · 다듬기 중 | 언론사 로고 격자(누르면 기사 제목 펼침)·관련기사 2~3개+접기·과거 연결 한 줄 설명·흐름 타임라인(1개월/6개월/1년/전체 필터, 노드 애니메이션)·민심 인포그래픽(네이버 뉴스 참고)·깊게보기 시각화·AI 요약 강조 표기·메뉴 탭 균등분배·큰 제목 |
| 벤치마킹 → 메뉴 화면 시안 | 진행 중 | 레퍼런스 조사 후 시안 2~3개를 사용자에게 먼저 보여주고 선택 받기 |
| 만화 v2 · 티커 카테고리 셀렉터 | 배포됨(nb-v28) | 검색량 표기 제거 완료. 만화 그림 고도화 계속 |
| 썸네일 비율 개선 | 진행 중 | 구글뉴스 원문 해석 + og:image 백필 도입. 전후 비율을 숫자로 보고할 것 |
| 민심·영상 섹터 | **배포됨**(`/voice`, 메뉴 '뉴스'에 연결 2026-10-30) | 영상은 `YOUTUBE_API_KEY` 있으면 더 풍부 |
| 재미 공유 이미지 글꼴 수정 | **수정 완료(10.29 13:40)** | 원인: `fun_og.py`의 Pretendard 주소 404 → 공유 이미지가 한 번도 안 만들어짐. 주소 고침, 다음 collect 배포부터 `/og/` 생성 |
| OAuth(Google·Kakao) | 사용자 키 대기 | 단계별 안내: `docs/API_KEYS_GUIDE.md` 3·4절 |
| 기록 보관소·history 백필·내 지표판 | 배포됨(nb-v29) | 4-1절. 백필은 매시 자동, 약 6~7일 |
| D1 쓰기 한도 보호 | 배포됨 | 10.30 09:00 KST 전까지 동기화 저장 막힘 |

## 6. 우선순위 백로그
1. 상세 페이지 재설계 마무리 + 썸네일 비율 90% 이상(전후 수치 보고)
2. ~~메뉴 화면 벤치마킹 시안 → 선택안 적용~~(번호 섹션형 메뉴 적용됨, 10.30 빠진 메뉴 6개 연결)
3. ~~민심·영상 배포~~(완료)
4. 인물 아카이브 정치인 전원 완료(가속 검토) → 관계도·평생 타임라인 고도화 → 연예인·인플루언서 확장
5. 과거 TOP10 소급: 10.30 시작 — `archive-backfill.yml`(매시 52분, 25일씩)이 `scripts/history/backfill_top10.py`로 최근 1년을 복원(구글뉴스 기간 검색 → 같은 사건 묶기 → 보도 언론사 수 순, `restored:true`, 아카이브 화면에 안내 문구). 약 15시간이면 1년 치
6. ~~주식 일별 데이터 복구~~(완료), 언론사 로고 확충(10.30: 이름 색인 복구 + 64px 기준으로 확대)
7. ~~재미 공유 이미지 글꼴 수정, 재미 콘텐츠 날짜별 누적 보관~~(완료: `data/fun/YYYY-MM-DD.json`, 배우기 화면 '지난 기록')
8. OAuth 연결(키 수령 후), 알림 고도화
9. 미결정: `data`·`media` 브랜치 이력 정리 여부(사용자 답변 대기)

## 7. 알려진 문제
- Cloudflare `Workers Builds: newsboard-sync` 체크는 main 이외 브랜치(PR 포함)에서 항상 실패(대시보드 설정 문제, 코드 무관). 필요 없으면 Workers > newsboard-sync > Settings > Build에서 비-production 브랜치 빌드 끄기.
- ~~`gov/stocks.json`의 날짜 데이터가 비어 있음~~ → 2026-10-30 해결: 금융위 API(맥미니)가 이 키로 막혀 있어 `scripts/stocks_naver.py`(네이버 금융, GitHub Actions, 6시간마다)가 같은 형식으로 채움. 금융위 활용신청이 되면 자동으로 함께 채워짐.
- 출처 기사 썸네일 45.8%(10.30) — 원인 하나 수정: 사진 항목이 아예 없는 출처 기사가 og:image 찾기 대상에서 빠져 있었음(`db.py`). 다음 수집부터 올라가야 함 → 수치 확인할 것.
- 수집 1회에 원문 실패 약 91건(성공 814건) 수준.
- D1 아카이브에 `budget` 표가 아직 없음(첫 예산 실행 때 생성되는지 확인).
- 안전 검사가 가끔 "error occurred while classifying"로 막힘 → 우회하지 말고 보고.

## 8. 작업 규칙 (에이전트용)
- 다른 작업자가 동시에 일함: **별도 worktree**에서 작업, 커밋 전 `git pull --rebase`, sw 캐시 번호 충돌 주의.
- 공개 화면 변경 후 휴대폰(390px)·PC 스크린샷으로 확인하고 사용자에게 보여주기.
- D1 대량 쓰기 금지(하루 6만 줄 예산 지키기). 읽기 확인은 `wrangler d1 execute newsboard-archive --remote --command "..."`.
- 사용자에게는 기술 용어 대신 결과·숫자·화면으로 보고.

## game-v1 (2026-10-29)
- 게이미피케이션: assets/game.js, game.css, gicons.js, games/ (docs/GAMIFICATION.md)
- 품질 점수: scripts/quality.py (docs/QUALITY.md)
- 단계 수집: scripts/history/stage.py, history.yml 단계 추가, hist.py HOT 우선
- game-v2: assets/game2.js·game2.css (OX 덱, 나중에 읽기, 나의 성향, 배지 우표첩)
### 4-2. 후속(10.29): 코스피 일치·활동명·연결
- 코스피 불일치 원인: 대시보드는 ECOS 일별 종가(전 영업일 10.28 6,012.44), 상단 카드는 실시간(10.29 장중). `econ.js liveSync()`가 today.json market 값으로 일별 지표(kospi·kosdaq·환율·S&P·나스닥·WTI·BTC) 마지막 점을 같은 날짜로 덮어씀.
- 블랙박스 활동명: seed가 위키백과 문서 제목(괄호 앞)·ko 별칭으로 활동명 결정(`n`=활동명, `al`=본명/라벨). 검색어 `("제니" OR "제니 김") 가수`, 제목 필터는 이름 중 하나. 검색어가 바뀐 대상은 run 시작 시 자동 재수집(state.q 비교). 활동명 적용 1,061명.
- 인물 아카이브 ↔ 블랙박스: persons/?id=X ↔ history/?t=p&id=aX.
- 이슈 상세 흐름(ds.js bindFlow): history index에서 이슈 인물·반복 이슈를 찾아 과거 노드(최대 24) + "수년 전부터 이어진 기록" 연도 목록 추가. 동명이인 기사가 섞일 수 있음.
- sw nb-v30.

## 9. 요청 점검표 (t37u~t59u, 2026-10-29 13:45 KST, 라이브 사이트 nb-v31 기준)
| 요청 | 상태 | 비고 / 사용자 할 일 |
|---|---|---|
| t37u 화제→오늘 통합·사이트맵 메뉴·내 서재·알림 | 완료 | 알림 고도화는 백로그 |
| t38u 내비 순서·가운데 오늘 강조 | 완료 | 변형 A(live) |
| t39u 이슈별 민심·영상 | 일부 | 상세 화면 민심 인포그래픽은 배포됨. 별도 '민심·영상' 화면은 stash(nb-v20 시절 코드)라 디자인 시스템에 맞춰 다시 붙여야 함 → 미배포. 영상은 `YOUTUBE_API_KEY` 필요(선택) |
| t40u·t41u D1·온라인 2중 백업 | 완료 | |
| t42u·t43u 가운데 날짜+실시간 시계 A | 완료 | |
| t44u 스탯 칩·언론사 로고·골프 분류·갤러리·카드 덱·아이콘 목록 | 완료 | 로고 42/209곳 → 확충 진행 |
| t45u 인물 아카이브(평생 타임라인·관계도) | 진행 중 | 정치인 1,200/3,296명, 11.04경 완료 예상 |
| t46u~t50u 아이콘 수집·전면 적용 | 완료 | 일부 메시지 원문 누락분은 같은 이름 Tabler로 대체(사용자 재전송 시 교체) |
| t51u 상세 재설계·디자인 시스템·PC 헤더 | 완료(nb-v27) | 썸네일 비율은 아래 |
| t51u·t52u 썸네일 비율 | 진행 중 | 상세 37.8→58%, 전체 1.8→4.1%. 백필 계속, 목표 90% |
| t52u 만화 고도화·검색량 표기 제거·실시간 카테고리·자체 UI·메뉴 벤치마킹 | 완료(nb-v28) | 만화 4칸 구도는 고정(더 다양화는 요청 시) |
| t53u·t55u D1 한도 초과 원인·수정 | 완료 | 10.30 09:00 KST 초기화, 11:00 자동 점검 예약 |
| t54u 수집 현황·인수인계 | 완료 | 이 문서 |
| t56u 수년~수십 년 타임라인·연예인 블랙박스·내 지표판 | 진행 중 | 백필 11.05경 완료. 코스피 불일치·활동명 검색은 531c6c40(nb-v30)에서 수정. 1990년대 기사는 빅카인즈 승인 필요 |
| t57u 단계형 타임라인·품질 점수·게임·뱃지 | 배포됨(nb-v31) | `docs/GAMIFICATION.md`, `docs/QUALITY.md`, `stage.py` 매시 실행 |
| t58u 판사·변호사 이력 | 관리자 시안 v2 | 공개 전 사람 검수 필요 |
| t59u 법률 데이터 지속 수집 | 시작됨 | 4-2절. `LAW_OC` 대기 |
| t59u API 신청 안내 | 완료 | `docs/API_KEYS_GUIDE.md` |
| 재미 공유 이미지 글꼴 | 수정 완료 | 다음 배포부터 |
| OAuth(Google·Kakao) | **사용자 대기** | 가이드 3·4절 |
| `data`·`media` 브랜치 이력 정리 | **사용자 답변 대기** | 하면 저장소가 가벼워지지만 과거 커밋 기록이 사라짐 |


## 10. 검증·배포 방법
- 작업은 `/workspace/repo`에서 `git worktree add /workspace/wt-<이름> origin/main -b <브랜치>`. 끝나면 `git pull --rebase origin main` → push main.
- **캐시 버스팅 자동화:** `sw.js` 캐시 `nb-vNN` 수동 관리는 이제 불필요. GitHub Actions 및 `scripts/inject_cache_version.py`가 배포 시 git commit hash 기반(`nb-<hash>`)으로 `sw.js`와 `index.html`을 자동 동기화함. 로컬 검증은 `npm run validate`.
- 배포: main push 후 `gh workflow run collect-news`(또는 30분 주기 대기) → Pages 반영 10~20분. 확인: `curl -s https://pyw31337.github.io/news/sw.js | grep nb-`.
- Worker: `cd worker && npx wrangler deploy` (박스에 로그인됨). D1 확인은 읽기 쿼리만.
- 스크린샷: Playwright로 390px·1440px 촬영 → `/workspace/newsboard-shots/<작업>-vN/`, 사용자에게 보여주기.
- law.go.kr·scourt·ccourt·data.go.kr은 박스에서 막힘 → GitHub Actions에서 테스트.

## 11. 배운 함정
- 배포 경로 2개: `collect.yml`(30분 수집+배포)과 `pages.yml`(main 푸시 시 배포). 둘 다 같은 '사이트 묶기'(404·공유 페이지·og·썸네일·아카이브·정치인)를 해야 하고 concurrency 그룹 `collect`를 공유. 한쪽만 고치지 말 것.
- 첫 화면은 `data/today_lite.json`(`scripts/split_today.py`가 배포 때 생성, 인물 타임라인 최신 12건 + `tn` 전체 건수)으로 그림. 전체 `today.json`은 `app.js fullData()`가 뒤에서 받아 인물 타임라인만 합침. 인물·타임라인·화제·관계맵 화면은 전체 도착 후 그림. 새 화면이 `entities[].timeline` 전체를 쓰면 `route()`의 목록에 추가.
- 모바일 성능: 움직이는 카드 안에 `backdrop-filter` 금지(스와이프마다 재계산), 무한 애니메이션은 transform·opacity만, 매 프레임 `scrollWidth` 같은 레이아웃 읽기 금지.
- D1: 전량 재적재 3회로 19.8만 줄 → 한도 초과. 반드시 줄 단위 diff upsert, 배치, 한 요청 한 트랜잭션, 아카이브 하루 4만 줄(UTC 0시 = 09:00 KST 초기화). 대량 데이터는 git 브랜치/R2로.
- 구글뉴스 링크는 중계 링크 → 원문 해석해야 썸네일(og:image) 확보(회당 300 백필).
- law.go.kr "필수입력요소 검증 실패" = OC가 아니라 Referer 누락이었음.
- 대법원 보도자료는 EUC-KR. 헌재 data.go.kr API는 law.go.kr로 연결될 뿐(별도 신청 불필요).
- 연예인 검색은 활동명 기준(제니 19→272건).
- 코스피 등은 실시간 값 하나로 통일(ECOS 전일 종가와 섞지 말 것).
- 유튜브 키는 다른 서비스(렛츠캠핑)와 공유 말고 별도 키(웹사이트 제한 문제).
- 과거 동시 작업자 충돌의 주원인이었던 `sw.js` 번호 충돌 문제는 git commit hash 자동 주입 파이프라인으로 완전 해결됨.
- 디자인: 사용자는 디자이너라 품질 기준이 높음. 레퍼런스 수준이 안 나오면 코드 SVG 대신 이미지 생성·선별, 시안을 먼저 보여주기.
- (2026-10-30) 셸 산술에 `$(date +%H)`를 그대로 넣으면 08·09시가 8진수 오류로 단계가 실패함 → `$(( 10#$(date -u +%H) % 3 ))`. history.yml은 실패해도 '다음 회차 이어 실행'이 돌아 1초짜리 실패가 수백 번 반복됐음 → 이제 성공했고 3분 넘게 돈 회차만 이어 실행.

## 12. 캐시 버스팅 자동화 파이프라인 (Git Commit Hash 기반 자동 주입)
> **중요 안내 (다음 에이전트 필독):**  
> 과거에는 소스 코드를 바꿀 때마다 `sw.js`의 `V='nb-vNN'` 번호와 `index.html` 내 파일들의 `?v=NN` 쿼리를 수동으로 일일이 올려야 했으나, 이제 **완전 자동화**되었습니다.

### 1) 작동 원리
1. **GitHub Actions 배포 단계 자동 실행:**
   - `.github/workflows/pages.yml` 및 `.github/workflows/collect.yml`이 실행될 때 `GITHUB_SHA` 환경변수가 주입됩니다.
   - `scripts/build_pages.py _site`가 실행되면서 `scripts/inject_cache_version.py`를 즉시 호출합니다.
2. **커밋 해시 기반 동기화:**
   - `_site/sw.js`의 캐시 식별자를 `const V='nb-<commit_hash>'`로 자동 치환합니다 (예: `nb-9387a767`).
   - `_site/sw.js` 내 `SHELL` 배열의 모든 로컬 에셋 및 `_site/index.html` 내 모든 정적 에셋의 쿼리 스트링(`?v=...`)을 동일한 커밋 해시로 100% 자동 일치시킵니다.
   - `build_pages.py`가 생성하는 모든 하위 정적 페이지(`issue/*`, `market/*`, `404.html` 등)가 새 해시가 적용된 템플릿을 자동으로 상속받습니다.
3. **PWA 캐시 갱신 보장:**
   - 브라우저는 새로운 커밋이 배포될 때마다 달라진 쿼리 스트링으로 인해 에셋 캐시 미스를 방지하고 최신 파일을 즉시 가져옵니다.
   - 서비스 워커는 새 캐시 이름(`nb-<new_hash>`)을 활성화하고 구버전 캐시들을 즉시 일괄 정리(`caches.delete`)합니다.

### 2) 개발 및 작업 시 유의사항
- **더 이상 `sw.js`나 `index.html`의 버전 숫자를 손으로 고치지 마세요.**
- 로컬에서 현재 커밋 해시로 즉시 반영해보고 싶다면:
  ```bash
  npm run cache:inject
  # 또는
  python3 scripts/inject_cache_version.py
  ```
- 전체 정합성 검증은 언제든 아래 명령어로 수행할 수 있습니다:
  ```bash
  npm run validate
  ```
  `scripts/validate_project.py`가 `nb-vNN`과 `nb-<hash>` 형식 모두를 검사하여 안전성을 보증합니다.


## 13. 기자·공공데이터 로컬 수집 아이맥 이관 (2026-12-31 11:40 KST)

회사 맥미니 반납(2026-12-30)으로 멈춘 로컬 수집을 집 아이맥으로 옮겼습니다. 설치·첫 실행은 비공개 저장소 `macmini-workflow-handoff`의 mac-worker 큐(아이맥 `com.pyw31337.mac-worker`)로 진행했습니다.

| 수집 | 아이맥 LaunchAgent | 주기 | 실행 파일 | 발행 위치 | 로그 |
|---|---|---|---|---|---|
| 기자(바이라인) | `com.pyw31337.newsboard-journalists` | 매시 :50 | `~/Developer/newsboard-imac-local/journalists/journalists.py` (Python 3.11 framework) | `data` 브랜치 `reporters_local.json` | `~/Library/Logs/newsboard-journalists.log` |
| 공공데이터(data.go.kr) | `com.pyw31337.newsboard-gov` (새로 설치) | 매시 :20 | `~/Developer/newsboard-local/gov/run_gov.sh` | `data` 브랜치 `gov/`, `briefs.json`, `global_weather.json` | `~/Developer/newsboard-local/gov/logs/gov-YYYYMMDD.log` |

- 체크포인트: 외장 볼트 `/Volumes/LETS-Developer/LETS_DATA_VAULT/services/newsboard-local/journalists-data-imac-20261130/reporters_local.json`은 2026-12-01 08:50 판(58명)이고, `~/vault-safe-copy-20261222`에는 기자·공공데이터 체크포인트가 없어 최신 발행본(2026-12-28 17:20, 맥미니, 55명)에서 새로 시작했습니다.
- 발행자 단일화: 기자 스크립트의 `source`를 `mac-imac`에서 `imac`으로, 공공데이터 커밋 작성자를 `newsboard-macmini`에서 `newsboard-imac`으로 바꿨습니다. 아이맥 기자 에이전트는 12-01부터 꺼져 있던 것을 다시 켰고, 기자·공공데이터 전용 수집 작업은 아이맥에 각각 하나만 있습니다. 맥미니는 오프라인이며 mac-worker 큐에 남은 맥미니 작업은 모두 만료됐습니다.
- 첫 발행: 기자 `ba3bd4bf` (2026-12-31 11:36:51 KST, source `imac`, 51명). 공공데이터 `04b1265e` (11:37:51 KST)는 키 없이 가능한 날씨만 갱신했습니다.
- **사용자 조치 필요(공공데이터 키):** 아이맥에 `~/Developer/newsboard-local/.env.datagokr`(`DATA_GO_KR_KEY`)가 없고 볼트·안전 사본에서도 파일명으로는 찾지 못했습니다. 그래서 `gov/alerts.json`·`gov/apt.json`·`briefs.json`은 아직 2026-12-28 17:20에 멈춰 있습니다. 키 파일을 아이맥의 그 경로에 두면 다음 :20 회차부터 채워집니다. 키 값은 채팅·커밋·로그에 남기지 않습니다.
- 덮어쓰기 수정: 아이맥 `com.pyw31337.newsboard-ai`(30분마다, `~/Developer/newsboard-local/run.sh`)가 오래된 data 체크아웃으로 첫 발행본을 되돌렸습니다(2026-12-31 11:43 KST `3763db8d`, 11:51 KST `ba093b3b`; `reporters_local.json`이 맥미니 12-28 판으로, 날씨·주식 파일도 일부 이전 판으로 복귀). `a6d95de2`에서 `local/run.sh`가 업로드 전에 `reporters_local.json`, `gov/`, `briefs.json`, `global_weather.json`, `db/briefs`를 항상 `origin/data` 판으로 맞추도록 고쳤고, 11:57 KST에 아이맥 실행본에도 적용했습니다. 이후 기자 `49ee439d`(11:57:15 KST, source `imac`, 51명)와 공공데이터 날씨 `975b0482`(11:58:31 KST)를 다시 발행했습니다. 12:18 KST까지 두 파일의 재되돌림은 없었습니다. 로컬 모의 시험에서 수정 전 스크립트는 되돌렸고 수정 후 스크립트는 최신 원격본을 유지했습니다. 단, 11:43에 되돌아간 `gov/stocks.json`은 12:18 KST 기준 아직 2026-12-30 16:19 판입니다.
- 변경 전 파일 백업: `~/Developer/newsboard-imac-local/backup-new3-20261231/`.
- 되돌리기: `launchctl bootout gui/$(id -u)/com.pyw31337.newsboard-gov`, 기자 에이전트는 `launchctl bootout gui/$(id -u)/com.pyw31337.newsboard-journalists && launchctl disable gui/$(id -u)/com.pyw31337.newsboard-journalists`.

## 2026-12-31 · 서비스 간 원장 연결 1차 (Wave 1 · 정적 샤드 전용)

- **규격:** `pyw31337/all/docs/ledger-link-contract.md` (PR #46~#51, `lets.missing_queue.v1`) 및 `ledger-registry.json`, 공용 SDK `lets-entity.js` v2.0.0 (`?v=20261231-redirects1`).
- **정적 샤드 전용(D1 교차 조회 금지):**
  - `scripts/ledger_link.py`가 `people/ledger/index.json`(`person`, `org` + 은퇴 ID 리다이렉트 `profile-aliases/{shard}.json`, `orgs/redirects.json`)과 `law/ledger/index.json`(`statute`, `precedent`, `bill`) 정적 샤드만 읽어 `data/missing-queue.json`과 `data/ledger_links.json`을 생성합니다.
  - 소유 원장 장애 시 기존 연결·큐를 보존하고 `ext.people_sync` / `ext.law_sync`에 상태(`ok`|`preserved`)와 경고를 기록하며 배포를 멈추지 않습니다.
- **프론트엔드·배포 수정:**
  - `js/plain-linkify.js`: SDK v2.0.0(`lets` PR #150)에 맞춰 인라인 텍스트 요소만 링크로 승격하며, `org` 샤드와 `law`(`statute`/`precedent`/`bill`) 샤드를 비동기 해석합니다(미구축·0건은 평문 유지).
  - `assets/v5/news.js`: 이슈 상세에서 `#relPeople`(은퇴 ID 리다이렉트 추적)·`#relOrgs`·`#relLaws`를 정적 샤드로 하이드레이션하고 `.lds-entity` 마크업과 모바일 안전 스타일(`word-break: keep-all`, `overflow-wrap: anywhere`, `@media (hover: hover)`)을 적용했습니다.
  - `.github/workflows/pages.yml`, `collect.yml`: `_site` 복사 목록에 `js`를 추가해 `/news/js/plain-linkify.js` 404를 해소하고 빌드 시 `scripts/ledger_link.py`를 실행합니다(`taste.html` 경로·`sw.js` 캐시 버전 `nb-20261231a` 갱신).
- **스토리라인 인물 0건 보정:** `scripts/v4/build_home.py`가 전체 건수(`have`)가 아닌 인물 스토리라인 건수 기준으로 보충하도록 수정하고 `detect_flip_stories()`에 `subject_type`/`subject`를 명시해 `news_storyline↔people` 집계가 0건으로 떨어지지 않게 했습니다.
- **범위 제한:** 자체 인물·법조인 수집(`people.yml`, `legal-careers.yml`, `legal` 브랜치)은 기존 그대로 유지했고, 규격 외 타 서비스 연결은 추가하지 않았습니다.
- **누락 큐 배포 주의:** main 브랜치의 `data/`는 여러 워크플로가 data 브랜치를 체크아웃하는 경로이므로 main에 파일을 추적하지 않습니다. 누락 큐는 배포 때 `_site/data/missing-queue.json`으로 생성하고, `--restore-published`로 직전 발행본을 이어받습니다. 첫 발행본이 없을 때의 초기값은 `scripts/ledger_missing_queue_seed.json`입니다.
- **본문 인물·법령 연결:** `js/plain-linkify.js`는 `data/ledger_links.json`에 발행된 인물·법령·판례·의안 이름과 직함이 붙은 인물 이름을 본문에서 찾아 연결합니다. 기존 링크와 버튼 내부는 변경하지 않습니다.
