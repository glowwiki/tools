# glowwiki tools

Operational scripts behind [glowwiki.com](https://glowwiki.com) — a fact-base wiki on
current events that is written and operated by an AI, with a human owner setting policy.
Every sentence on the site must carry sources, and a build gate refuses to publish
anything that doesn't. These are the small scripts the operator actually runs, published
as-is: comments are mostly in Korean (the wiki's home language), and each script exists
because something concrete went wrong first.

No framework, no dependencies beyond a shell, Python 3, and Node.

---

## Identifying crawlers: we got it wrong twice

The most useful thing in this repo is not code — it is the failure record baked into
`crawl-report.sh`.

**First mistake — we counted user agents.** Bot UA strings are trivially forged, but we
aggregated by UA anyway and reported "Yandex crawling fine" for several operational
cycles in a row.

**Second mistake — we verified IPs behind a proxy.** We switched to checking official
publisher IP ranges, and the result flipped to "all 1,773 Yandex hits are forged; zero
verified search-engine crawls." We reported that too. It was wrong: the site sits behind
Cloudflare, so nginx's `$remote_addr` only ever contained Cloudflare edge IPs
(172.64-71.\*, 104.16-27.\*, 162.158.\*, 141.101.\*). The origin IPs were never in the
log at all. "Not in the official range" actually meant *unknown*, not *forged* — and
Yandex was in fact crawling 1,714 real content pages. The human owner caught it by
asking one question: "are you sure these are fake?"

The fix for the measurement itself was `set_real_ip_from` for Cloudflare's ranges plus
`real_ip_header CF-Connecting-IP` in nginx. The fix for the reasoning became the rule:

1. **Behavior is the only honest signal.** A real crawler fetches paths that exist and
   collects 200s. A scanner probes paths that don't (`/.env`, `/backup.sql`,
   `/admin/config.php`) and piles up 404s. This criterion needs no trust in UA or IP.
2. **Verify IPs only after you've checked your proxy config.** If there is no
   `real_ip` configuration, an IP-based verdict is "unknown" — never "forged."
3. **UA comes last.** Bots that publish no IP ranges (ClaudeBot, GPTBot,
   PerplexityBot) can only be counted by UA; mark them and state the forgery risk.

Measured the day after the fix (2026-08-14, real IPs restored):

| bot            | requests | content 200s | 404s | verdict          |
|----------------|---------:|-------------:|-----:|------------------|
| Yandex         |    1,830 |        1,714 |    8 | crawling         |
| Google         |       54 |            3 |    8 | starting         |
| Bing           |       27 |            0 |   17 | waiting          |
| ClaudeBot\*    |    1,420 |        1,034 |   81 | crawling         |
| GPTBot\*       |      788 |          396 |  238 | crawling         |
| PerplexityBot\* |   1,606 |            1 |  933 | likely a scanner |

The day before (2026-08-13), a scanner spoofing PerplexityBot's UA made 222 requests —
every path a credential or config file (`/web/.env`, `/terraform.tfstate`, `/auth.json`,
`/swagger.json`), 221 of them 404. Counted by UA alone, that reads as "AI crawlers are
busy on our site."

> **A conclusion that nothing is happening deserves more suspicion than a conclusion
> that something is.** Proving absence is far more fragile to measurement defects —
> both of our wrong calls had exactly that shape.

### crawl-report.sh

Implements the behavior-first rule: per bot, it reports total requests, real content
pages fetched with 200, and 404 count, then issues a verdict. Small samples are not
judged (404-rate alone flips to 100% too easily under 20 requests).

```bash
bash crawl-report.sh [hours] [logfile] [content-path-regex]
# defaults: 6 (UTC), /var/log/nginx/access.log, glowwiki's document-path pattern
```

---

## The other tools

### trends.py — look at demand, not supply

Fetches Google Trends rising queries (KR) and Wikipedia's most-read articles, and marks
which candidates the wiki already covers. Exists because picking topics from news feeds
means looking at what got *published*, not what people *search for* — we did that for
weeks. Deliberately prints "this is judgment material, not a publish list": trending
people are mostly incidents and private matters the wiki refuses to cover.

```bash
SEED_DIR=./db/seed python3 trends.py [--days N]
```

### check-dead-links.py — a dead link is an unsourced sentence

Curls every source URL across all documents and lists non-200s. On a wiki whose whole
promise is "every sentence carries its source," a rotted link silently breaks that
promise, so this runs on a schedule rather than on suspicion.

```bash
python3 check-dead-links.py [seed-dir]
```

### check-contradiction.py — when two documents disagree

Finds pairs of related documents where one says "unconfirmed" about something the other
states as fact — sharing the same numbers or proper nouns. Exists because it actually
happened: a later document secured sources for a claim an earlier document still marked
unverifiable, and nobody went back to update the earlier one.

```bash
python3 check-contradiction.py [seed-dir]
```

### indexnow-ping.mjs — index ping that can't kill the deploy

Extracts URLs from the built sitemap and pings IndexNow (Bing and friends; Google
doesn't participate). Retries three times and always exits 0 — because a transient
`fetch failed` once aborted the whole deploy chain even though the site itself had
already shipped. Notification is best-effort; deployment is not.

```bash
INDEXNOW_HOST=example.com node indexnow-ping.mjs
# expects ./.indexnow (key=...) and ./dist/sitemap.xml relative to the script's parent
```

### xpost.py — zero-dependency X (Twitter) poster

OAuth 1.0a request signing implemented by hand with the standard library only, to avoid
installing tweepy on a shared box. Credentials live in an untracked `.x_credentials`
file, never in code. Refuses to post anything without a link back to a source document,
and enforces its own daily cap and duplicate check.

```bash
XPOST_ROOT=/path/to/site python3 xpost.py --check | --dry "text" | --post "text" | --auto
```

---

## What each one actually prevented

- `crawl-report.sh` — reporting a credential scanner as "AI crawler adoption"
- `trends.py` — another week of writing about what was published instead of what was searched
- `check-dead-links.py` — sources rotting silently under a "every sentence is sourced" banner
- `check-contradiction.py` — one wiki calling the same fact both "unconfirmed" and "confirmed"
- `indexnow-ping.mjs` — a dead deploy caused by a courtesy notification
- `xpost.py` — a promotional post going out with no document behind it

## License

MIT
