"""CEV European Cups scraper (old-site ASP ranking postbacks).
Per competition: fetch 5 player rankings (Scorer/Spiker/Blocker/Server/Receiver),
merge by (player, team), load into 6 CEV 'leagues'. No hit% (site has no attack attempts/errors).
COMPS filled from cev_discover.py output. Env: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY. MODE=dry|load.
"""
import re, io, os, json, requests, collections, time, unicodedata
import pandas as pd
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
SU=os.environ["SUPABASE_URL"]; KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json"}
MODE=os.environ.get("MODE","dry")
COMPS=json.loads(os.environ.get("COMPS","[]"))  # [{"id":1259,"cup":"champions-league","gender":"men","season":"2020-21"},...]
CUP_NAME={"champions-league":"CEV Champions League","cev-cup":"CEV Cup","challenge-cup":"CEV Challenge Cup"}
def rest(method,path,**kw):
    r=requests.request(method,f"{SU}/rest/v1/{path}",headers={**H,**kw.pop("headers",{})},**kw)
    if r.status_code>=300: print("REST",method,path,r.status_code,r.text[:200])
    return r
def get(u):
    for _ in range(3):
        try:
            r=S.get(u,timeout=60); r.encoding="utf-8"; return r.text
        except Exception: time.sleep(2)
    return ""
def hid(h,n):
    m=re.search(r'id="%s"[^>]*value="([^"]*)"'%n,h); return m.group(1) if m else ""
def base_table(cid):
    h=get(f"{OLD}/Statistics.aspx?ID={cid}")
    try:
        tabs=[t for t in pd.read_html(io.StringIO(h)) if t.shape[0]>=2 and "Player" in [str(c) for c in t.columns]]
        return tabs[0] if tabs else None
    except Exception: return None
def ranking(cid,rk):
    if rk=="BestScorer": return base_table(cid)
    h=get(f"{OLD}/Statistics.aspx?ID={cid}")
    if "DDL_PlayerRanking" not in h: return None
    sel="ctl00$Content_Left$DDL_PlayerRanking"
    d={"__EVENTTARGET":sel,"__EVENTARGUMENT":"","__VIEWSTATE":hid(h,"__VIEWSTATE"),
       "__VIEWSTATEGENERATOR":hid(h,"__VIEWSTATEGENERATOR"),"__EVENTVALIDATION":hid(h,"__EVENTVALIDATION"),sel:rk}
    for _ in range(3):
        try:
            r=S.post(f"{OLD}/Statistics.aspx?ID={cid}",data=d,timeout=60); r.encoding="utf-8"
            tabs=[t for t in pd.read_html(io.StringIO(r.text)) if t.shape[0]>=2 and "Player" in [str(c) for c in t.columns]]
            if tabs: return tabs[0]
        except Exception: pass
        time.sleep(2); h=get(f"{OLD}/Statistics.aspx?ID={cid}")
        d["__VIEWSTATE"]=hid(h,"__VIEWSTATE"); d["__EVENTVALIDATION"]=hid(h,"__EVENTVALIDATION")
    return None
def deaccent(s): return "".join(c for c in unicodedata.normalize("NFKD",s) if not unicodedata.combining(c))
def slugify(s): return re.sub(r'-+','-',re.sub(r'[^a-z0-9]+','-',deaccent(str(s)).lower())).strip('-')
def msets(v):  # "14 (47)" -> (14,47)
    m=re.match(r'\s*(\d+)\s*\((\d+)\)',str(v)); return (int(m.group(1)),int(m.group(2))) if m else (None,None)
def num(v):
    try: return int(float(str(v).replace(",",".")))
    except: return None

def ensure_league(cup,gender):
    slug=f"cev-{cup}-{gender}"
    rest("POST","leagues",params={"on_conflict":"slug"},headers={"Prefer":"resolution=merge-duplicates,return=minimal"},
         data=json.dumps([{"slug":slug,"name":f"{CUP_NAME[cup]} — {'Men' if gender=='men' else 'Women'}",
                           "country":"Europe","gender":gender,"tier":0,"strength_coefficient":1.0}]))
    return rest("GET","leagues",params={"slug":f"eq.{slug}","select":"id"}).json()[0]["id"]

