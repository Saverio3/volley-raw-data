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
    base = SITES["women"]["base"]
    url = list_url(base, 52) + "?lang=en"  # women 2025/26, English labels
    html = get(url)
    print("LIST PAGE:", url, "len", len(html))
    ids = re.findall(r"/statsPlayers/id/(\d+)\.html", html)
    print("unique id links:", len(set(ids)))
    for parser in ("lxml", "bs4", "html5lib"):
        try:
            tabs = pd.read_html(io.StringIO(html), flavor=parser)
        except Exception as e:
            print(f"[{parser}] failed: {str(e)[:120]}"); continue
        print(f"[{parser}] num tables: {len(tabs)}")
        big = max(tabs, key=lambda t: t.shape[0]*t.shape[1]) if tabs else None
        if big is not None:
            print("biggest table shape:", big.shape)
            print("COLS:", [str(c) for c in big.columns])
            print(big.head(3).to_string())
        break

if __name__ == "__main__":
    if "--diag" in sys.argv:
        diag()
    else:
        print("full mode not implemented yet")
