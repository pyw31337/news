"""놀면서 배우기 데이터: 오늘의 단어 퀴즈 · 설명 만화(4컷) · 카드뉴스 → data/fun.json
- 퀴즈: 정답은 검수된 사전(glossary.py)·위키 뜻에서 규칙으로 만들어 항상 맞음. AI는 해설 문장만 보탬.
- 만화: 이슈 사실(AI 요약·리드)에서 대본·장면 계획을 생성한다. AI 대본은 숫자·길이·화자 검증을 통과할 때만 사용, 아니면 규칙 대본.
  당일 고품질 편집 일러스트가 assets/editorial-art.json에 등록돼 있으면 연결하고, 없을 때도 기사 사진·장면 계획을 이용해 같은 틀을 반복하지 않는다.
- 카드뉴스: 기준금리(ECOS 시계열) + 여러 날 이어진 이슈(흐름 DB)로 5~8장 덱."""
import json, os, re, sys, random, hashlib, subprocess, urllib.request, urllib.error, time, datetime, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import ai_usage, llm_quota
sys.path.insert(0, os.path.dirname(__file__))
from glossary import G as GL
ROOT = os.environ.get('FUN_DATA') or os.path.join(os.path.dirname(__file__), '..', 'data')
ai_usage.setup(ROOT); llm_quota.setup(ROOT)
P = lambda n: os.path.join(ROOT, n)
def J(n, d=None):
    try: return json.load(open(P(n), encoding='utf-8'))
    except Exception: return d
D = J('today.json', {}); ES = J('ecos_series.json', {}) or {}
OLD = J('fun.json', {}) or {}
if not D.get('issues'): print('fun: no today.json'); sys.exit(0)
DATE = D.get('date') or datetime.date.today().isoformat()
rnd = random.Random(DATE)
WORD_TARGET = 10
DAILY_COMIC_LIMIT = 3
DAILY_DECK_LIMIT = 3
ART_MANIFEST = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', 'assets', 'editorial-art.json'))
try:
    EDITORIAL_ART = json.load(open(ART_MANIFEST, encoding='utf-8'))
except Exception:
    EDITORIAL_ART = {}
def editorial_art(kind, item_id, title=''):
    """선별한 기사별 시각화만 연결한다. 군집 ID가 다음 수집에서 바뀌어도, 모든 키워드가 맞는 기사만 엄격하게 이어 준다."""
    direct = str((EDITORIAL_ART.get(kind, {}) or {}).get(item_id, '') or '')
    if direct:
        return direct
    normalized = re.sub(r'\s+', '', str(title or '')).lower()
    for rule in (EDITORIAL_ART.get('matches', {}) or {}).get(kind, []) or []:
        terms = [re.sub(r'\s+', '', str(x)).lower() for x in rule.get('terms', [])]
        if terms and all(term in normalized for term in terms):
            return str(rule.get('asset', '') or '')
    return ''

def recent_words(days=14):
    """최근 학습판과 겹치는 답을 제외해 '오늘의' 단어가 매일 새롭게 바뀌게 한다."""
    seen = set()
    try:
        cutoff = (datetime.date.fromisoformat(DATE) - datetime.timedelta(days=days)).isoformat()
        for path in glob.glob(P('fun/20??-??-??.json')):
            day = os.path.basename(path)[:10]
            if not (cutoff <= day < DATE):
                continue
            item = json.load(open(path, encoding='utf-8'))
            seen.update(str(x.get('word', '')).strip() for x in (item.get('quiz') or {}).get('words', []))
    except Exception:
        pass
    return seen

def word_last_seen():
    """순환 복습이 필요할 때 가장 오래 전에 나온 검수 단어부터 고른다."""
    seen = {}
    try:
        for path in glob.glob(P('fun/20??-??-??.json')):
            day = os.path.basename(path)[:10]
            item = json.load(open(path, encoding='utf-8'))
            for x in (item.get('quiz') or {}).get('words', []):
                word = str(x.get('word', '')).strip()
                if word and day > seen.get(word, ''):
                    seen[word] = day
    except Exception:
        pass
    return seen

def same_day_words():
    """30분마다 다시 수집돼도 그날의 열 문제는 바뀌지 않게 첫 생성본을 고정한다."""
    if OLD.get('date') != DATE:
        return []
    out, used = [], set()
    for w in (OLD.get('quiz') or {}).get('words', []):
        word, mean = str(w.get('word', '')).strip(), str(w.get('mean', '')).strip()
        if word and mean and word not in used:
            out.append(w); used.add(word)
        if len(out) == WORD_TARGET:
            return out
    return []
# ---------- AI(선택): Gemini 또는 맥미니 nbai. 하루 1~2회, 결과 캐시 ----------
# Gemini 계정은 선불 과금이다(2026-12-12 잔액 소진으로 402 확인). 무료 등급 가정을 버리고 402를 계정 단위 소진으로 처리한다.
ENDPOINT = os.environ.get('LLM_ENDPOINT') or 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
TOKEN = os.environ.get('LLM_API_KEY') or ''
MODELS = [m for m in dict.fromkeys([os.environ.get('LLM_MODEL') or 'gemini-3.8-flash'] + (os.environ.get('LLM_FALLBACKS') or 'gemini-3.5-flash-lite,gemini-flash-lite-latest').split(',')) if m]
APPLE = os.environ.get('LLM_BACKEND') == 'apple'
NBAI = os.environ.get('NBAI', os.path.expanduser('~/Developer/newsboard-local/bin/nbai'))
SYS = '너는 친절한 한국어 뉴스 해설가다. 주어진 자료의 사실만 쓰고, 자료에 없는 숫자·인용·사실은 절대 만들지 마라. 특정인을 조롱하거나 단정하지 말고 중립적으로 써라. 출력은 지정한 JSON만.'
CACHE = OLD.get('_cache', {})
# 단계 시간 제한(5분) 안에 반드시 저장하도록 AI 호출은 합계 200초까지만(넘으면 기본 문구로 대체)
DEADLINE = time.time() + int(os.environ.get('FUN_AI_SEC', '200'))
def jparse(c):
    c = re.sub(r'^```(?:json)?|```$', '', c.strip()).strip(); a, b = c.find('{'), c.rfind('}')
    return json.loads(c[a:b + 1])
