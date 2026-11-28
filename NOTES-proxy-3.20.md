# Proxy 3.20 — switch pills next to the site name (2026-11-28)

## What was wrong

Two bugs in `_inject_switch_pill` (v3.17–3.19), both fixed here:

1. **Missing semicolon (root cause of "pills never seen").** The style
   string ended with `box-shadow:0 1px 6px rgba(0,0,0,.5)` and the
   format appended `top:%dpx` with NO `;` separator, so `top` was
   swallowed into the invalid box-shadow value and never set. A
   `position:fixed` element with no `top` falls to its static position
   = bottom of the page. A live browser check confirmed the links
   existed in the DOM at the end of the link list but were invisible
   at the top. Clearing the app cache / force-stopping could not fix
   it — it was never a cache problem.
2. **Placement (user decision, 2026-11-28 evening).** The pills must sit
   NEXT TO THE SITE'S NAME/logo in the header, not floating fixed
   top-left. This supersedes the v3.17 placement.

## Fix

`_inject_switch_pill` now injects a small script (before `</body>`,
same pattern as the v3.19 lite player; no CSP on any of the three
sites, so inline scripts run) that:

- finds the logo element in the header (`header a[href="/"]` first,
  then `[class*="logo"]` / `img[alt*="logo"|"xfree"|"redgif"]`, then
  first header button; header-ish containers as fallback) and inserts
  a wrapper with the two pills immediately AFTER it;
- re-inserts if the SPA re-renders the header (throttled
  MutationObserver, 1 s, + 500 ms interval for 20 s);
- falls back to correctly-styled fixed top-left pills (all declarations
  properly `;`-terminated) only if no logo is ever found;
- pills: small dark (`rgba(15,15,15,.88)`), white text, purple `#7e1fe0`
  border, 11 px, stacked in a narrow column so they fit next to the
  logo on a phone screen; plain `<a>` links to the other two sites.

Verified header structures from live pages: xfree `<header
class="header">` (logo = center `a[href="/"]` with `img[alt="xfree"]`,
re-rendered after hydration — hence the observer); tik-porn fixed
`<header>` with first child a button holding `span.header-logo`
(`pointer-events:none` on the header — pills set `pointer-events:auto`);
redgifs shell has NO header (React renders it client-side — hence the
interval/observer retries).

## Verification (local, before push)

- `python3 -m py_compile app.py` OK; injected JS passes `node --check`
  for all three sites; no `</script>` inside the JS; no
  `rgba(0,0,0,.5)top:` anywhere in the new script.
- Local proxy run (PORT=18099, v3.20): `/tik/` 200 + script + correct
  labels; `/red/` 200 + script + correct labels; `/` 502 (transient
  upstream challenge from this VM at that moment, not the code — live
  Railway serves `/` fine); video Range 206.
- Injection function run on saved live homepages of all three sites:
  ALL PASS (script present, MutationObserver, logoEl, no bad pattern,
  no old fixed pill, correct labels, before `</body>`).
- DOM-stub functional test (node): wrapper inserted immediately after
  the logo anchor, 2 pills, hrefs `/tik/`, `/red/`, texts
  «تیک‌پورن», «ردگیفز», correct wrapper/pill styles.

## Live verification (after push — fill in)

- X-Proxy-Version: 3.20
- Homepage: 200, script + pills present, no bad pattern
- /tik/, /red/: 200 with pills
- xfree video Range: 206
- /dub/gemini-status: configured:true

## Still only the phone test can prove

Whether the pills actually render next to the site name in the app's
WebView on the user's phone (first viewport, mobile), and that tapping
them switches sites. Also: in Chrome on the phone the age-gate modal
("Only adults are allowed" / "Agree & allow all") covers the page
until dismissed — pills sit behind it until then.
