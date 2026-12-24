#!/usr/bin/env python3
"""Zad page check: every lesson, quiz and game at phone and desktop sizes, in headless Chromium.

Usage:  python3 tests/zad_check.py [output-folder]
Needs:  pip install playwright  (and a Chromium for it)
Serves the repository root on a local port, so nothing is deployed and nothing leaves the machine.
Exit code 0 = no faults found, 1 = faults listed at the end.
"""
import functools, http.server, json, os, sys, threading
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else None
SIZES = {"phone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2),
         "desktop": dict(viewport={"width": 1366, "height": 768})}
VIEWS = ["home", "course", "learn", "games", "app", "about", "contact"]
LANGS = ["", "en", "ar"]
faults, notes = [], []


def fault(where, what):
    faults.append(f"{where}: {what}")
    print("FAULT", where, what)


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass
    handler = functools.partial(Quiet, directory=ROOT)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def overflow(page):
    return page.evaluate("""() => {
      const w = document.documentElement.clientWidth, bad = [];
      if (document.documentElement.scrollWidth > w + 1) bad.push('page scrolls sideways by ' + (document.documentElement.scrollWidth - w) + 'px');
      return bad }""")


def clipped(page, sel):
    """Visible elements matching sel whose text is cut off by their own box."""
    return page.evaluate("""sel => [...document.querySelectorAll(sel)].filter(e => e.offsetParent !== null &&
        (e.scrollWidth > e.clientWidth + 2) && getComputedStyle(e).overflowX !== 'visible')
        .map(e => (e.className || e.tagName) + ': ' + e.textContent.trim().slice(0, 40))""", sel)


def set_lang(page, lang):
    page.evaluate("l => document.querySelector(`.lang button[data-l=\"${l}\"]`).click()", lang)


def shot(page, name):
    if OUT:
        os.makedirs(OUT, exist_ok=True)
        page.screenshot(path=os.path.join(OUT, name + ".png"))


def goto(page, base, view):
    page.evaluate("v => { location.hash = v }", view)
    page.wait_for_function("v => !document.getElementById('v-' + v).hidden", arg=view)


def lessons(page, base, size):
    n = page.evaluate("() => document.querySelectorAll('#tocl button').length")
    if n != 10:
        fault(size, f"expected 10 lessons in the list, found {n}")
    for i in range(n):
        where = f"{size} lesson {i + 1}"
        if page.evaluate("i => document.querySelectorAll('#tocl button')[i].disabled", i):
            fault(where, "still locked after finishing the lesson before it")
            return
        page.evaluate("i => document.querySelectorAll('#tocl button')[i].click()", i)
        for lang in LANGS:
            set_lang(page, lang)
            for o in overflow(page):
                fault(f"{where} lang={lang or 'both'}", o)
            for c in clipped(page, "#les .opt, #les .step, #les .box, #les h1, #les .quote"):
                fault(f"{where} lang={lang or 'both'}", "text cut off: " + c)
        set_lang(page, "")
        if i in (0, 6):
            shot(page, f"{size}-lesson{i + 1}")
        if page.locator("#les .opt").count() != 3:
            fault(where, "quiz does not have 3 options")
        if not page.evaluate("() => document.getElementById('next').disabled"):
            fault(where, "Next is enabled before the quiz is answered")
        if page.locator("#og").count():  # order game inside lesson 7
            for s in range(6):
                page.evaluate("s => document.querySelector(`#og .ogb[data-s=\"${s}\"]`).click()", s)
            if page.locator("#og .ogb.ok").count() != 6 or "good" not in (page.locator("#ogm").get_attribute("class") or ""):
                fault(where, "order game did not accept the six steps in order")
        # one wrong answer first on even lessons, so both star paths are used
        if i % 2 == 0:
            page.evaluate("() => document.querySelector('#les .opt:not([data-k=\"0\"])').click()")
            if page.evaluate("() => !document.getElementById('next').disabled"):
                fault(where, "Next enabled after a wrong answer")
        page.evaluate("() => document.querySelector('#les .opt[data-k=\"0\"]').click()")
        st = page.evaluate("() => JSON.parse(localStorage.getItem('ilmify-taharah'))")
        want = 2 if i % 2 == 0 else 3
        if st["stars"].get(str(i)) != want:
            fault(where, f"stars {st['stars'].get(str(i))}, expected {want}")
        if i not in st["done"]:
            fault(where, "not recorded as done")
        if page.evaluate("() => document.getElementById('next').disabled"):
            fault(where, "Next still disabled after the right answer")
        if i == n - 1:
            page.evaluate("() => document.getElementById('next').click()")
            if not page.locator("#les .done").count():
                fault(where, "no course-complete screen")
            shot(page, f"{size}-course-complete")
    total = page.evaluate("() => document.querySelector('#pct .tot').textContent.trim()")
    notes.append(f"{size}: lessons finished, stars shown '{total}' (expected 25 / 30)")
    if "25 / 30" not in total:
        fault(size, f"star total shows '{total}', expected 25 / 30")


