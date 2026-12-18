"""Probe the PLS platform (plusliga/tauronliga/tauron1liga) from Actions.
Env: BASE (e.g. www.tauron1liga.pl), TID."""
import os, io, re, requests, pandas as pd
BASE = os.environ["BASE"].rstrip("/"); TID = os.environ.get("TID","55")
s = requests.Session(); s.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64)"
def get(u):
    r=s.get(u,timeout=60); r.encoding=r.apparent_encoding or "utf-8"; print("GET",u,"->",r.status_code,"len",len(r.text)); return r.text

# A) player list page — season dropdown + does it carry a full stats table?
pl = get(f"https://{BASE}/statsPlayers/tournament_1/{TID}/nocookies/1.html")
seasondd = re.findall(r'tournament_1/(\d+)[/.]\S*?["\'][^>]*>\s*([^<]*20\d{2}[^<]*)', pl)
print("SEASON DROPDOWN:", list(dict.fromkeys((t,re.sub(r'\s+',' ',l).strip()) for t,l in seasondd))[:12])
pids = list(dict.fromkeys(re.findall(r'/statsPlayers/id/(\d+)', pl)))
print("player links:", len(pids), "sample", pids[:4])
# card fields (name/club/position) around a player link
m = re.search(r'/statsPlayers/id/'+re.escape(pids[0]) if pids else 'NONE', pl)
if m:
    seg = pl[max(0,m.start()-400):m.start()+400]
    print("CARD CTX:", re.sub(r'<[^>]+>',' | ',seg)[:500])
try:
    lt = pd.read_html(io.StringIO(pl), decimal=",", thousands=" ")
    print("LIST PAGE tables:", len(lt), [t.shape for t in lt][:6])
    if lt:
        big=max(lt,key=lambda t:t.shape[0]*t.shape[1]); print(" LIST BIG", big.shape, "cols", [str(c) for c in big.columns][:16])
except Exception as e:
    print("list read:", str(e)[:120])

# B) player page — season selector, header position/club, T2 full
if pids:
    pid=pids[0]; pg=get(f"https://{BASE}/statsPlayers/tournament_1/{TID}/id/{pid}.html")
    sel = re.findall(r'tournament_1/(\d+)/id/\d+\.html["\'][^>]*>\s*([^<]{3,20})', pg)
    print("PLAYER SEASON SEL:", list(dict.fromkeys(sel))[:12])
    # header block (position/club) — look near the player name / top
    head = re.sub(r'<[^>]+>',' | ', pg[:6000])
    head = re.sub(r'(\s*\|\s*)+',' | ', head)
    print("HEADER:", head[:700])
    ts=pd.read_html(io.StringIO(pg), decimal=",", thousands=" ")
    for j,t in enumerate(ts):
        print(f" T{j} {t.shape}")
    # T2 is the per-match seasonal table
    cand=[t for t in ts if t.shape[1]>=20 and t.shape[0]>=2]
    if cand:
        T=cand[0]; print("SEASON TABLE cols:", [str(c) for c in T.columns]); print(T.head(2).to_string()[:1400]); print("LAST ROW:", T.tail(1).to_string()[:400])
