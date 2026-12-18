"""PlusLiga (men) + Tauron Liga (women) scraper/loader — runs in GitHub Actions (open internet).
Pages are static HTML (no Cloudflare). Two modes:
  --diag : fetch one season's player-list stats table + one player page, print structure, exit.
  (full) : parse all configured seasons, compute pos-v1, load to Supabase.
"""
import sys, re, io
import requests
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}

SITES = {
    "men":   {"base": "https://www.plusliga.pl",   "lslug": "pl-a1-men"},
    "women": {"base": "https://www.tauronliga.pl",  "lslug": "pl-a1-women"},
}

def get(url):
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    return r.text

def list_url(base, season_id):
    return f"{base}/statsPlayers/tournament_1/{season_id}/nocookies/1.html"

def player_url(base, pid):
    return f"{base}/statsPlayers/id/{pid}.html"

def diag():
    import html as _h
    base = "https://www.plusliga.pl"
    tid = 52  # PlusLiga men 2025/26
    lst = get(list_url(base, tid))
    # name map from list page: alt="..." next to /statsPlayers/id/{id}
    names = dict(re.findall(r'/statsPlayers/id/(\d+)\.html"[^>]*>\s*<img[^>]*alt="([^"]+)"', lst))
    pid = next(iter(names))
    print("sample name from list:", pid, names.get(pid))
    # scoped player page
    p = get(f"{base}/statsPlayers/tournament_1/{tid}/id/{pid}.html")
    # position
    mp = re.search(r"(Rozgrywaj\w+|Przyjmuj\w+|Atakuj\w+|[ŚS]rodkow\w+|Libero)", p)
    print("position token:", mp.group(1) if mp else "?")
    tabs = pd.read_html(io.StringIO(p), flavor="lxml", decimal=",", thousands=" ")
    print("num tables", len(tabs))
    t1 = tabs[1]
    print("table1 shape", t1.shape, "-> row:")
    print(list(t1.iloc[0].values))
    return

def _old():
    base = SITES["women"]["base"]
    url = list_url(base, 52) + "?lang=en"  # women 2025/26, English labels
    html = get(url)
    print("LIST PAGE:", url, "len", len(html))
    ids = re.findall(r"/statsPlayers/id/(\d+)\.html", html)
    pid = ids[0]
    purl = player_url(base, pid)
    ptxt = get(purl)
    print("PLAYER PAGE", purl, "len", len(ptxt))
    # season selector?
    sel = set(re.findall(r'(tournament_1/\w+)', ptxt))
    print("tournament refs on player page:", sorted(sel)[:12])
    # all tables on the player page
    try:
        tabs = pd.read_html(io.StringIO(ptxt), flavor="lxml", decimal=",", thousands=".")
        print("num tables:", len(tabs))
        for i, t in enumerate(tabs):
            print(f"-- table {i}: shape {t.shape}")
            print("   cols:", [str(c) for c in t.columns][:25])
            print(t.head(3).to_string()[:1500])
    except Exception as e:
        print("read_html failed:", str(e)[:200])
    # raw HTML around seasonal section to see season labels
    j = ptxt.find("Statystyki sezonowe")
    print("\n=== RAW around 'Statystyki sezonowe' ===")
    print(ptxt[j:j+3000])

if __name__ == "__main__":
    if "--diag" in sys.argv:
        diag()
    else:
        print("full mode not implemented yet")
