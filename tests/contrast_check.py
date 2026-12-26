"""Contrast of the Arabic and English text on every filled button and pill, in light and dark theme and the 3 language modes.
Run: python3 tests/contrast_check.py      (Playwright and Chromium). Lists every text under 4.5:1 (WCAG 1.4.3).
Exit code 1 if the Arabic on Qatra's main button is one of them. The gold on the lesson tiles is a known open point."""
import functools, http.server, pathlib, sys, threading
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = r"""() => {
  const cv = document.createElement('canvas'); cv.width = cv.height = 1; const cx = cv.getContext('2d', { willReadFrequently: true });
  const rgb = c => { cx.clearRect(0, 0, 1, 1); cx.fillStyle = c; cx.fillRect(0, 0, 1, 1); return [...cx.getImageData(0, 0, 1, 1).data]; };
  const lum = c => { const f = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const out = [];
  for (const b of document.querySelectorAll('a,button')) { const bg = rgb(getComputedStyle(b).backgroundColor); if (bg[3] < 255 || !b.offsetParent || b.disabled) continue;
    for (const t of [b, ...b.querySelectorAll('.a,.e')]) { if (![...t.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) || !t.getClientRects().length) continue;
      const own = rgb(getComputedStyle(t).backgroundColor); if (own[3]) continue;
      const x = lum(rgb(getComputedStyle(t).color)), y = lum(bg); out.push({ text: t.textContent.trim().slice(0, 30), id: b.id || b.className, go: !!b.closest('#qbub') && b.classList.contains('go'), arabic: t.classList.contains('a'), r: +((Math.max(x, y) + .05) / (Math.min(x, y) + .05)).toFixed(2) }); } }
  return out; }"""

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base, low, seen, main_btn = f"http://127.0.0.1:{srv.server_port}/", {}, 0, []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for theme in ("light", "dark"):
            for w, h in ((390, 844), (1366, 768)):
                c = b.new_context(viewport={"width": w, "height": h}, color_scheme=theme)
                p = c.new_page(); p.route("**/*", lambda r: r.continue_() if r.request.url.startswith((base, "data:")) else r.abort())
                p.goto(base); p.wait_for_timeout(500)
                for mode in ("both", "ar", "en"):
                    p.evaluate("m => m === 'both' ? document.body.removeAttribute('data-l') : document.body.dataset.l = m", mode); p.wait_for_timeout(250)
                    for o in p.evaluate(JS):
                        seen += 1
                        if o["go"] and o["arabic"]: main_btn.append((theme, w, mode, o["r"]))
                        if o["r"] < 4.5: low[(theme, o["id"], o["text"])] = o["r"]
                c.close()
        b.close()
    srv.shutdown()
    print("Arabic on Qatra's main button:", sorted({(t, r) for t, _, _, r in main_btn}), f"({len(main_btn)} readings)")
    for k, r in sorted(low.items(), key=lambda x: x[1]): print(f"  LOW {r}  {k}")
    print(f"{seen} readings on the home page, {len(low)} different texts under 4.5:1")
    return 0 if main_btn and all(r >= 4.5 for *_, r in main_btn) else 1

if __name__ == "__main__":
    sys.exit(main())
