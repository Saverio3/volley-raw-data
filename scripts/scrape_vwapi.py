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
URLS = {
    "statsland": f"https://en.volleyballworld.com/volleyball/competitions/{COMP}/player-statistics",
    "player":    f"https://en.volleyballworld.com/volleyball/competitions/{COMP}/players/148481",
}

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

def diag():
    for name, url in URLS.items():
        print(f"\n##### {name}")
        html = get(url)
        hosts = sorted(set(re.findall(r'https?://([a-z0-9.\-]+)', html, re.I)))
        print("ALL hosts:", [h for h in hosts if not h.endswith(".png")][:30])
        jsons = sorted(set(re.findall(r'https?://[^"\'\\\s]+\.json[^"\'\\\s]*', html, re.I)))
        print(".json refs:", jsons[:20])
        print("has __next_f:", html.count("__next_f"), " has __NEXT_DATA__:", "__NEXT_DATA__" in html)
        # windows around data keywords
        for kw in ["reception", "receptionsTotal", "bestReceiv", "competitionId", "player-statistics", "apiBase", "graphql", "playerId"]:
            i = html.lower().find(kw.lower())
            if i >= 0:
                w = html[max(0,i-60):i+120].replace("\n"," ")
                print(f"  [{kw}] ...{w}...")

if __name__ == "__main__":
    diag() if "--diag" in sys.argv else print("full not implemented")
