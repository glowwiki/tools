#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""주제 후보 수집 — 매 사이클 신규 문서 주제를 정할 때 참고한다.

무엇을 보나:
  1) Google Trends 급상승 검색어 (KR)  — '지금 사람들이 검색하는 말'
  2) Wikimedia 한국어 인기 문서        — '검색해서 실제로 읽은 항목'

왜 이 둘인가:
  - 뉴스 검색은 '보도된 것'을 찾아주지 급상승 검색어는 '찾는 것'을 알려준다. 우리가 지금까지
    뉴스 기반으로만 주제를 골라 왔는데, 그건 수요가 아니라 공급을 본 것이다.
  - 위키백과 인기 문서는 급상승보다 느리지만 '읽을 거리로서의 수요'를 보여준다.
    급상승 검색어가 단발성 사건이라면 이쪽은 배경을 찾아 읽는 수요다.

중요 — 이 목록은 '주제 후보'이지 '발행 목록'이 아니다. 걸러야 할 것이 많다:
  - 인물 관련 급상승은 대부분 사건·의혹·사생활이다 (CLAUDE.md 인물 규칙상 배제)
  - 스포츠 경기 결과, 단발 사건은 '1년 뒤에도 검색되는가' 기준에 걸린다
  - 이 스크립트는 그 판단을 대신하지 않는다. 자동 발행 금지.

사용: SEED_DIR=./db/seed python3 trends.py [--days N]
  SEED_DIR: 기존 문서 seed(json) 디렉터리 — 이미 다룬 주제 표시에 쓰인다(없으면 생략됨)
"""
import json, os, re, sys, urllib.request, datetime

UA = 'glowwiki/1.0 (topic research; https://glowwiki.com)'

def fetch(url, timeout=15):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'ko-KR,ko'})
    return urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8', 'ignore')

# ── 1) Google Trends 급상승 (KR) ────────────────────────────────
def google_trends():
    try:
        x = fetch('https://trends.google.co.kr/trending/rss?geo=KR')
    except Exception as e:
        return [], f'실패: {e}'
    items = re.findall(r'<item>(.*?)</item>', x, re.S)
    out = []
    for it in items:
        t = re.search(r'<title>(.*?)</title>', it, re.S)
        tr = re.search(r'<ht:approx_traffic>(.*?)</ht:approx_traffic>', it, re.S)
        news = re.findall(r'<ht:news_item_title>(.*?)</ht:news_item_title>', it, re.S)
        if not t:
            continue
        def clean(s):
            return re.sub(r'<!\[CDATA\[|\]\]>', '', s).strip()
        out.append({
            'term': clean(t.group(1)),
            'traffic': clean(tr.group(1)) if tr else '',
            'context': [clean(n)[:70] for n in news[:2]],
        })
    return out, None

# ── 2) Wikimedia 한국어 인기 문서 ───────────────────────────────
SKIP_PREFIX = ('특수:', '위키백과:', '파일:', '분류:', '틀:', '포털:')
SKIP_EXACT = {'대문', 'Special:Search'}

def wiki_top(days_back=1):
    d = datetime.date.today() - datetime.timedelta(days=days_back)
    url = (f'https://wikimedia.org/api/rest_v1/metrics/pageviews/top/'
           f'ko.wikipedia/all-access/{d.year}/{d.month:02d}/{d.day:02d}')
    try:
        j = json.loads(fetch(url))
    except Exception as e:
        return [], f'실패: {e}', d
    arts = j['items'][0]['articles']
    out = []
    for a in arts:
        t = a['article']
        if t.startswith(SKIP_PREFIX) or t in SKIP_EXACT:
            continue
        out.append({'title': t.replace('_', ' '), 'views': a['views']})
    return out[:25], None, d

# ── 우리 문서와 겹치는지 ────────────────────────────────────────
def existing_terms():
    import glob, io
    seed = os.environ.get('SEED_DIR', './db/seed')
    terms = set()
    if not os.path.isdir(seed):
        return terms
    for f in glob.glob(seed + '/*.json'):
        try:
            d = json.load(io.open(f, encoding='utf-8'))
        except Exception:
            continue
        terms.add(d.get('title', ''))
        for t in (d.get('tags') or []):
            terms.add(t)
    return {t for t in terms if t}

def covered(term, terms):
    """이미 다룬 주제인지 대략 판정 — 태그·제목에 부분 일치하면 covered."""
    t = term.replace(' ', '')
    for e in terms:
        e2 = e.replace(' ', '')
        if not e2:
            continue
        if t in e2 or e2 in t:
            return e
    return None

def main():
    days = 1
    if '--days' in sys.argv:
        days = int(sys.argv[sys.argv.index('--days') + 1])

    terms = existing_terms()
    print('=' * 66)
    print(' 주제 후보 — 자동 발행용이 아니라 판단 재료다')
    print('=' * 66)

    g, err = google_trends()
    print(f'\n■ Google 급상승 검색어 (KR){"  ← " + err if err else ""}')
    for x in g:
        c = covered(x['term'], terms)
        mark = f'  [이미 다룸: {c[:20]}]' if c else ''
        print(f"  {x['traffic']:>8}  {x['term']}{mark}")
        for ctx in x['context']:
            print(f"           · {ctx}")

    w, err2, d = wiki_top(days)
    print(f'\n■ 위키백과 한국어 인기 문서 ({d}){"  ← " + err2 if err2 else ""}')
    for x in w:
        c = covered(x['title'], terms)
        mark = f'  [이미 다룸: {c[:20]}]' if c else ''
        print(f"  {x['views']:>8,}  {x['title']}{mark}")

    print('\n' + '-' * 66)
    print(' 거르는 기준 (CLAUDE.md):')
    print('  · 인물 급상승 → 사건·의혹·사생활이면 제외. 공식 발표만 다룬다')
    print('  · 단발 사건·경기 결과 → "1년 뒤에도 검색되는가" 로 판단')
    print('  · 이미 다룸 표시가 있으면 신규 대신 기존 문서 보강을 검토')
    print('  · 시행일·수치가 확정되지 않은 정책은 발행하지 않는다')

if __name__ == '__main__':
    main()
