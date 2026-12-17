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
        # Chain: /en/team/ -> a team -> a player -> stat table
        try:
            pg.goto(BASE + "/en/team/", wait_until="networkidle", timeout=60000); pg.wait_for_timeout(3500)
            t = pg.evaluate("""() => {
              const hrefs=[...document.querySelectorAll('a')].map(a=>a.getAttribute('href')||'').filter(Boolean);
              const teamish=[...new Set(hrefs.filter(h=>/^\\/en\\/team\\/[a-z0-9-]+\\/?$/i.test(h)))];
              const pat=[...new Set(hrefs.map(h=>h.replace(/\\d+/g,'N')))].filter(h=>/team|player|detail/i.test(h));
              return {count:teamish.length, teams:teamish, patterns:pat.slice(0,15)};
            }""")
            print(f"/en/team/ : teamLinks={t['count']}")
            for p2 in t["patterns"]: print(f"    pat {p2}")
            for tl in t["teams"][:6]: print(f"    team {tl}")
            print(f"  totalTeams={t['count']}")
            if t["teams"]:
                turl = t["teams"][0].rstrip("/") + "/player/"; turl = BASE + turl
                pg.goto(turl, wait_until="networkidle", timeout=60000); pg.wait_for_timeout(3000)
                tp = pg.evaluate("""() => {
                  const hrefs=[...document.querySelectorAll('a')].map(a=>a.getAttribute('href')||'').filter(Boolean);
                  const players=[...new Set(hrefs.filter(h=>/\\/player\\//i.test(h) && h.split('/').filter(Boolean).length>=4))];
                  const txt=(document.body.innerText||'').replace(/\\s+/g,' ');
                  return {teamName:(document.querySelector('h1,h2')||{}).innerText||'', playerLinks:players.length, players:players.slice(0,6), posWords:/outside|opposite|middle|setter|libero/i.test(txt)};
                }""")
                print(f"  TEAM '{tp['teamName'][:40]}': playerLinks={tp['playerLinks']} posWords={tp['posWords']}")
                for pl in tp["players"][:6]: print(f"    player {pl}")
                if tp["players"]:
                    purl = tp["players"][0]; purl = purl if purl.startswith("http") else BASE + purl
                    pg.goto(purl, wait_until="networkidle", timeout=60000); pg.wait_for_timeout(3000)
                    pp = pg.evaluate("""() => {
                      const tables=[...document.querySelectorAll('table')].map(tb=>{const r=[...tb.querySelectorAll('tr')];return {rows:r.length, head:(r[0]?[...r[0].querySelectorAll('th,td')].map(c=>c.innerText.trim()):[]).slice(0,30)};});
                      return {h1:(document.querySelector('h1,h2')||{}).innerText||'', tables:tables.slice(0,4), meta:(document.body.innerText||'').replace(/\\s+/g,' ').slice(0,250)};
                    }""")
                    print(f"  PLAYER '{pp['h1'][:40]}' meta='{pp['meta']}'")
                    for i,tb in enumerate(pp["tables"]): print(f"    table{i} rows={tb['rows']} head={tb['head']}")
        except Exception as e:
            print(f"chain ERR {str(e)[:120]}")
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
