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
    url = list_url(base, 52)  # women 2025/26
    html = get(url)
    print("LIST PAGE:", url, "len", len(html))
    # player count
    m = re.search(r"Liczba zawodnik\w+:\s*(\d+)", html)
    print("count:", m.group(1) if m else "?")
    # parse tables
    try:
        tabs = pd.read_html(io.StringIO(html))
        print("num tables:", len(tabs))
        for i, t in enumerate(tabs):
            if t.shape[0] >= 5 and t.shape[1] >= 5:
                print(f"--- table {i}: shape {t.shape}")
                print("cols:", list(t.columns))
                print(t.head(2).to_string())
                break
    except Exception as e:
        print("read_html failed:", str(e)[:200])
    # player ids
    ids = re.findall(r"/statsPlayers/id/(\d+)\.html", html)
    print("sample ids:", ids[:5], "total id links:", len(set(ids)))
    if ids:
        purl = player_url(base, ids[0])
        ptxt = get(purl)
        print("\nPLAYER PAGE:", purl, "len", len(ptxt))
        # strip tags, collapse ws, print a window likely holding stat labels
        txt = re.sub(r"<[^>]+>", " ", ptxt)
        txt = re.sub(r"\s+", " ", txt)
        print(txt[:2200])

if __name__ == "__main__":
    if "--diag" in sys.argv:
        diag()
    else:
        print("full mode not implemented yet")