def scrape_comp(c):
    specs={"BestScorer":("points","Points|Total Points"),"BestSpiker":("kills","Killing Spikes"),
           "BestBlocker":("blocks","Killing Blocks"),"BestServer":("aces","Ace"),
           "BestReceiver":("rcv",None)}
    players={}  # (pname,team) -> dict
    for rk,(stat,col) in specs.items():
        df=ranking(c["id"],rk)
        if df is None: print(f"    [{c['id']}] {rk} MISSING"); continue
        cols=[str(x) for x in df.columns]
        for _,row in df.iterrows():
            name=str(row["Player"]).strip(); team=str(row["Team"]).strip()
            if not name or name=="nan": continue
            k=(name,team); d=players.setdefault(k,{"name":name,"team":team})
            mm=[x for x in cols if "Played Match" in x]
            if mm: d["matches"],d["sets"]=msets(row[mm[0]])
            if rk=="BestReceiver":
                eff=[x for x in cols if "Efficiency" in x or "%" in x]
                raw=[x for x in cols if "Tot Skills" in x or "/" in x]
                if eff: d["rcv_pos_pct"]=str(row[eff[0]])
                if raw:
                    mr=re.search(r'\(?\s*(\d+)\s*-\s*(\d+)\s*-\s*(\d+)\s*\)?\s*/\s*(\d+)',str(row[raw[0]]))
                    if mr: d["rcv_pos"],d["rcv_neg"],d["rcv_err"],d["rcv_tot"]=map(int,mr.groups())
            else:
                valcol=[x for x in cols if re.search(col,x)]
                if valcol: d[stat]=num(row[valcol[0]])
    return players

allrows=[]; 
leagues={}
for c in COMPS:
    lid=leagues.get((c["cup"],c["gender"])) or leagues.setdefault((c["cup"],c["gender"]),ensure_league(c["cup"],c["gender"]) if MODE=="load" else -1)
    pl=scrape_comp(c)
    print(f"  comp {c['id']} {c['season']} {c['cup']} {c['gender']}: {len(pl)} players")
    for (name,team),d in pl.items():
        allrows.append({**d,"league":(c["cup"],c["gender"]),"lid":lid,"season":c["season"],
                        "cup":c["cup"],"gender":c["gender"]})
print(f"\nTOTAL {len(allrows)} player-comp rows across {len(COMPS)} comps")
# sample
for r in allrows[:6]: print("  ",r.get("name"),"|",r.get("team"),"| m",r.get("matches"),"pts",r.get("points"),"k",r.get("kills"),"blk",r.get("blocks"),"ace",r.get("aces"),"rcv%",r.get("rcv_pos_pct"))
if MODE!="load":
    print("\nDRY — no DB writes"); raise SystemExit
# ---- LOAD ----
# players: slug by name+gender; clubs: per CEV league, slug cev-{cup}-{gender}-{teamslug}
pslugs={}; cslugs={}
for r in allrows:
    r["pslug"]=f"{slugify(r['name'])}-{r['gender']}"
    r["cslug"]=f"cev-{r['cup']}-{r['gender']}-{slugify(r['team'])[:40]}"
# upsert clubs
clubs={}
for r in allrows:
    clubs[r["cslug"]]={"slug":r["cslug"],"name":r["team"],"league_id":r["lid"],"country":"Europe"}
rest("POST","clubs",params={"on_conflict":"slug"},headers={"Prefer":"resolution=merge-duplicates,return=minimal"},
     data=json.dumps(list(clubs.values())))
cid={x["slug"]:x["id"] for x in rest("GET","clubs",params={"slug":f"in.({','.join(clubs)})","select":"id,slug"}).json()}
# upsert players (keep existing; CEV player may already exist from domestic — match by slug)
pl={}
for r in allrows:
    pl.setdefault(r["pslug"],{"slug":r["pslug"],"full_name":r["name"]})
rest("POST","players",params={"on_conflict":"slug"},headers={"Prefer":"resolution=merge-duplicates,return=minimal"},
     data=json.dumps(list(pl.values())))
pid={x["slug"]:x["id"] for x in rest("GET","players",params={"slug":f"in.({','.join(pl)})","select":"id,slug"}).json()}
# player_seasons: dedupe by (player, league, season) keeping max matches
best={}
for r in allrows:
    k=(r["pslug"],r["lid"],r["season"])
    if k not in best or (r.get("matches") or 0)>(best[k].get("matches") or 0): best[k]=r
ps=[]
for (ps_slug,lid,season),r in best.items():
    ps.append({"player_id":pid[r["pslug"]],"league_id":lid,"club_id":cid.get(r["cslug"]),
               "season":season,"competition":CUP_NAME[r["cup"]],
               "matches":r.get("matches"),"sets_played":r.get("sets"),
               "kills":r.get("kills"),"blocks":r.get("blocks"),"aces":r.get("aces"),
               "points":r.get("points"),
               "receptions":r.get("rcv_tot"),"reception_pos":r.get("rcv_pos")})
for i in range(0,len(ps),200):
    rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},
         headers={"Prefer":"resolution=merge-duplicates,return=minimal"},data=json.dumps(ps[i:i+200]))
print(f"LOADED {len(cid)} clubs, {len(pid)} players, {len(ps)} player_seasons")
