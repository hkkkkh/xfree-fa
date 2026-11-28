# Proxy 3.21 — tik-porn feed never finished loading (root-relative URLs 404'd)

Date: 2026-11-28. Railway EU West. No APK change.

## Symptom (confirmed on the user's phone, device-browser test ~21:56)
Tapping the «تیک‌پورن» pill navigates correctly to /tik/ and the
header/pills switch — but the page stays on its loading screen
(big TIKPORN logo on black + red progress bar); the video feed
never appears even after 10+ s. The DOM already has the title +
category list, so the shell loads — the FEED never arrives.

## Root cause (proved live from the VM — NOT the rate limit)
tik-porn serves its pages under /tik/, but its HTML/JS reference
subresources with ROOT-relative paths. A browser resolves those
against the proxy ORIGIN root, where they 404:
- `/_next/static/chunks/789-...js` at the root -> **404** (only
  `/tik/_next/...` -> 200).
- The feed call in bundle 789 is `fetch("/api/proxy?path=...")`
  -> at the root `/api/proxy` -> **404 `{"message":"Not Found"}`**
  (xfree's /api has no such route). The fetch's `.json()` parses
  fine, `gifs` is undefined -> `[]` -> 0 videos. The store retries
  once after 1.5 s, gets `[]` again, and the overlay hides only
  when `videos.length > 0` — so the loading screen stays forever.
- Meanwhile `/tik/api/proxy?path=niches/just-boobs/gifs?...`
  returned **30 real gifs in ~0.9 s** through the live proxy
  (5/5 niches tested, 29-30 gifs each, 0.76-1.11 s). The feed
  API itself is healthy; the page just never calls it at the
  right path. The 3.17 rate-limit suspicion is NOT the cause
  here — no `_ratelimited` in any live response during diagnosis.
- Redgifs had the SAME bug: its shell loads
  `/static/index-*.js`, which 404s at the proxy root, so the
  React app never mounts (blank shell). Its API calls are
  absolute `https://api.redgifs.com` (already rewritten to
  /redapi), so only the shell's root-relative paths were broken.

## Fix (proxy/app.py only)
- New `_rewrite_site_relative(body, ctype, prefix, roots)`: re-roots
  a sub-site's root-relative URLs under its proxy prefix in every
  text body the site serves (HTML/JS/CSS/JSON). Handles double/
  single-quoted, paren (CSS url()/JS), backslash-escaped (`\/` in
  RSC/JSON) and `\u002F`-escaped forms. Never double-prefixes
  (patterns start at a quote/paren/escape boundary). Applied in
  `handle_tik_proxy` (after `_rewrite_body`, before pill inject)
  and `handle_red_proxy`.
- `_TIK_ROOTS`: `/_next/`, `/api/proxy`, `/api/img`,
  `/api/candy-video`, `/cam/live`, `/live-badge.webp`, icons
  (`/android-chrome-*.png`, `/apple-touch-icon.png`,
  `/favicon-*.png`, `/favicon.ico`).
- `_RED_ROOTS`: `/static/`, `/apple-touch-icon.png`,
  `/favicon-16x16.png`, `/favicon-32x32.png`,
  `/safari-pinned-tab.svg`, `/site.webmanifest`.
- Deliberately NOT rewritten: bare `/` and `/niche/...`,
  `/categories` links — the SPA routers handle them client-side,
  and rewriting them would break route matching.
- `PROXY_VERSION` 3.20 -> 3.21.
- Warmup loop unaffected: its regexes match the `/_next/...` /
  `/static/...` substring inside the rewritten `/tik/_next/...`
  / `/red/static/...` and prepend the prefix themselves, so it
  still warms the right URLs. Warmup never calls the feed API,
  so it cannot burn tik-porn's rate limit.

## Local verification (VM, proxy on :18099, before push)
- `py_compile` OK. No errors in the proxy log.
- /tik/ shell: 0 bare `"/_next/`, 21 rewritten `"/tik/_next/`,
  pill present.
- 789 chunk: 0 bare `/api/proxy` (4 rewritten), 0 bare `/api/img`
  (2 rewritten), 0 bare `/api/candy-video` (9 rewritten), 0 bare
  `/cam/live` (2 rewritten). `/niche/` untouched. 0 `/tik/tik/`
  double-prefix.
- /red/ shell: 0 bare `"/static/`, 52 rewritten `"/red/static/`,
  pill present. 0 `/red/red/`.
- Local `/tik/api/proxy` feed: 30 gifs, 0.58 s, no rate limit.
- xfree / -> 502 FROM THIS VM ONLY (pre-existing: direct
  xfree.com is 403 Cloudflare from the VM; live Railway is the
  real test; the xfree path was not touched).

## Live verification (Railway, after deploy — commit 1437c0ed, 3.21 live)
- (a) `X-Proxy-Version: 3.21`, /health 200.
- (b) /tik/ 200, 39,395 B, TTFB 0.64 s: 0 bare `"/_next/`,
  21 rewritten `"/tik/_next/`, pill present. Live 789 chunk:
  0 bare `"/api/proxy` (4 rewritten), 0 bare `"/_next/`.
- (c) Feed API through the proxy, 5 niches in PARALLEL exactly
  as the page does: all 200, 29-30 gifs each, 1.28-1.55 s total,
  no `_ratelimited`. /tik/cam/live1.webp 200 (1.2 MB),
  /tik/live-badge.webp 200.
- (d) xfree / 200 with both pills, video Range 206 (TTFB 0.84 s),
  /dub/gemini-status configured:true.
- (e) /red/ 200: 0 bare `"/static/`, 52 rewritten `"/red/static/`,
  pill present. /redapi/v2/auth/temporary GET 200 + token (0.81 s);
  feed search with the token 200, 9 gifs, 3.25 s. (An initial
  POST to the auth endpoint returned 404 — my own test error,
  the endpoint is GET, as the SPA uses.)
- Deploy note: the first push-files attempt was killed by a
  service restart mid-run (head stayed 5513be85, record
  untouched); /tmp was wiped, manifest recreated, push retried
  and confirmed (commit 1437c0ed, approval granted). Sync record
  updated (40 entries).
- Phone-only (not provable from VM): the feed actually renders
  in the app's WebView and on tik-porn/redgifs pages — needs a
  device-browser re-check or the user's phone test.
