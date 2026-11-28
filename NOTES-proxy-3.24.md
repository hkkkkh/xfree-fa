# Proxy 3.24 — playback/switching still slow on the weak line (bytes + round trips)

Date: 2026-11-29. Railway EU West. No APK change.

## Symptom
User (2026-11-29 ~00:58): "بازم سرعت اجرا وپخش خیلی ضعیف" — execution
and playback still very slow, after 3.22 (tik feed/video fixed) and 3.23
(redgifs renders). Line: 5.3 Mbps down via VPN (660 KB/s hard ceiling).
Job: cut BYTES and round trips per switch/play.

## Measurement (live proxy, VM — before 3.24)
Wire sizes are gzipped where the client sends Accept-Encoding: gzip
(the phone's browser always does; homepage 480 KB raw -> 124 KB gz,
tik feed 396 KB raw -> 61 KB gz).

| stage | size (wire) | time (VM) |
|---|---|---|
| xfree / shell | 124 KB gz | 0.74 s |
| xfree /api/rs/homepage feed | 66 KB (30 posts) | 0.71 s |
| xfree thumb (small PNG) | 143 KB | 1.08 s (1st fetch 502, repeat 200) |
| xfree /lite master (cold, after deploy) | 215 B | **4.65 s** |
| xfree /lite first 240p segment | 124 KB | 0.75 s |
| tik / shell | 8.8 KB gz | 0.70 s |
| tik 789 chunk | 12 KB gz | 0.66 s |
| tik feed (60 s cache HIT) | 61 KB gz | 0.53 s |
| tik poster via /tik/api/img | 124 KB | 0.79 s |
| tik sd mp4 Range 1 MB via /tikm | 1 MB | 1.93 s |
| red / shell | 14 KB | 0.46 s |
| red common/vendor/react-runtime chunks | 54/34/68 KB gz | 0.61/0.88/0.59 s |
| red auth /v2/auth/temporary | ~1 KB | 0.58-0.85 s |
| red feed search | 66 KB (15 gifs) | 0.97 s (one run 6.6 s) |
| red poster mobile.jpg via /g/ | 39 KB | 0.55 s |
| red sd mp4 Range 1 MB via /g/ | 1 MB | 1.22 s |
| red sd.m3u8 + first .m4s Range | 1 KB + 122 KB | 0.75 s + 0.67 s |

What dominates a switch + first play on a 660 KB/s line:
1. Sequential round trips (shell -> chunks -> auth/feed -> poster -> video),
   each ~0.5-0.9 s TTFB from the VM, worse from the phone via VPN.
2. First video bytes: tik/red sd clip ~1.4 MB total (~1 Mbps, already the
   light rendition); first 1 MB Range ~1.5 s transfer on the phone line.
3. xfree lite master 4.65 s cold — every deploy wipes the ephemeral
   /lite/ disk cache, so the first play after a deploy re-transcodes.
4. Posters re-downloaded on EVERY switch: /g/ sent NO Cache-Control at
   all (red posters 39 KB x ~15 per feed view), while /tik/api/img
   already sends `public, max-age=604800` from upstream.
5. Red auth 0.6-0.85 s on EVERY red switch (SPA mounts fresh each time).
6. xfree thumb 502'd once live, then 200'd on repeat (transient upstream).

