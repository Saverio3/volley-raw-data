"""Crack Volleyball World (Genius Sports) data source. Runs in GitHub Actions.
--diag: fetch a competition stats page + a player page, extract __NEXT_DATA__,
        find buildId, API hosts, competition/season ids, and whether stats (incl
        reception) are embedded. Print compact findings.
"""
import sys, re, json
import requests

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "en"}

COMP = "legavolley-femminile-a1"   # Italy women on VW
BASE = "https://en.volleyballworld.com"
ROOT = f"{BASE}/volleyball/competitions/{COMP}"

def get(url):
    r = requests.get(url, headers=UA, timeout=60)
    print("GET", url, "->", r.status_code, "len", len(r.text))
    return r.text

def nextdata(html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m: return None
    try: return json.loads(m.group(1))
    except Exception as e:
        print("  NEXT_DATA parse fail:", str(e)[:100]); return None

def walk_keys(o, prefix="", depth=0, out=None):
    if out is None: out = []
    if depth > 4: return out
    if isinstance(o, dict):
        for k, v in o.items():
            out.append(f"{prefix}.{k}")
            walk_keys(v, prefix+"."+k, depth+1, out)
    return out

def links(html, pat):
    return sorted(set(re.findall(pat, html)))

def diag():
    root = get(ROOT)
    # internal section links
    secs = links(root, rf'(/volleyball/competitions/{COMP}/[a-z\-]+)"')
    print("sections:", secs[:20])
    teamlinks = links(root, rf'(/volleyball/competitions/{COMP}/teams/[^"]+)"')
    print("team links on root:", teamlinks[:20])
    # teams page: dump all internal link patterns
    tp = get(f"{ROOT}/teams")
    alllinks = links(tp, r'href="(/volleyball/competitions/[^"]+)"')
    import collections
    pats = collections.Counter(re.sub(r'/[^/]*\d[^/]*', '/<X>', l) for l in alllinks)
    print("link patterns on /teams:", dict(list(pats.items())[:20]))
    print("sample team-ish links:", [l for l in alllinks if 'team' in l][:10])
    print("sample player links:", [l for l in alllinks if 'player' in l][:10])
    # also check player-statistics page for how many players it lists
    ps = get(f"{ROOT}/player-statistics")
    psp = links(ps, r'/players/(\d+)')
    print("player ids on player-statistics:", len(set(psp)), sorted(set(psp))[:10])

def sniff():
    """Use a headless browser to capture the data API calls the page makes."""
    from playwright.sync_api import sync_playwright
    seen = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.on("response", lambda r: seen.append((r.status, r.headers.get("content-type",""), r.url)))
        for path in ["/player-statistics", "/teams"]:
            print(f"\n##### load {path}")
            try:
                pg.goto(ROOT + path, wait_until="domcontentloaded", timeout=60000)
            except Exception as e:
                print("  goto warn:", str(e)[:80])
            pg.wait_for_timeout(8000)
        b.close()
    # print data-ish responses (json / api / stats), skip assets+analytics
    print("\n=== captured data responses ===")
    for st, ct, url in seen:
        if re.search(r'png|jpg|svg|css|woff|gif|\.js($|\?)|googletag|cookielaw|facebook|gstatic|analytics', url, re.I):
            continue
        if "json" in ct.lower() or re.search(r'api|stat|player|competition|team|graphql|\.json', url, re.I):
            print(st, ct[:30], url[:200])

if __name__ == "__main__":
    if "--sniff" in sys.argv: sniff()
    elif "--diag" in sys.argv: diag()
    else: print("full not implemented")
