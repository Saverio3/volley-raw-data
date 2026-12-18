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

# full player card <article> (club/position/name)
if pids:
    i = pl.find(f'/statsPlayers/id/{pids[0]}')
    a = pl.rfind('<article', 0, i); b = pl.find('</article>', i)
    print("ARTICLE:", re.sub(r'\s+',' ', pl[a:b+10])[:1100])
# team page: does it list players? (club source)
tt = get(f"https://{BASE}/statsTeams/type/teamsTable/tournament_1/{TID}.html")
tids = re.findall(r'/statsTeams/\S*?/id/(\d+)\S*?tournament_1/'+re.escape(TID), tt) + re.findall(r'/statsTeams/type/teams/id/(\d+)', tt)
tids = list(dict.fromkeys(tids))
print("TEAM IDS:", tids[:6])
if tids:
    tp = get(f"https://{BASE}/statsTeams/type/teams/id/{tids[0]}/tournament_1/{TID}.html")
    tname = re.search(r'<h1[^>]*>\s*([^<]{2,40})', tp)
    print("TEAM NAME:", tname.group(1).strip() if tname else "?")
    tp_players = list(dict.fromkeys(re.findall(r'/statsPlayers/id/(\d+)', tp)))
    print("players on team page:", len(tp_players), tp_players[:5])
# B) player page — team link (club), position, T2 totals
if pids:
    pid=pids[0]; pg=get(f"https://{BASE}/statsPlayers/tournament_1/{TID}/id/{pid}.html")
    teamlinks = re.findall(r'/statsTeams/\S*?/id/(\d+)\S*?["\'][^>]*>\s*([^<]{2,30})', pg)
    print("TEAM LINKS:", list(dict.fromkeys(teamlinks))[:5])
    for kw in ["pozycja","Pozycja","Atakuj","Przyjmuj","Środkow","Srodkow","Rozgrywaj","Libero","klub","Klub","Drużyna","Druzyna","wzrost","Wzrost"]:
        i=pg.find(kw)
        if i>=0: print(f"KW[{kw}]:", re.sub(r'<[^>]+>',' ',pg[max(0,i-60):i+80]))
    # name + top header raw
    nm=re.search(r'name_[A-Z]', pg)
    if nm: print("NAMEAREA:", re.sub(r'\s+',' ', pg[nm.start()-200:nm.start()+600])[:600])
    ts=pd.read_html(io.StringIO(pg), decimal=",", thousands=" ")
    cand=[t for t in ts if t.shape[1]>=20 and t.shape[0]>=2]
    if cand:
        T=cand[0]; print("T2 rows", T.shape[0]); print("FIRST:",T.iloc[0].tolist()); print("LAST:",T.iloc[-1].tolist())