## Fixes (proxy/app.py only, PROXY_VERSION 3.23 -> 3.24)
- **Client caching for /g/ images** (`handle_host_relay`): image/*
  responses with no upstream Cache-Control now get
  `Cache-Control: public, max-age=86400`. Posters/thumbnails are
  content-addressed and immutable. Repeat switches serve them from
  the phone's own cache: 0 bytes, 0 requests.
- **Server-side RAM media cache** (`_MEDIA_CACHE`, TTL 3600, cap 400
  entries / 40 MB, oldest-quarter eviction): anonymous GET, no Range,
  200, image/*, <= 512 KB, in `handle_host_relay` (covers /g/ and
  /tikm/). Saves the upstream fetch (~0.2-0.4 s each) when the phone
  cache is cold. Separate from _RP_CACHE so images never evict page
  caches. `X-Proxy-Cache: HIT/MISS` on those responses.
- **Redgifs auth token cache** (`handle_red_proxy`): GET
  /v2/auth/temporary, anonymous only, cached 3600 s via the existing
  _RP_CACHE. Temp tokens are valid ~24 h and IP-bound to this proxy's
  egress IP, so one cached token serves every switch for an hour.
  Saves ~0.7 s per redgifs switch.
- **Forward X-Session-Id** (`handle_red_proxy`): the SPA sends it on
  getForYou / getTrendingFeed / niche calls; the proxy dropped it.
  (Note: /v2/feeds/for-you still 401s `UserTokenRequired` for temp
  tokens — that endpoint needs a user login by API design, not a
  missing header; the SPA falls back to other feeds.)
- **Thumbnail retry** (`handle_binary` image/static branch): one retry
  after 0.3 s on exception or upstream 5xx (video path already had
  its own retry loop).
- **Lite warmup** (`_warmup_loop`): after warming the homepage, fetch
  /api/rs/homepage and `ensure_job()` the first 2 media names
  (non-blocking; worker transcodes in background), so the first play
  after a deploy no longer waits ~4.7 s for the first segment.

## NOT done (measured reason)
- **No HLS transcode for tik/red clips.** sd clips are already the
  light rendition (~1 Mbps, 1-4 MB). A 360p transcode saves only
  ~1.5x bytes, 240p ~2.7x at visible quality loss, with NO ABR
  upgrade path in the sites' own players (tik chunk 789 has no m3u8
  support at all; the player would be stuck at 240p). Per-clip
  ffmpeg (2-5 s) + CPU + disk on the 0.1-CPU instance, and the first
  play of any clip still uses the original (job not ready). Redgifs
  already serves its own HLS (.m3u8 + .m4s via /g/, Range 206).
  The cache fixes above cut more bytes per switch with no new
  failure modes.

## Preserved (3.22/3.23, re-verified live)
- Feed JSON sd/hd/poster stay RAW media.redgifs.com URLs
  (media.tik-porn.com 403s rewritten ones).
- /static/ Referer routing for /red/ still works.
- Switch pills stay next to the site logo.

## Verification
- Local (proxy on :18099, RAILWAY_PUBLIC_DOMAIN set): py_compile OK;
  /g/ poster 1st MISS + `Cache-Control: public, max-age=86400`, 2nd
  HIT, different image MISS; red auth 1st MISS, 2nd HIT, same token;
  /tik/ 200, /red/ 200, X-Proxy-Version 3.24; lite-status ffmpeg
  true. (Local `/` 502 is a VM-egress artifact: xfree.com returns
  403 Cloudflare from this VM; live Railway serves / 200.)
- Live (Railway, after deploy — commit 13e43045, 3.24 live):
  X-Proxy-Version 3.24; /g/ poster 1st MISS + Cache-Control, 2nd HIT;
  red auth 1st MISS, 2nd HIT, same token; /red/ 200, /tik/ 200, xfree /
  200 with pills, video Range 206, gemini-status configured:true;
  /static/ Referer routing 200 (3.23 preserved); lite-status showed
  the warmup already transcoded 2 jobs to "done" (~3.4-3.8 MB each);
  lite master for a warmed video 200 in 0.58 s (was 4.65 s cold).
- Live (Railway, relay amendments — commit cbfc80b2, still 3.24):
  hls.js config present in served xfree page (startLevel:0 found);
  WebP live: 1st jpeg 39 KB MISS -> 2nd image/webp 17,608 B + ETag,
  HIT; clip pre-warm live: top feed clip Range served from disk,
  X-Clip-Cache: HIT, Content-Range bytes 0-1048575/1362610; red auth
  MISS -> HIT; red /v2/feeds/modules WITH X-Session-Id -> 200 in
  0.54 s (was 401 without it — see follow-up below); regression:
  / /tik/ /red/ 200, red static Referer 200, gemini configured:true.
- TTFF re-run post-deploy (same harness, throttled): tik cold 5.2 s
  (was 5.9), warm 3.7 s (was 4.7); red cold 7.4 s (was 6.7 — single
  run, upstream variance dominates), warm 4.5 s (was 6.1). Targets
  (warm <1.5 s, cold <3 s) still NOT met: a switch's first video MB
  alone needs ~1.5 s of transfer on a 660 KB/s line plus ~1 s of
  sequential round trips. The relay items cut ~1-1.6 s off warm
  switches; the remaining floor is the line itself.

## Follow-up (found in verification, NOT implemented)
- Red /v2/feeds/modules still 401s in the real browser run even
  after the X-Session-Id forward. Proved by isolation: token only
  (no session id) -> 200; session id only -> 401; neither -> 401.
  So the browser's 401 is a missing-Authorization race (the SPA
  calls modules before auth completes), NOT a missing session id.
  Possible proxy-side fix: attach the cached temp token to /redapi/
  calls that arrive without Authorization (the token is anonymous,
  IP-bound, shared — the SPA would hold an equivalent one a moment
  later). NOT done: it changes auth behaviour and was not in the
  relay brief; needs an explicit decision. Cost of the 401 today:
  one wasted ~0.6-0.9 s round trip per red load; the SPA recovers
  (feed renders, video plays).

## Notes
- The .m4s full GET without Referer/Range 403s at media.redgifs.com;
  with Range -> 206, with Referer -> 200. Players fetch BYTERANGE,
  so playback is unaffected (proved: first .m4s Range 206, 122 KB).
- Red for-you 401 is by API design (temp tokens cannot use it).

## Relay round (2026-11-29 ~01:00, folded into 3.24 — same version)
Both AIs answered the speed text. Answers to ChatGPT's 3 questions (record):
(1) player is the app's WebView + injected hls.js 1.5.13 light (native
HLS if supported) — NOT ExoPlayer/Media3; (2) yes, ONE proxy domain,
three path prefixes (/ , /tik/, /red/); (3) the user sees ALL THREE:
first frame late, switching slow, buffering during playback.

### Implemented (genuinely new)
1. **hls.js start policy** (`proxy/hls.py` LITE_PLAYER_JS): was
   `{maxBufferLength:30, retries}` only; now
   `{startLevel:0, autoStartLoad:true, capLevelToPlayerSize:true,
   maxBufferLength:12, maxMaxBufferLength:20, retries}`. Master
   playlist verified ascending 240/360/480 (BANDWIDTH 464k/814k/
   1296k), so startLevel 0 = 240p; hls.js ABR steps up/down from
   there (360p after buffer stabilises, 480p only if measured
   capacity allows).
2. **Tik clip pre-warm** (`proxy/app.py`): when a tik feed is served
   (HIT or fresh), a background thread downloads the top 3 sd clips
   fully (<= 5 MB each) into /tmp/clip-cache (200 MB LRU cap).
   /tikm Range requests serve from disk when the whole requested
   range is cached (`X-Clip-Cache: HIT`, correct Content-Range);
   anything else falls through to upstream. Raw media.redgifs.com
   URLs only (rewritten /g/ URLs 403 — 3.22 rule respected).
   Local proof: 3 clips cached (0.59/1.01/1.36 MB), Range 0-1 MB
   served from disk, Content-Range bytes 0-1048575/1362610.
3. **Posters -> WebP q70** (`proxy/app.py`, `handle_host_relay`):
   measured 39 KB jpg -> 17.5 KB webp (2.2x), 124 KB jpg -> 49 KB
   webp (2.5x). Conversion runs in a background thread (never blocks
   serving); the variant is served only once cached, with ETag +
   Last-Modified + `Cache-Control: public, max-age=86400`, and 304
   on If-None-Match. Clients without `image/webp` in Accept still
   get the original. Local proof: 2nd fetch webp 17.5 KB, 3rd with
   If-None-Match -> 304, non-webp client -> jpeg. (Bug found in
   testing: ffmpeg cannot infer the format from a `.tmp` output
   name — added explicit `-f webp`.)

### Measured (not built)
4. **Connection occupancy** (Playwright, throttled 660 KB/s + 150 ms
   RTT): fetch /tik/ took 334 ms idle vs 465 ms while an xfree video
   played (readyState 4, t=2.71 s). The +131 ms is the shared
   660 KB/s line, not connection exhaustion: Chrome has 5 other
   connections free, and the pool never queues (MAX_PER_HOST = 6,
   ephemeral connection when busy). NO semaphore added.
5. **IDR keyframes** (local ffmpeg, hls.py command shape): every
   segment's first frame is key_frame=1 (4 s and 6 s variants).
   Aligned GOP confirmed, not assumed.
6. **TTFF T1 (switch tap) -> T9 (first frame), Playwright, throttled
   660 KB/s + 150 ms RTT, live 3.24 BEFORE the relay amendments**
   (so these are the baseline to beat after deploy):
   tik cold 5.9 s / warm 4.7 s; red cold 6.7 s / warm 6.1 s (blob:
   HLS); xfree cold 11.2 s / warm 10.6 s (includes homepage load +
   thumbnail click; warm figure polluted by autoplay during the
   1.5 s post-click wait — first frame likely earlier). Targets
   (warm <1.5 s, cold <3 s, cached switch <1 s) are NOT met: the
   video's first MB alone needs ~1.5 s of transfer on this line,
   plus ~1 s of sequential round trips. Post-deploy re-run will
   measure the relay items' effect (clip pre-warm + webp + auth
   cache). Notable non-blockers seen: one tik poster 403 (a
   proxy-rewritten URL fed into /tik/api/img — same class as 3.22,
   one poster only), red /v2/feeds/modules 401 on every load
   (re-check after the X-Session-Id forward is live; may be a
   user-token requirement like for-you), ad/tracker aborts.
7. **Transcode short clips — verdict: NO.** Criteria applied:
   tik sd clip 1.36 MB @ ~1 Mbps, 11 s; line 5.3 Mbps (bitrate does
   NOT exceed the line); TTFF dominated by TTFB + sequential round
   trips, not clip bytes; repeat plays are now covered by the clip
   disk cache (item 2) with no quality loss. A 360p transcode would
   save only ~1.5x bytes, 240p ~2.7x at visible quality loss with
   NO ABR upgrade path in the sites' own players.
8. **Segment length 6-8 s — verdict: KEEP 4 s.** Local test, 11 s
   clip: 4 s -> 3 segments, 477 KB; 6 s -> 2 segments, 481 KB
   (same bytes). First segment ready ~0.5 s later with 6 s GOP,
   ABR switching coarser, request-count saving (85 -> 57 over a
   337 s video) is backgrounded/pipelined by hls.js, not on the
   TTFF path.

### NOT done (already done or useless)
- faststart MP4 (since 3.19); 240p default start (already lowest);
  Caddy/HTTP2 front layer (Railway edge already terminates TLS +
  HTTP/2); MTU/MSS clamp (no access on managed host); gzip-9
  precompression of statics (upstream gzip already forwarded);
  server-region move (needs the user's VPN exit location, unknown).
