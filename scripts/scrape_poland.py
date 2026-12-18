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
    base = "https://www.tauronliga.pl"
    t = get(f"{base}/statsPlayers/nocookies/1.html")
    mt = re.search(r"<title>(.*?)</title>", t, re.S)
    print("DEFAULT title:", _h.unescape(mt.group(1)).strip() if mt else "?")
    # competition/season dropdown entries
    print("tournament links w/ labels:")
    for m in re.finditer(r'tournament_1/(\d+)[^>]*>([^<]+)</a>', t):
        print("  ", m.group(1), "->", _h.unescape(m.group(2)).strip()[:40])
    ids = re.findall(r"/statsPlayers/id/(\d+)\.html", t)
    print("first player id:", ids[0] if ids else None, "count", len(set(ids)))
    if ids:
        p = get(player_url(base, ids[0]))
        mp = re.search(r"<title>(.*?)</title>", p, re.S)
        print("player title:", _h.unescape(mp.group(1)).strip() if mp else "?")
        print("player season dropdown:")
        for m in re.finditer(r'tournament_1/(\d+)/id/\d+\.html[^>]*>([^<]+)</a>', p):
            print("  ", m.group(1), "->", _h.unescape(m.group(2)).strip()[:40])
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