def llm(key, prompt, maxtok=1500):
    if key in CACHE: ai_usage.note('fun', key.split(':')[0], reused=True); return CACHE[key]
    if time.time() > DEADLINE: return None
    out = None
    try:
        if APPLE and os.path.exists(NBAI):
            r = subprocess.run([NBAI, SYS, str(maxtok)], input=prompt, capture_output=True, text=True, timeout=240)
            if not r.returncode: out = jparse(r.stdout); ai_usage.note('fun', key.split(':')[0], 'apple', 'apple')
        elif TOKEN:
            for m in llm_quota.order(MODELS, key.split(':')[0]):
              if llm_quota.prepaid_out(): break  # 402 선불 소진: 오늘 남은 호출은 건너뛴다
                if time.time() > DEADLINE: break
                body = json.dumps({'model': m, 'temperature': 0.3, 'max_tokens': maxtok, 'response_format': {'type': 'json_object'},
                                   'messages': [{'role': 'system', 'content': SYS}, {'role': 'user', 'content': prompt}]}).encode()
                for a in range(2):
                    try:
                        r = urllib.request.urlopen(urllib.request.Request(ENDPOINT, body, {'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'}), timeout=max(5, min(40, DEADLINE - time.time())))
                        out = jparse(json.loads(r.read())['choices'][0]['message']['content']); llm_quota.ok(m); ai_usage.note('fun', key.split(':')[0], m); break
                    except urllib.error.HTTPError as e:
                          if e.code == 402 and llm_quota.limited(m, e.code, e.read()[:4000].decode('utf-8', 'replace')): break  # 선불 소진 → 다음 모델도 같은 계정이라 402. 순회 상단의 prepaid_out 검사가 전체를 멈춘다.
                        if e.code == 429 and llm_quota.limited(m, e.code, e.read()[:4000].decode('utf-8', 'replace')): break
                        if e.code in (429, 500, 502, 503, 504) and a == 0: time.sleep(8); continue
                        break
                    except Exception: break
                if out: break
    except Exception as e: print('fun llm:', str(e)[:120])
    if out: CACHE[key] = out
    elif APPLE or TOKEN: ai_usage.note('fun', key.split(':')[0], (MODELS or [''])[0], 'apple' if APPLE else None, ok=False)
    return out
def bat(w):
    c = w[-1]
    return '가' <= c <= '힣' and (ord(c) - 0xAC00) % 28 != 0
eun = lambda w: w + ('은' if bat(w) else '는')
ira = lambda w: w + ('이라는' if bat(w) else '라는')
hk = lambda *a: hashlib.md5('|'.join(map(str, a)).encode()).hexdigest()[:12]

# ---------- 기사 제목 풀 ----------
ARTS = []
for i in D['issues']:
    for s in (i.get('sources') or []) + (i.get('timeline') or []): ARTS.append(dict(title=s.get('title', ''), url=s.get('url', ''), press=s.get('press', ''), issue=i['id']))
    for f in i.get('flow') or []:
        for x in f.get('items', []): ARTS.append(dict(title=x.get('title', ''), url=x.get('url', ''), press=x.get('press', ''), issue=i['id']))
for sec in (D.get('sections') or {}).values():
    for x in sec: ARTS.append(dict(title=x.get('title', ''), url=x.get('url', ''), press=x.get('press', ''), issue=''))
def examples(w, n=2):
    seen, out = set(), []
    for a in ARTS:
        t = re.sub(r'\s+', ' ', a['title']).strip()
        if w in t and t not in seen: seen.add(t); out.append(a)
        if len(out) >= n: break
    return out
iss_of = {i['id']: i for i in D['issues']}

# ---------- 1) 오늘의 단어 퀴즈 ----------
# 매일 정확히 10개. 최근 14일 답·같은 기사·같은 분야 쏠림을 피하고, 사전 정의가
# 있는 말만 답으로 삼는다. 하루 첫 생성 결과는 다음 회차에서도 그대로 유지한다.
WORDS = same_day_words()
# 같은 날짜의 재실행은 단어뿐 아니라 순환 복습 표기도 첫 생성본을 유지한다.
rotation_reused = list((((OLD.get('quiz') or {}).get('quality') or {}).get('rotation') or {}).get('reused_after_catalog_exhaustion') or [])
if not WORDS:
    blocked = recent_words()
    pool = []
    for w, (mean, field, rel) in GL.items():
        ex = examples(w, 3)
        if len(w) < 2 or not mean or w in blocked:
            continue
        pool.append(dict(word=w, mean=mean, field=field, related=rel, examples=ex, src='사전', hits=sum(w in a['title'] for a in ARTS)))
    have = {w['word'] for w in pool}
    # 위키 단어는 AI가 '어려운 말'로 고른 것만(뜻이 기사 맥락과 다를 수 있는 일상어는 제외)
    for w in D.get('words') or []:
        word = str(w.get('word', '')).strip()
        if word in have or word in blocked or not w.get('ai') or not w.get('easy'):
            continue
        ex = examples(word, 3)
        if ex:
            pool.append(dict(word=word, mean=w['easy'].rstrip('.'), field='오늘의 말', related=[], examples=ex, src='위키백과', hits=w.get('count', 1), url=(w.get('wiki') or {}).get('url', '')))
            have.add(word)
    def norm_t(t): return re.sub(r'[^\w가-힣]', '', (t or '')).lower()
    def toks_t(t): return set([x for x in re.sub(r'[^\w가-힣\s]', ' ', (t or '')).split() if len(x) >= 2])
    def is_dup_story(t1, t2):
        if not t1 or not t2: return False
        n1, n2 = norm_t(t1), norm_t(t2)
        if n1 == n2 or (len(n1) >= 8 and len(n2) >= 8 and n1[:8] == n2[:8]): return True
        return len(toks_t(t1) & toks_t(t2)) >= 2
    used_words, used_issues, field_n = set(), set(), {}
    used_titles = []
    def pick(strict=True):
        if len(WORDS) >= WORD_TARGET:
            return
        for w in pool:
            if len(WORDS) >= WORD_TARGET:
                return
            if w['word'] in used_words:
                continue
            exs = w.get('examples') or []
            chosen_ex = None
            if exs:
                for ex in exs:
                    t = ex.get('title', '')
                    if t and not any(is_dup_story(u, t) for u in used_titles):
                        chosen_ex = ex
                        break
                if not chosen_ex:
                    if strict:
                        continue
                    chosen_ex = exs[0]
            issue = (chosen_ex or {}).get('issue', '')
            if strict and issue and issue in used_issues:
                continue
            if strict and field_n.get(w.get('field'), 0) >= 2:
                continue
            if chosen_ex:
                w['examples'] = [chosen_ex] + [e for e in exs if e != chosen_ex]
                if chosen_ex.get('title'):
                    used_titles.append(chosen_ex.get('title'))
            WORDS.append(w); used_words.add(w['word']); field_n[w.get('field')] = field_n.get(w.get('field'), 0) + 1
            if issue: used_issues.add(issue)
            if len(WORDS) == WORD_TARGET:
                return
    pick(True); pick(False)
    # 오늘 제목에서 열 개가 안 나오면 검수된 시사 사전으로만 채운다. 빈칸형은
    # 예문이 있을 때만 만들므로 출처 없는 단어가 정답 문맥을 꾸며 내지는 않는다.
    for word in list(GL):
        if len(WORDS) == WORD_TARGET:
            break
        if word in used_words or word in blocked:
            continue
        mean, field, rel = GL[word]
        WORDS.append(dict(word=word, mean=mean, field=field, related=rel, examples=[], src='검수 사전', hits=0))
        used_words.add(word)
    # 검수 사전은 현재 67개라 14일(140개) 완전 비중복을 물리적으로 보장할 수 없다.
    # 이 경우에도 배포를 멈추거나 정답을 날조하지 않는다. 오늘 이미 고른 단어는
    # 제외하고, 검수된 정의만 가장 오래된 순환 학습 후보로 되돌린다. 이 사실은
    # quality 메타데이터에 명시해 운영 화면에서 보충 필요성을 추적할 수 있게 한다.
    if len(WORDS) < WORD_TARGET:
        last_seen = word_last_seen()
        for word in sorted(GL, key=lambda x: (last_seen.get(x, ''), x)):
            if len(WORDS) == WORD_TARGET:
                break
            if word in used_words:
                continue
            mean, field, rel = GL[word]
            WORDS.append(dict(word=word, mean=mean, field=field, related=rel,
                              examples=[], src='검수 사전 · 순환 복습', hits=0,
                              rotation=True))
            used_words.add(word)
            rotation_reused.append(word)
    # 여기까지는 모두 glossary.py의 검수된 정의다. 그래도 부족하면 사전 자체가
    # 손상된 것이므로 오류를 내되, 정적 배포 단계에서는 이전 안전판을 유지한다.
    if len(WORDS) != WORD_TARGET:
        raise RuntimeError('fun: reviewed glossary is incomplete (%d/%d)' % (len(WORDS), WORD_TARGET))