def play(page, gid):
    page.evaluate("id => document.querySelector(`[data-play=\"${id}\"]`).click()", gid)


def game_score(page):
    page.wait_for_selector("#gplay .gend", timeout=60000)
    return int(page.locator("#gplay .gend .big-stars b").inner_text())


def games(page, base, size):
    goto(page, base, "games")
    ids = page.evaluate("() => [...document.querySelectorAll('[data-play]')].map(b => b.dataset.play)")
    if len(ids) != 9:
        fault(size, f"expected 9 unlocked games after the course, found {len(ids)}: {ids}")
    for lang in LANGS:
        set_lang(page, lang)
        for o in overflow(page):
            fault(f"{size} games list lang={lang or 'both'}", o)
    set_lang(page, "")
    shot(page, f"{size}-games")
    scores = {}
    for gid in ids:
        where = f"{size} game {gid}"
        goto(page, base, "games")
        play(page, gid)
        for o in overflow(page):
            fault(where, o)
        typ = page.evaluate("id => GAMES_TYPE(id)", gid)
        if typ == "colour":
            for k in page.evaluate("() => [...document.querySelectorAll('#cimg .rg')].map(r => r.dataset.k)"):
                page.evaluate("k => document.querySelector(`#cimg .rg[data-k=\"${k}\"]`).dispatchEvent(new MouseEvent('click', {bubbles: true}))", k)
            shot(page, f"{size}-game-colour")
            page.click("#cdone")
        elif typ == "catch":
            page.click("#cstart")
            # follow the lowest clean drop with the basin for the whole 30 s round
            page.evaluate("""() => { window._follow = setInterval(() => {
                const ar = document.getElementById('arena'); if (!ar) return clearInterval(window._follow);
                const r = ar.getBoundingClientRect(); let best = null;
                ar.querySelectorAll('.fall').forEach(f => { if (!f.innerHTML.includes('7CC4E8')) return;
                  const b = f.getBoundingClientRect(); if (!best || b.top > best.top) best = b });
                if (best) ar.dispatchEvent(new PointerEvent('pointermove', {clientX: best.left + best.width / 2, clientY: r.top + 10, bubbles: true}));
              }, 30) }""")
            page.wait_for_timeout(3000)
            shot(page, f"{size}-game-catch")
        elif typ == "race":
            for s in range(6):
                page.evaluate("s => document.querySelector(`.rb[data-r=\"${s}\"]`).click()", s)
        elif typ == "memory":
            cards = page.evaluate("() => [...document.querySelectorAll('.mc')].map(c => c.querySelector('.face').textContent)")
            shot(page, f"{size}-game-match")
            pairs = page.evaluate("() => MEM_PAIRS()")
            idx = {t: k for k, t in enumerate(cards)}
            for a, e in pairs:
                page.evaluate("k => document.querySelector(`.mc[data-c=\"${k}\"]`).click()", idx[a])
                page.evaluate("k => document.querySelector(`.mc[data-c=\"${k}\"]`).click()", idx[e])
        elif typ == "words":
            for r in range(5):
                page.wait_for_function("r => document.querySelector('#gplay .bubble') && document.querySelector('#gplay .bubble').textContent.includes('Word ' + (r + 1) + ' of')", arg=r)
                if r == 0:
                    shot(page, f"{size}-game-words")
                    if page.evaluate("() => getComputedStyle(document.getElementById('wbox')).direction") != "rtl":
                        fault(where, "word box is not right-to-left")
                n = page.locator(".lt").count()
                for _ in range(n):
                    page.evaluate("""() => { const L = WORD_STATE(); const b = [...document.querySelectorAll('.lt:not(:disabled)')].find(b => b.dataset.ch === L.L[L.pos]); b.click() }""")
        elif typ == "pick":
            total = page.evaluate("() => PICK_LEN()")
            for r in range(total):
                page.wait_for_function("r => document.querySelector('#gplay .bubble') && document.querySelector('#gplay .bubble').textContent.includes('Question ' + (r + 1) + ' of')", arg=r)
                if r == 0:
                    shot(page, f"{size}-game-{gid}")
                page.evaluate("() => document.querySelector(`#gplay [data-ch=\"${PICK_ANSWER()}\"]`).click()")
        elif typ == "tf":
            shot(page, f"{size}-game-tf")
            for r in range(40):
                if page.locator("#gplay .gend").count():
                    break
                try:
                    page.wait_for_function("() => document.querySelector('#gplay .gend') || (document.querySelector('.tfb') && !document.querySelector('.tfb.right,.tfb.wrong'))", timeout=5000)
                except Exception:
                    fault(where, "round did not move on")
                    break
                if page.locator("#gplay .gend").count():
                    break
                page.evaluate("() => document.querySelector(`.tfb[data-tf=\"${PICK_ANSWER()}\"]`).click()")
        try:
            scores[gid] = game_score(page)
        except Exception as e:
            fault(where, f"game did not reach its end screen ({type(e).__name__})")
            continue
        best = page.evaluate("id => JSON.parse(localStorage.getItem('ilmify-taharah')).best[id]", gid)
        if best != scores[gid]:
            fault(where, f"best score saved as {best}, end screen shows {scores[gid]}")
        if not 0 <= scores[gid] <= 100:
            fault(where, f"score {scores[gid]} is outside 0 to 100")
    notes.append(f"{size}: game scores {json.dumps(scores)}")
    for gid, want in {"colour": 100, "race": 100, "match": 100, "words": 100, "pure": 100, "breaks": 100, "tay": 80, "tf": 100}.items():
        if gid in scores and scores[gid] != want:
            fault(f"{size} game {gid}", f"perfect play scored {scores[gid]}, expected {want}")
    if scores.get("catch", 0) < 40:
        fault(f"{size} game catch", f"following the clean drops scored only {scores.get('catch')}")
    # points chip = 10 per star + sum of best scores
    goto(page, base, "games")
    chip = int(page.locator("#ptschip b").inner_text())
    want = 25 * 10 + sum(scores.values())
    if chip != want:
        fault(size, f"points chip shows {chip}, expected {want}")


