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
    pid = ids[0]
    purl = player_url(base, pid)
    ptxt = get(purl)
    print("PLAYER PAGE", purl, "len", len(ptxt))
    # season selector?
    sel = set(re.findall(r'(tournament_1/\w+)', ptxt))
    print("tournament refs on player page:", sorted(sel)[:12])
    # dump windows around each Polish stat keyword
    for kw in ["Przyj", "Atak", "Blok", "Zagryw", "Punkt", "Sety", "Mecze", "sezon", "Sezon"]:
        j = ptxt.find(kw)
        if j >= 0:
            w = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ptxt[max(0,j-80):j+300]))
            print(f"\n[{kw}] {w}")

if __name__ == "__main__":
    if "--diag" in sys.argv:
        diag()
    else:
        print("full mode not implemented yet")
