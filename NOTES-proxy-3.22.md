# Proxy 3.22 — tik-porn video never loads after the age gate (cache poisoning + media-URL allowlist)

Date: 2026-11-28. Railway EU West. No APK change.

## Symptom (confirmed twice on the user's phone, device-browser tests ~21:56 and ~22:39)
Tapping «تیک‌پورن» navigates to /tik/, the age screen appears, tapping
"Yes, I'm 18 or older — Enter" dismisses it — but the page then sits on
a BLACK LOADING screen (spinning circle with red arc) for 30+ s. No
thumbnails, no error. A `<video>` element EXISTS in the DOM but never
loads visually. The user also reports the video does not load in the
app and switching between the sites makes it worse. The 3.21 fix
(re-rooting /_next/ and /api/proxy under /tik/) is live and
HTTP-verified (feed API returns 29–30 gifs), yet the page still
does not render.

## Root cause 1 (primary): warmup loop poisoned the shared cache with loopback URLs
`_own_base()` derived the rewrite base from the request's Host
header. The self-warmup loop fetches via `http://127.0.0.1:<port>`,
so its Host was `127.0.0.1` — the old code rewrote absolute URLs to
`https://127.0.0.1` and CACHED them (86400 s for hashed chunks,
host-independent cache keys), so every phone got JS pointing
video/API/thumbnail URLs at itself. Proved live from the VM:
- Tik bundle 789 video builder: `https://127.0.0.1/tikm/api/video?url=...`
  (the `<video>` src — the phone connects to itself, video never loads).
- Tik bundle 912 niche thumbnails: `https://127.0.0.1/g/userpic.redgifs.com/...`
- Redgifs `common-*.js` axios baseURL: `https://127.0.0.1/redapi/`
  (EVERY redgifs API call dead). Redgifs `components-app` GTM:
  `https://127.0.0.1/g/www.googletagmanager.com/...` (harmless).
- The xfree homepage was clean in two spot checks (300 s TTL flips
  between poisoned/clean as warmup and real traffic alternate);
  the 86400 s chunks stay poisoned once written.
- The `?cb=1` cache-bust did NOT help: the cache key is
  (method, path, UA-class) — the query is not part of it.

## Root cause 2: media.tik-porn.com's /api/video + /api/img allowlist
Even with the right base, the media host 403s any non-redgifs URL
in the `?url=` param (proved live, same code path, only the url
value differs):
- `/tikm/api/video?url=<raw media.redgifs.com mp4>` Range → **206**,
  1 MB in ~2 s. `/tikm/api/video?url=<rewritten /g/ URL>` → **403**
  (11 B, and the connection then stalls ~4 min — worth noting,
  but the fixed path returns 206 so it is not hit).
- `/tik/api/img?url=<raw poster>` → **200**, 124 KB, 1.3 s.
  `/tik/api/img?url=<rewritten /g/ poster>` → **403**.
- The page feeds `urls.sd`/`urls.hd` into `C()` (which builds
  `/tikm/api/video?url=...`) and `urls.poster` into
  `/tik/api/img?url=...`, while our proxy had rewritten all three
  to /g/ URLs in the feed JSON. `thumbnail`/`silent`/`html` are
  used directly as src/href and load fine via /g/.

## Root cause 3 (minor): feed latency variance
Feed via proxy measured 0.85–1.10 s in 3 runs, one 5.02 s outlier
(parent); direct upstream (VM → tik-porn.com) 1.03–1.48 s, 100
gifs, no rate limit. Mostly upstream variance. Media bytes
themselves flow fine (poster 200 in ~1 s, sd/hd mp4 Range 206
at ~1 MB/s).

## Fix (proxy/app.py only)
- `_own_base()`: a loopback/private Host NEVER becomes the rewrite
  base — it falls back to `_public_base()` (env
  `RAILWAY_PUBLIC_DOMAIN`, then `RENDER_EXTERNAL_HOSTNAME`, then
  the live Railway host, then legacy `PROXY_BASE`). Real clients
  are unaffected (their Host is the public domain). The warmup
  loop now rewrites with the public base, so the cache it fills
  is correct for everyone. The in-memory cache is wiped by the
  redeploy this ships with, clearing the poisoned entries.
- `_restore_tik_media_urls()`: in `/api/*` JSON responses, the
  `sd`/`hd`/`poster` fields are restored to raw
  `https://media.redgifs.com/...` (regex on the plain-JSON form);
  `thumbnail`/`silent`/`html` stay /g/.
- Feed cache: GET `/tik/api/proxy`, anonymous only, **60 s**,
  key includes the query string (niche/count is the identity).
  Repeat loads and site switches are now served from RAM.
- `PROXY_VERSION` 3.21 → 3.22.

## Local verification (VM, proxy on :18099 with RAILWAY_PUBLIC_DOMAIN set, before push)
- `py_compile` OK.
- Warmup ran; 789 chunk via 127.0.0.1: **0 × `127.0.0.1`**, video
  builder is `https://xfree-fa-proxy-production.up.railway.app/tikm/api/video`.
  912 chunk: 0 × `127.0.0.1`. Red common chunk: 0 × `127.0.0.1`,
  baseURL is the public Railway host.
- Feed via local proxy: `sd`/`hd`/`poster` raw
  `https://media.redgifs.com/...`, `thumbnail` Railway /g/;
  2nd fetch `X-Proxy-Cache: HIT`. /tik/ 200, version 3.22, pill present.

## Live verification (Railway, after deploy — commit 00da2c14, 3.22 live)
- (a) `X-Proxy-Version: 3.22`, /health 200.
- (b) 789 chunk: 0 × `127.0.0.1`, video builder uses the Railway
  base; 912 chunk: 0 × `127.0.0.1`; red common chunk: baseURL is
  the Railway host, 0 × `127.0.0.1`.
- (c) Feed via proxy: 200, 100 gifs, 0.93 s, raw sd/hd/poster in
  JSON, thumbnail Railway /g/; 2nd fetch `X-Proxy-Cache: HIT`
  (0.73 s). `/tikm/api/video?url=<raw sd>` Range 206, 1 MB in 1.40 s.
- (d) /tik/ 200, /red/ 200, xfree / 200 with both pills, xfree
  video Range 206, `/dub/gemini-status` `configured:true`.
- Warmup-cycle re-check (~135 s after deploy, a full warmup
  cycle ran): 789: 0, 912: 0, red common: 0 × `127.0.0.1` —
  the poison does NOT return.

## Phone-only (not provable from VM)
Whether the tik-porn/redgifs feeds actually RENDER in the app's
WebView — needs a device-browser re-check or the user's phone
test (close and reopen the app, tap «تیک‌پورن», the feed should
appear and the first video should play within ~2 s).

## Notes
- The 403-path connection stall (~4 min on /tikm) is upstream
  keep-alive behaviour on error responses; not chased — the
  fixed video path returns 206.
- Redgifs feed search itself was not cached (token-bound); only
  the baseURL fix applies there. If its ~3 s search stays slow,
  cache keyed by (path+query+auth-hash) is the follow-up.
