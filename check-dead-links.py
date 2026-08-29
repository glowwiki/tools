#!/usr/bin/env python3
# 출처 URL 죽은 링크 점검 — "죽은 링크 = 출처 없는 문장" 이므로 정기 점검이 필요
import json, glob, os, subprocess, collections, sys
SEED = sys.argv[1] if len(sys.argv) > 1 else './db/seed'
urls = collections.defaultdict(list)
for f in sorted(glob.glob(os.path.join(SEED, '*.json'))):
    d = json.load(open(f, encoding='utf-8'))
    for s in d.get('sources', []):
        urls[s['url']].append((os.path.basename(f)[:-5], s.get('outlet','')))
print(f"점검 대상 {len(urls)}개 URL")
bad = []
for i, u in enumerate(urls, 1):
    r = subprocess.run(['curl','-sL','-o','/dev/null','-w','%{http_code}','--max-time','12',u],
                       capture_output=True, text=True).stdout.strip()
    if r not in ('200','204'):
        bad.append((r, u, urls[u][0]))
    if i % 40 == 0: print(f"  ...{i}/{len(urls)}")
print(f"\n=== 비정상 응답 {len(bad)}건 ===")
for code, u, (slug, outlet) in sorted(bad):
    print(f"  {code}  [{slug[:24]}] {outlet[:16]}  {u[:78]}")
