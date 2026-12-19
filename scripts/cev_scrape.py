"""CEV European Cups loader (old-site ASP ranking postbacks).
Per competition fetch 5 rankings (Scorer from base page, others via postback), merge by (player,team),
load into 2 CEV leagues (cev-cups-men/women), one player_seasons row per player per season.
No hit% (site exposes no attack attempts/errors). Env: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, MODE=dry|load.
"""
import re, io, os, json, requests, time, unicodedata
import pandas as pd
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
SU=os.environ["SUPABASE_URL"]; KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json"}
MODE=os.environ.get("MODE","dry")
# club-cup main draws (club-name tops, >=12 teams) from cev_discover.py
COMPS=[
 {"id":1035,"gender":"men","season":"2017-18","cup":"challenge-cup"},
 {"id":1036,"gender":"women","season":"2017-18","cup":"cev-cup"},
 {"id":1037,"gender":"women","season":"2017-18","cup":"champions-league"},
 {"id":1114,"gender":"men","season":"2018-19","cup":"champions-league"},
 {"id":1115,"gender":"men","season":"2018-19","cup":"cev-cup"},
 {"id":1120,"gender":"women","season":"2018-19","cup":"cev-cup"},
 {"id":1193,"gender":"men","season":"2019-20","cup":"champions-league"},
 {"id":1195,"gender":"men","season":"2019-20","cup":"challenge-cup"},
 {"id":1196,"gender":"women","season":"2019-20","cup":"cev-cup"},
 {"id":1197,"gender":"women","season":"2019-20","cup":"cev-cup"},
 {"id":1259,"gender":"men","season":"2020-21","cup":"champions-league"},
 {"id":1260,"gender":"men","season":"2020-21","cup":"cev-cup"},
 {"id":1261,"gender":"men","season":"2020-21","cup":"challenge-cup"},
 {"id":1262,"gender":"women","season":"2020-21","cup":"champions-league"},
 {"id":1263,"gender":"women","season":"2020-21","cup":"cev-cup"},
 {"id":1264,"gender":"women","season":"2020-21","cup":"challenge-cup"},
 {"id":1316,"gender":"men","season":"2021-22","cup":"champions-league"},
 {"id":1318,"gender":"men","season":"2021-22","cup":"cev-cup"},
 {"id":1319,"gender":"men","season":"2021-22","cup":"challenge-cup"},
 {"id":1317,"gender":"women","season":"2021-22","cup":"cev-cup"},
 {"id":1320,"gender":"women","season":"2021-22","cup":"cev-cup"},
]
CUPSHORT={"champions-league":"cl","cev-cup":"cup","challenge-cup":"challenge"}
CUPFULL={"champions-league":"CEV Champions League","cev-cup":"CEV Cup","challenge-cup":"CEV Challenge Cup"}
def rest(method,path,**kw):
    r=requests.request(method,f"{SU}/rest/v1/{path}",headers={**H,**kw.pop("headers",{})},**kw)
    if r.status_code>=300: print("REST",method,path,r.status_code,r.text[:160])
    return r
def get(u):
    for _ in range(3):
        try:
            r=S.get(u,timeout=60); r.encoding="utf-8"; return r.text
        except Exception: time.sleep(2)
    return ""
def hid(h,n):
    m=re.search(r'id="%s"[^>]*value="([^"]*)"'%n,h); return m.group(1) if m else ""
def pick(h):
    try:
        tabs=[t for t in pd.read_html(io.StringIO(h)) if t.shape[0]>=2 and "Player" in [str(c) for c in t.columns]]
        return tabs[0] if tabs else None
    except Exception: return None
def ranking(cid,rk):
    if rk=="BestScorer": return pick(get(f"{OLD}/Statistics.aspx?ID={cid}"))
    h=get(f"{OLD}/Statistics.aspx?ID={cid}")
    if "DDL_PlayerRanking" not in h: return None
    sel="ctl00$Content_Left$DDL_PlayerRanking"
    for _ in range(3):
        d={"__EVENTTARGET":sel,"__EVENTARGUMENT":"","__VIEWSTATE":hid(h,"__VIEWSTATE"),
           "__VIEWSTATEGENERATOR":hid(h,"__VIEWSTATEGENERATOR"),"__EVENTVALIDATION":hid(h,"__EVENTVALIDATION"),sel:rk}
        try:
            r=S.post(f"{OLD}/Statistics.aspx?ID={cid}",data=d,timeout=60); r.encoding="utf-8"
            t=pick(r.text)
            if t is not None: return t
        except Exception: pass
        time.sleep(2); h=get(f"{OLD}/Statistics.aspx?ID={cid}")
    return None
def deacc(s): return "".join(c for c in unicodedata.normalize("NFKD",str(s)) if not unicodedata.combining(c))
def slug(s): return re.sub(r'-+','-',re.sub(r'[^a-z0-9]+','-',deacc(s).lower())).strip('-')
def msets(v):
    m=re.match(r'\s*(\d+)\s*\((\d+)\)',str(v)); return (int(m.group(1)),int(m.group(2))) if m else (None,None)
def num(v):
    try: return int(float(str(v).replace(",",".")))
    except: return None