# AI 해설(선택): 왜 오늘 나왔는지 한 문장. 뜻 자체는 검수 사전을 따름
ai = llm('wx:' + hk(DATE, *[w['word'] for w in WORDS]),
         '아래 단어마다 오늘 기사 제목을 근거로 "오늘 뉴스에서는 ~" 형식의 한 문장(40자 안팎) 맥락 설명과, 헷갈리기 쉬운 점 한 문장을 써라. 뜻은 주어진 뜻을 바꾸지 마라.\n' +
         '\n'.join('- %s (뜻: %s) 기사: %s' % (w['word'], w['mean'], ' / '.join(e['title'] for e in w['examples'][:2])) for w in WORDS) +
         '\nJSON: {"words":[{"word":"단어","context":"...","tip":"..."}]}', 1200)
am = {x.get('word'): x for x in (ai or {}).get('words', []) if isinstance(x, dict)}
for w in WORDS:
    # 기사 예문이 없는 보충 단어에는 그날의 맥락을 AI가 추측해 붙이지 않는다.
    a = (am.get(w['word']) or {}) if w['examples'] else {}
    ok = lambda s: isinstance(s, str) and 5 < len(s) < 120 and not (set(re.findall(r'\d+', s)) - set(re.findall(r'\d+', ' '.join(e['title'] for e in w['examples']) + w['mean'])))
    w['context'] = a.get('context') if ok(a.get('context')) else (('오늘 “%s” 같은 기사에 나왔어요.' % w['examples'][0]['title'][:40]) if w['examples'] else '뉴스에 자주 나오는 말이에요.')
    w['tip'] = a.get('tip') if ok(a.get('tip')) else ''
    w['ai'] = bool(a)
Q = []
def other(w, k=3):
    """오답 뜻은 검수 사전에서만(같은 분야 먼저). 위키 설명처럼 엉뚱한 문장이 오답으로 섞여 너무 쉬워지던 문제(2026-10-31)"""
    same = [dict(word=k_, mean=v[0]) for k_, v in GL.items() if k_ != w['word'] and v[1] == w.get('field')]
    rest = [dict(word=k_, mean=v[0]) for k_, v in GL.items() if k_ != w['word'] and v[1] != w.get('field')]
    rnd.shuffle(same); rnd.shuffle(rest); return (same + rest)[:k]
for n, w in enumerate(WORDS):
    kind = ['ox', 'mc', 'ox', 'blank'][n % 4]
    if kind == 'blank' and not w['examples']: kind = 'mc'
    if kind == 'ox':
        truth = rnd.random() < .5
        m = w['mean'] if truth else other(w, 1)[0]['mean']
        # 뜻 안에 인용부호가 들어갈 수 있으므로, 표시용 문장을 다시 split해 정답을
        # 검증하지 않는다. 검증용 값은 출력 직전에 제거한다.
        Q.append(dict(kind='ox', word=w['word'], q='‘%s’%s “%s”%s 뜻이다.' % (w['word'], eun(w['word'])[len(w['word']):], m, ira(m)[len(m):]), answer=truth, _meaning=m))
    elif kind == 'mc':
        ch = [w['mean']] + [o['mean'] for o in other(w, 3)]; rnd.shuffle(ch)
        Q.append(dict(kind='mc', word=w['word'], q='‘%s’의 뜻으로 알맞은 것은?' % w['word'], choices=ch, answer=ch.index(w['mean'])))
    else:
        t = w['examples'][0]['title']; ch = [w['word']] + [o['word'] for o in other(w, 3)]; rnd.shuffle(ch)
        Q.append(dict(kind='blank', word=w['word'], q='오늘 기사 제목의 빈칸에 들어갈 말은?', quote=t.replace(w['word'], '〔　　〕', 1), choices=ch, answer=ch.index(w['word'])))
# 검증: 정답·선택지·빈칸 원문을 다시 대조한다. 이 검사에 통과한 10문제만 배포한다.
mean_of = {w['word']: w['mean'] for w in WORDS}
level_for = {'ox': '기초', 'mc': '보통', 'blank': '심화'}
for q in Q:
    if q['kind'] == 'ox': assert (q.pop('_meaning') == mean_of[q['word']]) == q['answer']
    elif q['kind'] == 'mc': assert q['choices'][q['answer']] == mean_of[q['word']] and len(set(q['choices'])) == len(q['choices'])
    else: assert q['choices'][q['answer']] == q['word']
    # 문제 형식 자체를 기준으로 난도를 고정한다: 뜻 참/거짓 → 선택지 판별 →
    # 실제 기사 문맥 빈칸. 단어 길이처럼 내용과 무관한 값으로 난도를 매기지 않는다.
    q['level'] = level_for[q['kind']]
    q['reviewed'] = True
