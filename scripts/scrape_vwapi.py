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
        # API hosts / endpoints in raw HTML
        hosts = set(re.findall(r'https?://([a-z0-9.\-]+\.(?:geniussports|volleyballworld|aws|cloudfront|amazonaws)[a-z.]*)', html, re.I))
        print("hosts seen:", sorted(hosts)[:15])
        eps = set(re.findall(r'["\'](https?://[^"\']*(?:api|stat|widget|genius|competition)[^"\']*)["\']', html, re.I))
        print("endpoint-ish urls:", sorted(eps)[:15])
        nd = nextdata(html)
        if nd:
            print("NEXT_DATA buildId:", nd.get("buildId"))
            keys = walk_keys(nd.get("props", {}), "props")
            # keys mentioning stats/reception/competition/api
            hot = [k for k in keys if re.search(r'(stat|recept|compet|season|player|api|runtime|config)', k, re.I)]
            print("hot keys:", hot[:40])
            # find reception anywhere in the JSON text
            blob = json.dumps(nd)
            for kw in ["reception", "receptionsTotal", "competitionId", "seasonId", "apiUrl", "baseUrl", "/api/"]:
                i = blob.lower().find(kw.lower())
                if i >= 0:
                    print(f"  [{kw}] ...{blob[max(0,i-40):i+80]}...")

if __name__ == "__main__":
    diag() if "--diag" in sys.argv else print("full not implemented")
