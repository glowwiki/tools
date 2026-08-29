#!/usr/bin/env node
// 배포 후 IndexNow 핑 — Bing 등 참여 엔진에 갱신 URL 즉시 통지 (구글은 미지원 — GSC sitemap 사용)
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const key = readFileSync(join(ROOT, '.indexnow'), 'utf8').trim().split('=')[1];
const sitemap = readFileSync(join(ROOT, 'dist', 'sitemap.xml'), 'utf8');
const urls = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1].replace(/&amp;/g, '&'));

// 네트워크 일시 실패로 배포 체인 전체가 죽지 않게 재시도한다.
// 실제로 'TypeError: fetch failed' 로 deploy 가 비정상 종료한 적이 있다(재실행하니 200).
// 색인 통지는 실패해도 사이트 배포는 이미 끝난 상태이므로, 최종 실패해도 exit 0 으로 둔다.
const HOST = process.env.INDEXNOW_HOST || process.argv[2];
if (!HOST) { console.error('사용: INDEXNOW_HOST=example.com node indexnow-ping.mjs (또는 인자로 호스트)'); process.exit(1); }
const body = JSON.stringify({ host: HOST, key, keyLocation: `https://${HOST}/${key}.txt`, urlList: urls });
let ok = false;
for (let i = 1; i <= 3 && !ok; i++) {
  try {
    const res = await fetch('https://api.indexnow.org/indexnow', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
      body,
      signal: AbortSignal.timeout(20000),
    });
    console.log(`IndexNow ping: ${res.status} (${urls.length} urls)`);
    ok = true;
  } catch (e) {
    console.warn(`IndexNow ping 실패 (${i}/3): ${e.message}`);
    if (i < 3) await new Promise((r) => setTimeout(r, i * 3000));
  }
}
if (!ok) console.warn('IndexNow 통지 실패 — 배포 자체는 완료됨. 다음 배포에서 다시 통지된다.');