assert len(Q) == WORD_TARGET and len({q['word'] for q in Q}) == WORD_TARGET
quiz = dict(date=DATE, words=WORDS, questions=Q,
            quality=dict(target=WORD_TARGET, delivered=len(Q), reviewed=len(Q),
                         levels={k: sum(q['level'] == k for q in Q) for k in ('기초', '보통', '심화')},
                         rules=['검수 사전 정의 대조', '선택지 중복 검사', '빈칸 원문 포함 검사', '최근 14일 답 제외'],
                         rotation=dict(recent_exclusion_days=14,
                                       reused_after_catalog_exhaustion=rotation_reused,
                                       review_needed=bool(rotation_reused))))

# ---------- 2) 설명 만화(4컷) ----------
def sents(t):
    return [s.strip() for s in re.split(r'(?<=[다요]\.)\s+', re.sub(r'\s+', ' ', t or '')) if len(s.strip()) > 8]
def short(s, n=78):
    s = re.sub(r'\([^)]*\)', '', s).strip()
    if len(s) <= n: return s
    c = s[:n]; k = max(c.rfind(' '), n - 12); return c[:k].rstrip(',·') + '…'
def topic(i):
    t = re.sub(r'^\[[^\]]*\]\s*', '', i['title']); t = re.sub(r'[“”"\'‘’]', '', t)
    return short(t, 16)
def word_in(i):
    t = i['title'] + ' ' + ' '.join(i.get('summary') or [])
    return next((w for w in WORDS if w['word'] in t), None)
FILLER = re.compile(r'원문.{0,12}(확인|보|읽)|기사.{0,12}(확인|보|읽)|이해가.{0,8}(쏙|돼)|지켜보|같이 확인')
CAUSE = re.compile(r'때문|원인|배경|비용|영향|여파|반영|투자|화재|갈등|파업|수요|공급|정책|규제|금리|환율|감소|증가|하락|상승|매도|매물|선거|변경|지분|최대주주|이사회|의결권|법안|판결')
def choose_fact(facts, pattern, fallback=''):
    return next((x for x in facts if pattern.search(x)), fallback)
def causal_fact(facts):
    """첫 카드의 사건 설명을 원인 카드에서 되풀이하지 않도록 후속 근거를 우선한다."""
    return choose_fact(facts[1:], CAUSE, '')
def same_fact(a, b):
    return re.sub(r'\s+', '', a or '') == re.sub(r'\s+', '', b or '')
def evidence_fact(facts, cause):
    """원인 문장을 그대로 한 번 더 쓰지 않고, 다른 수치·사실을 고른다."""
    return choose_fact([fact for fact in facts[1:] if not same_fact(fact, cause)], re.compile(r'\d'), cause)
def next_signal(i, cause, evidence, flow):
    """사실을 반복하거나 원문 읽기를 권하지 않고, 다음 보도에서 볼 검증 지점을 만든다."""
    title = topic(i)
    if flow and not FILLER.search(flow[-1]):
        return short(flow[-1], 60)
    text = ' '.join([cause, evidence, i.get('title', '')])
    if re.search(r'적자|손실|매출|실적|비용|주가|금리', text):
        return '다음 실적에서 일회성 비용과 본업 수익 흐름이 어떻게 달라지는지 봐야 해.'
    if re.search(r'공장|생산|노사|파업|재가동', text):
        return '합의 뒤 실제 가동 일정과 현장 인력 변화가 이어지는지 확인하면 돼.'
    if re.search(r'해킹|보안|유출|사이버', text):
        return '피해 범위와 추가 보안 조치가 공개되는지를 다음으로 살펴봐야 해.'
    if re.search(r'지분|최대주주|공개매수|이사회|경영권|주주', text):
        return '다음 공시에서 지분 변동과 이사회 진입·의결권 행사 계획을 확인해야 해.'
    if re.search(r'법안|재판|수사|특검|기소|판결', text):
        return '다음 절차의 일정과 공식 결정문에 담길 쟁점 변화를 확인해야 해.'
    return short('%s의 원인이었던 조건이 다음 발표에서도 이어지는지 보면 돼.' % title, 60)
def comic_facts(i):
    """리드가 있어도 원문 설명문을 함께 보존해 사건·원인·수치가 한 문장에 뭉개지지 않게 한다."""
    source_facts = []
    for source in (i.get('sources') or []) + (i.get('timeline') or []):
        source_facts.extend(sents(source.get('desc', '') or source.get('title', '')))
    primary = sents((i.get('ai') or {}).get('deep')) or sents(i.get('lead')) or sents(' '.join(i.get('summary') or []))
    out, seen = [], set()
    # 첫 장은 리드의 사건을 쓰고, 그 다음 장들은 원문 출처의 수치·조건을 먼저
    # 읽는다. 리드의 두 번째 문장이 원인 카드까지 독점하는 일을 피한다.
    for fact in primary[:1] + source_facts + primary[1:] + list(i.get('summary') or []) + [i.get('title', '')]:
        key = re.sub(r'\s+', '', fact or '')
        if key and key not in seen:
            out.append(fact); seen.add(key)
    return out
def visual_plan(i):
    """기사 주제에 맞는 장면·그리드 계획. 고정된 '도시→얼굴→칠판→노을' 순서를 금지한다."""
    text = (i.get('title', '') + ' ' + ' '.join(i.get('summary') or [])).lower()
    if re.search(r'공장|생산|재가동|노사|파업|라인|제조', text):
        scene, captions = 'industry', ['현장에 무슨 일이', '멈춘 이유와 조건', '합의의 핵심', '가동 뒤 확인할 점']
    elif re.search(r'해킹|보안|악성|사이버|정보.?유출|랜섬', text):
        scene, captions = 'security', ['무슨 일이 포착됐나', '공격은 어떻게', '피해 범위 확인', '지금 살필 신호']
    elif re.search(r'물류|배송|매장|유통|쿠팡|영업|적자|매출|투자|주가|금리', text):
        scene, captions = 'business', ['현장에서 시작된 변화', '돈의 흐름은', '핵심 수치와 쟁점', '다음 공시·보도 확인']
    elif re.search(r'우주|과학|연구|기술|반도체|ai|인공지능', text):
        scene, captions = 'science', ['새로 나온 소식', '어떤 원리인가', '핵심 데이터', '다음 연구 단계']
    elif i.get('category') == '정치':
        scene, captions = 'civic', ['무슨 결정·발언인가', '쟁점은 어디에', '공개된 근거', '후속 절차 확인']
    elif i.get('category') == '세계':
        scene, captions = 'world', ['현지에서 벌어진 일', '배경과 경로', '지금까지 확인된 점', '다음 발표 확인']
    else:
        scene, captions = 'reportage', ['무슨 일이 있었나', '배경을 짚어 보면', '핵심 사실', '앞으로 확인할 점']
    layouts = {'industry':['blueprint','reportage','assembly'], 'security':['signal','reportage','evidence'],
               'business':['ledger','reportage','collage'], 'science':['blueprint','signal','collage'],
               'civic':['evidence','reportage','ledger'], 'world':['reportage','collage','signal'], 'reportage':['reportage','collage','evidence']}
    choices = layouts[scene]
    return dict(scene=scene, layout=choices[int(hk(i.get('id', ''), i.get('title', '')), 16) % len(choices)], captions=captions)
