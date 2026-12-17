"""KOVO (Korea V-League) recon — www.kovo.co.kr. --probe tests access + finds stats/record URLs."""
import re, argparse, urllib.request, gzip
ap = argparse.ArgumentParser(); ap.add_argument("--probe", action="store_true"); args = ap.parse_args()
BASE = "https://www.kovo.co.kr"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko,en", "Accept-Encoding": "gzip"})
    r = urllib.request.urlopen(req, timeout=40); raw = r.read()
    if r.headers.get("Content-Encoding") == "gzip": raw = gzip.decompress(raw)
    return r.status, raw.decode("utf-8", "ignore")

def probe():
    print("=== PLAIN HTTP ===")
    for p in ["/", "/stats/", "/player/"]:
        try:
            st, html = get(BASE + p)
            cf = bool(re.search(r"challenge-platform|Just a moment", html, re.I))
            print(f"{p}: {st} len={len(html)} cf={cf}")
        except Exception as e:
            print(f"{p}: ERR {str(e)[:80]}")
    print("=== PLAYWRIGHT (render homepage, find stats nav) ===")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page(extra_http_headers={"Accept-Language": "ko,en"})
        pg.goto(BASE + "/", wait_until="networkidle", timeout=60000); pg.wait_for_timeout(3500)
        info = pg.evaluate("""() => {
          const links=[...document.querySelectorAll('a')].map(a=>({t:(a.innerText||'').trim(), h:a.getAttribute('href')||''}));
          const stat=links.filter(l=>/stat|record|rank|기록|순위|선수|player/i.test(l.t+l.h)).slice(0,25);
          return {total:links.length, stat:[...new Map(stat.map(s=>[s.h,s])).values()]};
        }""")
        print(f"total links={info['total']}")
        for s in info["stat"]: print(f"    '{s['t'][:24]}' -> {s['h'][:80]}")
        b.close(); print("PROBE DONE")

if args.probe: probe()
