#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 문서 간 모순 점검 — 빅뱅 사례가 다른 곳에도 있는지.
#
# 문제의 형태: 같은 사안을 A 문서는 '확인 불가/미확인'으로, B 문서는 '사실'로 적는 경우.
# 나중에 쓴 문서가 근거를 확보했는데 먼저 쓴 문서를 갱신하지 않으면 생긴다.
#
# 탐지 방법: related 로 연결된 문서 쌍에서, 한쪽 claims 의 '미확인/확인되지 않음' 문구와
#   다른 쪽 facts 가 같은 숫자·고유명사를 공유하는지 본다.
import io, json, os, re, sys

S = (sys.argv[1] if len(sys.argv) > 1 else './db/seed').rstrip('/') + '/'
docs = {}
for f in os.listdir(S):
    if not f.endswith('.json'):
        continue
    docs[f[:-5]] = json.load(io.open(S + f, encoding='utf-8'))

UNCERTAIN = ('확인되지 않', '확인할 수 없', '확인 불가', '미확인', '확정하지 않')

def keys(text):
    """비교용 핵심 토큰 — 숫자+단위, 고유명사 후보"""
    out = set()
    for m in re.findall(r'\d[\d,]*\s*(?:개 도시|회|%|억|만|명|년|일)', text):
        out.add(m.replace(' ', ''))
    for m in re.findall(r'[A-Z]{2,}[a-zA-Z\s:]*', text):
        t = m.strip()
        if len(t) >= 2:
            out.add(t)
    return out

found = []
for slug, d in docs.items():
    rel = d.get('related') or []
    unc = [c for c in (d.get('claims') or [])
           if any(u in (c.get('text', '') + (c.get('origin') or '')) for u in UNCERTAIN)]
    if not unc:
        continue
    for r in rel:
        if r not in docs:
            continue
        other_facts = docs[r].get('facts') or []
        for c in unc:
            ck = keys(c['text'])
            if not ck:
                continue
            for fct in other_facts:
                shared = ck & keys(fct['text'])
                if len(shared) >= 1:
                    found.append((slug, r, sorted(shared)[:3],
                                  c['text'][:60], fct['text'][:60]))

print(f"모순 의심 {len(found)}건\n")
seen = set()
for a, b, sh, ct, ft in found:
    k = (a, b, tuple(sh))
    if k in seen:
        continue
    seen.add(k)
    print(f"[{a}] 미확인 주장")
    print(f"  → {ct}…")
    print(f"[{b}] 사실")
    print(f"  → {ft}…")
    print(f"  공유 토큰: {sh}\n")

if not found:
    print("추가 모순 없음")