PRI = {'경제': 0, '세계': 1, '사회': 2, 'IT': 3, '정치': 5}
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sensitive import ok_issue   # 부고·범죄·재난 기사는 만화·카드뉴스로 만들지 않음
cands = [i for i in D['issues'] if ok_issue(i) and i.get('category') not in ('연예', '스포츠') and comic_facts(i) and causal_fact(comic_facts(i))]
# 개인 발언 공방(따옴표 제목)보다 사건·제도 이슈를 우선 — 실존 인물 풍자 위험을 줄임
cands.sort(key=lambda i: (0 if CAUSE.search(' '.join(comic_facts(i))) else 1, PRI.get(i.get('category'), 4), 3 if re.search(r'[“"]', i['title'][:30]) else 0, i['rank']))
COMICS = []
for i in cands[:DAILY_COMIC_LIMIT]:
    facts = comic_facts(i)
    flow = [f.get('meaning', '') for f in (i.get('ai') or {}).get('flow') or [] if f.get('meaning')]
    w = word_in(i); tp = topic(i); visual = visual_plan(i)
    numsrc = ' '.join(facts + flow + [i['title']] + (i.get('summary') or []))
    cause = causal_fact(facts)
    evidence = evidence_fact(facts, cause)
    signal = next_signal(i, cause, evidence, flow)
    script = llm('cx:' + hk(i['id'], i['title']),
        '아래 사실만 써서 초보자에게 이 뉴스를 설명하는 4컷 만화 대본을 만들어라. 등장인물은 마스코트 둘뿐: "보리"(궁금한 게 많은 학생), "누리"(차분한 해설가). 실존 인물은 등장시키지 말고 이름만 언급 가능. 네 컷은 서로 다른 장소·카메라·소품이어야 하며, 추상적인 "도시/칠판/노을" 반복을 금지한다. 각 칸은 대사 1~2개(각 45자 이내), 사실을 가리키는 칸 위 설명 캡션(20자 이내), 시각 장면 설명(scene: 32자 이내)을 써라. 반드시 1칸 무슨 일, 2칸 왜 이런 일이 생겼는지(제시된 원인), 3칸 그 원인을 뒷받침하는 수치·근거, 4칸 다음에 검증할 구체 지표·조건을 다룬다. "원문을 확인", "기사를 읽어", "지켜보자", "이해가 쏙" 같은 빈말은 절대 쓰지 마라. mood는 curious, explain, surprised, think, smile 중 하나.\n'
        '제목: %s\n권장 장면 주제: %s\n권장 캡션: %s\n사실: %s\n흐름: %s\nJSON: {"title":"만화 제목(18자 이내)","panels":[{"caption":"","scene":"","mood":"curious","lines":[{"who":"보리","text":""}]}]}' % (i['title'], visual['scene'], ' / '.join(visual['captions']), ' '.join(facts[:6]), ' '.join(flow[:2])), 1500)
    def valid(s):
        try:
            ps = s['panels']; assert len(ps) == 4 and 2 <= len(s.get('title', '')) <= 24
            for p in ps:
                assert 1 <= len(p['lines']) <= 2 and len(p.get('caption', '')) <= 24
                for l in p['lines']:
                    assert l['who'] in ('보리', '누리') and 2 <= len(l['text']) <= 60
                    assert not (set(re.findall(r'\d+', l['text'])) - set(re.findall(r'\d+', numsrc)))
                    assert not FILLER.search(l['text'])
            # 원인과 다음 검증 지점이 없는 대본은, 문장이 자연스러워도 통과시키지 않는다.
            assert any(re.search(r'왜|원인|배경|비용|영향|때문', l['text']) for l in ps[1]['lines'])
            assert any(re.search(r'다음|실적|발표|일정|범위|지표|확인', l['text']) for l in ps[3]['lines'])
            return True
        except Exception: return False
    if script and valid(script):
        panels, title, gen = script['panels'], script['title'], 'ai'
        for p in panels: p['caption'] = re.sub(r'^\s*\d\s*칸\s*[:：.]?\s*', '', p.get('caption', ''))
    else:
        f = facts + [''] * 4
        panels = [dict(caption=visual['captions'][0], scene=visual['scene'] + ' 현장', mood='curious', lines=[dict(who='보리', text='오늘 ‘%s’ 뉴스는 무슨 일이야?' % tp), dict(who='누리', text=short(f[0], 60))]),
                  dict(caption=visual['captions'][1], scene=visual['scene'] + ' 배경', mood='explain', lines=[dict(who='보리', text='왜 이런 일이 생긴 거야?'), dict(who='누리', text=short(cause, 60))]),
                  dict(caption=visual['captions'][2], scene=visual['scene'] + ' 근거', mood='surprised', lines=[dict(who='보리', text='그 배경을 보여 주는 근거가 있어?'), dict(who='누리', text=short(evidence, 60))]),
                  dict(caption=visual['captions'][3], scene=visual['scene'] + ' 관찰', mood='think', lines=[dict(who='보리', text='다음에는 무엇을 보면 돼?'), dict(who='누리', text=signal)])]
        title, gen = short(tp + ', 4컷으로 보기', 22), 'rule'
    src = [dict(title=s['title'], url=s['url'], press=s['press']) for s in (i.get('sources') or [])[:4]]
    comic_id = 'c' + i['id'][1:9]
    COMICS.append(dict(id=comic_id, issue=i['id'], category=i.get('category'), headline=i['title'], title=title, panels=panels, gen=gen, word=w['word'] if w else '', sources=src, date=DATE, image=i.get('image', ''), visual=visual, art=editorial_art('comics', comic_id, i['title']), quality=dict(cause=bool(CAUSE.search(cause)), evidence=bool(evidence), next_signal=bool(signal), no_filler=not any(FILLER.search(l.get('text', '')) for p in panels for l in p.get('lines', [])))))
# 지난 만화 보관(최근 14개)
past = []
for c in OLD.get('comics', []):
    if c['id'] in {x['id'] for x in COMICS}:
        continue
    c = dict(c)
    c['art'] = c.get('art') or editorial_art('comics', c.get('id', ''), c.get('headline') or c.get('title', ''))
    # 같은 날 수집 차수마다 ID가 바뀌어도, 사람이 선별한 작화가 붙은 만화의 링크와
    # 대본은 유지한다. 자동 텍스트만인 당일 항목은 최신 기사로 교체한다.
    if c.get('date') == DATE and not c.get('art'):
        continue
    past.append(c)