def scrape(cid):
    out={}
    specs={"BestScorer":("points",r"Points"),"BestSpiker":("kills",r"Killing Spikes"),
           "BestBlocker":("blocks",r"Killing Blocks"),"BestServer":("aces",r"\bAce\b")}
    for rk,(stat,col) in specs.items():
        df=ranking(cid,rk)
        if df is None: print(f"    [{cid}] {rk} MISSING"); continue
        cols=[str(x) for x in df.columns]; mm=[x for x in cols if "Played Match" in x]
        vc=[x for x in cols if re.search(col,x)]
        for _,row in df.iterrows():
            nm=str(row["Player"]).strip(); tm=str(row["Team"]).strip()
            if not nm or nm=="nan": continue
            d=out.setdefault((nm,tm),{"name":nm,"team":tm})
            if mm and d.get("matches") is None: d["matches"],d["sets"]=msets(row[mm[0]])
            if vc: d[stat]=num(row[vc[0]])
    df=ranking(cid,"BestReceiver")
    if df is not None:
        cols=[str(x) for x in df.columns]
        eff=[x for x in cols if "Efficiency" in x or "%" in x]; raw=[x for x in cols if "/" in x or "Tot Skills" in x]
        for _,row in df.iterrows():
            nm=str(row["Player"]).strip(); tm=str(row["Team"]).strip()
            if not nm or nm=="nan": continue
            d=out.setdefault((nm,tm),{"name":nm,"team":tm})
            if raw:
                mr=re.search(r'(\d+)\s*-\s*(\d+)\s*-\s*(\d+)\s*\)?\s*/\s*(\d+)',str(row[raw[0]]))
                if mr: d["rcv_pos"],_,_,d["rcv_tot"]=[int(x) for x in mr.groups()]
    else: print(f"    [{cid}] BestReceiver MISSING")
    return out
rows=[]
for c in COMPS:
    pl=scrape(c["id"])
    print(f"  comp {c['id']} {c['season']} {c['gender']}: {len(pl)} players",flush=True)
    for (nm,tm),d in pl.items(): rows.append({**d,"gender":c["gender"],"season":c["season"],"cup":c["cup"]})
print(f"\nTOTAL {len(rows)} player-comp rows")
for r in rows[:6]: print("  ",r["name"],"|",r["team"],"| m",r.get("matches"),"pts",r.get("points"),"k",r.get("kills"),"blk",r.get("blocks"),"ace",r.get("aces"),"rcvpos",r.get("rcv_pos"),"/",r.get("rcv_tot"))
if MODE!="load": print("\nDRY — no writes"); raise SystemExit
# 6 leagues keyed (cup,gender)
lids={}
for r in rows:
    key=(r["cup"],r["gender"])
    if key in lids: continue
    short=CUPSHORT[r["cup"]]; sl=f"cev-{short}-{r['gender']}"
    rest("POST","leagues",params={"on_conflict":"slug"},headers={"Prefer":"resolution=merge-duplicates,return=minimal"},
         data=json.dumps([{"slug":sl,"name":f"{CUPFULL[r['cup']]} — {'Men' if r['gender']=='men' else 'Women'}",
                           "country":"Europe","gender":r["gender"],"tier":0,"strength_coefficient":1.0}]))
    lids[key]=rest("GET","leagues",params={"slug":f"eq.{sl}","select":"id"}).json()[0]["id"]
for r in rows:
    r["pslug"]=f"{slug(r['name'])}-{r['gender']}"; r["lid"]=lids[(r["cup"],r["gender"])]
    r["cslug"]=f"cev-{CUPSHORT[r['cup']]}-{r['gender']}-{slug(r['team'])[:36]}"
clubs={r["cslug"]:{"slug":r["cslug"],"name":r["team"],"league_id":r["lid"],"country":"Europe"} for r in rows}
for i in range(0,len(clubs),200):
    rest("POST","clubs",params={"on_conflict":"slug"},headers={"Prefer":"resolution=merge-duplicates,return=minimal"},
         data=json.dumps(list(clubs.values())[i:i+200]))
cid={}
cl=list(clubs)
for i in range(0,len(cl),100):
    for x in rest("GET","clubs",params={"slug":f"in.({','.join(cl[i:i+100])})","select":"id,slug"}).json(): cid[x["slug"]]=x["id"]
players={}
for r in rows: players.setdefault(r["pslug"],{"slug":r["pslug"],"full_name":r["name"]})
pv=list(players.values())
for i in range(0,len(pv),200):
    rest("POST","players",params={"on_conflict":"slug"},headers={"Prefer":"resolution=merge-duplicates,return=minimal"},data=json.dumps(pv[i:i+200]))
pid={}; pk=list(players)
for i in range(0,len(pk),100):
    for x in rest("GET","players",params={"slug":f"in.({','.join(pk[i:i+100])})","select":"id,slug"}).json(): pid[x["slug"]]=x["id"]
best={}
for r in rows:
    k=(r["pslug"],r["lid"],r["season"])
    if k not in best or (r.get("matches") or 0)>(best[k].get("matches") or 0): best[k]=r
ps=[{"player_id":pid[r["pslug"]],"league_id":r["lid"],"club_id":cid.get(r["cslug"]),"season":r["season"],
     "competition":CUPFULL[r["cup"]],"matches":r.get("matches"),"sets_played":r.get("sets"),
     "kills":r.get("kills"),"blocks":r.get("blocks"),"aces":r.get("aces"),"points":r.get("points"),
     "receptions":r.get("rcv_tot"),"reception_pos":(round(r["rcv_pos"]/r["rcv_tot"],4) if r.get("rcv_pos") is not None and r.get("rcv_tot") else None)} for r in best.values()]
for i in range(0,len(ps),200):
    rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},
         headers={"Prefer":"resolution=merge-duplicates,return=minimal"},data=json.dumps(ps[i:i+200]))
print(f"LOADED {len(cid)} clubs, {len(pid)} players, {len(ps)} player_seasons")
