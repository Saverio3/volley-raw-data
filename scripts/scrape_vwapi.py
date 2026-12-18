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
    # try the teams page
    tp = get(f"{ROOT}/teams")
    teamlinks = links(tp, rf'(/volleyball/competitions/{COMP}/teams/[^"]+)"')
    print("team links on /teams:", teamlinks[:20])
    if teamlinks:
        turl = BASE + teamlinks[0]
        tm = get(turl)
        pids = links(tm, r'/players/(\d+)"')
        print("player ids on first team:", pids[:30], "count", len(set(pids)))
        if pids:
            pu = f"{ROOT}/players/{pids[0]}"
            p = get(pu)
            i = p.find("Reception")
            print("\n--- player stat HTML around 'Reception' ---")
            print(re.sub(r"\s+"," ", p[max(0,i-1500):i+400]))

if __name__ == "__main__":
    diag() if "--diag" in sys.argv else print("full not implemented")