COMICS = COMICS + past[:12]

# ---------- 3) 카드뉴스 ----------
DECKS = []
s = (ES.get('series') or {}).get('base')
if s and len(s.get('data', [])) > 6:
    d = s['data']; cur = d[-1][1]
    ch = [(d[k][0], d[k - 1][1], d[k][1]) for k in range(1, len(d)) if d[k][1] != d[k - 1][1]]
    last = ch[-1] if ch else None
    hook = '지금 기준금리는 연 %.2f%%' % cur
    since = ('%s에 %.2f%% → %.2f%%로 %s 뒤 그대로예요' % (last[0].replace('-', '년 ') + '월', last[1], last[2], '올린' if last[2] > last[1] else '내린')) if last else '최근 변동이 없어요'
    up = sum(1 for c in ch if c[2] > c[1]); dn = len(ch) - up
    DECKS.append(dict(id='base-rate', kind='recurring', title='기준금리, 한눈에 보기', tag='정기 발표 · 한국은행', date=DATE, cards=[
        dict(t='hook', big=hook, text=since, icon='🏦'),
        dict(t='bg', title='기준금리가 뭐예요?', text=GL['기준금리'][0] + '. 오르면 대출 이자가 늘고, 내리면 돈 빌리기가 쉬워져요.'),
        dict(t='timeline', title='언제 바뀌었나', items=[dict(d=c[0], text='%.2f%% → %.2f%%' % (c[1], c[2]), dir='up' if c[2] > c[1] else 'down') for c in ch[-6:]]),
        dict(t='chart', title='%s 이후 추이' % d[0][0][:4], unit='%', series=[[k, v] for k, v in d], note='최근 %d년 동안 %d번 올리고 %d번 내렸어요.' % (round(len(d) / 12), up, dn)),
        dict(t='numbers', title='숫자로 보면', nums=[dict(v='%.2f%%' % cur, l='현재'), dict(v='%.2f%%' % max(v for _, v in d), l='기간 최고'), dict(v='%.2f%%' % min(v for _, v in d), l='기간 최저')]),
        dict(t='next', title='다음에 볼 점', text='한국은행 금융통화위원회는 1년에 8번 기준금리를 정해요. 물가와 환율, 가계대출 흐름이 결정의 주요 근거가 돼요.'),
        dict(t='src', sources=[dict(title='한국은행 경제통계시스템(ECOS) 기준금리', url='https://ecos.bok.or.kr/', press='한국은행')])]))
def span(i):
    ds = sorted({f['date'] for f in i.get('flow') or []}); return ds, (datetime.date.fromisoformat(ds[-1]) - datetime.date.fromisoformat(ds[0])).days if len(ds) > 1 else 0
flowing = [i for i in D['issues'] if ok_issue(i) and i.get('category') not in ('연예', '스포츠') and not re.search(r'[“"]', i['title'][:30]) and len(span(i)[0]) >= 3 and span(i)[1] >= 3]
flowing.sort(key=lambda i: (-len(span(i)[0]), i['rank']))
# 정기 카드도 그날 만든 카드뉴스 한 편으로 센다. 같은 날에 텍스트만 바꾼 덱을
# 과도하게 늘리지 않고, 남은 슬롯에서만 흐름 카드를 만든다.
for i in flowing[:max(0, DAILY_DECK_LIMIT-len(DECKS))]:
    ds, sp = span(i); ai_ = i.get('ai') or {}
    mean = {f['date']: f.get('meaning', '') for f in ai_.get('flow') or []}
    fl = sorted(i['flow'], key=lambda f: f['date'])
    tl = [dict(d=f['date'], text=short((f['items'][0]['title'] if f['items'] else ''), 46), note=short(mean.get(f['date'], ''), 70)) for f in fl][-6:]
    cnt = {}
    for t in i.get('timeline') or []: k = (t.get('t') or '')[:10]; cnt[k] = cnt.get(k, 0) + 1
    for f in fl: cnt[f['date']] = max(cnt.get(f['date'], 0), len(f['items']))
    bg_ = sents(ai_.get('deep')) or sents(i.get('lead')) or i.get('summary') or [i['title']]
    w = word_in(i)
    deck_id = 'd' + i['id'][1:9]
    art = editorial_art('decks', deck_id, i['title'])
    cards = [dict(t='hook', big=short(i['title'], 46), text='%d일에 걸쳐 이어진 이야기 · 언론사 %d곳' % (sp + 1, i.get('presses', 0)), img=art or i.get('image', ''), art=art),
             dict(t='bg', title='무슨 일이에요?', text=' '.join(short(s_, 90) for s_ in bg_[:2]), img=i.get('image', ''))]
    if w: cards.append(dict(t='word', title='알아두면 좋은 말', word=w['word'], text=w['mean']))
    cards += [dict(t='timeline', title='흐름 따라가기', items=tl),
              dict(t='bars', title='날짜별 보도량', unit='건', series=sorted(cnt.items())[-10:], note='보도가 몰린 날에 큰 변화가 있었어요.'),
              dict(t='next', title='앞으로 볼 점', text=short(mean.get(ds[-1], '') or '다음 보도에서 원인이 된 조건과 핵심 수치가 어떻게 달라지는지 확인해요.', 140)),
              dict(t='src', sources=[dict(title=s_['title'], url=s_['url'], press=s_['press']) for s_ in (i.get('sources') or [])[:5]])]
    DECKS.append(dict(id=deck_id, kind='flow', issue=i['id'], title=short(re.sub(r'^\[[^\]]*\]\s*', '', i['title']), 26), tag='이어지는 사건 · ' + i.get('category', ''), date=DATE, cards=cards[:8], art=art, image=i.get('image', '')))

