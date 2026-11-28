# Proxy 3.23 — redgifs page is BLACK and never renders (Vite lazy chunks 404 at the proxy root)

Date: 2026-11-28. Railway EU West. No APK change.

## Symptom (reproduced on a real phone browser 2026-11-28 ~23:55, and in headless Chromium on this VM)
Tapping «ردگیفز» navigates to /red/ (title "Porn Gifs and Porn Pics | RedGIFs")
but the screen stays COMPLETELY BLACK — no header, no feed, no spinner, no
error — after 20 s AND after a full refresh (after refresh even the two
switch pills disappear, 0 interactive elements). Tik-porn and xfree switches
work in the same test. /red/ returns 200 (14 KB shell) from the VM.

## Diagnosis — proved in a REAL browser (Playwright headless Chromium, mobile UA)
HTTP-level checks all pass (that is why 3.21/3.22 missed it): the shell is
correct, all 52 `/red/static/*` resources return 200 with correct
Content-Type and `Access-Control-Allow-Origin: *`, the axios baseURL is the
proxy `/redapi/`, `/redapi/v2/auth/temporary` returns a token in ~1 s and a
feed search returns real gifs, and the served JS differs from upstream ONLY
by the intended URL rewrites. But in a real browser the React app never
mounts — `#root` stays empty for 30 s — because the browser requests
**102 chunk files as `/static/<name>` at the proxy ROOT, every one 404**
(`/* script not found */` from xfree.com), including the entry graph itself
(`src-BARU3o7M.js`, `common-DD3Zzbnh.js`, `react-runtime-Xq02oniC.js`,
`vendor-Bk5orc4B.js`, `rolldown-runtime-8BhlS34s.js`,
`components-app-D1AsA8Zr.js`) and the home page itself
(`pages-home-page-D0wLGFPc.js`, dynamically imported on first render).
The module graph can never load, so nothing renders. The ONLY content after
25 s is our two switch pills (the 20 s fixed fallback) — exactly matching
the phone test.

Mechanism: redgifs is a Vite/Rolldown build. Its `__vite__mapDeps` array
lists lazy chunks as BARE relative paths (`"static/pages-....js"`,
`"static/vendor-....js"`, ...) and the preload resolves them against the
SITE ROOT, not `/red/static/` — so the browser asks the proxy root for
them. The 3.21 `_rewrite_site_relative` cannot catch this: it only rewrites
strings starting with `"/static/` (leading slash after the quote); the map
entries have NO leading slash. All 102 root `/static/` requests carry
`Referer: https://<proxy>/red/` (verified per-request in the browser),
including CSS-imported assets (Referer = the CSS file under /red/static/).

## Fix (proxy/app.py only)
- **Root `/static/` routing (the fix):** in do_GET, a request for
  `/static/*` whose Referer starts with this proxy's own base + `/red/`
  is served by `handle_red_proxy` as `/red/static/*` (same handler, cache
  and rewrites as a normal /red/static/ request). Requests with no Referer
  or an xfree Referer keep today's behaviour (404 at xfree.com) — xfree's
  own assets were never bare `/static/<file>` (JS/CSS moved to `/_nuxt/`
  in v3.0), so nothing else changes. Only 200s are cached, so the old 404s
  left no stale entries.
- **Switch-pill stacking (second issue):** the in-header pill wrapper now
  has `position:relative;z-index:2147483647` (the fixed fallback already
  had it). In the same phone test, the «ایکس‌فری» pill tap on tik-porn did
  not respond on the first two tries until the bottom ad popup was closed
  — the site's overlay was covering the pills. Residual risk: if a site's
  header itself creates a stacking context with a low z-index, the wrapper
  is still capped by it; re-check on the phone.
- `PROXY_VERSION` 3.22 → 3.23.

## Local verification (VM, proxy on :18099 with RAILWAY_PUBLIC_DOMAIN set)
- `py_compile` OK. `X-Proxy-Version: 3.23`.
- `/static/common-DD3Zzbnh.js` with `Referer: <base>/red/` → **200**,
  183,265 B, 0.74 s. Same URL with NO Referer → 404; with Referer
  `<base>/` (xfree page) → 404 — xfree behaviour preserved.
- `/static/pages-home-page-D0wLGFPc.js` + `/static/logo-short-red-B4JBNzaw.svg`
  with Referer /red/ → 200. `/red/static/common-DD3Zzbnh.js` → 200.
- Pill wrapper `position:relative;z-index:2147483647` present in the
  served /red/ shell.

## Live verification (Railway, after deploy — commit 747720b0, 3.23 live)
- (a) `X-Proxy-Version: 3.23`, /health 200.
- (b) Real-browser (Playwright headless Chromium, mobile UA) load of
  /red/: **#root renders within 5 s** — rootLen 85,881 (was 0 for 30 s
  before the fix), 46 links, 27 images, 1 video; header + logo + "For
  You"/"Trending" feed with real gifs visible; **0 failed requests,
  0 slow requests**. Only console errors: CookieYes URL-mismatch
  (expected — banner won't show; pre-existing) and the Partytown
  service-worker 404 (`/~partytown/partytown-sw.js`, GTM worker never
  registers; harmless, pre-existing).
- (c) /redapi/v2/auth/temporary 200 + token (0.58 s), feed search 200
  (30 KB, real gifs; one run took 6.6 s — slow but working).
- (d) /tik/ 200, xfree / 200 with both pills, xfree video Range 206,
  `/dub/gemini-status` configured:true.
- (e) Redgifs media: mp4 Range 206 via /g/ (1.0 s); sd.m3u8 for a real
  feed gif 200 (1,019 B, 0.65 s) with segment URLs rewritten to /g/;
  .m4s segment fetch 200 with bytes (Range form returned 200, not 206
  — pre-existing /g/ relay behaviour, playback still gets the bytes;
  not chased in 3.23).
- (f) /static/common-DD3Zzbnh.js with Referer /red/ → 200 live;
  pill wrapper z-index present in the served /red/ shell.

## Test-environment notes (for the next builder)
- The system Chromium (/opt/meta-chromium/chrome) refuses to start
  directly ("Hatch WebGL domain policy is required"). Use Playwright's
  own `chromium-headless-shell` (installed in ~/.cache/ms-playwright).
  It downloads to /tmp by default and FAILS there — /tmp is a 512 MB
  tmpfs; set TMPDIR to a dir on /home before `npx playwright install`.
- The VM egress MITMs TLS (Hatch Sandbox Egress CA, in the system store
  but NOT in Chromium's root store) and the egress proxy allows
  unauthenticated CONNECT. Chromium needs `ignoreHTTPSErrors: true` in
  the Playwright context; curl/jsdom work as-is (system CA store).
  Chromium's direct connection to hatch-egress-proxy:3128 fails with
  ERR_TUNNEL_CONNECTION_FAILED while byte-identical traffic through a
  localhost TCP relay to the same proxy works — launch Playwright with
  `proxy: { server: "http://127.0.0.1:3129" }` and relay.js running.
  Test scripts live in ~/tmp-pw/redtest/ (pw.js, pw2.js, pw3.js, relay.js).
- jsdom does NOT execute `<script type="module">` — a jsdom run showing
  an empty #root proves nothing about module loading; use Playwright.