def regressions(page, base, size):
    # 1. leaving a game half way must not break the next one
    goto(page, base, "games")
    play(page, "pure")
    page.evaluate("() => document.querySelector(`#gplay [data-ch=\"${PICK_ANSWER()}\"]`).click()")
    page.evaluate("() => document.querySelector('[data-back]').click()")
    play(page, "match")
    page.wait_for_timeout(1800)
    if page.locator("#gplay .mc").count() != 12:
        fault(f"{size} leave-and-switch", "an answer timer from the game just left replaced the new game's screen")
    # 2. catch game left half way, then played again: one key press = one step
    goto(page, base, "games")
    for _ in range(2):
        play(page, "catch")
        page.evaluate("() => document.querySelector('[data-back]').click()")
    play(page, "catch")
    page.click("#cstart")
    page.keyboard.press("ArrowRight")
    left = page.evaluate("() => parseFloat(document.getElementById('basin').style.left)")
    if abs(left - 58) > 0.01:
        fault(f"{size} catch keys", f"one Right-arrow press moved the basin from 50% to {left}% (expected 58%)")
    page.evaluate("() => document.querySelector('[data-back]').click()")
    # 3. Start again (reset) must not break points or the games page
    goto(page, base, "learn")
    page.evaluate("() => document.getElementById('reset').click()")
    page.evaluate("() => document.querySelector('#les .opt[data-k=\"0\"]').click()")
    goto(page, base, "games")
    if page.locator("#glist .gcard").count() != 9:
        fault(f"{size} after reset", "games page did not draw its 9 cards")
    if page.locator("#ptschip b").inner_text() != "30":
        fault(f"{size} after reset", f"points chip shows {page.locator('#ptschip b').inner_text()}, expected 30")


HELPERS = """
window.GAMES_TYPE = id => GAMES.find(g => g.id === id).type;
window.MEM_PAIRS = () => GS.g.pairs;
window.WORD_STATE = () => GS;
window.PICK_LEN = () => GS.list.length;
window.PICK_ANSWER = () => GS.list[GS.n][2];
"""