# 여러 날의 타임라인이 아직 쌓이지 않았다고 해도, 원인과 근거가 확인된 오늘의
# 이슈는 카드뉴스로 설명할 가치가 있다. 만화와 같은 사실 묶음에서 만들되 카드는
# "사건 → 원인 → 근거 → 다음 신호"를 각각 한 장에 담아 텍스트만 바꾼 장식물이
# 되지 않게 한다. 이미 장기 흐름 덱이 있는 이슈는 중복해서 만들지 않는다.
decked_issues = {d.get('issue') for d in DECKS}
for i in cands:
    if i.get('id') in decked_issues or len(DECKS) >= DAILY_DECK_LIMIT:
        continue
    facts = comic_facts(i)
    if not facts:
        continue
    flow = [f.get('meaning', '') for f in (i.get('ai') or {}).get('flow') or [] if f.get('meaning') and not FILLER.search(f.get('meaning', ''))]
    cause = causal_fact(facts)
    evidence = evidence_fact(facts, cause)
    signal = next_signal(i, cause, evidence, flow)
    src = [dict(title=s_['title'], url=s_['url'], press=s_['press']) for s_ in (i.get('sources') or [])[:5]]
    if not src:
        continue
    deck_id = 'd' + i['id'][1:9]
    art = editorial_art('decks', deck_id, i['title'])
    w = word_in(i)
    cards = [
        dict(t='hook', big=short(i['title'], 46), text=short(facts[0], 100), img=art or i.get('image', ''), art=art),
        dict(t='bg', title='무슨 일이 있었나', text=short(facts[0], 150), img=i.get('image', '')),
        dict(t='fact', title='왜 이렇게 됐나', text=short(cause, 150), label='원인' if not same_fact(cause, evidence) else '원인·근거'),
    ]
    if not same_fact(cause, evidence):
        cards.append(dict(t='fact', title='핵심 근거', text=short(evidence, 150), label='근거'))
    if w:
        cards.append(dict(t='word', title='알아두면 좋은 말', word=w['word'], text=w['mean']))
    cards += [
        dict(t='next', title='다음에 볼 점', text=short(signal, 150)),
        dict(t='src', sources=src),
    ]
    DECKS.append(dict(
        id=deck_id, kind='explainer', issue=i['id'], title=short(re.sub(r'^\[[^\]]*\]\s*', '', i['title']), 30),
        tag='오늘의 쟁점 · ' + i.get('category', ''), date=DATE, cards=cards[:8], art=art, image=i.get('image', ''),
        quality=dict(cause=bool(CAUSE.search(cause)), evidence=bool(evidence), next_signal=bool(signal),
                     no_filler=not any(FILLER.search(str(card.get('text', ''))) for card in cards), sources=len(src))
    ))
    decked_issues.add(i.get('id'))
oldd = []
for d in OLD.get('decks', []):
    if d['id'] in {y['id'] for y in DECKS}:
        continue
    d = dict(d)
    d['art'] = d.get('art') or editorial_art('decks', d.get('id', ''), d.get('title', ''))
    # 기사 군집 ID는 재수집 때 달라질 수 있다. 사람이 선별한 작화가 연결된 당일
    # 덱은 자동 텍스트 덱처럼 지우지 않고 남겨 공유 링크와 품질을 함께 지킨다.
    if d.get('date') == DATE and not d.get('art'):
        continue
    oldd.append(d)
DECKS += oldd[:10]
# ---------- 해외(영어 원문) 학습판: 해외 탭에서 쓰는 단어·카드뉴스·만화 ----------
# 영어는 '원문 그대로'(번역문이 아님), 한국어는 해외 수집기가 만든 번역(title_ko 등)이나 AI가 함께 쓴 풀이.
# 해외 탭 기본 = ko, '영어 원문 보기' = en. 국내 콘텐츠를 영어로 옮긴 것이 아님(2026-10-31 사용자 요청: 뉴욕타임스형 영어 학습)
GJ = J('global.json', {}) or {}; GI = (GJ.get('issues') or [])[:10]
HEAD = [dict(title=x['title'], title_ko=x.get('title_ko', ''), url=x['url'], press=x['press']) for i in GI for x in [i] + (i.get('sources') or [])[:6] if x.get('title')] + \
       [dict(title=x['title'], title_ko=x.get('title_ko', ''), url=x['url'], press=x['press']) for L in (GJ.get('sections') or {}).values() for x in L]
HEAD = list({h['title']: h for h in HEAD}.values())
def gwords():
    """영어 헤드라인에서 학습 가치가 있는 단어·표현 8개: 뜻(쉬운 영어 + 한국어), 품사, 원문 예문"""
    if not HEAD: return []
    r = llm('gw:' + hk(DATE, *[h['title'] for h in HEAD[:30]]),
            'You teach English to Korean adults through today\'s news. From the real headlines below, pick 8 useful words or short phrases '
            '(B1–C1 level, news vocabulary; no names, no basic words). For each: the exact word as it appears, part of speech, a simple English definition (max 14 words), '
            'a natural Korean meaning (짧게), and the headline number it comes from.\nHeadlines:\n' + '\n'.join('%d. %s' % (k, h['title']) for k, h in enumerate(HEAD[:30])) +
            '\nJSON: {"words":[{"word":"","pos":"noun","mean_en":"","mean_ko":"","h":0}]}', 1500) or {}
    out = []
    for x in r.get('words', []) if isinstance(r, dict) else []:
        try:
            w = str(x.get('word', '')).strip()
            try: h = HEAD[int(x.get('h'))]
            except Exception: h = None
            # 번호가 어긋나도 단어가 실제로 들어 있는 헤드라인을 찾아 예문으로(없으면 버림 · 지어낸 단어 방지)
            if not h or w.lower() not in h['title'].lower(): h = next((y for y in HEAD if w and w.lower() in y['title'].lower()), None)
            if not w or not h or not x.get('mean_en') or not re.search(r'[가-힣]', x.get('mean_ko', '')): continue
            out.append(dict(word=w, pos=str(x.get('pos', ''))[:12], mean_en=str(x['mean_en'])[:120], mean_ko=str(x['mean_ko'])[:60], example=h['title'], example_ko=h['title_ko'], url=h['url'], press=h['press']))
        except Exception: continue
    return out[:8]
WW = gwords()
def wquiz(lang):
    """해외 단어 퀴즈: 원문 예문 속 표현의 뜻 고르기(오답은 오늘의 다른 표현 뜻)"""
    m = 'mean_en' if lang == 'en' else 'mean_ko'
    words = [dict(word=w['word'], mean=w[m], field=w['pos'], related=[], examples=[dict(title=w['example'], url=w['url'], press=w['press'])], src='headline',
                  context=('Seen today in: “%s”' % w['example'][:80]) if lang == 'en' else ('오늘 “%s” 기사에 나왔어요.' % (w['example_ko'] or w['example'])[:60]),
                  tip=w['mean_en'] if lang == 'ko' else w['mean_ko'], ai=True) for w in WW]
    qs = []
    for k, w in enumerate(words):
        others = [x['mean'] for x in words if x['word'] != w['word']]; rnd.shuffle(others)
        if len(others) < 3: continue
        ch = [w['mean']] + others[:3]; rnd.shuffle(ch)
        qs.append(dict(kind='mc', word=w['word'], q=('What does “%s” mean in this headline?' % w['word']) if lang == 'en' else ('이 헤드라인의 “%s”는 무슨 뜻일까요?' % w['word']),
                       quote=w['examples'][0]['title'], choices=ch, answer=ch.index(w['mean'])))
    return dict(date=DATE, words=words, questions=qs)
