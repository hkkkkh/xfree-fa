#!/usr/bin/env python3
"""XFreeFa proxy v3.1 — fast no-VPN backend for the Persian XFree app.

v3.2 (2026-11-22):
  * GOOGLE LOGIN FIX: googleURL/appleURL (the OAuth redirect_uri
    the "Continue with Google/Apple" button sends) are NEVER
    rewritten to the proxy origin. v3.1 rewrote them, so Google
    rejected login with 400 redirect_uri_mismatch — proved live:
    the proxy redirect_uri 302s to Google's /signin/oauth/error
    (redirect_uri_mismatch, naming the proxy URL); the
    www.xfree.com redirect_uri 302s to the Google sign-in page.
    The callback itself still lands on the proxy (the /g/ relay
    rewrites Google's Location to proxy-relative, and the app
    intercepts any direct navigation there), so the callback
    page stays same-origin and its postMessage reaches the login
    modal (cross-origin messages are ignored by the modal).
  * SPEED: pool acquire no longer spins up to 5s waiting for a
    free slot under a ~30-request burst — an ephemeral connection
    is opened at once instead (a fresh TLS handshake ~0.4s beats
    waiting seconds). Video streaming chunks 1 MB -> 2 MB
    (fewer write syscalls on the 0.1-CPU free instance). The
    server was already threaded (ThreadingHTTPServer, backlog
    128) — verified, no change needed there.
  * APP (WebActivity.java): video detail pages prefetch the first
    1 MB (unmetered networks only) and serve it from memory when
    the player asks; OAuth callback navigations are intercepted
    to the proxy; the login popup uses the same intercepting
    client as the main WebView, so its cookies flow back.

v3.1 (2026-11-22):
  * MOBILE LAYOUT: the proxy used to fetch the site with a DESKTOP
    Chrome UA, so the site served its DESKTOP layout (no hamburger,
    no mobile bottom nav, no top carousel, wide grid) — the app on a
    phone showed a different site than the user's browser. Now the
    client's real User-Agent is forwarded (mobile WebView UA), so the
    site serves its MOBILE layout. Page cache is keyed by UA class.
  * VIDEO: Range streams now use the pooled keep-alive connection to
    cdn.xfree.com (was: a fresh TLS handshake per Range request via
    urllib) with 1 MB chunks (was 256 KB).
  * GOOGLE/APPLE LOGIN: all OAuth/asset hosts are relayed under /g/
    (accounts.google.com, oauth2.googleapis.com, apis.google.com,
    ssl/fonts.gstatic.com, translate.google.com, appleid.*, ...)
    because they load DIRECT in the WebView and are filtered in Iran.
  * PERSIAN UI: the site has NO fa locale (11 languages: en/de/es/
    fr/it/pt/cs/pl/ko/ja/zh — verified via /api/settings), so the
    Persian screen in the user's browser is Chrome's page
    translation. The proxy now injects Google Translate Element
    (auto fa) into HTML pages, so the app shows the site in Persian
    like the user's translated browser view.
  * /upload 404 and /settings 302->/login are the SITE's own answers
    for anonymous users, not proxy gaps (verified live).


Runs on Render free tier or Railway trial (or anywhere with
Python 3, zero dependencies — only the standard library, so
there is nothing to pip-install).

Why this exists: xfree.com / thumbs.xfree.com / cdn.xfree.com are filtered
in Iran, so the phone cannot reach them directly with VPN off. The phone
talks ONLY to this service and this service — running
outside Iran — fetches the bytes and streams them back.

v3.19 (2026-11-28) — WEAK-LINE PLAYBACK + SPEED (transcode-once HLS):
  NEW proxy/hls.py: one ffmpeg invocation per video (first request)
  produces 3 HLS renditions (240p ~300k, 360p ~600k, 480p ~1000k;
  H.264 + AAC, 4 s segments, aligned GOP, EVENT playlists) + a
  progressive 360p MP4 (faststart). Cache on the ephemeral disk,
  LRU, 700 MB cap (~1 GB Railway free disk). One transcode at a
  time (FIFO queue); a queued video falls back to the original mp4
  for that play. Served at /lite/<name>/master.m3u8 (+ media
  playlists, .ts segments, 360.mp4) and /lite-status (JSON diag).
  The video page gets an injected player script (xfree HTML only):
  native HLS if supported, else hls.js 1.5.13 light (pinned,
  served as /hls.js, 296 KB, cached); video.currentSrc is kept on
  the ORIGINAL mp4 URL so the subtitle engine keeps working;
  fallback chain HLS -> light 360p MP4 -> original mp4. ffmpeg
  added to the Dockerfile (apt-get, bookworm 5.1).
  SPEED KNOBS MEASURED AND REJECTED (see NOTES-proxy-3.19.md):
  pool 6 -> 12 (browser opens max 6/host; pool already matches),
  TCP_NODELAY (local TTFB already <1 ms; live TTFB is 0.5 s of
  network RTT), VIDEO_CHUNK 1 MB -> 64 KB (first-byte saving
  ~50 ms, costs 16x syscalls), Brotli (not in stdlib), immutable
  headers (upstream already sends max-age=31536000), parallel
  Range prefetch (unneeded once light renditions exist), request
  collapsing (single user, no concurrency to collapse).

v3.18 (2026-11-28) — THIRD SITE, NO APP INSTALL:
  redgifs.com joins through the proxy only: /red/ reverse-proxies
  www.redgifs.com (React SPA) and /redapi/ reverse-proxies
  api.redgifs.com (the v2 API incl. the IP-bound
  v2/auth/temporary token flow and /v2/gifs/<id>/<q>.m3u8 HLS).
  Routing token request + API calls through this one proxy keeps
  them on a single egress IP (the token is IP-bound — WrongSender
  otherwise). Media files go through the /g/ relay. The switch
  pill now shows TWO pills (the other two sites) on every page.
  .m3u8 playlists are rewritten (mpegurl added to the rewriteable
  content types) so HLS segment URLs stay on the proxy.

v3.17 (2026-11-28) — SECOND SITE, NO APP INSTALL:
  tik-porn.com joins the app through the proxy only, so the
  already-installed v3.17 app gets it with no reinstall: /tik/
  reverse-proxies tik-porn.com (Next.js RedGifs client — feed via
  its own /api/proxy, /api/img, /api/candy-video routes) and /tikm/
  reverse-proxies its video host media.tik-porn.com
  (/api/video?url=<redgifs mp4>, Range 206 verified live; real
  clips ~4 MB). A small fixed top-left pill is injected into the
  HTML the proxy serves: «تیک‌پورن» -> /tik/ on xfree pages,
  «ایکس‌فری» -> / on tik-porn pages. RedGifs poster/avatar images
  go through the /g/ relay. Tik-porn's /api/proxy rate-limits
  this VM's rotating datacenter IP (_ratelimited:true) — whether
  Railway's egress IP is also limited is only provable live.

v3.0 SPEED (measured 2026-11-22, warm proxy):
  BEFORE:  / 2.44s (568 KB uncompressed), /playlist 1.23s, /search 1.80s,
           /_nuxt/ bundle 0.8-1.15s EACH, thumb 0.68s. Every request did
           a fresh TCP+TLS handshake to upstream (urllib opens a new
           connection per request) and upstream sent pages uncompressed.
  AFTER:   keep-alive connection pool (up to 6 reused TLS connections per
           upstream host), upstream gzip (568 KB page -> ~130 KB on the
           wire), in-memory cache for anonymous HTML pages (300s, v3.16:
           was 120s — shorter than the warmup interval, so the homepage
           expired mid-cycle) and
           /_nuxt/ assets (86400s, v3.16: was 3600s; hashed names are
           immutable), Jina removed from the hot path
           (it was unreachable from Render and wasted time on every
           API JSON body >= 1000 bytes — looks_like_page() is False for
           JSON, so the old code fired a doomed Jina fetch on API calls).
           First byte of a cached homepage is served from memory.

Endpoints (all GET unless noted):
  /health            -> "ok" (light wake probe; root / is the site now)
  /                  reverse proxy: the real xfree.com homepage
  /page?path=/...    site page HTML, direct-first with Jina fallback
                     (legacy; the app uses the reverse proxy now)
  /img?u=<url>       thumbnail from thumbs.xfree.com (pooled, cached headers)
  /static?u=<url>    static.xfree.com asset; .js/.css come from the FAST
                     www.xfree.com /_nuxt/ path instead (static host is
                     ~25s/file from Render's IP, www is ~0.8s)
  /video?u=<mp4 url> video from cdn.xfree.com, streamed, HTTP Range
                     passthrough (206) so seeking/resume work
  /x-scraper/<path>  relay to scraper.xfree.com (site's scraper API —
                     the Nuxt config points the browser straight at
                     scraper.xfree.com, which is filtered in Iran)
  /x-upload/<path>   relay to upload.xfree.com/media-api (video upload —
                     same leak: the site POSTs uploads there directly)
  /* (any other path) reverse proxy for the whole site:
                     GET /_nuxt/..., /api/..., /video?id=..., /playlist,
                     /search, /<username> ... forwarded to
                     https://www.xfree.com + path, Cookie / apiversion /
                     Set-Cookie forwarded, absolute www/thumbs/cdn/
                     static/scraper/upload URLs rewritten to this proxy,
                     redirects rewritten to this origin. POSTs to /api/*
                     forwarded the same way (login, follow, ...).
  POST /auth         JSON relay for login/signup (v2.4, unchanged)
  GET  /auth?url=... cookie-authenticated GET relay (v2.4, unchanged)
  POST /upload?url=<upload host> raw multipart relay (v2.3, unchanged)
  GET  /diag?url=... diagnostic only (upstream status/headers)

Security: only these hosts are allowed (anything else -> 403), so the
proxy cannot be abused as an open proxy:
  thumbs.xfree.com, cdn.xfree.com, www.xfree.com, xfree.com,
  static.xfree.com, scraper.xfree.com, upload.xfree.com, r.jina.ai

Limits (honest): Render free sleeps after ~15 min idle; the first
request after sleep takes ~30-60s to wake the service (the app loads
the site immediately and auto-retries; the keep-alive cron pings every
12 min 07:00-23:00 Tehran, so daytime opens are warm). Render free also
has monthly hours/bandwidth limits — fine for personal use.
"""

import gzip
import hashlib
import http.client
import json
import os
import re
import subprocess
import threading
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import dub as dub_mod  # v3.2: live Persian dubbing (stdlib only, no keys)
import hls as hls_mod  # v3.19: transcode-once HLS light renditions

ALLOWED_HOSTS = {
    "thumbs.xfree.com",
    "cdn.xfree.com",
    "www.xfree.com",
    "xfree.com",
    "static.xfree.com",
    "scraper.xfree.com",
    "upload.xfree.com",
    "r.jina.ai",
}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# v3.1: fallback UA when the client sends none — the user's phone
# (Redmi Note 13, mobile Chrome). The proxy forwards the CLIENT's
# real UA whenever one is present (see Handler.client_ua).
MOBILE_UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Note 13) "
             "AppleWebKit/537.36 (KHTML, like Gecko) "
             "Chrome/131.0.0.0 Mobile Safari/537.36")

# v3.1: external hosts the site (and its login flows) call DIRECTLY
# in the browser. They are filtered in Iran, so the proxy relays
# them under /g/<host>/<path> and rewrites their URLs in pages.
RELAY_HOSTS = {
    "accounts.google.com", "oauth2.googleapis.com",
    "www.googleapis.com", "apis.google.com",
    "ssl.gstatic.com", "fonts.gstatic.com",
    "www.google.com", "lh3.googleusercontent.com",
    "translate.google.com", "translate.googleapis.com",
    "www.googletagmanager.com", "challenges.cloudflare.com",
    "appleid.cdn-apple.com", "appleid.apple.com", "idmsa.apple.com",
    "content.xfree.com", "mtm.ntl.cloud",
    # v3.17: tik-porn.com poster/avatar images live on RedGifs
    # hosts (media.redgifs.com, userpic.redgifs.com) — the page
    # <img>s them directly, so they are relayed under /g/ too.
    "media.redgifs.com", "userpic.redgifs.com",
}

# v3.6: Google Translate Element injection REMOVED (user correction
# 2026-11-22, screenshot 1000300657): it produced the Chrome
# translate bar/popup the user rejected — subtitles must be the
# bottom-of-video caption overlay only, never page translation.
# The site now shows in its own language; Persian comes only from
# the subtitle overlay. The constant is kept as an empty string so
# old references fail loudly instead of silently reappearing.
TRANSLATE_INJECT = ""

PROXY_VERSION = "3.25"
# v3.12: PROXY_BASE is now the FALLBACK public base only. The live
# base is derived per request from the Host header (_own_base), so
# the same code serves correct self-URLs on Render AND Railway
# without any hardcoded host. PROXY_BASE is used only when the
# Host header is missing or unusable.
PROXY_BASE = "https://xfree-fa-proxy.onrender.com"


def _is_loopback_or_private(host):
    """True when a hostname is loopback or RFC1918-private (never a
    public client origin). Used so an internal fetch can never
    poison rewritten pages with a loopback base (see _own_base)."""
    h = (host or "").lower()
    if h in ("localhost", "::1", "[::1]") or h.startswith("127."):
        return True
    parts = h.split(".")
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        a, b = int(parts[0]), int(parts[1])
        if a == 10 or (a == 172 and 16 <= b <= 31) \
                or (a == 192 and b == 168):
            return True
    return False


def _public_base():
    """This proxy's PUBLIC base URL for absolute-URL rewrites,
    from the environment first: Railway sets RAILWAY_PUBLIC_DOMAIN
    and Render sets RENDER_EXTERNAL_HOSTNAME automatically.
    Falls back to the live Railway host, then the legacy
    PROXY_BASE. Never returns a loopback/private host."""
    for _var in ("RAILWAY_PUBLIC_DOMAIN", "RENDER_EXTERNAL_HOSTNAME"):
        _host = (os.environ.get(_var) or "").strip()
        if _host and re.fullmatch(r"[A-Za-z0-9.-]+", _host) \
                and "." in _host and not _is_loopback_or_private(_host):
            return "https://" + _host
    # Last resort: the live Railway public host (the service's
    # stable public URL; the env vars above are authoritative
    # when present), then the legacy PROXY_BASE.
    return "https://xfree-fa-proxy-production.up.railway.app"

# v3.2: every spelling of the two OAuth callback URLs that can
# appear in served HTML/JS/JSON, with a placeholder each.
# googleURL/appleURL in the site's Nuxt state ARE these URLs — the
# redirect_uri the "Continue with Google/Apple" button sends to
# Google/Apple. They must stay exactly
# https://www.xfree.com/api/external/<google|apple> (registered in
# xfree.com's OAuth clients). Longest/most specific forms first:
# the "//..." form is a substring of the "https://..." form, so
# protecting the full form first keeps protocol-relative hits real.
_OAUTH_CALLBACK_PROTECT = [
    ("https://www.xfree.com/api/external/google",
     "__XF_OAUTH_GOOGLE_CB__"),
    ("https://www.xfree.com/api/external/apple",
     "__XF_OAUTH_APPLE_CB__"),
    ("http://www.xfree.com/api/external/google",
     "__XF_OAUTH_GOOGLE_CB_HTTP__"),
    ("http://www.xfree.com/api/external/apple",
     "__XF_OAUTH_APPLE_CB_HTTP__"),
    ("//www.xfree.com/api/external/google",
     "__XF_OAUTH_GOOGLE_CB_PROTO__"),
    ("//www.xfree.com/api/external/apple",
     "__XF_OAUTH_APPLE_CB_PROTO__"),
    ("https:\\u002F\\u002Fwww.xfree.com\\u002Fapi\\u002Fexternal\\u002Fgoogle",
     "__XF_OAUTH_GOOGLE_CB_ESC__"),
    ("https:\\u002F\\u002Fwww.xfree.com\\u002Fapi\\u002Fexternal\\u002Fapple",
     "__XF_OAUTH_APPLE_CB_ESC__"),
    ("https:\\/\\/www.xfree.com\\/api\\/external\\/google",
     "__XF_OAUTH_GOOGLE_CB_SLASH__"),
    ("https:\\/\\/www.xfree.com\\/api\\/external\\/apple",
     "__XF_OAUTH_APPLE_CB_SLASH__"),
]

