"""SV.League (Japan) scraper — svleague.jp. Player detail pages carry full season
stats (attack/block/serve/reception). --probe tests access + structure."""
import re, argparse, urllib.request, gzip

ap = argparse.ArgumentParser()
ap.add_argument("--probe", action="store_true")
args = ap.parse_args()

BASE = "https://www.svleague.jp"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
HEADERS = {"User-Agent": UA,
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
           "Accept-Language": "en-US,en;q=0.9,ja;q=0.8", "Accept-Encoding": "gzip, deflate",
           "Referer": "https://www.svleague.jp/en/"}

def get(url):
    req = urllib.request.Request(url, headers=HEADERS)
    r = urllib.request.urlopen(req, timeout=40)
    raw = r.read()
    if r.headers.get("Content-Encoding") == "gzip": raw = gzip.decompress(raw)
    return r.status, raw.decode("utf-8", "ignore")

CANDIDATES = [
    "/en/", "/en/sv_men/team/detail/268", "/en/sv_women/player/detail/4076",
    "/en/sv_men/", "/en/sv_women/team", "/sv_women/player/detail/4076",
]

def http_probe():
    print("=== PLAIN HTTP ===")
    for p in CANDIDATES:
        try:
            st, html = get(BASE + p)
            tl = len(set(re.findall(r'/team/detail/\d+', html)))
            pl = len(set(re.findall(r'/player/detail/\d+', html)))
            stats = bool(re.search(r"Reception|Attack|Block|Serve|Total Points", html, re.I))
            cf = bool(re.search(r"challenge-platform|Just a moment", html, re.I))
            print(f"{p}: {st} len={len(html)} team={tl} player={pl} stats={stats} cf={cf}")
            smp = re.findall(r'/(?:team|player)/detail/\d+', html)[:6]
            if smp: print(f"    {smp}")
        except Exception as e:
            print(f"{p}: ERR {str(e)[:90]}")

def pw_probe():
    print("=== PLAYWRIGHT ===")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page(extra_http_headers={"Accept-Language": "en"})
        # First: render the live /en/ root and dump its actual nav + link patterns
        try:
            pg.goto(BASE + "/en/", wait_until="networkidle", timeout=60000); pg.wait_for_timeout(3500)
            root = pg.evaluate("""() => {
              const hrefs=[...document.querySelectorAll('a')].map(a=>a.getAttribute('href')||'').filter(Boolean);
              const pat=[...new Set(hrefs.map(h=>h.replace(/\\d+/g,'N')))].filter(h=>/player|team|club|stat|rank|standing|schedule|sv_|v_/i.test(h));
              const nav=[...document.querySelectorAll('nav a, header a')].map(a=>(a.innerText||'').trim()+'='+(a.getAttribute('href')||'')).filter(x=>x.length>1).slice(0,25);
              return {totalLinks:hrefs.length, patterns:pat.slice(0,30), nav};
            }""")
            print(f"/en/ ROOT: links={root['totalLinks']}")
            for p2 in root["patterns"]: print(f"    pat {p2}")
            for n in root["nav"]: print(f"    nav {n}")
        except Exception as e:
            print(f"/en/ root ERR {str(e)[:100]}")
        for p_ in []:
            try:
                resp = pg.goto(BASE + p_, wait_until="networkidle", timeout=60000)
                pg.wait_for_timeout(2500)
                info = pg.evaluate("""() => ({
                  teamLinks: new Set([...document.querySelectorAll('a[href*="/team/detail/"]')].map(a=>a.getAttribute('href'))).size,
                  playerLinks: new Set([...document.querySelectorAll('a[href*="/player/detail/"]')].map(a=>a.getAttribute('href'))).size,
                  tables: document.querySelectorAll('table').length,
                  h1: (document.querySelector('h1,h2')||{}).innerText||'',
                  hasStats: /Reception|Attack|Block|Total Points/i.test(document.body.innerText||''),
                  sample: [...document.querySelectorAll('a[href*="/detail/"]')].slice(0,6).map(a=>a.getAttribute('href'))
                })""")
                print(f"{p_}: http={resp.status if resp else '?'} teamLinks={info['teamLinks']} playerLinks={info['playerLinks']} tables={info['tables']} stats={info['hasStats']} h1='{info['h1'][:40]}'")
                print(f"    sample={info['sample']}")
            except Exception as e:
                print(f"{p_}: ERR {str(e)[:100]}")
        b.close()

if args.probe:
    http_probe()
    try: pw_probe()
    except Exception as e: print("pw ERR", str(e)[:120])
    print("PROBE DONE")
