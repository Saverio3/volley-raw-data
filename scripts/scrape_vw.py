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
    print("=== PLAIN HTTP + embedded JSON ===")
    st, html = get(BASE + "/volleyball/competitions/superlega/players/")
    print(f"superlega list: {st} len={len(html)}")
    # Next.js / embedded JSON?
    for marker in ["__NEXT_DATA__", "application/json", "window.__", "self.__next_f"]:
        print(f"  has {marker}: {marker in html}")
    # player id patterns in raw html
    for pat in [r'/players/(\d+)', r'players\\+/(\d+)', r'playerId\\?["\s:=]+(\d+)', r'"id":(\d+)', r'/(\d{6})\\"']:
        ids = re.findall(pat, html)
        print(f"  pattern {pat[:26]}: {len(set(ids))} ids e.g. {list(set(ids))[:4]}")
    i = html.lower().find('"player')
    if i < 0: i = html.lower().find('playerid')
    if i < 0: i = html.find('/players/')
    print(f"  snippet: {html[max(0,i-40):i+320] if i>=0 else 'NOT FOUND'}")
    # a player page: look for stat JSON + reception
    st2, ph = get(BASE + "/volleyball/competitions/superlega/players/152408")
    print(f"player page: {st2} len={len(ph)} reception={'reception' in ph.lower() or 'dig' in ph.lower()}")
    m = re.search(r'__NEXT_DATA__[^>]*>(.*?)</script>', ph, re.S)
    if m: print(f"  NEXT_DATA sample: {m.group(1)[:600]}")
    print("=== PLAYWRIGHT network capture ===")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page(extra_http_headers={"Accept-Language": "en"})
        hits = []
        def on_resp(r):
            try:
                ct = r.headers.get("content-type", ""); u = r.url
                if "json" in ct or re.search(r"/api/|graphql|/players|/competition|stats|feed", u, re.I):
                    hits.append((r.status, ct.split(";")[0], u))
            except Exception: pass
        pg.on("response", on_resp)
        pg.goto(BASE + "/volleyball/competitions/superlega/players/", wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(6000)
        print("--- API/data requests ---")
        seen = set()
        for st, ct, u in hits:
            k = re.sub(r"\d+", "N", u)
            if k in seen: continue
            seen.add(k); print(f"  [{st}] {ct} {u[:150]}")
        pl = pg.evaluate("""() => {
          const links=[...new Set([...document.querySelectorAll('a[href*="/players/"]')].map(a=>a.getAttribute('href')).filter(h=>/\\/players\\/\\d+/.test(h||'')))];
          return {count:links.length, sample:links.slice(0,4)};
        }""")
        print(f"SuperLega player list: links={pl['count']} sample={pl['sample']}")
        # player page structure
        if pl["sample"]:
            purl = pl["sample"][0]; purl = purl if purl.startswith("http") else BASE + purl
            pg.goto(purl, wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(4000)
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
