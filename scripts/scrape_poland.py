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
    # hunt for data endpoints
    eps = set(re.findall(r'["\'](/[^"\']*(?:ajax|api|json|stats)[^"\']*)["\']', html, re.I))
    print("candidate endpoints:", sorted(eps)[:25])
    # dump HTML window around the first player-row link to see stat markup
    i = html.find("/statsPlayers/id/")
    print("\n--- HTML around first player row ---")
    print(html[max(0,i-400):i+1400])

if __name__ == "__main__":
    if "--diag" in sys.argv:
        diag()
    else:
        print("full mode not implemented yet")
