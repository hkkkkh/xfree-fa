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
- Live (Railway, after deploy): _TO BE FILLED after push_.

## Notes
- The .m4s full GET without Referer/Range 403s at media.redgifs.com;
  with Range -> 206, with Referer -> 200. Players fetch BYTERANGE,
  so playback is unaffected (proved: first .m4s Range 206, 122 KB).
- Red for-you 401 is by API design (temp tokens cannot use it).