# v1.9: 900s TTL — the keep-alive pings /page every 12 min, so the
# cache must outlive the ping interval or the home page is cold again.
_PAGE_CACHE = {}  # (path, want_md) -> (body_bytes, content_type, at)
_PAGE_CACHE_TTL = 900
_PAGE_CACHE_LOCK = threading.Lock()

CHUNK = 2 * 1024 * 1024  # v3.2: 2 MB writes for video streaming
                      # (was 1 MB — fewer write syscalls per MB
                      # on the 0.1-CPU Render free instance)

# v3.10 (ChatGPT priority 1): video Range streams are written in
# 64 KB chunks — the first bytes reach the player ~0.05 s after
# the upstream responds instead of after a full 2 MB read, so a
# slow phone starts playback sooner. The body is NEVER read into
# memory whole: pool_stream + stream_response_pooled stream it.
VIDEO_CHUNK = 1024 * 1024  # v3.11: 1 MB streaming chunks (ChatGPT #5:
# log the browser's real Range sizes first — the VIDEO log line does
# that — then stream in 1-2 MB chunks. The browser's own Range
# requests are forwarded verbatim upstream and never re-chunked;
# this is only the proxy's read/write granularity. 1 MB halves the
# write syscalls vs 64 KB on the 0.1-CPU free instance, and the
# CDN->Render leg is fast enough that the first byte is not
# measurably later. Was 64 KB in v3.10, 2 MB in v3.1.)

# ----------------------------------------------------------------------
# v3.0: keep-alive upstream connection pool.
# The old code used urllib.request.urlopen() per request: every single
# subresource (15 JS bundles, dozens of thumbs) paid a fresh TCP+TLS
# handshake to upstream (~0.4-0.7s each on this host). A page load is
# ~30 upstream requests, so handshakes alone cost seconds. The pool
# keeps up to 6 reusable TLS connections per host (what browsers do);
# a reused connection answers in ~0.1-0.2s. Connections are NOT shared
# between threads: each pooled slot has its own lock.
# ----------------------------------------------------------------------
class ConnPool:
    MAX_PER_HOST = 6

    def __init__(self):
        self._guard = threading.Lock()
        self._pools = {}  # host -> list of [conn, lock]

    def _new_conn(self, host, timeout):
        """Direct TLS, unless this machine routes egress through an
        HTTP proxy (https_proxy env — this dev VM does; Render does
        not). http.client ignores env proxies, unlike urllib, so
        tunnel explicitly with CONNECT; the tunnel itself is
        keep-alive, so pooling still works through it."""
        proxy = (os.environ.get("https_proxy")
                 or os.environ.get("HTTPS_PROXY") or "")
        if proxy:
            p = urllib.parse.urlparse(proxy)
            if p.scheme in ("http", "https") and p.hostname:
                # HTTPSConnection (not HTTPConnection): connect() does
                # the CONNECT tunnel AND then wraps the socket in TLS.
                # Plain HTTPConnection would send HTTP to port 443
                # ("plain HTTP request was sent to HTTPS port").
                conn = http.client.HTTPSConnection(
                    p.hostname, p.port or 3128, timeout=timeout)
                headers = {}
                if p.username:
                    import base64
                    cred = base64.b64encode(
                        ("%s:%s" % (
                            urllib.parse.unquote(p.username),
                            urllib.parse.unquote(p.password or ""))).encode()
                    ).decode()
                    headers["Proxy-Authorization"] = "Basic " + cred
                conn.set_tunnel(host, 443, headers=headers)
                return conn
        return http.client.HTTPSConnection(host, timeout=timeout)

    def acquire(self, host, timeout):
        """Return (conn, slot). slot is None for an ephemeral conn
        (created when all pooled slots are busy — closed after use).
        v3.2: NO 5s spin waiting for a free slot. A page load fires
        ~30 parallel subrequests against 6 pooled slots, so most
        requests used to poll for up to 5s before getting an
        ephemeral connection — a fresh TLS handshake (~0.4s) is
        far cheaper than waiting seconds for a pooled slot."""
        with self._guard:
            pool = self._pools.setdefault(host, [])
            for slot in pool:
                if slot[1].acquire(blocking=False):
                    return slot[0], slot
            if len(pool) < self.MAX_PER_HOST:
                conn = self._new_conn(host, timeout)
                lock = threading.Lock()
                lock.acquire()
                slot = [conn, lock]
                pool.append(slot)
                return conn, slot
        return self._new_conn(host, timeout), None

    def release(self, host, conn, slot, broken=False):
        if slot is None:
            try:
                conn.close()
            except Exception:
                pass
            return
        if broken:
            try:
                conn.close()
            except Exception:
                pass
            with self._guard:
                pool = self._pools.get(host, [])
                if slot in pool:
                    pool.remove(slot)
            try:
                slot[1].release()
            except Exception:
                pass
            return
        try:
            slot[1].release()
        except Exception:
            pass


POOL = ConnPool()


def _header_get(headers, name):
    """Case-insensitive lookup in a [(name, value)] list. Returns ''."""
    low = name.lower()
    for k, v in headers:
        if k.lower() == low:
            return v
    return ""


def _header_all(headers, name):
    low = name.lower()
    return [v for k, v in headers if k.lower() == low]


def pool_request(host, method, path, headers, body=None, timeout=15):
    """One upstream request over a pooled keep-alive connection.
    Returns (status, [(name, value), ...], body_bytes). Upstream gzip
    is requested and transparently decompressed (the old code fetched
    pages uncompressed: 568 KB per homepage). Retries once on a stale
    pooled connection (server closed it while idle)."""
    headers = dict(headers)
    headers.setdefault("Accept-Encoding", "gzip")
    last_exc = None
    for _attempt in range(2):
        conn, slot = POOL.acquire(host, timeout)
        try:
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            status = resp.status
            hdrs = resp.getheaders()
            POOL.release(host, conn, slot)
            enc = _header_get(hdrs, "Content-Encoding")
            if enc == "gzip" and data:
                try:
                    data = gzip.decompress(data)
                except Exception:
                    pass
                hdrs = [(k, v) for k, v in hdrs
                        if k.lower() != "content-encoding"]
                hdrs = [(k, v) for k, v in hdrs
                        if k.lower() != "content-length"]
                hdrs.append(("Content-Length", str(len(data))))
            elif enc == "deflate" and data:
                try:
                    import zlib
                    data = zlib.decompress(data)
                except Exception:
                    pass
                hdrs = [(k, v) for k, v in hdrs
                        if k.lower() not in ("content-encoding",
                                             "content-length")]
                hdrs.append(("Content-Length", str(len(data))))
            return status, hdrs, data
        except Exception as exc:  # stale pooled conn, reset, timeout...
            last_exc = exc
            POOL.release(host, conn, slot, broken=True)
    raise last_exc


def pool_stream(host, method, path, headers, timeout=30):
    """Like pool_request but STREAMING: returns
    (status, headers, resp, token). The caller streams resp.read()
    itself and then calls release_stream(token, broken=...).
    Video Range requests used to open a FRESH TLS connection to
    cdn.xfree.com per request via urllib (0.4-0.7s handshake each,
    and the player fires many Range requests) — that was the video
    lag. A pooled connection answers in ~0.1s. Retries once on a
    stale pooled connection."""
    headers = dict(headers)
    headers["Accept-Encoding"] = "identity"  # never gzip video
    last_exc = None
    for _attempt in range(2):
        conn, slot = POOL.acquire(host, timeout)
        try:
            conn.request(method, path, headers=headers)
            resp = conn.getresponse()
            return resp.status, resp.getheaders(), resp, (host, conn, slot)
        except Exception as exc:
            last_exc = exc
            POOL.release(host, conn, slot, broken=True)
    raise last_exc


def release_stream(token, broken=False):
    host, conn, slot = token
    POOL.release(host, conn, slot, broken=broken)


# ----------------------------------------------------------------------
# v3.0: response cache for anonymous GETs.
# The homepage / playlist / search HTML is identical for every logged-out
# visitor and turns over slowly; serving it from memory makes the cold
# open ~instant once the proxy is awake. NEVER cached: anything with a
# Cookie (logged-in / session), POSTs, /api/rs/next (cursor), /api/user/me.
# ----------------------------------------------------------------------
_RP_CACHE = {}  # key -> (status, headers, body, at)
_RP_CACHE_LOCK = threading.Lock()
_RP_CACHE_RULES = [  # (path prefix / exact, ttl seconds)
    ("/_nuxt/", 86400),         # hashed filenames = immutable (v3.16: was 3600)
    ("/api/post/", 300),        # video metadata, near-static
    ("/api/tag/", 300),
    ("/api/playlist/", 300),
    ("/api/user/", 120),        # public profiles (not /api/user/me)
    ("/api/rs/homepage", 30),   # anonymous recommendation feed
]


def _cache_ttl(path):
    for prefix, ttl in _RP_CACHE_RULES:
        if path.startswith(prefix):
            return ttl
    return 0


def _cache_get(key):
    with _RP_CACHE_LOCK:
        hit = _RP_CACHE.get(key)
        if hit is not None and time.time() - hit[3] < hit[4]:
            return hit
        if hit is not None:
            del _RP_CACHE[key]
    return None


def _cache_put(key, status, headers, body, ttl):
    if ttl <= 0 or len(body) > 2 * 1024 * 1024:
        return
    # NEVER cache Set-Cookie: the homepage sets a per-visitor
    # anonymous JWT; caching it would hand every visitor the SAME
    # anonymous session.
    headers = [(k, v) for k, v in headers if k.lower() != "set-cookie"]
    with _RP_CACHE_LOCK:
        if len(_RP_CACHE) > 200:  # bound memory on a 512 MB instance
            _RP_CACHE.clear()
        _RP_CACHE[key] = (status, headers, body, time.time(), ttl)


# v3.25: redgifs temp-token attach for /redapi/ calls that arrive
# without Authorization. The SPA calls /v2/feeds/modules before its
# own auth completes and gets 401 (one wasted ~0.6-0.9 s round trip
# per red load). The temp token is anonymous and IP-bound to this
# proxy's egress IP, and the SPA would hold an equivalent token a
# moment later — attaching the proxy's cached token is safe. The
# token VALUE is never logged anywhere.
_RED_TOKEN_LOCK = threading.Lock()


def _red_temp_token():
    """Return the cached redgifs temp token (the `token` field of
    /v2/auth/temporary), fetching one first if none is cached.
    Returns None on any failure — the caller then passes the request
    through bare, exactly as before."""
    for cls in ("m", "d"):
        hit = _cache_get(("GET", "/redapi/v2/auth/temporary", cls))
        if hit is not None and hit[0] == 200:
            try:
                tok = json.loads(hit[2]).get("token")
            except Exception:
                tok = None
            if tok:
                return tok
    # Nothing cached: fetch one, single-flight via lock (re-check
    # inside the lock — another thread may have fetched it meanwhile).
    with _RED_TOKEN_LOCK:
        for cls in ("m", "d"):
            hit = _cache_get(("GET", "/redapi/v2/auth/temporary", cls))
            if hit is not None and hit[0] == 200:
                try:
                    tok = json.loads(hit[2]).get("token")
                except Exception:
                    tok = None
                if tok:
                    return tok
        try:
            status, resp_headers, body = pool_request(
                "api.redgifs.com", "GET", "/v2/auth/temporary",
                {"User-Agent": MOBILE_UA,
                 "Referer": "https://www.redgifs.com/",
                 "Origin": "https://www.redgifs.com"},
                timeout=15)
        except Exception:
            return None
        if status != 200:
            return None
        try:
            tok = json.loads(body).get("token")
        except Exception:
            return None
        if not tok:
            return None
        for cls in ("m", "d"):
            _cache_put(("GET", "/redapi/v2/auth/temporary", cls),
                       status, resp_headers, body, 3600)
        return tok


# v3.24: RAM cache for small public images served by
# handle_host_relay (/g/ posters/thumbnails/avatars, /tikm/).
# Separate from _RP_CACHE so image entries can never evict page
# caches (the 200-entry clear-all rule). Key: (host, target path
# + query). Only anonymous GETs, no Range, 200, image/*, <= 512 KB.
_MEDIA_CACHE = {}  # key -> (status, ctype, body, at)
_MEDIA_CACHE_LOCK = threading.Lock()
_MEDIA_CACHE_TTL = 3600
_MEDIA_CACHE_MAX_ENTRIES = 400
_MEDIA_CACHE_MAX_BYTES = 40 * 1024 * 1024


def _media_cache_get(key):
    with _MEDIA_CACHE_LOCK:
        hit = _MEDIA_CACHE.get(key)
        if hit is not None and time.time() - hit[3] < _MEDIA_CACHE_TTL:
            return hit[:3]
        if hit is not None:
            del _MEDIA_CACHE[key]
    return None


