"""Probe the PLS platform (plusliga.pl / tauronliga.pl / tauron1liga.pl) from Actions.
Server-rendered, no Cloudflare. Env: BASE (e.g. www.tauron1liga.pl), TID (tournament/season id).
Goal: confirm per-season PLAYER stats (with reception + position + club) are extractable."""
import os, io, re, requests, pandas as pd
BASE = os.environ["BASE"].rstrip("/"); TID = os.environ.get("TID","55")
s = requests.Session(); s.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64)"
def get(u):
    r=s.get(u,timeout=60); r.encoding=r.apparent_encoding or "utf-8"; print("GET",u,"->",r.status_code,"len",len(r.text)); return r.text

# 1) season/tournament selector -> map seasons to tournament ids
home = get(f"https://{BASE}/statsPlayers/type/playersTable/tournament_1/{TID}.html")
sel = re.findall(r'tournament_1/(\d+)\.html"[^>]*>\s*([^<]{4,20})', home)
print("TOURNAMENTS:", list(dict.fromkeys(sel))[:12])

# 2) player classification table (all players, one season) — the ideal source
try:
    tabs = pd.read_html(io.StringIO(home), decimal=",", thousands=" ")
    print("playersTable ntables", len(tabs))
    if tabs:
        big = max(tabs, key=lambda t:t.shape[0]*t.shape[1])
        print("BIG", big.shape, "cols", [str(c) for c in big.columns])
        print(big.head(3).to_string()[:1200])
except Exception as e:
    print("playersTable read fail", str(e)[:150])

# 3) player links + one player page tables
pl = get(f"https://{BASE}/statsPlayers/tournament_1/{TID}/nocookies/1.html")
pids = re.findall(r'/statsPlayers/id/(\d+)', pl) + re.findall(r'/statsPlayers/.*?/id/(\d+)', pl)
pids = list(dict.fromkeys(pids))
print("player links on list:", len(pids), "sample", pids[:5])
if pids:
    pid = pids[0]
    pg = get(f"https://{BASE}/statsPlayers/tournament_1/{TID}/id/{pid}.html")
    # position/club hints
    for kw in ["pozycja","position","klub","club","Rozgrywaj","Atakuj","Środkow","Przyjmuj","Libero"]:
        i=pg.lower().find(kw.lower())
        if i>=0: print(f"KW[{kw}]:", re.sub(r'\s+',' ',pg[max(0,i-40):i+60]))
    try:
        ts=pd.read_html(io.StringIO(pg), decimal=",", thousands=" ")
        print("player page ntables", len(ts))
        for j,t in enumerate(ts):
            print(f" T{j} {t.shape} cols={[str(c) for c in t.columns][:14]}")
    except Exception as e:
        print("player read fail", str(e)[:150])
