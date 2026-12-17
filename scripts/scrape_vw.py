"""VolleyballWorld (en.volleyballworld.com) recon — Italy SuperLega, Poland PlusLiga, etc.
--probe: test access + structure (player list, player page, stat fields incl reception/dig)."""
import re, argparse, urllib.request, gzip
ap = argparse.ArgumentParser(); ap.add_argument("--probe", action="store_true"); args = ap.parse_args()
BASE = "https://en.volleyballworld.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en", "Accept-Encoding": "gzip"})
    r = urllib.request.urlopen(req, timeout=40); raw = r.read()
    if r.headers.get("Content-Encoding") == "gzip": raw = gzip.decompress(raw)
    return r.status, raw.decode("utf-8", "ignore")

def probe():
    print("=== PLAIN HTTP ===")
    for p in ["/volleyball/competitions/superlega/players/", "/volleyball/competitions/plusliga/players/"]:
        try:
            st, html = get(BASE + p)
            cf = bool(re.search(r"challenge-platform|Just a moment", html, re.I))
            pl = len(set(re.findall(r'/players/\d+', html)))
            stats = bool(re.search(r"Reception|Dig|Attack|Block|Serve", html, re.I))
            print(f"{p}: {st} len={len(html)} playerLinks={pl} statWords={stats} cf={cf}")
        except Exception as e:
            print(f"{p}: ERR {str(e)[:80]}")
    print("=== PLAYWRIGHT ===")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page(extra_http_headers={"Accept-Language": "en"})
        # player list
        pg.goto(BASE + "/volleyball/competitions/superlega/players/", wait_until="networkidle", timeout=60000); pg.wait_for_timeout(3500)
        pl = pg.evaluate("""() => {
          const links=[...new Set([...document.querySelectorAll('a[href*="/players/"]')].map(a=>a.getAttribute('href')).filter(h=>/\\/players\\/\\d+/.test(h||'')))];
          return {count:links.length, sample:links.slice(0,4)};
        }""")
        print(f"SuperLega player list: links={pl['count']} sample={pl['sample']}")
        # player page structure
        if pl["sample"]:
            purl = pl["sample"][0]; purl = purl if purl.startswith("http") else BASE + purl
            pg.goto(purl, wait_until="networkidle", timeout=60000); pg.wait_for_timeout(3000)
            pp = pg.evaluate("""() => {
              const txt=(document.body.innerText||'').replace(/\\s+/g,' ');
              const heads=[...document.querySelectorAll('h1,h2,h3,th')].map(h=>(h.innerText||'').trim()).filter(Boolean).slice(0,30);
              const hasRec=/reception|dig|pass/i.test(txt); const hasPos=/position/i.test(txt);
              return {heads, hasRec, hasPos, meta: txt.slice(0,350)};
            }""")
            print(f"PLAYER heads={pp['heads']}")
            print(f"  hasReception/Dig={pp['hasRec']} hasPosition={pp['hasPos']}")
            print(f"  meta='{pp['meta']}'")
        b.close(); print("PROBE DONE")

if args.probe: probe()