def _media_cache_put(key, status, ctype, body):
    with _MEDIA_CACHE_LOCK:
        total = sum(len(v[2]) for v in _MEDIA_CACHE.values())
        if len(_MEDIA_CACHE) >= _MEDIA_CACHE_MAX_ENTRIES \
                or total + len(body) > _MEDIA_CACHE_MAX_BYTES:
            # evict oldest quarter by insertion time
            old = sorted(_MEDIA_CACHE.items(),
                         key=lambda kv: kv[1][3])
            for k, _v in old[:max(1, len(old) // 4)]:
                del _MEDIA_CACHE[k]
        _MEDIA_CACHE[key] = (status, ctype, body, time.time())


# v3.24 (relay round): disk byte-cache for tik-porn clips.
# The player fetches the sd mp4 through /tikm/api/video?url=<raw>;
# the first Range pays the upstream fetch (~0.5-1 s TTFB) before a
# single byte flows. Pre-warming the top 3 feed clips into this
# cache lets the first Range serve from proxy disk instantly.
# Files are immutable per URL (content-addressed names). Cap 200 MB
# total / 5 MB per file, LRU by mtime. Range-aware: a request is
# served from disk only when the whole requested range is inside
# the cached file; anything else falls through to upstream.
CLIP_CACHE_DIR = os.environ.get("CLIP_CACHE_DIR", "/tmp/clip-cache")
CLIP_CACHE_CAP = 200 * 1024 * 1024
CLIP_CACHE_MAX_FILE = 5 * 1024 * 1024
_CLIP_WARMING = set()
_CLIP_WARMING_LOCK = threading.Lock()
_SD_RE = re.compile(r'"sd":"(https://media\.redgifs\.com/[^"]+)"')


def _clip_key(url):
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:24]


def _clip_path(url):
    return os.path.join(CLIP_CACHE_DIR, _clip_key(url) + ".mp4")


def _clip_evict():
    try:
        total = 0
        files = []
        for name in os.listdir(CLIP_CACHE_DIR):
            p = os.path.join(CLIP_CACHE_DIR, name)
            try:
                st = os.stat(p)
            except OSError:
                continue
            files.append((st.st_mtime, p, st.st_size))
            total += st.st_size
        for _mt, p, sz in sorted(files):
            if total <= CLIP_CACHE_CAP:
                break
            try:
                os.unlink(p)
            except OSError:
                pass
            total -= sz
    except OSError:
        pass


def _clip_download(url):
    """Download one clip fully (<= 5 MB) into the cache. Runs in a
    background thread; never blocks serving. Returns True on success."""
    try:
        path = _clip_path(url)
        if os.path.exists(path):
            return True
        with _CLIP_WARMING_LOCK:
            if url in _CLIP_WARMING:
                return False
            _CLIP_WARMING.add(url)
        try:
            os.makedirs(CLIP_CACHE_DIR, exist_ok=True)
            req = urllib.request.Request(url, headers={
                "User-Agent": ("Mozilla/5.0 (Linux; Android 13) "
                               "AppleWebKit/537.36 (KHTML, like Gecko) "
                               "Chrome/120.0 Mobile Safari/537.36")})
            with urllib.request.urlopen(req, timeout=30) as r:
                tmp = path + ".tmp"
                size = 0
                with open(tmp, "wb") as f:
                    while True:
                        chunk = r.read(65536)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > CLIP_CACHE_MAX_FILE:
                            raise ValueError("clip too big")
                        f.write(chunk)
            os.rename(tmp, path)
            _clip_evict()
            return True
        finally:
            with _CLIP_WARMING_LOCK:
                _CLIP_WARMING.discard(url)
    except Exception:
        return False


def _tik_prewarm_from_feed(body):
    """Background-fetch the top 3 sd clips of a /api/proxy feed
    JSON into the clip cache, so tapping a video starts from proxy
    disk instead of paying the upstream fetch first."""
    try:
        text = body.decode("utf-8", "ignore") \
            if isinstance(body, bytes) else body
        urls = []
        for m in _SD_RE.finditer(text):
            u = m.group(1)
            if u not in urls:
                urls.append(u)
            if len(urls) >= 3:
                break
        if not urls:
            return

        def _run():
            for u in urls:
                _clip_download(u)
        threading.Thread(target=_run, daemon=True,
                         name="xf-clip-warm").start()
    except Exception:
        pass


# v3.24 (relay round): WebP variants of posters/thumbnails.
# Measured: 39 KB jpg -> 17.5 KB webp q70 (2.2x), 124 KB jpg ->
# 49 KB webp q70 (2.5x). Conversion runs in a background thread
# (never blocks serving); the variant is served only once cached.
WEBP_CACHE_DIR = os.environ.get("WEBP_CACHE_DIR", "/tmp/webp-cache")
WEBP_CACHE_CAP = 100 * 1024 * 1024
_WEBP_CONVERTING = set()
_WEBP_CONVERTING_LOCK = threading.Lock()


def _webp_key(host, target):
    return hashlib.sha1((host + target).encode("utf-8")).hexdigest()[:24]


def _webp_path(host, target):
    return os.path.join(WEBP_CACHE_DIR, _webp_key(host, target) + ".webp")


def _webp_convert_async(host, target, orig_body, ctype):
    """Convert one JPEG/PNG to WebP q70 in the background. No-op if
    ffmpeg is missing, the variant exists, or a conversion is
    already running for this URL."""
    try:
        if not hls_mod.ffmpeg_available():
            return
        if ctype.split(";")[0].strip() not in ("image/jpeg", "image/png"):
            return
        if len(orig_body) > 512 * 1024:
            return
        key = (host, target)
        with _WEBP_CONVERTING_LOCK:
            if key in _WEBP_CONVERTING:
                return
            _WEBP_CONVERTING.add(key)

        def _run():
            try:
                path = _webp_path(host, target)
                if os.path.exists(path):
                    return
                os.makedirs(WEBP_CACHE_DIR, exist_ok=True)
                tmp = path + ".tmp"
                proc = subprocess.run(
                    ["ffmpeg", "-hide_banner", "-loglevel", "error",
                     "-nostdin", "-y", "-i", "pipe:0",
                     "-c:v", "libwebp", "-quality", "70",
                     "-f", "webp", tmp],
                    input=orig_body, capture_output=True, timeout=20)
                if proc.returncode == 0 and os.path.exists(tmp) \
                        and os.path.getsize(tmp) > 0:
                    os.rename(tmp, path)
                    try:
                        total = 0
                        files = []
                        for name in os.listdir(WEBP_CACHE_DIR):
                            p = os.path.join(WEBP_CACHE_DIR, name)
                            st = os.stat(p)
                            files.append((st.st_mtime, p, st.st_size))
                            total += st.st_size
                        for _mt, p, sz in sorted(files):
                            if total <= WEBP_CACHE_CAP:
                                break
                            try:
                                os.unlink(p)
                            except OSError:
                                pass
                            total -= sz
                    except OSError:
                        pass
                elif os.path.exists(tmp):
                    try:
                        os.unlink(tmp)
                    except OSError:
                        pass
            except Exception:
                pass
            finally:
                with _WEBP_CONVERTING_LOCK:
                    _WEBP_CONVERTING.discard(key)
        threading.Thread(target=_run, daemon=True,
                         name="xf-webp").start()
    except Exception:
        pass


def fetch_stream(url, headers, timeout=30):
    """Open an upstream URL, return the response object (caller streams it).
    Used ONLY for video Range streams (one long-lived connection per
    stream — pooling would block the slot for the whole playback)."""
    req = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(req, timeout=timeout)


# v3.22: media.tik-porn.com's /api/video and /api/img proxies only
# accept RAW media.redgifs.com URLs (allowlist) — they 403 any
# proxy-rewritten /g/ URL (proved live 2026-11-28: raw sd mp4 ->
# 206 in ~2 s, rewritten /g/ sd -> 403 + connection stall;
# raw poster -> 200 in 1.3 s, rewritten poster -> 403). The
# tik-porn page feeds urls.sd/hd into C() (which builds
# /tikm/api/video?url=...) and urls.poster into
# /tik/api/img?url=..., so those three fields must stay raw in
# the /api/proxy JSON. thumbnail/silent/html stay /g/ (used
# directly as src/href and load fine through the relay).
_TIK_MEDIA_RESTORE = re.compile(
    r'"(sd|hd|poster)":"https://[^"/]+/g/media\.redgifs\.com/')


def _restore_tik_media_urls(body):
    """Restore raw media.redgifs.com URLs for the sd/hd/poster
    fields of a tik-porn /api/proxy JSON response (see above).
    Plain-JSON form only — the feed JSON carries plain URLs."""
    if not body:
        return body
    try:
        text = body.decode("utf-8")
    except Exception:
        return body
    text = _TIK_MEDIA_RESTORE.sub(
        lambda m: '"%s":"https://media.redgifs.com/' % m.group(1),
        text)
    return text.encode("utf-8")


def _rewrite_site_relative(body, ctype, prefix, roots):
    """v3.21: re-root a proxied sub-site's ROOT-relative URLs under
    its proxy prefix. tik-porn and redgifs are served under /tik/
    and /red/, but their HTML/JS reference subresources with
    root-relative paths ("/_next/...", "/api/proxy?...",
    "/static/..."). A browser resolves those against the proxy
    ORIGIN root, where they 404 — xfree's /api has no /proxy
    route, and there is no /_next or /static at the root — so the
    tik feed fetch got {"message":"Not Found"}, the JS chunks
    404'd, hydration never ran, and the homepage stayed on its
    SSR loading screen forever (proved live 2026-11-28: root
    /api/proxy -> 404, root /_next chunk -> 404, while
    /tik/api/proxy returned 30 real gifs in ~0.9 s). Redgifs had
    the same bug: its shell loads /static/index-*.js, which 404s
    at the root, so the React app never mounted.
    Only the listed roots are rewritten. Bare "/" and /niche/...,
    /categories links are left alone on purpose: the SPA routers
    handle them client-side, and rewriting them would break route
    matching. Text bodies only; binary passes through. Handles
    double/single-quoted, paren (CSS url()/JS), backslash-escaped
    (\\/ in RSC/JSON) and \\u002F-escaped forms. A path already
    under the prefix is never double-prefixed: every pattern
    starts at a quote/paren/escape boundary, and the replacement
    puts the prefix between that boundary and the root."""
    if not body or not ctype:
        return body
    low = ctype.lower()
    if not (low.startswith("text/") or "javascript" in low
            or "json" in low or "xml" in low or "mpegurl" in low):
        return body
    try:
        text = body.decode("utf-8")
    except Exception:
        return body
    for root in roots:
        new = prefix + root
        for lead in ('"', "'", "("):
            text = text.replace(lead + root, lead + new)
        esc = lambda s: s.replace("/", "\\/")
        text = text.replace(esc(root), esc(new))
        uni = lambda s: s.replace("/", "\\u002F")
        text = text.replace(uni(root), uni(new))
    return text.encode("utf-8")


_TIK_ROOTS = ("/_next/", "/api/proxy", "/api/img",
              "/api/candy-video", "/cam/live", "/live-badge.webp",
              "/android-chrome-192x192.png",
              "/android-chrome-512x512.png", "/apple-touch-icon.png",
              "/favicon-16x16.png", "/favicon-32x32.png",
              "/favicon.ico")
_RED_ROOTS = ("/static/", "/apple-touch-icon.png",
              "/favicon-16x16.png", "/favicon-32x32.png",
              "/safari-pinned-tab.svg", "/site.webmanifest")


def _inject_lite_player(body):
    """v3.19: the light-player script (see proxy/hls.py). Appended
    before </body> on xfree HTML pages only — never on tik/red
    pages (their videos stay as-is). The script is inert unless a
    main video element exists; a failure inside it just leaves the
    original video playing."""
    try:
        text = body.decode("utf-8")
    except Exception:
        return body
    tag = '<script>' + hls_mod.LITE_PLAYER_JS + '</script>'
    idx = text.lower().rfind("</body>")
    if idx >= 0:
        return (text[:idx] + tag + text[idx:]).encode("utf-8")
    return (text + tag).encode("utf-8")


_SWITCH_PILL_JS = r"""(function(){var L=__LINKS_JSON__;var ID="__xfSwitch";
function ps(){return "display:inline-block;background:rgba(15,15,15,.88);color:#fff;font:600 11px/1.4 -apple-system,system-ui,sans-serif;padding:3px 8px;border-radius:10px;text-decoration:none;border:1px solid #7e1fe0;white-space:nowrap;pointer-events:auto;";}
function build(){var w=document.createElement("span");w.id=ID;w.style.cssText="display:inline-flex;flex-direction:column;gap:4px;align-items:flex-start;margin-left:8px;vertical-align:middle;align-self:center;flex:none;pointer-events:auto;position:relative;z-index:2147483647;";for(var i=0;i<L.length;i++){var a=document.createElement("a");a.href=L[i][1];a.textContent=L[i][0];a.style.cssText=ps();w.appendChild(a);}return w;}
function logoEl(){var hs=document.querySelectorAll("header");for(var i=0;i<hs.length;i++){var h=hs[i];var a=h.querySelector('a[href="/"]');if(a)return a;var lg=h.querySelector('[class*="logo" i],img[alt*="logo" i],img[alt*="xfree" i],img[alt*="redgif" i]');if(lg)return lg.closest("a,button")||lg;var b=h.querySelector("button");if(b)return b;}var c=document.querySelector('[class*="header" i],[class*="navbar" i],[class*="topbar" i],[role="banner"]');if(c){var a2=c.querySelector('a[href="/"]');if(a2)return a2;var lg2=c.querySelector('[class*="logo" i],img[alt*="logo" i]');if(lg2)return lg2.closest("a,button")||lg2;}return null;}
function place(){if(document.getElementById(ID))return true;var logo=logoEl();if(!logo||!logo.parentNode)return false;logo.parentNode.insertBefore(build(),logo.nextSibling);return true;}
function fallback(){if(document.getElementById(ID))return;var w=build();w.style.cssText="position:fixed;left:6px;top:6px;z-index:2147483647;display:flex;flex-direction:column;gap:6px;";document.body.appendChild(w);}
var tries=0;var iv=setInterval(function(){if(place()){clearInterval(iv);return;}if(++tries>=40){clearInterval(iv);fallback();}},500);
var lastTry=0;var mo=new MutationObserver(function(){if(document.getElementById(ID))return;var n=Date.now();if(n-lastTry<1000)return;lastTry=n;place();});
if(document.documentElement)mo.observe(document.documentElement,{childList:true,subtree:true});
place();})();"""


def _inject_switch_pill(body, site):
    """v3.20: site-switch pills sit NEXT TO THE SITE'S NAME/logo in the
    header (user decision 2026-11-28 — supersedes the v3.17 floating
    fixed top-left pills). The old floating pills had a second bug
    too: the style string ended with
    `box-shadow:0 1px 6px rgba(0,0,0,.5)` and the format appended
    `top:%dpx` with NO `;` separator, so `top` was swallowed into
    the invalid box-shadow value and never set — a position:fixed
    element with no top falls to its static position (bottom of the
    page). A live browser check confirmed the links existed in the
    DOM at the end of the link list but were invisible at the top.
    Both bugs are gone here: pills are placed by a small script
    right after the logo element in the header, re-inserted if the
    SPA re-renders the header (throttled MutationObserver + 500 ms
    interval for 20 s); a correctly-styled fixed fallback shows
    only if no logo is ever found. site "xfree" ->
    «تیک‌پورن» (/tik/) + «ردگیفز» (/red/); site "tik" ->
    «ایکس‌فری» (/) + «ردگیفز» (/red/); site "red" ->
    «ایکس‌فری» (/) + «تیک‌پورن» (/tik/). Plain <a> links, small
    dark pills, white text, purple #7e1fe0 border, stacked in a
    narrow column so they fit next to the logo on a phone screen.
    Injected before </body> (or appended)."""
    others = {"xfree": (("تیک‌پورن", "/tik/"), ("ردگیفز", "/red/")),
              "tik": (("ایکس‌فری", "/"), ("ردگیفز", "/red/")),
              "red": (("ایکس‌فری", "/"), ("تیک‌پورن", "/tik/"))}
    links = others.get(site, others["xfree"])
    tag = ("<script>"
           + _SWITCH_PILL_JS.replace(
               "__LINKS_JSON__",
               json.dumps(links, ensure_ascii=False))
           + "</script>")
    try:
        text = body.decode("utf-8")
    except Exception:
        return body
    idx = text.lower().rfind("</body>")
    if idx >= 0:
        return (text[:idx] + tag + text[idx:]).encode("utf-8")
    return (text + tag).encode("utf-8")


def looks_like_page(body):
    """True if a fetched body is the real site page, not a Cloudflare
    challenge / block page. A challenge page must never be cached or
    returned — it would poison the cache for 15 minutes."""
    if body is None or len(body) < 1000:
        return False
    low = body[:2000].lower()
    if b"just a moment" in low or b"cf-challenge" in low \
            or b"attention required" in low or b"captcha" in low:
        return False
    return True


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # v3.0: a page load fires ~30 parallel subrequests; the default
    # listen backlog (5) queued/dropped them under load.
    request_queue_size = 128


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep Render logs readable
        print("proxy:", fmt % args, flush=True)

    # -- helpers ---------------------------------------------------------
    def client_ua(self):
        """v3.1: forward the CLIENT's real User-Agent upstream. The
        proxy used to send a hardcoded DESKTOP Chrome UA, so the site
        served its desktop layout (no hamburger, no mobile bottom
        nav, no top carousel) even though the app runs on a phone.
        The WebView sends a mobile UA; forwarding it makes the site
        serve its mobile layout — the exact screen in the user's
        screenshot. Falls back to a mobile UA when the client sent
        none (curl, keep-alive pings)."""
        ua = self.headers.get("User-Agent") or ""
        return ua if ua.startswith("Mozilla/") else MOBILE_UA

    def send_text(self, code, body, ctype="text/plain; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Proxy-Version", PROXY_VERSION)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def stream_response(self, resp, extra_headers=()):
        """Stream an upstream response to the client, chunk by chunk."""
        status = resp.status
        self.send_response(status)
        for name in ("Content-Type", "Content-Length", "Content-Range",
                     "Accept-Ranges", "Cache-Control", "Content-Disposition"):
            value = resp.headers.get(name)
            if value:
                self.send_header(name, value)
        # v1.4: thumbnails never change — let clients/CDNs cache them a day
        if self.path.startswith("/img") and not resp.headers.get("Cache-Control"):
            self.send_header("Cache-Control", "public, max-age=86400")
        for name, value in extra_headers:
            self.send_header(name, value)
        self.send_header("X-Proxy-Version", PROXY_VERSION)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            while True:
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass  # client (player) stopped / seeked away — normal

    def stream_response_pooled(self, resp, token, log=None):
        """Stream a pooled http.client response (video Range) to the
        client, then release the pooled connection. v3.1: the old
        video path used urllib (fresh TLS per Range request); pooled
        streaming reuses the cdn connection and writes VIDEO_CHUNK
        pieces (v3.11: 1 MB, ChatGPT #5 — back up from the v3.10
        64 KB: fewer write syscalls on the 0.1-CPU free instance,
        first byte not measurably later). A client that stops early
        marks the slot broken so the next request gets a fresh
        connection.
        v3.11: `log` (dict, optional) carries the video-diagnosis
        fields (request_id, Range, upstream status/timings). One
        VIDEO log line is printed when the stream ends, so a stall
        can be located: upstream vs downstream vs client disconnect.
        The client can send its own request id as X-Request-Id and
        the phone logs the same id — one id ties phone + proxy logs
        together (ChatGPT #4)."""
        status = resp.status
        self.send_response(status)
        for name in ("Content-Type", "Content-Length", "Content-Range",
                     "Accept-Ranges", "Cache-Control", "Content-Disposition"):
            value = resp.headers.get(name)
            if value:
                self.send_header(name, value)
        if log is not None and log.get("req_id"):
            self.send_header("X-Request-Id", log["req_id"])
        self.send_header("X-Proxy-Version", PROXY_VERSION)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command == "HEAD":
            release_stream(token, broken=False)
            return
        broken = False
        bytes_sent = 0
        t_start = time.time()
        try:
            while True:
                chunk = resp.read(VIDEO_CHUNK)
                if not chunk:
                    break
                self.wfile.write(chunk)
                bytes_sent += len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            broken = True  # player stopped / seeked away — normal
        except Exception:
            broken = True
        finally:
            try:
                resp.close()
            except Exception:
                pass
            release_stream(token, broken=broken)
        if log is not None:
            # v3.11 VIDEO diagnosis line (one per Range request).
            print("VIDEO req=%s range=%s upstream=%s downstream=%s "
                  "content_range=%s bytes_sent=%d upstream_ms=%d "
                  "total_ms=%d client_disconnect=%s" % (
                      log.get("req_id", "-"),
                      log.get("range", "-"),
                      log.get("upstream_status", "-"),
                      status,
                      resp.headers.get("Content-Range") or "-",
                      bytes_sent,
                      log.get("upstream_ms", -1),
                      int((time.time() - t_start) * 1000)
                      + log.get("upstream_ms", 0),
                      "true" if broken else "false"), flush=True)

    def upstream_headers(self, extra=None):
        headers = {"User-Agent": self.client_ua()}
        for name in ("Range", "If-Range"):
            value = self.headers.get(name)
            if value:
                headers[name] = value
        if extra:
            headers.update(extra)
        return headers

    def allowed(self, url):
        try:
            host = urllib.parse.urlparse(url).hostname or ""
        except Exception:
            return False
        return host in ALLOWED_HOSTS

    # -- routes ----------------------------------------------------------
    def do_GET(self):
        self.handle_all()

    def do_HEAD(self):
        self.handle_all()

    def do_OPTIONS(self):
        # v3.13 ROOT FIX: the site's <video> element carries
        # crossOrigin="anonymous", so its Range fetch is a CORS
        # fetch. Range was NOT a CORS-safelisted header before
        # Chrome 111, so an older System WebView sends a CORS
        # PREFLIGHT (OPTIONS) before the video GET. BaseHTTPRequest
        # Handler has no do_OPTIONS, so the proxy answered 501
        # with no CORS headers (proved live 2026-11-24) — the
        # preflight failed, the media element errored, and the
        # video NEVER played in the app, while up-to-date Chrome
        # (no preflight: Range is safelisted since M111) played
        # the same URL through the same proxy. Thumbnails are
        # plain <img> (no crossorigin, no Range) so they never
        # preflight — which is why only video broke. Answer every
        # preflight with the CORS grant the media fetch needs.
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods",
                         "GET, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers",
                         "Range, If-Range, Content-Type, "
                         "Authorization, X-Request-Id")
        self.send_header("Access-Control-Max-Age", "86400")
        self.send_header("Content-Length", "0")
        self.send_header("X-Proxy-Version", PROXY_VERSION)
        self.end_headers()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        # v3.5 ROOT FIX: /dub/* must be routed BEFORE the body is
        # read. do_POST used to read rfile here and then
        # dub_mod.handle_dub() read rfile AGAIN — the second read
        # blocked forever on a keep-alive connection (body already
        # consumed), so POST /dub/stt and /dub/translate hung until
        # timeout while GET /dub/health worked fine. Local smoke
        # tests passed because dub.py's standalone server calls
        # handle_dub directly without pre-reading. handle_dub reads
        # the body itself, so it must run first.
        if parsed.path.startswith("/dub/"):
            if dub_mod.handle_dub(self):
                return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length > 64 * 1024 * 1024:
            self.send_text(413, "body too large")
            return
        raw = self.rfile.read(length) if length > 0 else b""

        if parsed.path.startswith("/g/"):
            self.handle_generic_relay(parsed, raw,
                                      self.headers.get("Content-Type"))
            return
        if parsed.path == "/auth":
            self.handle_auth(raw)
            return
        if parsed.path == "/upload":
            self.handle_upload(query, raw)
            return
        # v3.0: scraper / upload relays (any method, any path under
        # the prefix) — the site calls these hosts directly, which is
        # filtered in Iran; the rewritten JS calls the proxy instead.
        if parsed.path.startswith("/x-scraper/"):
            self.handle_host_relay("scraper.xfree.com", "/x-scraper",
                                   parsed, raw,
                                   self.headers.get("Content-Type"))
            return
        if parsed.path.startswith("/x-upload/"):
            self.handle_host_relay("upload.xfree.com", "/x-upload",
                                   parsed, raw,
                                   self.headers.get("Content-Type"))
            return
        # v3.17: tik-porn write methods (same handler as GET).
        if parsed.path == "/tik" or parsed.path.startswith("/tik/") \
                or parsed.path == "/tikm" \
                or parsed.path.startswith("/tikm/"):
            self.handle_tik_proxy(parsed, raw,
                                  self.headers.get("Content-Type"))
            return
        # v3.18: redgifs write methods (same handler as GET).
        if parsed.path == "/red" or parsed.path.startswith("/red/") \
                or parsed.path == "/redapi" \
                or parsed.path.startswith("/redapi/"):
            self.handle_red_proxy(parsed, raw,
                                  self.headers.get("Content-Type"))
            return
        # v2.6: any other POST (e.g. /api/login, /api/follow) goes
        # through the reverse proxy to the real site.
        self.handle_reverse_proxy(parsed, raw,
                                  self.headers.get("Content-Type"))

    def do_PUT(self):
        self._do_write_method()

    def do_DELETE(self):
        self._do_write_method()

    def do_PATCH(self):
        self._do_write_method()

    def _do_write_method(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length > 0 else b""
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/g/"):
            self.handle_generic_relay(parsed, raw,
                                      self.headers.get("Content-Type"))
            return
        if parsed.path.startswith("/x-scraper/"):
            self.handle_host_relay("scraper.xfree.com", "/x-scraper",
                                   parsed, raw,
                                   self.headers.get("Content-Type"))
            return
        if parsed.path.startswith("/x-upload/"):
            self.handle_host_relay("upload.xfree.com", "/x-upload",
                                   parsed, raw,
                                   self.headers.get("Content-Type"))
            return
        if parsed.path == "/tik" or parsed.path.startswith("/tik/") \
                or parsed.path == "/tikm" \
                or parsed.path.startswith("/tikm/"):
            self.handle_tik_proxy(parsed, raw,
                                  self.headers.get("Content-Type"))
            return
        if parsed.path == "/red" or parsed.path.startswith("/red/") \
                or parsed.path == "/redapi" \
                or parsed.path.startswith("/redapi/"):
            self.handle_red_proxy(parsed, raw,
                                  self.headers.get("Content-Type"))
            return
        self.handle_reverse_proxy(parsed, raw,
                                  self.headers.get("Content-Type"))

    def handle_host_relay(self, host, prefix, parsed, raw, content_type):
        """Forward a request to scraper.xfree.com / upload.xfree.com
        (path after the prefix, same method/body/headers) and return
        the upstream status/body verbatim. Used by the rewritten site
        JS, which otherwise calls these filtered hosts directly."""
        rest = parsed.path[len(prefix):] or "/"
        target = rest
        if parsed.query:
            target += "?" + parsed.query
        headers = {"User-Agent": self.client_ua()}
        for name in ("Accept", "Accept-Language", "Range", "If-Range"):
            value = self.headers.get(name)
            if value:
                headers[name] = value
        cookies = self.headers.get("Cookie")
        if cookies:
            headers["Cookie"] = cookies
        auth = self.headers.get("Authorization")
        if auth:
            headers["Authorization"] = auth
        if content_type:
            headers["Content-Type"] = content_type
        headers["Origin"] = "https://www.xfree.com"
        headers["Referer"] = "https://www.xfree.com/"
        if host in ("media.redgifs.com", "userpic.redgifs.com"):
            # v3.17: RedGifs hotlink protection 403s any request
            # carrying a foreign Referer (proved live 2026-11-28:
            # Referer https://tik-porn.com/ -> 403, no Referer ->
            # 200). The relay's xfree Referer would 403 every
            # poster/avatar, so send neither header for these hosts.
            headers.pop("Origin", None)
            headers.pop("Referer", None)
        # v3.24 (relay round): serve a cached WebP variant when the
        # client accepts it — 2.2-2.5x smaller than the JPEG/PNG
        # (39 KB -> 17.5 KB, 124 KB -> 49 KB at q70, measured).
        _accept = self.headers.get("Accept") or ""
        if self.command == "GET" and "image/webp" in _accept \
                and not self.headers.get("Range"):
            _wp = _webp_path(host, target)
            try:
                if os.path.exists(_wp):
                    with open(_wp, "rb") as f:
                        _wb = f.read()
                    _etag = '"%s"' % _webp_key(host, target)
                    if (self.headers.get("If-None-Match")
                            or "").strip() == _etag:
                        self.send_response(304)
                        self.send_header("ETag", _etag)
                        self.send_header(
                            "Cache-Control", "public, max-age=86400")
                        self.send_header("X-Proxy-Version",
                                         PROXY_VERSION)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "image/webp")
                    self.send_header("Content-Length", str(len(_wb)))
                    self.send_header("Cache-Control",
                                     "public, max-age=86400")
                    self.send_header("ETag", _etag)
                    self.send_header("Last-Modified", time.strftime(
                        "%a, %d %b %Y %H:%M:%S GMT",
                        time.gmtime(os.path.getmtime(_wp))))
                    self.send_header("X-Proxy-Version", PROXY_VERSION)
                    self.send_header("X-Proxy-Cache", "HIT")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    self.wfile.write(_wb)
                    return
            except Exception:
                pass
        # v3.24: server-side RAM cache for small public images
        # (see _MEDIA_CACHE). The phone re-downloaded every poster
        # on every switch; the client header below fixes repeats,
        # and this cache saves the upstream fetch (~0.2-0.4 s each)
        # when the phone cache is cold.
        _media_key = None
        if self.command == "GET" and not self.headers.get("Range") \
                and not self.headers.get("Cookie"):
            _media_key = (host, target)
            _hit = _media_cache_get(_media_key)
            if _hit is not None:
                _st, _ct, _bd = _hit
                self.send_response(_st)
                if _ct:
                    self.send_header("Content-Type", _ct)
                self.send_header("Content-Length", str(len(_bd)))
                self.send_header("Cache-Control",
                                 "public, max-age=86400")
                self.send_header("X-Proxy-Version", PROXY_VERSION)
                self.send_header("X-Proxy-Cache", "HIT")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(_bd)
                return
        try:
            status, resp_headers, body = pool_request(
                host, self.command, target, headers,
                body=raw or None, timeout=60)
        except Exception as exc:
            self.send_text(502, "upstream failed: %s" % exc)
            return
        ctype = _header_get(resp_headers, "Content-Type")
        body = self._rewrite_body(body, ctype)
        _is_img = bool(ctype) and ctype.split(";")[0].strip() \
            .startswith("image/")
        if _media_key is not None and status == 200 and _is_img \
                and len(body) <= 512 * 1024:
            _media_cache_put(_media_key, status, ctype, body)
        if status == 200 and _is_img \
                and not self.headers.get("Range"):
            # v3.24 (relay round): convert in the background; the
            # variant is served on the next request (see above).
            _webp_convert_async(host, target, body, ctype)
        self.send_response(status)
        if ctype:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for name in ("Cache-Control", "Content-Range", "Accept-Ranges",
                     "Content-Disposition", "ETag"):
            value = _header_get(resp_headers, name)
            if value:
                self.send_header(name, value)
        if _is_img and not _header_get(resp_headers, "Cache-Control"):
            # v3.24: posters/thumbnails are content-addressed and
            # immutable — let the phone cache them across switches
            # instead of re-downloading every poster on every
            # switch (/g/ previously sent no Cache-Control at all).
            self.send_header("Cache-Control", "public, max-age=86400")
        if _media_key is not None:
            self.send_header("X-Proxy-Cache", "MISS")
        loc = _header_get(resp_headers, "Location")
        if loc:
            self.send_header("Location", self._rewrite_location(loc))
        for cookie in _header_all(resp_headers, "Set-Cookie"):
            self.send_header("Set-Cookie", cookie)
        self.send_header("X-Proxy-Version", PROXY_VERSION)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


    def handle_generic_relay(self, parsed, raw, content_type):
        """v3.1: /g/<host>/<path> — relay for the external hosts the
        site and its login flows call directly (Google OAuth/GSI,
        Apple ID, Translate, GTM, Turnstile, Matomo, content.xfree).
        They are filtered in Iran; the relay fetches them from
        outside Iran and returns status/headers/body verbatim (with
        Location and in-body URLs rewritten to stay on the proxy).
        Only allowlisted hosts (RELAY_HOSTS) — never an open proxy.
        NOTE (honest limit): cookies Google sets with
        Domain=.google.com are dropped by the browser because the
        page origin is the proxy, not google.com; host-only cookies
        do stick. The redirect (popup) OAuth flow does not depend on
        those cookies, but Google OneTap may refuse the proxy origin
        — only the user's own login test can prove the full flow."""
        rest = parsed.path[3:]  # strip "/g/"
        host = rest.split("/", 1)[0]
        if host not in RELAY_HOSTS:
            self.send_text(403, "disallowed relay host")
            return
        self.handle_host_relay(host, "/g/" + host, parsed, raw,
                               content_type)

    def handle_auth(self, raw):
        """POST /auth {"url": ..., "body": {...}, "cookies": "...",
        "origin": "...", "referer": "..."} -> upstream JSON POST.
        Only xfree.com / www.xfree.com targets are allowed.
        v2.4: forwards the app's Cookie header (the site's login flow
        is cookie-based: POST /api/anonymous-login first, then
        POST /api/login with that cookie — bundle 6347c71.js) and
        returns upstream Set-Cookie headers in "setCookie", because
        without them the session is lost. Nothing is invented: the
        upstream status/body/cookies are returned verbatim."""
        try:
            import json
            payload = json.loads(raw.decode("utf-8"))
            target = payload.get("url") or ""
            body = payload.get("body") or {}
            cookies = payload.get("cookies") or ""
            origin = payload.get("origin") or ""
            referer = payload.get("referer") or ""
        except Exception as exc:
            self.send_text(400, "bad json: %s" % exc)
            return
        host = urllib.parse.urlparse(target).hostname or ""
        if host not in ("www.xfree.com", "xfree.com") \
                or not target.startswith("https://"):
            self.send_text(403, "disallowed auth target")
            return
        # v2.4: the site's axios request interceptor (6347c71.js) puts
        # these headers on EVERY /api call: apiversion "1.0", language,
        # country, plus the cookie. Without apiversion the API edge
        # answers 404 "null" even for real paths.
        headers = {"User-Agent": self.client_ua(),
                   "Content-Type": "application/json",
                   "Accept": "application/json, text/plain, */*",
                   "apiversion": "1.0",
                   "language": "en",
                   "Origin": "https://www.xfree.com",
                   "Referer": "https://www.xfree.com/"}
        if cookies:
            headers["Cookie"] = cookies
        if origin:
            headers["Origin"] = origin
        if referer:
            headers["Referer"] = referer
        try:
            import json
            status, resp_headers, upstream = pool_request(
                host, "POST", urllib.parse.urlparse(target).path
                + (("?" + urllib.parse.urlparse(target).query)
                   if urllib.parse.urlparse(target).query else ""),
                headers, body=json.dumps(body).encode("utf-8"), timeout=30)
            upstream_body = upstream.decode("utf-8", "replace")
            set_cookie = _header_all(resp_headers, "Set-Cookie")
        except Exception as exc:
            self.send_text(502, "upstream failed: %s" % exc)
            return
        import json
        out = json.dumps({"status": status, "body": upstream_body,
                          "setCookie": set_cookie})
        self.send_text(200, out, "application/json; charset=utf-8")

    def handle_auth_get(self, query):
        """GET /auth?url=https://www.xfree.com/api/... — same relay
        for GET calls that need the session cookie (e.g. the site's
        loadMyInfo: GET /api/user/<userId>, bundle 6347c71.js).
        Cookie header of the phone is forwarded; upstream Set-Cookie
        headers are returned in "setCookie"."""
        target = (query.get("url") or [""])[0]
        host = urllib.parse.urlparse(target).hostname or ""
        if host not in ("www.xfree.com", "xfree.com") \
                or not target.startswith("https://"):
            self.send_text(403, "disallowed auth target")
            return
        headers = {"User-Agent": self.client_ua(),
                   "Accept": "application/json, text/plain, */*",
                   "apiversion": "1.0",
                   "language": "en",
                   "Origin": "https://www.xfree.com",
                   "Referer": "https://www.xfree.com/"}
        cookies = self.headers.get("Cookie")
        if cookies:
            headers["Cookie"] = cookies
        parsed_t = urllib.parse.urlparse(target)
        path = parsed_t.path + (("?" + parsed_t.query)
                                if parsed_t.query else "")
        try:
            status, resp_headers, upstream = pool_request(
                host, "GET", path, headers, timeout=30)
            upstream_body = upstream.decode("utf-8", "replace")
            set_cookie = _header_all(resp_headers, "Set-Cookie")
        except Exception as exc:
            self.send_text(502, "upstream failed: %s" % exc)
            return
        import json
        out = json.dumps({"status": status, "body": upstream_body,
                          "setCookie": set_cookie})
        self.send_text(200, out, "application/json; charset=utf-8")

    def handle_upload(self, query, raw):
        """POST /upload?url=<target> — forward a raw multipart body to
        upload.xfree.com, return the upstream status + body verbatim."""
        target = (query.get("url") or [""])[0]
        host = urllib.parse.urlparse(target).hostname or ""
        if host != "upload.xfree.com" or not target.startswith("https://"):
            self.send_text(403, "disallowed upload target")
            return
        headers = {"User-Agent": self.client_ua()}
        ctype = self.headers.get("Content-Type")
        if ctype:
            headers["Content-Type"] = ctype
        auth = self.headers.get("Authorization")
        if auth:
            headers["Authorization"] = auth
        parsed_t = urllib.parse.urlparse(target)
        path = parsed_t.path + (("?" + parsed_t.query)
                                if parsed_t.query else "")
        try:
            status, resp_headers, body = pool_request(
                host, "POST", path, headers, body=raw or None, timeout=120)
        except Exception as exc:
            self.send_text(502, "upstream failed: %s" % exc)
            return
        self.send_response(status)
        self.send_header("Content-Type",
                         _header_get(resp_headers, "Content-Type")
                         or "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Proxy-Version", PROXY_VERSION)
        self.end_headers()
        self.wfile.write(body)

    def handle_diag(self, query):
        """GET /diag?url=https://www.xfree.com/... — diagnostic only:
        returns the upstream status + response headers (incl.
        Set-Cookie) without the body. Used to learn exactly what the
        site sets on a page load, so the app can reproduce the site's
        own boot sequence instead of guessing it."""
        target = (query.get("url") or [""])[0]
        host = urllib.parse.urlparse(target).hostname or ""
        if host not in ("www.xfree.com", "xfree.com") \
                or not target.startswith("https://"):
            self.send_text(403, "disallowed diag target")
            return
        parsed_t = urllib.parse.urlparse(target)
        path = parsed_t.path + (("?" + parsed_t.query)
                                if parsed_t.query else "")
        try:
            status, resp_headers, _body = pool_request(
                host, "GET", path, {"User-Agent": self.client_ua()},
                timeout=30)
            headers = dict(resp_headers)
            set_cookie = _header_all(resp_headers, "Set-Cookie")
        except Exception as exc:
            self.send_text(502, "upstream failed: %s" % exc)
            return
        import json
        out = json.dumps({"status": status, "headers": headers,
                          "setCookie": set_cookie})
        self.send_text(200, out, "application/json; charset=utf-8")

    # -- v2.6 reverse proxy (whole site through this origin) ---------
    def _rewrite_location(self, loc):
        """A redirect to www.xfree.com must stay on this proxy origin,
        or the WebView would navigate straight to the filtered site.
        v3.1: redirects to a relay host (e.g. Google's OAuth server
        redirecting to accounts.google.com) are rewritten to the
        /g/<host>/ relay the same way.
        v3.2: NOTE — this rewriting is INTENTIONAL for the OAuth
        callback too: Google's 302 to
        https://www.xfree.com/api/external/google?code=... becomes
        the proxy-relative /api/external/google?code=..., so the
        callback page loads on the proxy origin and its postMessage
        to the login modal is same-origin (the modal ignores
        cross-origin messages). The redirect_uri SENT to Google is
        a different thing — that one must stay www.xfree.com and is
        protected in _rewrite_body, never here."""
        if not loc:
            return loc
        for host in ("https://www.xfree.com", "https://xfree.com",
                     "http://www.xfree.com", "http://xfree.com",
                     "//www.xfree.com", "//xfree.com"):
            if loc.startswith(host):
                return loc[len(host):] or "/"
        # v3.17: tik-porn redirects stay on the proxy too.
        for host, prefix in (("https://tik-porn.com", "/tik"),
                             ("https://media.tik-porn.com", "/tikm"),
                             ("http://tik-porn.com", "/tik"),
                             ("http://media.tik-porn.com", "/tikm"),
                             ("//tik-porn.com", "/tik"),
                             ("//media.tik-porn.com", "/tikm"),
                             # v3.18: redgifs redirects too.
                             ("https://www.redgifs.com", "/red"),
                             ("https://api.redgifs.com", "/redapi"),
                             ("http://www.redgifs.com", "/red"),
                             ("http://api.redgifs.com", "/redapi"),
                             ("//www.redgifs.com", "/red"),
                             ("//api.redgifs.com", "/redapi")):
            if loc.startswith(host):
                rest = loc[len(host):] or "/"
                return prefix + rest if rest.startswith("/") \
                    else prefix + "/" + rest
        for scheme in ("https://", "http://", "//"):
            for host in RELAY_HOSTS:
                prefix = scheme + host
                if loc.startswith(prefix):
                    return "/g/" + host + loc[len(prefix):]
        return loc

    def _own_base(self):
        """This proxy's own public base URL, derived from the Host
        header of the request being served — so the same code
        serves correct self-URLs on Render, Railway, or a local
        dev instance without a hardcoded host. Falls back to
        _public_base() when the Host header is missing or unusable
        (validated: plain hostname characters + a dot, so a
        hostile Host header can never inject a scheme, path, or
        query into rewritten pages).
        v3.22: a loopback/private Host NEVER becomes the rewrite
        base. The self-warmup loop fetches via
        http://127.0.0.1:<port>, so its Host was 127.0.0.1 — the
        old code rewrote absolute URLs to https://127.0.0.1 and
        CACHED them (86400 s for hashed chunks, host-independent
        keys), so every phone got JS pointing video/API/thumbnail
        URLs at itself: tik-porn's video builder became
        https://127.0.0.1/tikm/api/video?url=... (video never
        loads, feed spinner forever), niche thumbnails became
        https://127.0.0.1/g/userpic/... and redgifs' axios
        baseURL became https://127.0.0.1/redapi/ (every redgifs
        API call dead). Proved live 2026-11-28. Loopback/private
        hosts now fall back to the public base instead."""
        host = (self.headers.get("Host") or "").strip().split(":")[0]
        if host and re.fullmatch(r"[A-Za-z0-9.-]+", host) \
                and "." in host and not _is_loopback_or_private(host):
            return "https://" + host
        return _public_base()

    def _rewrite_body(self, body, ctype):
        """Rewrite absolute site URLs in text bodies so subresources
        stay on the proxy origin instead of the filtered hosts.
        Only for text/* and JS/JSON; binary bodies pass through.
        Also handles the \\u002F-escaped URLs inside the Nuxt state
        JSON (e.g. scraperUrl:"https:\\u002F\\u002Fscraper.xfree.com")."""
        if not body or not ctype:
            return body
        low = ctype.lower()
        if not (low.startswith("text/") or "javascript" in low
                or "json" in low or "xml" in low or "mpegurl" in low):
            return body
        try:
            text = body.decode("utf-8")
        except Exception:
            return body
        # v3.12: base is derived per request from the Host header
        # (_own_base) — the old code hardcoded the Render host
        # here, so pages served from Railway still pointed video/
        # thumbs/static URLs at the suspended Render service.
        base = self._own_base()
        host = base[8:]  # hostname without "https://"
        esc = "https:\\u002F\\u002F"
        # v3.2: protect the OAuth callback URLs BEFORE any rewrite
        # runs (see _OAUTH_CALLBACK_PROTECT): googleURL/appleURL
        # must stay https://www.xfree.com/api/external/... — the
        # registered redirect_uri. v3.1 rewrote them to the proxy
        # origin and Google rejected login with
        # 400 redirect_uri_mismatch (proved live 2026-11-22).
        # Restored at the end of this function.
        for _orig, _ph in _OAUTH_CALLBACK_PROTECT:
            text = text.replace(_orig, _ph)
        # v3.1: relay hosts — Google/Apple/Translate/GTM/Turnstile/
        # Matomo and content.xfree.com are called DIRECTLY by the
        # page and its login flows; in Iran they are filtered, so
        # their URLs are rewritten to the /g/<host>/ relay (plain,
        # protocol-relative and \u002F-escaped forms).
        for _h in sorted(RELAY_HOSTS):
            text = text.replace("https://" + _h, base + "/g/" + _h)
            text = text.replace("//" + _h,
                                "//" + host + "/g/" + _h)
            text = text.replace(esc + _h,
                                esc + host + "\\u002Fg\\u002F" + _h)
        # v3.0: the Nuxt config sends the browser straight to
        # scraper.xfree.com and upload.xfree.com/media-api — both
        # filtered in Iran, so upload/scraper would silently fail.
        # Rewrite them to the proxy relays (added in v3.0).
        text = text.replace("https://scraper.xfree.com",
                            base + "/x-scraper")
        text = text.replace("https://upload.xfree.com",
                            base + "/x-upload")
        text = text.replace("//scraper.xfree.com", "//" + base[8:] + "/x-scraper")
        text = text.replace("//upload.xfree.com", "//" + base[8:] + "/x-upload")
        text = text.replace(esc + "scraper.xfree.com",
                            esc + host + "\\u002Fx-scraper")
        text = text.replace(esc + "upload.xfree.com",
                            esc + host + "\\u002Fx-upload")
        text = text.replace(esc + "www.xfree.com", esc + host)
        text = text.replace(esc + "xfree.com", esc + host)
        text = text.replace(esc + "thumbs.xfree.com", esc + host + "\\u002Fimg?u=https:\\u002F\\u002Fthumbs.xfree.com")
        text = text.replace(esc + "cdn.xfree.com", esc + host + "\\u002Fvideo?u=https:\\u002F\\u002Fcdn.xfree.com")
        text = text.replace(esc + "static.xfree.com", esc + host + "\\u002Fstatic?u=https:\\u002F\\u002Fstatic.xfree.com")
        # thumbs/cdn absolute URLs -> proxy /img / /video relays
        def _thumb(m):
            u = m.group(0)
            return base + "/img?u=" + urllib.parse.quote(u, safe="")
        def _cdn(m):
            u = m.group(0)
            return base + "/video?u=" + urllib.parse.quote(u, safe="")
        text = re.sub(r"https://thumbs\.xfree\.com/[^\s\"'<>]+", _thumb, text)
        text = re.sub(r"https://cdn\.xfree\.com/[^\s\"'<>]+", _cdn, text)
        # v2.7/v3.0: static.xfree.com is ~25s+ per request FROM Render's IP
        # (measured 2026-11-22: /static?u=<js> took 25s for 9 KB, and
        # /_nuxt/<same file> via www.xfree.com took 0.77s). The same
        # bundles are served by www.xfree.com under /_nuxt/, so .js AND
        # .css go there (fast pooled path); only non-JS/CSS static assets
        # (icons/svg) still use /static.
        def _static_fast(m):
            u = m.group(0)
            name = u.rsplit("/", 1)[-1]
            return base + "/_nuxt/" + name
        text = re.sub(r"https://static\.xfree\.com/[^\s\"'<>]+\.(?:js|css)",
                      _static_fast, text)
        def _static(m):
            u = m.group(0)
            return base + "/static?u=" + urllib.parse.quote(u, safe="")
        text = re.sub(r"https://static\.xfree\.com/[^\s\"'<>]+", _static, text)
        text = text.replace("https://www.xfree.com", base)
        text = text.replace("https://xfree.com", base)
        text = text.replace("//www.xfree.com", "//" + host)
        text = text.replace("//xfree.com", "//" + host)
        # v3.17: tik-porn.com as a second site. Media host FIRST
        # (it contains "tik-porn.com" as a substring of its own
        # suffix — the scheme forms can't collide, but order keeps
        # the intent obvious). The video element builds its src as
        # https://media.tik-porn.com/api/video?url=<redgifs mp4>
        # (bundle 789) and the JSON-LD contentUrl uses the same
        # host; both become proxy-relative /tikm/... so video bytes
        # flow through this proxy like xfree's /video relay.
        text = text.replace("https://media.tik-porn.com",
                            base + "/tikm")
        text = text.replace("https://tik-porn.com", base + "/tik")
        text = text.replace("//media.tik-porn.com",
                            "//" + host + "/tikm")
        text = text.replace("//tik-porn.com", "//" + host + "/tik")
        text = text.replace("https:\\/\\/media.tik-porn.com",
                            base + "/tikm")
        text = text.replace("https:\\/\\/tik-porn.com", base + "/tik")
        text = text.replace(esc + "media.tik-porn.com",
                            esc + host + "\\u002Ftikm")
        text = text.replace(esc + "tik-porn.com",
                            esc + host + "\\u002Ftik")
        # v3.18: redgifs.com as a third site. The React app calls
        # https://api.redgifs.com/ (axios baseURL, incl. the
        # IP-bound v2/auth/temporary token flow and the
        # /v2/gifs/<id>/<q>.m3u8 HLS playlists) — all rewritten to
        # /redapi/ so token request + API calls share this proxy's
        # single egress IP. media/userpic redgifs hosts are already
        # in RELAY_HOSTS (rewritten to /g/ above).
        text = text.replace("https://api.redgifs.com",
                            base + "/redapi")
        text = text.replace("https://www.redgifs.com", base + "/red")
        text = text.replace("//api.redgifs.com",
                            "//" + host + "/redapi")
        text = text.replace("//www.redgifs.com", "//" + host + "/red")
        text = text.replace("https:\\/\\/api.redgifs.com",
                            base + "/redapi")
        text = text.replace("https:\\/\\/www.redgifs.com",
                            base + "/red")
        text = text.replace(esc + "api.redgifs.com",
                            esc + host + "\\u002Fredapi")
        text = text.replace(esc + "www.redgifs.com",
                            esc + host + "\\u002Fred")
        # v3.2: restore the OAuth callback URLs untouched — they
        # must reach the browser as https://www.xfree.com/...
        for _orig, _ph in _OAUTH_CALLBACK_PROTECT:
            text = text.replace(_ph, _orig)
        return text.encode("utf-8")

    def handle_reverse_proxy(self, parsed, raw=b"", content_type=None):
        """Forward any other path/method to https://www.xfree.com
        and return the upstream response (status, headers, Set-Cookie,
        body). v3.0: pooled keep-alive + upstream gzip + anonymous
        response cache. Jina fires ONLY for an HTML page that came back
        as a Cloudflare challenge (never on the happy path, never for
        API JSON — the v2.x bug was firing a doomed Jina fetch on every
        API body >= 1000 bytes, because looks_like_page() is False for
        JSON). A challenge page is still never served as if it were
        the site."""
        path = parsed.path
        if path.startswith("/site/"):
            path = path[5:] or "/"
        if not path.startswith("/"):
            path = "/" + path
        target_path = path
        if parsed.query:
            target_path += "?" + parsed.query
        method = self.command
        has_cookie = bool(self.headers.get("Cookie"))
        # v3.0 cache: anonymous GETs only.
        cache_key = None
        cache_ttl = 0
        if method == "GET" and not has_cookie:
            if path.startswith("/_nuxt/"):
                cache_ttl = 3600
            else:
                cache_ttl = _cache_ttl(path)
                if path in ("/", "/playlist") or path.startswith("/search") \
                        or path.startswith("/video"):
                    # v3.16: was 120s — the warmup loop ran every 300s, so
                    # the homepage entry expired ~180s of every cycle and
                    # the first real load after any idle stretch paid a
                    # full upstream fetch (~1.8s). 300s TTL + 120s warmup
                    # keeps it warm continuously. Safe: anonymous HTML
                    # shell only; the feed itself comes from
                    # /api/rs/homepage (30s TTL) client-side, and
                    # Set-Cookie is stripped on cache put.
                    cache_ttl = max(cache_ttl, 300)
            if cache_ttl > 0:
                # v3.1: mobile and desktop SSR differ — never serve
                # a cached desktop page to a phone (or vice versa).
                _ua = self.client_ua()
                _cls = "m" if ("Mobile" in _ua or "Android" in _ua) else "d"
                cache_key = (method, target_path, _cls)
                hit = _cache_get(cache_key)
                if hit is not None:
                    _status, _hdrs, _body, _at, _ttl = hit
                    self._send_proxied(_status, _hdrs, _body, cache_hit=True)
                    return
        headers = {"User-Agent": self.client_ua()}
        for name in ("Accept", "Accept-Language", "Range", "If-Range"):
            value = self.headers.get(name)
            if value:
                headers[name] = value
        cookies = self.headers.get("Cookie")
        if cookies:
            headers["Cookie"] = cookies
        if path.startswith("/api"):
            headers["apiversion"] = "1.0"
            headers["language"] = "en"
        # v3.12: the browser's Origin/Referer carry THIS proxy's
        # host (Render or Railway) — accept the live per-request
        # base as well as the PROXY_BASE fallback.
        _own = self._own_base()
        origin = self.headers.get("Origin") or ""
        if origin.startswith(_own) or origin.startswith(PROXY_BASE):
            origin = "https://www.xfree.com"
        headers["Origin"] = origin or "https://www.xfree.com"
        referer = self.headers.get("Referer") or ""
        if referer.startswith(_own):
            referer = "https://www.xfree.com/" + referer[len(_own + "/"):]
        elif referer.startswith(PROXY_BASE):
            referer = "https://www.xfree.com/" + referer[len(PROXY_BASE + "/"):]
        headers["Referer"] = referer or "https://www.xfree.com/"
        if content_type:
            headers["Content-Type"] = content_type
        try:
            status, resp_headers, body = pool_request(
                "www.xfree.com", method, target_path, headers,
                body=raw or None, timeout=30)
        except Exception as exc:
            self.send_text(502, "upstream failed: %s" % exc)
            return
        ctype = _header_get(resp_headers, "Content-Type") or ""
        body = self._rewrite_body(body, ctype)
        if method == "GET" and ctype.startswith("text/html") \
                and len(body) >= 1000 and not looks_like_page(body):
            # v3.0: Cloudflare challenge page (or a 403 with one).
            # The happy path (Render's IP, 200 + real page) never
            # reaches this — it costs nothing when direct works.
            # When the IP IS challenged, Jina Reader is the only
            # fallback that still returns the real page (same as
            # legacy /page). One attempt, short timeout; if it also
            # fails, report the real failure instead of a fake page.
            jina_url = ("https://r.jina.ai/https://www.xfree.com"
                        + target_path)
            try:
                req = urllib.request.Request(
                    jina_url,
                    headers={"User-Agent": self.client_ua(),
                             "X-Return-Format": "html"},
                    method="GET")
                with urllib.request.urlopen(req, timeout=15) as resp:
                    cand = resp.read(25 * 1024 * 1024)
                if looks_like_page(cand):
                    body = cand
                    status = 200
                    ctype = "text/html; charset=utf-8"
                    resp_headers = [("Content-Type", ctype)]
                else:
                    self.send_text(
                        502, "upstream blocked (challenge page)")
                    return
            except Exception:
                self.send_text(502, "upstream blocked (challenge page)")
                return
        # v3.6: Translate Element injection REMOVED (user correction
        # 2026-11-22): it produced the Chrome translate bar/popup
        # the user rejected. Subtitles are the bottom-of-video
        # caption overlay only — never page translation.
        # v3.17: site-switch pill on xfree HTML pages («تیک‌پورن» ->
        # /tik/). Injected AFTER the Jina fallback too, so a Jina
        # page would also carry it; cached pages store the pill.
        # v3.19: light-player script (HLS 240/360/480p + 360p MP4
        # fallback, original mp4 as the last resort; the script
        # keeps video.currentSrc on the original mp4 so subtitles
        # keep working). Injected on xfree HTML only.
        if method == "GET" and status == 200 \
                and ctype.startswith("text/html"):
            body = _inject_switch_pill(body, "xfree")
            body = _inject_lite_player(body)
        if cache_key is not None and status == 200:
            if ctype.startswith("text/html") and not looks_like_page(body):
                pass  # never cache a challenge page
            else:
                _cache_put(cache_key, status, resp_headers, body, cache_ttl)
        self._send_proxied(status, resp_headers, body)

    def _serve_clip_cache(self, target):
        """Serve a /tikm Range request from the pre-warmed clip
        cache. Returns True if served, False to fall through to
        upstream. Only when the whole requested range is inside
        the cached file (files are immutable per URL)."""
        try:
            q = urllib.parse.parse_qs(
                urllib.parse.urlparse(target).query)
            raw = (q.get("url") or [""])[0]
            if not raw.startswith("https://media.redgifs.com/"):
                return False
            rng = (self.headers.get("Range") or "").strip()
            m = re.match(r"bytes=(\d+)-(\d*)$", rng)
            if not m:
                return False
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else None
            path = _clip_path(raw)
            try:
                size = os.path.getsize(path)
            except OSError:
                return False
            if start >= size:
                return False
            if end is None or end >= size:
                end = size - 1
            length = end - start + 1
            self.send_response(206)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(length))
            self.send_header("Content-Range",
                             "bytes %d-%d/%d" % (start, end, size))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("X-Proxy-Version", PROXY_VERSION)
            self.send_header("X-Clip-Cache", "HIT")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            if self.command == "HEAD":
                return True
            with open(path, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(65536, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            return True
        except Exception:
            return False

    def handle_tik_proxy(self, parsed, raw=b"", content_type=None):
        """v3.17: tik-porn.com as a SECOND site in the same app
        (NO app install — the already-installed v3.17 app reaches
        it through the switch pill).
        /tik/<path>  -> https://tik-porn.com/<path> (pages,
        _next chunks, same-origin /api/* routes: /api/proxy,
        /api/img, /api/candy-video — the RedGifs feed data flows
        through the site's own backend, so no RedGifs key is
        needed here).
        /tikm/<path> -> https://media.tik-porn.com/<path> (the
        video host: /api/video?url=<redgifs mp4>, Range 206).
        Verified 2026-11-28: the site is a Next.js RedGifs client;
        real clips are ~4 MB (media.redgifs.com/<Name>-mobile.mp4);
        media /api/video?url= answers Range 206 (TTFB ~1.1 s);
        /video?url= (no /api) is a 404 Next page on the media host
        — the <video> element uses the /api form (bundle 789).
        Tik-porn's /api/proxy rate-limits THIS VM's rotating
        datacenter IP (_ratelimited:true); whether Railway's egress
        IP is also limited is only provable live. RedGifs poster /
        avatar images (media.redgifs.com, userpic.redgifs.com) go
        through the /g/ relay (RELAY_HOSTS). HTML responses get
        the switch pill («ایکس‌فری» -> /)."""
        path = parsed.path
        if path == "/tikm" or path.startswith("/tikm/"):
            host = "media.tik-porn.com"
            rest = path[5:] or "/"
        elif path == "/tik" or path.startswith("/tik/"):
            host = "tik-porn.com"
            rest = path[4:] or "/"
        else:
            self.send_text(404, "unknown tik path")
            return
        if not rest.startswith("/"):
            rest = "/" + rest
        target = rest
        if parsed.query:
            target += "?" + parsed.query
        method = self.command
        # Range (video) always streams — never buffered in memory.
        if self.headers.get("Range"):
            # v3.24 (relay round): serve a pre-warmed clip from disk
            # when the whole requested range is cached.
            if host == "media.tik-porn.com" \
                    and "/api/video" in target:
                if self._serve_clip_cache(target):
                    return
            headers = {"User-Agent": self.client_ua()}
            for name in ("Accept", "Accept-Language", "If-Range"):
                value = self.headers.get(name)
                if value:
                    headers[name] = value
            headers["Range"] = self.headers.get("Range")
            headers["Referer"] = "https://tik-porn.com/"
            try:
                _st, _hdrs, resp, token = pool_stream(
                    host, "GET", target, headers, timeout=30)
            except Exception as exc:
                self.send_text(502, "upstream failed: %s" % exc)
                return
            self.stream_response_pooled(resp, token)
            return
        headers = {"User-Agent": self.client_ua()}
        for name in ("Accept", "Accept-Language"):
            value = self.headers.get(name)
            if value:
                headers[name] = value
        cookies = self.headers.get("Cookie")
        if cookies:
            headers["Cookie"] = cookies
        _own = self._own_base()
        referer = self.headers.get("Referer") or ""
        if referer.startswith(_own + "/tikm/"):
            referer = ("https://media.tik-porn.com/"
                       + referer[len(_own + "/tikm/"):])
        elif referer.startswith(_own + "/tik/"):
            referer = ("https://tik-porn.com/"
                       + referer[len(_own + "/tik/"):])
        elif referer.startswith(_own):
            referer = "https://tik-porn.com/"
        headers["Referer"] = referer or "https://tik-porn.com/"
        origin = self.headers.get("Origin") or ""
        if origin.startswith(_own):
            origin = "https://tik-porn.com"
        headers["Origin"] = origin or "https://tik-porn.com"
        if content_type:
            headers["Content-Type"] = content_type
        # Cache: _next chunks (hashed, immutable) 86400s; the /tik/
        # shell 300s; feed (/api/proxy) 60s anonymous — upstream
        # feed latency varies 0.9-5.0 s, so a 60 s cache makes
        # repeat loads and site switches instant. The query IS the
        # identity (niche/count), so it joins the key. Everything
        # else uncached (feed/API is dynamic).
        cache_key = None
        cache_ttl = 0
        if method == "GET" and not cookies:
            _ua = self.client_ua()
            _cls = "m" if ("Mobile" in _ua or "Android" in _ua) else "d"
            if rest.startswith("/_next/static/"):
                cache_ttl = 86400
            elif rest == "/":
                # v3.17: 300s, not 120s — the warmup runs every 120s,
                # so a 120s TTL expires right at the next warmup
                # (same mid-cycle expiry bug v3.16 fixed for xfree).
                cache_ttl = 300
            elif rest.startswith("/api/proxy"):
                # v3.22: 60 s anonymous feed cache (see above).
                cache_ttl = 60
            if cache_ttl > 0:
                if rest.startswith("/api/proxy"):
                    cache_key = (method,
                                 path + "?" + (parsed.query or ""), _cls)
                else:
                    cache_key = (method, path, _cls)
                hit = _cache_get(cache_key)
                if hit is not None:
                    _status, _hdrs, _body, _at, _ttl = hit
                    if rest.startswith("/api/proxy"):
                        # v3.24 (relay round): pre-warm top clips.
                        _tik_prewarm_from_feed(_body)
                    self._send_proxied(_status, _hdrs, _body,
                                       cache_hit=True)
                    return
        try:
            status, resp_headers, body = pool_request(
                host, method, target, headers,
                body=raw or None, timeout=30)
        except Exception as exc:
            self.send_text(502, "upstream failed: %s" % exc)
            return
        ctype = _header_get(resp_headers, "Content-Type") or ""
        body = self._rewrite_body(body, ctype)
        # v3.21: re-root the site's root-relative URLs under /tik
        # (/_next chunks, /api/proxy feed, /cam, icons) — without
        # this the chunks 404 at the proxy root, hydration never
        # runs, and the homepage stays on its loading screen.
        body = _rewrite_site_relative(body, ctype, "/tik", _TIK_ROOTS)
        # v3.22: restore raw media.redgifs.com URLs for the sd/hd/
        # poster fields of /api/* JSON (see _restore_tik_media_urls
        # — the media host 403s proxy-rewritten /g/ URLs).
        if rest.startswith("/api/") and "json" in ctype:
            body = _restore_tik_media_urls(body)
        if method == "GET" and status == 200 \
                and ctype.startswith("text/html"):
            if not looks_like_page(body):
                self.send_text(502, "upstream blocked (challenge page)")
                return
            body = _inject_switch_pill(body, "tik")
        if cache_key is not None and status == 200:
            _cache_put(cache_key, status, resp_headers, body, cache_ttl)
        if rest.startswith("/api/proxy") and status == 200:
            # v3.24 (relay round): pre-warm top clips.
            _tik_prewarm_from_feed(body)
        self._send_proxied(status, resp_headers, body)

    def handle_red_proxy(self, parsed, raw=b"", content_type=None):
        """v3.18: redgifs.com as a THIRD site in the same app.
        /red/<path>    -> https://www.redgifs.com/<path> (React
        SPA shell + /static chunks).
        /redapi/<path> -> https://api.redgifs.com/<path> (the API
        the SPA calls: v2/auth/temporary token flow, feeds,
        /v2/gifs/<id>/<q>.m3u8 HLS playlists + segments).
        The token is IP-bound (WrongSender if the token request and
        the API call come from different IPs — proved from this VM,
        whose egress IPv6 rotates); routing both through this proxy
        keeps them on ONE egress IP. Media files
        (media.redgifs.com mp4/poster, userpic.redgifs.com avatar)
        go through the /g/ relay (RELAY_HOSTS, no-Referer fix).
        HTML responses get the two switch pills (xfree + tik-porn).
        Verified 2026-11-28: React SPA, 11 KB shell, API base
        https://api.redgifs.com/ (axios), m3u8 builder
        /v2/gifs/<id>/<q>.m3u8 in bundle common-*."""
        path = parsed.path
        if path == "/redapi" or path.startswith("/redapi/"):
            host = "api.redgifs.com"
            rest = path[7:] or "/"
        elif path == "/red" or path.startswith("/red/"):
            host = "www.redgifs.com"
            rest = path[4:] or "/"
        else:
            self.send_text(404, "unknown red path")
            return
        if not rest.startswith("/"):
            rest = "/" + rest
        target = rest
        if parsed.query:
            target += "?" + parsed.query
        method = self.command
        # Range (video/.ts segments) always streams.
        if self.headers.get("Range"):
            headers = {"User-Agent": self.client_ua()}
            for name in ("Accept", "Accept-Language", "If-Range"):
                value = self.headers.get(name)
                if value:
                    headers[name] = value
            headers["Range"] = self.headers.get("Range")
            headers["Referer"] = "https://www.redgifs.com/"
            try:
                _st, _hdrs, resp, token = pool_stream(
                    host, "GET", target, headers, timeout=30)
            except Exception as exc:
                self.send_text(502, "upstream failed: %s" % exc)
                return
            self.stream_response_pooled(resp, token)
            return
        headers = {"User-Agent": self.client_ua()}
        for name in ("Accept", "Accept-Language"):
            value = self.headers.get(name)
            if value:
                headers[name] = value
        cookies = self.headers.get("Cookie")
        if cookies:
            headers["Cookie"] = cookies
        auth = self.headers.get("Authorization")
        if auth:
            headers["Authorization"] = auth
        elif host == "api.redgifs.com" \
                and rest != "/v2/auth/temporary":
            # v3.25: the SPA calls some endpoints (e.g.
            # /v2/feeds/modules) before its own auth completes, so
            # they arrive with no Authorization and 401. Attach the
            # proxy's cached anonymous temp token so the call
            # succeeds on the first try. A client-supplied token is
            # NEVER overwritten (checked above).
            _tok = _red_temp_token()
            if _tok:
                headers["Authorization"] = "Bearer " + _tok
        # v3.24: forward the SPA's session id (getForYou /
        # getTrendingFeed / niches send X-Session-Id; the proxy
        # dropped it, so any endpoint requiring it failed).
        _sess = self.headers.get("X-Session-Id")
        if _sess:
            headers["X-Session-Id"] = _sess
        _own = self._own_base()
        referer = self.headers.get("Referer") or ""
        if referer.startswith(_own + "/redapi/"):
            referer = "https://www.redgifs.com/"
        elif referer.startswith(_own + "/red/"):
            referer = ("https://www.redgifs.com/"
                       + referer[len(_own + "/red/"):])
        elif referer.startswith(_own):
            referer = "https://www.redgifs.com/"
        headers["Referer"] = referer or "https://www.redgifs.com/"
        origin = self.headers.get("Origin") or ""
        if origin.startswith(_own):
            origin = "https://www.redgifs.com"
        headers["Origin"] = origin or "https://www.redgifs.com"
        if content_type:
            headers["Content-Type"] = content_type
        # Cache: /static/ chunks (hashed names) 86400s; the /red/
        # shell 300s; API never cached (token/feed are dynamic).
        cache_key = None
        cache_ttl = 0
        if method == "GET" and not cookies:
            _ua = self.client_ua()
            _cls = "m" if ("Mobile" in _ua or "Android" in _ua) else "d"
            if rest.startswith("/static/"):
                cache_ttl = 86400
            elif rest == "/":
                cache_ttl = 300
            elif rest == "/v2/auth/temporary":
                # v3.24: anonymous temp tokens are valid ~24 h and
                # IP-bound to this proxy's egress IP, so one cached
                # token serves every switch for an hour (saves the
                # ~0.7 s auth round trip per redgifs switch).
                cache_ttl = 3600
            if cache_ttl > 0:
                cache_key = (method, path, _cls)
                hit = _cache_get(cache_key)
                if hit is not None:
                    _status, _hdrs, _body, _at, _ttl = hit
                    self._send_proxied(_status, _hdrs, _body,
                                       cache_hit=True)
                    return
        try:
            status, resp_headers, body = pool_request(
                host, method, target, headers,
                body=raw or None, timeout=30)
        except Exception as exc:
            self.send_text(502, "upstream failed: %s" % exc)
            return
        ctype = _header_get(resp_headers, "Content-Type") or ""
        body = self._rewrite_body(body, ctype)
        # v3.21: re-root the shell's root-relative URLs under /red
        # (/static chunks, icons, manifest) — without this the
        # /static/index-*.js bundle 404s at the proxy root and the
        # React app never mounts (blank shell).
        body = _rewrite_site_relative(body, ctype, "/red", _RED_ROOTS)
        if method == "GET" and status == 200 \
                and ctype.startswith("text/html"):
            if not looks_like_page(body):
                self.send_text(502, "upstream blocked (challenge page)")
                return
            body = _inject_switch_pill(body, "red")
        if cache_key is not None and status == 200:
            _cache_put(cache_key, status, resp_headers, body, cache_ttl)
        self._send_proxied(status, resp_headers, body)

    def _serve_local_file(self, path, content_type, cache_control):
        """Serve a file from the proxy's disk with Range support,
        streamed in 1 MB chunks (never read whole into memory).
        Used for HLS segments + the light 360p MP4."""
        try:
            size = os.path.getsize(path)
        except OSError:
            self.send_text(404, "not found")
            return
        start, end = 0, size - 1
        status = 200
        rng = self.headers.get("Range") or ""
        m = re.match(r"bytes=(\d*)-(\d*)\s*$", rng)
        if m:
            a, b = m.group(1), m.group(2)
            if a == "" and b != "":
                start = max(0, size - int(b))
            elif a != "":
                start = int(a)
                if b != "":
                    end = min(int(b), size - 1)
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range",
                                 "bytes */%d" % size)
                self.send_header("X-Proxy-Version", PROXY_VERSION)
                self.end_headers()
                return
            status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        if status == 206:
            self.send_header("Content-Range",
                             "bytes %d-%d/%d" % (start, end, size))
        if cache_control:
            self.send_header("Cache-Control", cache_control)
        self.send_header("X-Proxy-Version", PROXY_VERSION)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with open(path, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(1024 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass  # client stopped / seeked away — normal

    def handle_lite(self, parsed):
        """v3.19: light renditions for xfree videos.
        /lite/<name>/master.m3u8  -> ABR master playlist (blocks
          up to ~8 s for the first segment, else 503 + retry).
        /lite/<name>/<240|360|480>.m3u8 -> media playlist (grows
          while the transcode runs; no-cache).
        /lite/<name>/<rend>_%03d.ts -> HLS segment (immutable).
        /lite/<name>/360.mp4 -> progressive 360p MP4, only once
          the transcode finished (else 503); repeat-play / old-
          WebView fallback.
        /lite-status -> JSON diagnostics (ffmpeg, cache, jobs).
        Any failure degrades to the original mp4: the injected
        player falls back, and the job keeps running (or fails)
        in the background for the next play."""
        if parsed.path == "/lite-status":
            self.send_text(200, json.dumps(hls_mod.status_dict()),
                           "application/json")
            return
        parts = parsed.path.split("/")
        if len(parts) != 4 or parts[1] != "lite":
            self.send_text(404, "unknown lite path")
            return
        name, fname = parts[2], parts[3]
        if not hls_mod.valid_name(name):
            self.send_text(404, "bad video name")
            return
        if not hls_mod.ffmpeg_available():
            self.send_text(503, "ffmpeg not available")
            return
        job = hls_mod.ensure_job(name)
        if fname == "master.m3u8":
            if job.state == "failed":
                self.send_text(503, "transcode failed: %s"
                               % job.error)
                return
            if not hls_mod.wait_for_first_segment(job):
                self.send_text(503, "transcoding, retry")
                return
            self._send_proxied(
                200, [("Content-Type",
                       "application/vnd.apple.mpegurl"),
                      ("Cache-Control", "no-cache")],
                hls_mod.master_playlist(job))
            return
        if fname in ("240.m3u8", "360.m3u8", "480.m3u8"):
            path = os.path.join(job.dir, fname)
            try:
                with open(path, "rb") as f:
                    body = f.read()
            except OSError:
                self.send_text(503, "playlist not ready")
                return
            self._send_proxied(
                200, [("Content-Type",
                       "application/vnd.apple.mpegurl"),
                      ("Cache-Control", "no-cache")], body)
            return
        if fname == "360.mp4":
            if job.state != "done":
                self.send_text(503, "transcoding, retry")
                return
            self._serve_local_file(
                os.path.join(job.dir, fname), "video/mp4",
                "public, max-age=31536000, immutable")
            return
        m = re.match(r"^(240|360|480)_(\d+)\.ts$", fname)
        if m:
            self._serve_local_file(
                os.path.join(job.dir, fname), "video/MP2T",
                "public, max-age=31536000, immutable")
            return
        self.send_text(404, "unknown lite file")

    def _send_proxied(self, status, resp_headers, body, cache_hit=False):
        """Send a reverse-proxied response: status, headers (with
        Location rewritten to this origin, Set-Cookie passed through),
        body. Used by handle_reverse_proxy and the cache path."""
        self.send_response(status)
        ctype = _header_get(resp_headers, "Content-Type")
        if ctype:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for name in ("Cache-Control", "Content-Range", "Accept-Ranges",
                     "Content-Disposition", "ETag"):
            value = _header_get(resp_headers, name)
            if value:
                self.send_header(name, value)
        loc = _header_get(resp_headers, "Location")
        if loc:
            self.send_header("Location", self._rewrite_location(loc))
        for cookie in _header_all(resp_headers, "Set-Cookie"):
            self.send_header("Set-Cookie", cookie)
        self.send_header("X-Proxy-Version", PROXY_VERSION)
        if cache_hit:
            self.send_header("X-Proxy-Cache", "HIT")
        else:
            self.send_header("X-Proxy-Cache", "MISS")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_all(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)

        # v2.6: "/" IS the site homepage for the WebView app (the
        # WebView loads the proxy origin as if it were xfree.com).
        # Health moved to /health only, so the root is not "ok" text.
        if parsed.path in ("/health",):
            self.send_text(200, "ok")
            return

        # v3.2: live Persian dubbing endpoints.
        if parsed.path.startswith("/dub/"):
            if dub_mod.handle_dub(self):
                return

        if parsed.path == "/auth":
            self.handle_auth_get(query)
            return

        if parsed.path == "/diag":
            self.handle_diag(query)
            return

        if parsed.path == "/page":
            self.handle_page(query)
            return

        if parsed.path == "/img":
            self.handle_binary(query, "image")
            return

        if parsed.path == "/static":
            # v2.6: JS bundles + icons from static.xfree.com.
            self.handle_binary(query, "static")
            return

        if parsed.path == "/video":
            # ?u=... is the mp4 relay; anything else (/video?id=...)
            # is a site page through the reverse proxy.
            if (query.get("u") or [""])[0]:
                self.handle_binary(query, "video")
                return
            self.handle_reverse_proxy(parsed)
            return

        # v3.19: light renditions (HLS 240/360/480p + 360p MP4)
        # for xfree videos, transcoded once and cached. /hls.js is
        # the pinned hls.js light build the injected player loads.
        if parsed.path == "/lite-status" \
                or parsed.path.startswith("/lite/"):
            self.handle_lite(parsed)
            return
        if parsed.path == "/hls.js":
            self._serve_local_file(
                os.path.join(os.path.dirname(__file__), "static",
                             "hls.light.min.js"),
                "text/javascript",
                "public, max-age=31536000, immutable")
            return

        # v3.1: generic relay for Google/Apple/Translate/etc.
        if parsed.path.startswith("/g/"):
            self.handle_generic_relay(parsed, b"", None)
            return

        # v3.0: scraper / upload relays (GET side; POST/PUT/DELETE
        # are routed in do_POST/_do_write_method).
        if parsed.path.startswith("/x-scraper/"):
            self.handle_host_relay("scraper.xfree.com", "/x-scraper",
                                   parsed, b"", None)
            return
        if parsed.path.startswith("/x-upload/"):
            self.handle_host_relay("upload.xfree.com", "/x-upload",
                                   parsed, b"", None)
            return

        # v3.17: tik-porn.com as a second site (/tik/ -> the site,
        # /tikm/ -> its video host media.tik-porn.com).
        if parsed.path == "/tik" or parsed.path.startswith("/tik/") \
                or parsed.path == "/tikm" \
                or parsed.path.startswith("/tikm/"):
            self.handle_tik_proxy(parsed)
            return

        # v3.18: redgifs.com as a third site (/red/ -> the site,
        # /redapi/ -> api.redgifs.com).
        if parsed.path == "/red" or parsed.path.startswith("/red/") \
                or parsed.path == "/redapi" \
                or parsed.path.startswith("/redapi/"):
            self.handle_red_proxy(parsed)
            return

        # v3.23: redgifs' Vite build requests its chunks as bare
        # "/static/<name>" at the proxy ROOT (the __vite__mapDeps
        # array lists "static/<name>" and the preload resolves it
        # against the site root, not /red/static/ — proved in a
        # real browser 2026-11-28: 102 x 404 for /static/*.js/.css,
        # every one with Referer /red/, while the same names return
        # 200 at /red/static/; xfree.com has no such files, so the
        # React app never mounts and /red/ stays black). Route root
        # /static/* to redgifs ONLY when the request comes from a
        # /red/ page (Referer) — xfree pages keep today's
        # behaviour (they 404 at xfree.com as before).
        if parsed.path.startswith("/static/"):
            _ref = self.headers.get("Referer") or ""
            if _ref.startswith(self._own_base() + "/red/"):
                self.handle_red_proxy(
                    parsed._replace(path="/red" + parsed.path))
                return

        # v2.6: everything else is the real site, served from this
        # origin (/_nuxt/..., /api/..., /playlist, /search,
        # /<username>, ...). Unknown paths are NOT invented — the
        # upstream status/body is returned verbatim.
        self.handle_reverse_proxy(parsed)

    def send_cached_page(self, body, ctype, hit=True):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Proxy-Version", PROXY_VERSION)
        self.send_header("X-Proxy-Cache", "HIT" if hit else "MISS")
        # v1.9 diagnostic: what the upstream (Jina/direct) actually did
        # and how long it took, e.g. "jina:200:8.4s" or "jina:429:2.0s".
        upstream = getattr(self, "_upstream", "")
        if upstream:
            self.send_header("X-Upstream", upstream)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_page(self, query):
        path = (query.get("path") or [""])[0]
        if not path.startswith("/"):
            self.send_text(400, "path must start with /")
            return
        want_md = (query.get("format") or [""])[0] == "md"
        _ua = self.client_ua()
        _cls = "m" if ("Mobile" in _ua or "Android" in _ua) else "d"
        cache_key = (path, want_md, _cls)
        with _PAGE_CACHE_LOCK:
            hit = _PAGE_CACHE.get(cache_key)
            if hit is not None and time.time() - hit[2] < _PAGE_CACHE_TTL:
                self.send_cached_page(hit[0], hit[1])
                return
        # v1.9: DIRECT FIRST. Live X-Upstream measurements (2026-11-21)
        # proved Jina is currently UNREACHABLE from Render — both Jina
        # attempts throw instantly (0.1-0.3s, then ~2.2s) — while a
        # direct fetch of www.xfree.com from Render returns HTTP 200
        # with the real page (24 wall__item cards) in 1.2-1.8s. The old
        # Jina-first order wasted ~6.5s on two doomed Jina attempts +
        # sleeps before the direct fallback ever ran: that was the
        # ~9s /page cost. Direct may be Cloudflare-challenged on some
        # IPs/times (it is from this VM), so the direct body is
        # VALIDATED before use: a challenge page is never cached or
        # returned — Jina is the fallback for exactly that case.
        body = None
        last_exc = None
        upstream_info = []
        t_start = time.time()
        direct = "https://www.xfree.com" + path
        try:
            with fetch_stream(direct, {"User-Agent": self.client_ua()},
                             timeout=10) as resp:
                candidate = resp.read()
            upstream_info.append("direct:%s:%.1fs"
                                 % (resp.status, time.time() - t_start))
            if resp.status == 200 and looks_like_page(candidate):
                body = candidate
        except Exception as exc:
            last_exc = exc
            upstream_info.append("direct:%s:%.1fs"
                                 % (type(exc).__name__, time.time() - t_start))
        if body is None:
            jina_url = "https://r.jina.ai/https://www.xfree.com" + path
            headers = self.upstream_headers(
                {} if want_md else {"X-Return-Format": "html"})
            for attempt in range(2):
                try:
                    with fetch_stream(jina_url, headers, timeout=20) as resp:
                        if resp.status == 429 or resp.status >= 500:
                            upstream_info.append("jina:%s:%.1fs"
                                                 % (resp.status, time.time() - t_start))
                            retry_after = resp.headers.get("Retry-After")
                            wait = 2 * (attempt + 1)
                            if retry_after:
                                try:
                                    wait = max(wait, int(retry_after))
                                except ValueError:
                                    pass
                            time.sleep(wait)
                            continue
                        body = resp.read()
                        upstream_info.append("jina:%s:%.1fs"
                                             % (resp.status, time.time() - t_start))
                    break
                except Exception as exc:
                    last_exc = exc
                    upstream_info.append("jina:%s:%.1fs"
                                         % (type(exc).__name__, time.time() - t_start))
                    time.sleep(2 * (attempt + 1))
        self._upstream = ";".join(upstream_info)
        if body is not None:
            ctype = ("text/markdown; charset=utf-8" if want_md
                     else "text/html; charset=utf-8")
            with _PAGE_CACHE_LOCK:
                _PAGE_CACHE[cache_key] = (body, ctype, time.time())
            self.send_cached_page(body, ctype, hit=False)
            return
        self.send_text(502, "upstream failed: %s" % last_exc)

    def handle_binary(self, query, _kind):
        target = (query.get("u") or [""])[0]
        # v3.10: unwrap a double-wrapped relay URL ONCE. The app's
        # v3.9 SubtitleEngine wrapped an already-proxied /video?u=
        # URL a second time, so the target host was the proxy
        # itself — not in ALLOWED_HOSTS — and the proxy answered
        # 400 "bad or disallowed url". That 400 was the whole
        # "audio cannot be captured" subtitle failure (the mp4
        # DOES have an audio track; ffprobe proves it). One unwrap
        # only, then the normal allowed() check runs on the inner
        # URL, so no new host is ever smuggled in. The proxy's own
        # host is PROXY_BASE's hostname plus the Host header this
        # request arrived on (so it also works on a local dev
        # instance, not just on Render).
        try:
            _pt = urllib.parse.urlparse(target)
            _own = {urllib.parse.urlparse(PROXY_BASE).hostname}
            _host_hdr = (self.headers.get("Host") or "").split(":")[0]
            if _host_hdr:
                _own.add(_host_hdr)
            if _pt.hostname in _own:
                _inner = urllib.parse.parse_qs(
                    _pt.query).get("u", [""])[0]
                if _inner.startswith("https://"):
                    target = _inner
        except Exception:
            pass
        if not target or not target.startswith("https://") \
                or not self.allowed(target):
            self.send_text(400, "bad or disallowed url")
            return
        # v3.0: .js/.css via /static now come from the FAST www
        # /_nuxt/ path (pooled) instead of the slow static host.
        if _kind == "static":
            low = target.lower()
            if low.endswith(".js") or low.endswith(".css"):
                name = target.rsplit("/", 1)[-1]
                try:
                    status, resp_headers, body = pool_request(
                        "www.xfree.com", "GET", "/_nuxt/" + name,
                        {"User-Agent": self.client_ua(),
                         "Accept": self.headers.get("Accept") or "*/*"},
                        timeout=15)
                except Exception as exc:
                    self.send_text(502, "upstream failed: %s" % exc)
                    return
                self.send_response(status)
                ctype = _header_get(resp_headers, "Content-Type")
                if ctype:
                    self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                cc = _header_get(resp_headers, "Cache-Control")
                if cc:
                    self.send_header("Cache-Control", cc)
                self.send_header("X-Proxy-Version", PROXY_VERSION)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)
                return
        if _kind == "video":
            # v3.1: Range stream over a POOLED keep-alive connection
            # to cdn.xfree.com. The old urllib path paid a fresh
            # TCP+TLS handshake per Range request (0.4-0.7s each) and
            # the player fires many Range requests — that was the
            # stutter. The slot is released when the stream ends.
            # v3.11: per-request VIDEO diagnosis (ChatGPT #4). The
            # phone sends X-Request-Id on its probes and the player
            # path; the same id is echoed back as a response header
            # and printed in the VIDEO log line, so one id ties the
            # phone log to the proxy log. upstream_ms = time to get
            # the upstream response headers (pool + CDN); the
            # stream itself is timed inside stream_response_pooled.
            parsed_t = urllib.parse.urlparse(target)
            host = parsed_t.hostname
            path = parsed_t.path + (("?" + parsed_t.query)
                                    if parsed_t.query else "")
            req_id = (self.headers.get("X-Request-Id") or "").strip()
            if not req_id:
                req_id = uuid.uuid4().hex[:12]
            vlog = {"req_id": req_id,
                    "range": self.headers.get("Range") or "-",
                    "upstream_status": "-",
                    "upstream_ms": -1}
            last_exc = None
            for attempt in range(2):
                token = None
                try:
                    t_up = time.time()
                    _st, _hdrs, resp, token = pool_stream(
                        host, "GET", path, self.upstream_headers(),
                        timeout=30)
                    vlog["upstream_ms"] = int(
                        (time.time() - t_up) * 1000)
                    vlog["upstream_status"] = _st
                    self.stream_response_pooled(resp, token, vlog)
                    return
                except Exception as exc:
                    last_exc = exc
                    if token is not None:
                        release_stream(token, broken=True)
                    if attempt == 0:
                        time.sleep(0.5)
            print("VIDEO req=%s range=%s upstream=FAILED "
                  "downstream=502 error=%s" % (
                      req_id, vlog["range"], last_exc), flush=True)
            self.send_text(502, "upstream failed: %s" % last_exc)
            return
        # v3.0: thumbs + static icons via the pooled connection
        # (keep-alive) instead of a fresh TLS handshake per image.
        parsed_t = urllib.parse.urlparse(target)
        host = parsed_t.hostname
        path = parsed_t.path + (("?" + parsed_t.query)
                                if parsed_t.query else "")
        # v3.24: one retry on transient upstream 5xx / pool errors
        # (a thumb 502'd once live, then 200'd on repeat — the
        # browser shows a broken image for that thumb otherwise).
        status = None
        resp_headers = []
        body = b""
        last_exc = None
        for _attempt in range(2):
            try:
                status, resp_headers, body = pool_request(
                    host, "GET", path, self.upstream_headers(),
                    timeout=12)
                last_exc = None
            except Exception as exc:
                last_exc = exc
                status = None
            if status is not None and status < 500:
                break
            if _attempt == 0:
                time.sleep(0.3)
        if status is None:
            self.send_text(502, "upstream failed: %s" % last_exc)
            return
        self.send_response(status)
        ctype = _header_get(resp_headers, "Content-Type")
        if ctype:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for name in ("Content-Range", "Accept-Ranges", "Cache-Control"):
            value = _header_get(resp_headers, name)
            if value:
                self.send_header(name, value)
        if _kind == "image" and not _header_get(resp_headers,
                                                 "Cache-Control"):
            self.send_header("Cache-Control", "public, max-age=86400")
        self.send_header("X-Proxy-Version", PROXY_VERSION)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


def _warmup_loop(port):
    """v3.14 FIRST-LAUNCH FIX: keep the response cache warm.

    Measured 2026-11-24: a cold proxy cache serves the homepage in
    ~1.76 s and each _nuxt bundle in ~1.1-2.1 s (upstream fetch);
    warm, the same requests take ~0.72 s / ~0.4-0.8 s — 2-3x
    faster. But the cache only fills when a real client asks: the
    homepage HTML is cached 300 s (v3.16, was 120 s — shorter than
    the old 300 s warmup interval, so it expired mid-cycle) and the
    _nuxt bundles (86400 s TTL) are
    never fetched by the ping at all — so the first user load after
    any idle stretch pays the upstream latency for every asset, on
    top of the ~3 s the phone itself needs to download ~2 MB of
    HTML+JS over a 5.3 Mbps line. This daemon thread re-fetches
    the homepage (mobile UA, so the "m" cache class is warmed)
    and every _nuxt script it references through the normal
    handler path every 2 minutes, so the first real load is served
    from proxy RAM. v3.16: was every 5 minutes — but the homepage
    TTL was only 120s, so the entry expired mid-cycle and the first
    load after any idle stretch still paid a full upstream fetch.
    Ingress from xfree.com is free on Railway;
    ~2 MB per cycle is negligible. Never blocks serving: all
    errors are swallowed and the loop always sleeps.
    """
    import urllib.request
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}))  # never use env proxies
    ua = ("Mozilla/5.0 (Linux; Android 14; Redmi Note 13) "
          "AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/131.0.0.0 Mobile Safari/537.36")
    time.sleep(5)  # let the server start listening first
    while True:
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:%d/" % port,
                headers={"User-Agent": ua})
            with opener.open(req, timeout=15) as r:
                html = r.read().decode("utf-8", "ignore")
            scripts = sorted(set(re.findall(
                r'/_nuxt/[A-Za-z0-9._-]+\.js', html)))
            for path in scripts:
                try:
                    req = urllib.request.Request(
                        "http://127.0.0.1:%d%s" % (port, path),
                        headers={"User-Agent": ua})
                    with opener.open(req, timeout=15) as r:
                        r.read()
                except Exception:
                    pass
        except Exception:
            pass
        # v3.24: warm the light transcode for the first videos in
        # the anonymous feed. A deploy wipes the ephemeral /lite/
        # disk cache, so the first play after a deploy waited
        # ~4.7 s for the first segment (measured live). ensure_job
        # is non-blocking; the worker transcodes in the background
        # and the master is ready long before the user taps play.
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/rs/homepage" % port,
                headers={"User-Agent": ua})
            with opener.open(req, timeout=15) as r:
                _feed = json.loads(r.read().decode("utf-8", "ignore"))
            for _p in (_feed.get("body") or {}).get("posts", [])[:2]:
                _n = (_p.get("media") or {}).get("name")
                if _n and hls_mod.valid_name(_n):
                    hls_mod.ensure_job(_n)
        except Exception:
            pass
        # v3.17: also warm the tik-porn homepage + its _next chunks
        # (same reason: the first real load should hit proxy RAM).
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:%d/tik/" % port,
                headers={"User-Agent": ua})
            with opener.open(req, timeout=15) as r:
                tik_html = r.read().decode("utf-8", "ignore")
            for path in sorted(set(re.findall(
                    r'/_next/static/chunks/[A-Za-z0-9._-]+\.js',
                    tik_html))):
                try:
                    req = urllib.request.Request(
                        "http://127.0.0.1:%d/tik%s" % (port, path),
                        headers={"User-Agent": ua})
                    with opener.open(req, timeout=15) as r:
                        r.read()
                except Exception:
                    pass
        except Exception:
            pass
        # v3.18: also warm the redgifs homepage + its /static chunks.
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:%d/red/" % port,
                headers={"User-Agent": ua})
            with opener.open(req, timeout=15) as r:
                red_html = r.read().decode("utf-8", "ignore")
            for path in sorted(set(re.findall(
                    r'/static/[A-Za-z0-9._-]+\.js', red_html))):
                try:
                    req = urllib.request.Request(
                        "http://127.0.0.1:%d/red%s" % (port, path),
                        headers={"User-Agent": ua})
                    with opener.open(req, timeout=15) as r:
                        r.read()
                except Exception:
                    pass
        except Exception:
            pass
        time.sleep(120)  # v3.16: was 300 — must stay under the 300s page TTL


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    server = Server(("0.0.0.0", port), Handler)
    print("xfree-fa proxy listening on port %d" % port, flush=True)
    threading.Thread(target=_warmup_loop, args=(port,),
                     daemon=True, name="xf-warmup").start()
    server.serve_forever()
