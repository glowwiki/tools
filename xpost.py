#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
X(트위터) 자동 포스팅 — glowwiki 운영용.

의존성 없음(표준 라이브러리만). OAuth 1.0a 서명을 직접 만든다.
공유 서버에 tweepy/requests_oauthlib 를 설치하지 않으려는 의도.

키는 코드에 넣지 않는다. $XPOST_ROOT/.x_credentials (chmod 600) 에서 읽는다.
  X_API_KEY=...
  X_API_SECRET=...
  X_ACCESS_TOKEN=...
  X_ACCESS_SECRET=...

사용:
  python3 xpost.py --check                 # 인증만 확인(글 안 올림)
  python3 xpost.py --dry "본문"            # 실제 전송 없이 출력만
  python3 xpost.py --post "본문"           # 실제 게시
  python3 xpost.py --auto                  # 최근 갱신 문서로 자동 작성 후 게시
  python3 xpost.py --auto --dry            # 자동 작성 결과만 확인

--auto 는 하루 상한(기본 2건)과 중복 게시를 자체적으로 막는다.
"""
import base64, hashlib, hmac, io, json, os, random, re, string, sys, time
import urllib.parse, urllib.request

ROOT = os.environ.get('XPOST_ROOT', '.').rstrip('/') + '/'
CRED = ROOT + '.x_credentials'
LOG  = ROOT + '.x_posted.json'      # 이미 올린 문서 기록 — 중복 방지
DAILY_LIMIT = 1

# ── 자격 증명 ──────────────────────────────────────────────────────────────
def creds():
    if not os.path.exists(CRED):
        sys.exit(f"자격 증명 파일이 없습니다: {CRED}\n"
                 "X_API_KEY / X_API_SECRET / X_ACCESS_TOKEN / X_ACCESS_SECRET 를 넣어주세요.")
    c = {}
    for line in io.open(CRED, encoding='utf-8'):
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            k, v = line.split('=', 1)
            c[k.strip()] = v.strip().strip('"').strip("'")
    need = ['X_API_KEY', 'X_API_SECRET', 'X_ACCESS_TOKEN', 'X_ACCESS_SECRET']
    missing = [k for k in need if not c.get(k)]
    if missing:
        sys.exit("자격 증명 누락: " + ', '.join(missing))
    return c

# ── OAuth 1.0a 서명 ────────────────────────────────────────────────────────
def q(s):
    return urllib.parse.quote(str(s), safe='~')

def sign(method, url, oauth, body_params, api_secret, token_secret):
    # 서명 기준 문자열: 파라미터를 정렬해 연결
    allp = {**oauth, **body_params}
    base = '&'.join(f'{q(k)}={q(allp[k])}' for k in sorted(allp))
    raw = f'{method}&{q(url)}&{q(base)}'
    key = f'{q(api_secret)}&{q(token_secret)}'.encode()
    return base64.b64encode(hmac.new(key, raw.encode(), hashlib.sha1).digest()).decode()

def auth_header(method, url, c, body_params=None):
    oauth = {
        'oauth_consumer_key': c['X_API_KEY'],
        'oauth_nonce': ''.join(random.choices(string.ascii_letters + string.digits, k=32)),
        'oauth_signature_method': 'HMAC-SHA1',
        'oauth_timestamp': str(int(time.time())),
        'oauth_token': c['X_ACCESS_TOKEN'],
        'oauth_version': '1.0',
    }
    oauth['oauth_signature'] = sign(method, url, oauth, body_params or {},
                                    c['X_API_SECRET'], c['X_ACCESS_SECRET'])
    return 'OAuth ' + ', '.join(f'{q(k)}="{q(v)}"' for k, v in sorted(oauth.items()))

def api(method, url, c, json_body=None):
    data = json.dumps(json_body).encode() if json_body is not None else None
    # 주의: JSON 바디는 OAuth 서명 대상이 아니다(폼 인코딩일 때만 포함)
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header('Authorization', auth_header(method, url, c))
    if data:
        req.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or '{}')

# ── 게시 기록 ──────────────────────────────────────────────────────────────
def load_log():
    if os.path.exists(LOG):
        try:
            return json.load(io.open(LOG, encoding='utf-8'))
        except Exception:
            pass
    return {'posts': []}

def save_log(l):
    json.dump(l, io.open(LOG, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

def today_kst():
    return time.strftime('%Y-%m-%d', time.localtime(time.time() + 9 * 3600))

# ── 문서에서 포스트 문안 만들기 ────────────────────────────────────────────
def _clean(t):
    """문서 문체를 소셜 문체로. 과장하지 않고 어미만 정리한다."""
    t = re.sub(r'\*\*', '', t)
    t = re.sub(r'\s+', ' ', t).strip()
    for a, b in [('것으로 보도됨', '입니다'), ('것으로 기재됨', '입니다'),
                 ('것으로 전해짐', '입니다'), ('것으로 확인됨', '입니다'),
                 ('것으로 집계됨', '입니다'), ('것으로 소개됨', '입니다'),
                 ('것으로 발표됨', '입니다'), ('것으로 파악됨', '입니다'),
                 ('로 보도됨', '입니다'), ('로 기재됨', '입니다'),
                 ('로 집계됨', '입니다'), ('로 전해짐', '입니다'),
                 ('로 제시됨', '입니다'), ('로 발표됨', '입니다'),
                 ('보도됨', '보도됐습니다'), ('기재됨', '기재돼 있습니다'),
                 ('확인됨', '확인됩니다'), ('제시됨', '제시됩니다'),
                 ('지목됨', '지목됩니다'), ('설명됨', '설명됩니다'),
                 ('소개됨', '소개됩니다'), ('예정됨', '예정돼 있습니다'),
                 ('나타남', '나타납니다'), ('않음', '않습니다'),
                 ('없음', '없습니다'), ('있음', '있습니다'),
                 ('임.', '입니다.'), ('됨.', '됩니다.'), ('함.', '합니다.'), ('이뤄짐', '이뤄집니다'), ('벌어짐', '벌어집니다'), ('진행됨', '진행됩니다'), ('적용됨', '적용됩니다'), ('폐지됨', '폐지됩니다'), ('시작됨', '시작됩니다')]:
        t = t.replace(a, b)
    t = re.sub(r'([가-힣])음$', r'\1습니다', t)
    t = re.sub(r'([가-힣])임$', r'\1입니다', t)
    return t.strip()


def _first_sentence(t, minlen=30):
    parts = re.split(r'(?<=다\.)\s+', t)
    if len(parts) > 1 and len(parts[0]) >= minlen:
        return parts[0]
    return t


def pick_and_compose():
    """최근 갱신됐고 아직 안 올린 문서로 포스트 문안을 만든다.

    구조: [제목] / [무엇에 관한 문서인지 - summary] / [URL]
      summary 는 문서 전체를 단독으로 설명하도록 쓰여 있어 맥락이 끊기지 않는다.
      본문 문단을 떼어오면 앞 문단을 읽은 전제라 맥락이 사라진다(1차 시도에서 실패).
    """
    seed = ROOT + 'db/seed/'
    log = load_log()
    posted = {p['doc'] for p in log['posts']}

    cands = []
    for f in os.listdir(seed):
        if not f.endswith('.json'):
            continue
        slug = f[:-5]
        if slug in posted:
            continue
        d = json.load(io.open(seed + f, encoding='utf-8'))
        body = sum(len(p['text']) for s in (d.get('sections') or []) for p in s['paragraphs'])
        if body < 600:
            continue
        cands.append((d.get('updated') or '', slug, d))
    if not cands:
        return None, None
    cands.sort(reverse=True)
    _, slug, d = cands[0]

    title = d.get('title', slug)
    url = 'https://glowwiki.com/문서/' + slug + '/'

    summary = _clean(d.get('summary') or '')
    body_txt = _first_sentence(summary, 40) if len(summary) > 150 else summary

    text = f"{title}\n\n{body_txt}\n\n{url}"

    # 여유가 있으면 '읽을 이유' 한 줄을 덧붙인다 — 출처 불일치를 정리한 문서라면 그것이 차별점이다
    extra = None
    for c in (d.get('claims') or []):
        o = c.get('origin') or ''
        if '불일치' in o or '미확인' in o or '확정' in o:
            extra = '출처마다 수치가 달라, 무엇이 확인됐고 무엇이 아닌지 나눠 적었습니다.'
            break
    if extra and len(text) + len(extra) + 2 < 250:
        text = f"{title}\n\n{body_txt}\n\n{extra}\n\n{url}"

    return slug, text

def encode_urls(text):
    """본문 안의 glowwiki.com URL 을 퍼센트 인코딩한다.

    t.co 는 한글이 든 URL 을 끝까지 인식하지 못해 링크가 잘린다(2026-08-14 실측).
    문안 파일(docs/X_게시대기.md)에는 사람이 읽기 좋게 한글 URL 로 두고,
    게시 직전에 여기서만 변환한다.
    """
    def enc(m):
        base, path = m.group(1), m.group(2)
        return base + urllib.parse.quote(path)
    return re.sub(r'(https://glowwiki\.com)(/[^\s]*)', enc, text)


def tweet_len(text):
    """게시 시 실제로 카운트되는 길이.

    한글 경로 URL 은 퍼센트 인코딩하면 대폭 늘어나고(예: 한 문서 URL 이 40자→120자)
    그 길이가 그대로 한도에 반영된다. 실측으로 확인한 사항이라 인코딩 후 기준으로 센다.
    """
    return len(encode_urls(text))


MAX_LEN = 280


# ── 계획 기반 게시 ─────────────────────────────────────────────────────────
def load_planned():
    """docs/X_게시대기.md 에서 (MM/DD, 본문) 목록을 읽는다.

    문안을 파일로 두는 이유: 자동 생성 문안보다 품질이 높고, 사람이 미리 검토·수정할 수 있다.
    루프는 이 파일을 갱신만 하고, 게시는 여기서 그날 것을 꺼내 쓴다.
    """
    path = ROOT + 'docs/X_게시대기.md'
    if not os.path.exists(path):
        return {}
    txt = io.open(path, encoding='utf-8').read()
    out = {}
    # "## 08/14" 다음에 오는 첫 ``` 블록이 그날 문안
    # "## 08/14 morning (123자)" / "## 08/14 (123자)" 둘 다 지원
    for m in re.finditer(r'^## (\d{2}/\d{2})(?:\s+(\w+))?[^\n]*\n+```\n(.*?)^```', txt, re.M | re.S):
        date, slot, body = m.group(1), (m.group(2) or 'main'), m.group(3).strip()
        out[f'{date}:{slot}'] = body
    return out


def current_slot():
    """지금 시각에 해당하는 슬롯. 슬롯을 지난 뒤 실행돼도 그 슬롯을 처리한다.

    루프가 매시 :13 에 도는데 정확한 슬롯 시각에 안 걸릴 수 있으므로,
    '아직 안 올린 슬롯 중 시간이 지난 것'을 고르는 방식으로 둔다.
    """
    h = int(time.strftime('%H', time.localtime(time.time() + 9 * 3600)))
    # 2026-08-21 사용자 지시: X 는 하루 1슬롯(noon)으로 축소 — 블로거 확대와 세트.
    # 대기열의 morning/evening 문안은 보관용이며 게시하지 않는다.
    if h >= 13:
        return ['noon']
    return []


def post_planned(dry=False):
    """오늘 슬롯 중 아직 안 올린 것을 게시한다. 하루 상한·중복을 자체적으로 막는다."""
    c = creds()
    log = load_log()
    today = today_kst()
    mmdd = today[5:].replace('-', '/')

    done_today = [p for p in log['posts'] if p['at'][:10] == today]
    if len(done_today) >= DAILY_LIMIT:
        print(f"오늘 이미 {len(done_today)}건 게시 — 상한({DAILY_LIMIT}) 도달, 건너뜀")
        return 0

    planned = load_planned()
    posted_keys = {p['doc'] for p in log['posts']}

    # 시간이 지난 슬롯 중 아직 안 올린 것 하나를 고른다(오래된 슬롯부터)
    target = None
    for slot in reversed(current_slot()):
        key = f'plan:{mmdd}:{slot}'
        if key in posted_keys:
            continue
        text = planned.get(f'{mmdd}:{slot}') or (planned.get(f'{mmdd}:main') if slot == 'noon' else None)
        if text:
            target = (slot, key, text)
            break

    if not target:
        print(f"{mmdd} 지금 게시할 슬롯 없음 (이미 완료했거나 문안 미준비)")
        return 0

    slot, key, text = target

    # 링크 없는 게시 차단 — 채널의 목적이 사이트 유입이므로 링크 없는 글은 의미가 없다.
    # 2026-08-14 evening 이 링크 없이 나가 사용자 지적을 받았다. 정책이 아니라 코드로 막는다.
    if 'glowwiki.com' not in text:
        print("게시 중단 — 문서 링크가 없습니다. 모든 게시물에 glowwiki.com 링크가 필요합니다.")
        return 0

    tl = tweet_len(text)
    print(f"[{mmdd} {slot}] 원문 {len(text)}자 / 게시 기준 {tl}자\n{text}\n")
    if tl > MAX_LEN:
        print(f"⚠ 게시 기준 {tl}자로 한도({MAX_LEN}) 초과 — {tl - MAX_LEN}자 줄여야 합니다.")
        return 0
    if dry:
        print("(--dry: 실제 게시 안 함)")
        return 0

    st, r = api('POST', 'https://api.x.com/2/tweets', c, {'text': encode_urls(text)})
    if st in (200, 201):
        tid = r.get('data', {}).get('id')
        log['posts'].append({
            'at': time.strftime('%Y-%m-%d %H:%M', time.localtime(time.time() + 9 * 3600)),
            'doc': key, 'id': tid})
        save_log(log)
        print(f"게시 완료 [{slot}] — https://x.com/glowwiki/status/{tid}")
        return 1
    if st == 402:
        print("게시 보류 — X API 크레딧 없음(402). 충전 시 자동 재개됨.")
    else:
        print(f"게시 실패 [{st}] {json.dumps(r, ensure_ascii=False)[:400]}")
    return 0


# ── 메인 ───────────────────────────────────────────────────────────────────
def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    dry = '--dry' in args
    c = creds()

    if '--check' in args:
        st, r = api('GET', 'https://api.x.com/2/users/me', c)
        if st == 200:
            u = r.get('data', {})
            print(f"인증 성공 — @{u.get('username')} ({u.get('name')})")
        else:
            print(f"인증 실패 [{st}] {json.dumps(r, ensure_ascii=False)[:400]}")
            sys.exit(1)
        return

    if '--plan' in args:
        post_planned(dry=dry)
        return

    if '--auto' in args:
        log = load_log()
        today = today_kst()
        n = sum(1 for p in log['posts'] if p['at'][:10] == today)
        if n >= DAILY_LIMIT:
            print(f"오늘 이미 {n}건 게시 — 상한({DAILY_LIMIT}) 도달, 건너뜀")
            return
        slug, text = pick_and_compose()
        if not slug:
            print("올릴 문서 없음(전부 게시했거나 조건 미달)")
            return
        print(f"[문서] {slug}\n[문안 {len(text)}자]\n{text}\n")
        if dry:
            print("(--dry: 실제 게시 안 함)")
            return
        st, r = api('POST', 'https://api.x.com/2/tweets', c, {'text': encode_urls(text)})
        if st in (200, 201):
            tid = r.get('data', {}).get('id')
            log['posts'].append({'at': time.strftime('%Y-%m-%d %H:%M', time.localtime(time.time()+9*3600)),
                                 'doc': slug, 'id': tid})
            save_log(log)
            print(f"게시 완료 — https://x.com/i/status/{tid}")
        else:
            print(f"게시 실패 [{st}] {json.dumps(r, ensure_ascii=False)[:500]}")
            sys.exit(1)
        return

    for flag in ('--post', '--dry'):
        if flag in args:
            i = args.index(flag)
            if i + 1 < len(args):
                text = args[i + 1]
                print(f"[문안 {len(text)}자]\n{text}\n")
                if flag == '--dry':
                    print("(--dry: 실제 게시 안 함)")
                    return
                st, r = api('POST', 'https://api.x.com/2/tweets', c, {'text': encode_urls(text)})
                if st in (200, 201):
                    print(f"게시 완료 — https://x.com/i/status/{r.get('data',{}).get('id')}")
                else:
                    print(f"게시 실패 [{st}] {json.dumps(r, ensure_ascii=False)[:500]}")
                    sys.exit(1)
                return
    print(__doc__)

if __name__ == '__main__':
    main()
