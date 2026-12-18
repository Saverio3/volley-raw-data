"""Italy Lega Volley stats (legacy ASP, server-rendered). Runs in GitHub Actions.
Women: ww5.legavolleyfemminile.it/Statistiche_i.asp
--diag: fetch one role page, dump role/serie/season filter values + table columns + rows.
"""
import sys, re, io
import requests
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
BASE_W = "https://ww5.legavolleyfemminile.it/Statistiche_i.asp"

def get(url):
    r = requests.get(url, headers=UA, timeout=60)
    r.encoding = r.apparent_encoding or "utf-8"
    print("GET", url, "->", r.status_code, "len", len(r.text))
    return r.text

def diag():
    html = get(f"{BASE_W}?TipoStat=2.4&Serie=1&Ruolo=5")
    # filter option values + labels
    for key in ["Ruolo", "Serie", "TipoStat", "dal", "al"]:
        opts = re.findall(rf'{key}=([0-9.]+)[^>]*>([^<]{{1,30}})', html)
        # also <option value=..>label
        opts += re.findall(rf'<option value="?([0-9./]+)"?[^>]*>\s*([^<]{{1,30}})', html)
        uniq = []
        seen=set()
        for v,l in opts:
            l=re.sub(r"\s+"," ",l).strip()
            if (v,l) not in seen: seen.add((v,l)); uniq.append((v,l))
        print(f"\n{key} options:", uniq[:20])
    # tables
    try:
        tabs = pd.read_html(io.StringIO(html), decimal=",", thousands=".")
        print("\nnum tables:", len(tabs))
        big = max(tabs, key=lambda t: t.shape[0]*t.shape[1])
        print("biggest:", big.shape)
        print("COLS:", [str(c) for c in big.columns])
        print(big.head(3).to_string()[:1800])
    except Exception as e:
        print("read_html fail:", str(e)[:200])
        # dump a window around a stat header to inspect markup
        i = html.lower().find("ricezione")
        print(html[max(0,i-200):i+600] if i>=0 else html[:600])

if __name__ == "__main__":
    diag() if "--diag" in sys.argv else print("full tbd")