def gdecks(lang):
    """해외 이슈 카드뉴스(규칙): 원문 제목·요약·보도 흐름·숫자·출처"""
    T_ = lambda o, k: (o.get(k + '_ko') or o.get(k, '')) if lang == 'ko' else o.get(k, '')
    L = lambda ko, en: ko if lang == 'ko' else en
    out = []
    for i in [x for x in GI if len(x.get('sources') or []) >= 3][:4]:
        S_ = sorted(i['sources'], key=lambda x: x.get('t', ''))
        cards = [dict(t='hook', big=short(T_(i, 'title'), 90), text=L('언론사 %d곳 · 기사 %d건이 다뤘어요' % (i.get('presses', 0), i.get('mentions', 0)), '%d publishers · %d stories' % (i.get('presses', 0), i.get('mentions', 0))), img=i.get('image', '')),
                 dict(t='bg', title=L('무슨 일이에요?', 'What happened'), text=short(T_(i, 'summary'), 260))]
        ww = next((w for w in WW if w['word'].lower() in (i['title'] + ' ' + ' '.join(x['title'] for x in i['sources'])).lower()), None)
        if ww: cards.append(dict(t='word', title=L('오늘의 영어 표현', 'Word to know'), word=ww['word'], text=ww['mean_ko'] if lang == 'ko' else ww['mean_en']))
        cards += [dict(t='timeline', title=L('보도 흐름', 'How the story unfolded'), items=[dict(d=(x.get('t') or '')[5:16].replace('T', ' '), text=short(T_(x, 'title'), 80), note=x.get('press', '')) for x in S_[-6:]]),
                  dict(t='numbers', title=L('숫자로 보면', 'By the numbers'), nums=[dict(v=str(i.get('presses', 0)), l=L('언론사', 'publishers')), dict(v=str(i.get('mentions', 0)), l=L('관련 기사', 'stories')), dict(v=str(len(i.get('keywords') or [])), l=L('핵심어', 'key terms'))]),
                  dict(t='src', sources=[dict(title=x['title'], url=x['url'], press=x['press']) for x in i['sources'][:5]])]
        out.append(dict(id='w' + i['id'][1:9], kind='flow', issue=i['id'], title=short(T_(i, 'title'), 64), tag=L('해외 이슈 · ', 'World · ') + i.get('category', ''), date=DATE, cards=cards))
    return out
def gcomics():
    """해외 이슈 4컷(영어 원문 + 한국어 풀이를 AI가 함께 씀). 숫자는 원문에 있는 것만"""
    out = {'en': [], 'ko': []}
    for i in [x for x in GI if ok_issue(x) and x.get('category') not in ('연예', '스포츠') and x.get('summary')][:2]:
        src = i['title'] + ' ' + i.get('summary', '') + ' ' + ' '.join(x['title'] for x in i.get('sources') or [])
        sc = llm('gcx:' + hk(i['id'], i['title']),
                 'Write a 4-panel explainer comic for English learners about this news, using only these facts. Two mascots: "Bori" (curious student) and "Nuri" (calm explainer). '
                 'No real people as characters. Each panel: a caption (max 6 words) and 1–2 short lines (max 16 words each) in simple, natural English, plus a Korean translation of each. '
                 'Panel 1 what happened, 2 why/how, 3 a key word or number, 4 what to watch. mood: curious, explain, surprised, think, smile.\n'
                 'Headline: %s\nFacts: %s\nJSON: {"title_en":"","title_ko":"","panels":[{"caption_en":"","caption_ko":"","mood":"curious","lines":[{"who":"Bori","en":"","ko":""}]}]}' % (i['title'], i.get('summary', '')[:600]), 1600)
        try:
            ps = sc['panels']; assert len(ps) == 4
            for p in ps:
                assert 1 <= len(p['lines']) <= 2
                for l in p['lines']:
                    assert l['who'] in ('Bori', 'Nuri') and 2 <= len(l['en']) <= 120 and re.search(r'[가-힣]', l['ko'])
                    assert not (set(re.findall(r'\d+', l['en'])) - set(re.findall(r'\d+', src)))
        except Exception: continue
        for lg in ('en', 'ko'):
            who = (lambda w: w) if lg == 'en' else (lambda w: {'Bori': '보리', 'Nuri': '누리'}[w])
            out[lg].append(dict(id='g' + i['id'][1:9], issue=i['id'], category=i.get('category'), headline=i['title'] if lg == 'en' else (i.get('title_ko') or i['title']),
                                title=sc.get('title_' + lg) or i['title'][:40], gen='ai', word='', date=DATE, image=i.get('image', ''),
                                sources=[dict(title=x['title'], url=x['url'], press=x['press']) for x in (i.get('sources') or [])[:4]],
                                panels=[dict(caption=p.get('caption_' + lg, ''), mood=p.get('mood', 'explain') if p.get('mood') in ('curious', 'explain', 'surprised', 'think', 'smile') else 'explain',
                                             lines=[dict(who=who(l['who']), text=l[lg]) for l in p['lines']]) for p in sc['panels']]))
    return out
GC_ = gcomics()
WORLD = {lg: dict(quiz=wquiz(lg), decks=gdecks(lg), comics=GC_[lg]) for lg in ('ko', 'en')}
WORLD['vocab'] = WW
out = dict(date=DATE, updated=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec='minutes'), quiz=quiz, comics=COMICS, decks=DECKS, world=WORLD,
           _cache={k: v for k, v in CACHE.items()} if len(CACHE) < 80 else {})
json.dump(out, open(P('fun.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
# 날짜별 보관: fun/YYYY-MM-DD.json(그날 만든 것만) + fun/index.json(날짜 목록). 배우기 화면 '지난 기록'에서 다시 봄
os.makedirs(P('fun'), exist_ok=True)
day = dict(date=DATE, updated=out['updated'], quiz=quiz, comics=[c for c in COMICS if c.get('date') == DATE], decks=[d for d in DECKS if d.get('date') == DATE], world=WORLD)
json.dump(day, open(P('fun/%s.json' % DATE), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
IX = J('fun/index.json', {}) or {}; IX.setdefault('days', {})
IX['days'][DATE] = dict(q=len(Q), c=len(day['comics']), d=len(day['decks']), w=[w['word'] for w in WORDS[:3]])
IX['days'] = dict(sorted(IX['days'].items())[-400:]); IX['updated'] = out['updated']
json.dump(IX, open(P('fun/index.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('fun: words %d, questions %d, comics %d (%s), decks %d' % (len(WORDS), len(Q), len(COMICS), ','.join(c['gen'] for c in COMICS), len(DECKS)))