def main():
    srv = serve()
    base = f"http://localhost:{srv.server_address[1]}/"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for size, opts in SIZES.items():
            ctx = browser.new_context(**opts)
            page = ctx.new_page()
            errs = []
            page.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
            page.on("console", lambda m, errs=errs: errs.append(m.text) if m.type == "error" and "ERR_" not in m.text and "Failed to load resource" not in m.text else None)
            # the page keeps its state in a block scope; expose what the test needs, read-only
            html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
            marker = "addEventListener('hashchange',route);route();"
            assert marker in html, "test hook marker not found"
            body = html.replace(marker, marker + "window.GAMES=GAMES;Object.defineProperty(window,'GS',{get:()=>GS});")
            def hooked(route, body=body):
                route.fulfill(body=body, content_type="text/html; charset=utf-8")
            page.route(base, lambda route: hooked(route))
            page.route(base + "index.html", lambda route: hooked(route))
            page.goto(base)
            page.evaluate("() => {" + HELPERS + "}")
            for view in VIEWS:
                goto(page, base, view)
                for lang in LANGS:
                    set_lang(page, lang)
                    for o in overflow(page):
                        fault(f"{size} {view} lang={lang or 'both'}", o)
                    if view in ("home", "course") and lang in ("", "ar"):
                        shot(page, f"{size}-{view}-{lang or 'both'}")
                set_lang(page, "")
            ar_dir = page.evaluate("() => { document.querySelector('.lang button[data-l=ar]').click(); const d = getComputedStyle(document.querySelector('#v-home h1 .a, #v-home .a')).direction; document.querySelector('.lang button[data-l=\"\"]').click(); return d }")
            if ar_dir != "rtl":
                fault(size, "Arabic text on the home page is not laid out right-to-left")
            goto(page, base, "learn")
            lessons(page, base, size)
            games(page, base, size)
            regressions(page, base, size)
            # sound switch is remembered
            goto(page, base, "learn")
            page.evaluate("() => document.getElementById('snd').click()")
            if page.evaluate("() => localStorage.getItem('ilmify-sound')") != "off" or page.get_attribute("#snd", "aria-pressed") != "false":
                fault(size, "sound switch did not turn off and stay off")
            page.evaluate("() => document.getElementById('snd').click()")
            if page.evaluate("() => !window._ac") :
                fault(size, "no sound was started when sound was turned back on")
            # contact form: must say plainly that nothing was sent
            goto(page, base, "contact")
            page.fill("#cn", "Test"); page.fill("#ce", "test@example.com"); page.fill("#cm", "Test")
            page.click("#cf button")
            if page.evaluate("() => document.getElementById('cfm').hidden"):
                fault(size, "contact form shows no message after Send")
            for e in errs:
                fault(f"{size} script error", e)
            ctx.close()

        # install and offline, with the real files (no test hook)
        ctx = browser.new_context(**SIZES["phone"])
        page = ctx.new_page()
        page.goto(base)
        try:
            page.wait_for_function("() => navigator.serviceWorker.controller || navigator.serviceWorker.ready.then(() => true)", timeout=15000)
            page.wait_for_function("async () => (await caches.keys()).length > 0", timeout=15000)
            page.reload()
            page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=15000)
            ctx.set_offline(True)
            page.reload()
            ok = page.evaluate("() => document.querySelectorAll('#tiles > *').length > 0 && !!document.querySelector('#heroimg svg')")
            if not ok:
                fault("offline", "page did not draw from the offline cache")
            page.evaluate("() => { location.hash = 'learn' }")
            if not page.locator("#les h1").count():
                fault("offline", "lesson did not open offline")
            imgs = page.evaluate("() => [...document.images].filter(i => !i.complete || !i.naturalWidth).length")
            if imgs:
                fault("offline", f"{imgs} images missing offline")
            notes.append("offline: page, lesson 1 and all images load with the network off")
            ctx.set_offline(False)
        except Exception as e:
            fault("offline", f"service worker check failed: {type(e).__name__}: {e}")
        man = json.load(open(os.path.join(ROOT, "manifest.webmanifest"), encoding="utf-8"))
        for ic in man["icons"]:
            p = os.path.join(ROOT, ic["src"])
            if not os.path.exists(p):
                fault("install", f"manifest icon missing: {ic['src']}")
            else:
                with open(p, "rb") as f:
                    head = f.read(24)
                w, h = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
                if f"{w}x{h}" != ic["sizes"]:
                    fault("install", f"{ic['src']} is {w}x{h}, manifest says {ic['sizes']}")
        sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
        for f in ["index.html", "manifest.webmanifest"] + [i["src"] for i in man["icons"]]:
            if f not in sw:
                fault("install", f"{f} is not in the offline list in sw.js")
        ctx.close()
        browser.close()
    srv.shutdown()
    print("\nNOTES"); [print(" -", n) for n in notes]
    print(f"\nFAULTS: {len(faults)}"); [print(" -", f) for f in faults]
    sys.exit(1 if faults else 0)


if __name__ == "__main__":
    main()
