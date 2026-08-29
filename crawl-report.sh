#!/bin/bash
# 크롤러 실태 리포트 — UA 만 믿지 않는다.
#
# 배경: 2026-08-13, PerplexityBot 을 사칭한 스캐너가 222건을 요청했다. 경로는 전부
#   /web/.env · /terraform.tfstate · /auth.json · /swagger.json 같은 자격증명·설정 파일이었고
#   221건이 404 였다. 같은 스캔이 curl/8.5.0, l9explore/1.2.2 UA 로도 들어왔다.
#   UA 로만 집계하면 이걸 "AI 크롤러가 활발하다"로 잘못 읽게 된다.
#
# 판별 기준: 실제 존재하는 문서 경로(/문서/, /en/, /인물/, /태그/)를 200 으로 받아갔는가.
#   스캐너는 존재하지 않는 경로만 찍어보므로 404 비율이 압도적으로 높다.
#
# 사용: bash crawl-report.sh [최근시간수] [로그파일] [콘텐츠경로 정규식]
#   기본: 6시간(UTC), /var/log/nginx/access.log, glowwiki 문서 경로 패턴

HOURS="${1:-6}"
L="${2:-/var/log/nginx/access.log}"
# 실재하는 콘텐츠 경로 판별용 정규식 — 사이트에 맞게 바꿔서 쓴다
CONTENT_RE="${3:-%E|/(문서|인물|태그)/|^/en/}"

awk -v hours="$HOURS" -v nowh="$(date -u +%H)" -v contentre="$CONTENT_RE" '
BEGIN {
  for (i = 0; i < hours; i++) ok[sprintf("%02d", (nowh - i + 24) % 24)] = 1
}
{
  split($4, a, ":"); if (!(a[2] in ok)) next
  ua = $0; path = $7; code = $9

  if (ua ~ /Googlebot/)                       b = "Google"
  else if (ua ~ /bingbot/)                    b = "Bing"
  else if (ua ~ /YandexBot/)                  b = "Yandex"
  else if (ua ~ /ClaudeBot|Claude-SearchBot/) b = "Claude"
  else if (ua ~ /GPTBot|OAI-SearchBot/)       b = "OpenAI"
  else if (ua ~ /PerplexityBot/)              b = "Perplexity"
  else if (ua ~ /DuckDuckBot/)                b = "DuckDuck"
  else if (ua ~ /NaverBot|Yeti/)              b = "Naver"
  else                                        next

  req[b]++
  if (code == 404) notfound[b]++
  # 실제 콘텐츠 경로를 200 으로 받아간 경우만 진짜 크롤로 센다
  if (code == 200 && path ~ contentre) real[b]++
}
END {
  printf "  %-11s %7s %8s %8s   %s\n", "봇", "요청", "문서수집", "404", "판정"
  for (k in req) {
    r = real[k] + 0; nf = notfound[k] + 0
    rate = (req[k] > 0) ? (nf * 100 / req[k]) : 0
    # 표본이 적으면 404 비율이 쉽게 100% 가 되므로 요청 20건 이상일 때만 사칭으로 판정한다
    if (r == 0 && rate > 80 && req[k] >= 20) verdict = "⚠ 사칭 의심 (문서 0 + 404 " int(rate) "%)"
    else if (r == 0)              verdict = "대기 (robots/sitemap 만)"
    else                          verdict = "정상 수집"
    printf "  %-11s %7d %8d %8d   %s\n", k, req[k], r, nf, verdict
  }
}' "$L"
