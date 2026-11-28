# Proxy 3.25 — redgifs /v2/feeds/modules 401 race (attach cached temp token)

Date: 2026-11-29. Railway EU West. No APK change. User-approved fix.

## Symptom (found in 3.24 verification, NOT fixed there)
Redgifs' SPA calls `/redapi/v2/feeds/modules` before its own auth
completes, so the call arrives with NO Authorization header and gets
401 — one wasted ~0.6-0.9 s round trip per red load. The SPA recovers
(feed renders, video plays), but every red switch pays the round trip.
Isolated in 3.24 by curl: token-only -> 200; session-id-only -> 401;
neither -> 401. So it is a missing-Authorization race, NOT a missing
session id (the X-Session-Id forward in 3.24 did not fix it).

## Fix (proxy/app.py only, PROXY_VERSION 3.24 -> 3.25)
- **Token attach** (`handle_red_proxy`, non-Range branch only): for
  /redapi/ calls arriving WITHOUT an Authorization header, attach the
  proxy's cached anonymous temp token as `Authorization: Bearer
  <token>`. A client-supplied token is NEVER overwritten (checked
  first). The auth endpoint itself (`/v2/auth/temporary`) is excluded
  — it needs no token. Media Range requests are untouched (segments
  work without auth, proved in 3.24).
- **Token source** (`_red_temp_token()`): reads the token from the
  existing 3.24 `_RP_CACHE` entry for `GET /redapi/v2/auth/temporary`
  (both UA classes, "m" and "d") — the same entry the SPA's own auth
  call populates. If nothing is cached, fetches one fresh from
  api.redgifs.com (single-flight via `_RED_TOKEN_LOCK`, double-checked
  inside the lock) and caches the response under both classes for
  3600 s, exactly as the normal auth path does. Any failure returns
  None and the request passes through bare, as before.
- The token is anonymous and IP-bound to this proxy's egress IP; the
  SPA would hold an equivalent token a moment later. The token VALUE
  is never logged anywhere (verified: 0 occurrences in local logs).

## Why the SPA's format matches
The redgifs bundle (common-DD3Zzbnh.js) sets
`Authorization: Bearer ${token}` from `getAccessToken()` — the
proxy attaches the identical header form. The temp-token response
is `{"token": "<JWT ~900 chars>", "addr", "agent", "session",
"rtfm"}` (verified live, keys only).

## Local verification (proxy on :18099, RAILWAY_PUBLIC_DOMAIN set)
- py_compile OK; diff vs remote head (cbfc80b2/ed0ff120) is exactly
  the 3.25 change (version + helper + hook); `handle_host_relay`
  untouched (an earlier edit landed there by mistake and was reverted
  before testing).
- Modules with NO auth, cold cache (fetch-first path): upstream
  answered 401 `WrongSender` — the token WAS attached (the error
  would otherwise be `NoAuthorizationData`), but this VM's egress
  IPv6 rotates between requests, so the token's bound IP differs from
  the API call's egress IP. Proved directly: fresh token + immediate
  modules call from the same process also 401s `WrongSender` on this
  VM. This is a VM-egress artifact, NOT a code bug — Railway's egress
  IP is stable (token flow proved working there in 3.18/3.24), so the
  live check is the deciding one.
- Modules with a BOGUS Authorization: 401 in 0.22 s (client token
  passed through, not overwritten — would have been 200 otherwise).
- Auth endpoint 200 (cache HIT); /red/ 200, /tik/ 200,
  X-Proxy-Version: 3.25; 0 token-value occurrences in the proxy log.

## Live verification (Railway, after deploy — code commit d7564e38, notes 8f8178ed, 3.25 live on first check)
- `X-Proxy-Version: 3.25`, `/health` 200.
- **Modules NO auth -> 200, 2,710 B, 0.73 s** (was 401) with real
  `modules` data; 2nd no-auth call 200 in 0.58 s; 3rd 200 in 0.86 s
  (cached-token path). **The race is fixed: the wasted ~0.6-0.9 s
  round trip per red load is gone.**
- Modules with a BOGUS Authorization -> 401 in 0.56 s (client token
  passed through, NOT overwritten — proved live).
- Auth endpoint 200 in 0.50 s; feed search 200, 30,862 B, 0.83 s.
- /red/ 200 (0.57 s), /tik/ 200 (0.60 s), xfree / 200 (0.72 s) with
  both pills (1 occurrence each); xfree video Range 206 (0.93 s);
  `/dub/gemini-status` configured:true; /static/ with Referer /red/
  -> 200 (0.61 s).
- Tik feed 200, 100 gifs: sd/hd/poster still RAW media.redgifs.com
  URLs, thumbnail via /g/ (3.22 rule preserved).

## Preserved (re-verified live)
- Feed JSON sd/hd/poster stay RAW media.redgifs.com URLs.
- /static/ Referer routing for /red/ still works.
- Switch pills stay next to the site logo; X-Session-Id still forwarded.
