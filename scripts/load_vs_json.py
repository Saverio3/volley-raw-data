"""Load a VolleyStation scrape JSON into Supabase via REST (runs in Actions).
Same parsing as build_vs_sql.py (hit_pct as RATIO), but upserts via PostgREST so no giant SQL paste.
Env: SRC (json path), LSLUG, GENDER, COUNTRY, PLAYER_CONFLICT(keep|update), MODE(dry|load),
     SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY
"""
import os, re, json, unicodedata, statistics, collections, requests

SRC=os.environ["SRC"]; LSLUG=os.environ["LSLUG"]; GENDER=os.environ["GENDER"]
COUNTRY=os.environ["COUNTRY"]; PC=os.environ.get("PLAYER_CONFLICT","update"); MODE=os.environ.get("MODE","dry")

TR=str.maketrans({"İ":"i","I":"i","ı":"i","Ş":"s","ş":"s","Ğ":"g","ğ":"g","Ü":"u","ü":"u","Ö":"o","ö":"o","Ç":"c","ç":"c"})
def keyify(s):
    s=(s or "").translate(TR); s=unicodedata.normalize("NFKD",s).encode("ascii","ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+","-",s).strip("-").lower()
def num(x):
    try: return float(str(x).replace("%","").replace(",",".").strip())
    except: return 0.0
POSMAP={"libero":"L","middle blocker":"MB","outside hitter":"OH","opposite":"OPP","setter":"S"}
POS_W={"OH":dict(atk=.32,eff=.18,blk=.12,srv=.10,rcv=.18,rvol=.10),"OPP":dict(atk=.42,eff=.20,blk=.18,srv=.15,rcv=.03,rvol=.02),
       "MB":dict(atk=.20,eff=.18,blk=.42,srv=.10,rcv=.06,rvol=.04),"S":dict(atk=.14,eff=.10,blk=.26,srv=.26,rcv=.12,rvol=.12),
       "L":dict(atk=.00,eff=.00,blk=.00,srv=.05,rcv=.45,rvol=.50)}
FACETS=["atk","eff","blk","srv","rcv","rvol"]
def season_of(r):
    lbl=r.get("season_label") or r.get("title") or ""
    m=re.search(r'(20\d\d)\s*-\s*(20\d\d)',lbl) or re.search(r'(20\d\d)\s*/\s*(20\d\d)',lbl)
    return f"{m.group(1)}-{m.group(2)[2:]}" if m else None

d=json.load(open(SRC,encoding="utf-8"))
recs=[]; skipped=0
for r in d:
    bt=r.get("bodyText","")
    m=re.search(r'\b(libero|middle blocker|outside hitter|opposite|setter)\b\s+(.*?)\s+Height',bt,re.I)
    season=season_of(r); name=(r.get("title") or "").split(" - ")[0].strip(); tabs=r.get("tables") or []
    if not (m and season and name and tabs and len(tabs[0])>=4): skipped+=1; continue
    pos=POSMAP[m.group(1).lower()]; club=m.group(2).strip()
    rows=tabs[0]; body=rows[2:]
    if len(body)<2: skipped+=1; continue
    totals=body[-1]; opp=body[:-2] if len(body)>=3 else body[:-1]
    def c(row,i): return num(row[i]) if i<len(row) else 0.0
    matches=sum(1 for rr in opp if any(c(rr,i) for i in (1,4,8,12,18)))
    if matches<2: skipped+=1; continue
    kills=c(totals,15); att=c(totals,12); aerr=c(totals,13); blocks=c(totals,18)
    aces=c(totals,6); serr=c(totals,5); recs_=c(totals,8); pos_pct=c(totals,10); perf=c(totals,11); points=c(totals,1)
    recs.append(dict(pslug=f"{keyify(name)}-{GENDER}",name=name,pos=pos,cslug=f"{LSLUG}-{keyify(club)}",club=club,season=season,
        matches=int(matches),attempts=int(att),kills=int(kills),aerr=int(aerr),blocks=int(blocks),aces=int(aces),serr=int(serr),
        recs=int(recs_),rcp=pos_pct,rce=perf,hit=(round((kills-aerr)/att,3) if att>0 else None),points=int(points),
        atk=kills/matches,blk=blocks/matches,srv=aces/matches,rvol=recs_/matches,eff=((kills-aerr)/att if att>0 else None),
        rcv=(pos_pct if recs_>0 else None)))

byseason=collections.defaultdict(list)
for x in recs: byseason[x["season"]].append(x)
for season,pool in byseason.items():
    st={}
    for f in FACETS:
        vals=[x[f] for x in pool if x[f] is not None]
        st[f]=(statistics.mean(vals),statistics.pstdev(vals) or 1.0) if vals else (0.0,1.0)
    for x in pool:
        w=POS_W.get(x["pos"],POS_W["OH"]); z=0.0
        for f in FACETS:
            if x[f] is None: continue
            mu,sd=st[f]; z+=w[f]*((x[f]-mu)/sd)
        x["rating"]=max(1,min(99,round(58+16*z)))

sc=collections.Counter(x["season"] for x in recs)
top=sorted(recs,key=lambda x:-x["rating"])[:8]
print(f"{LSLUG}: rows={len(recs)} skipped={skipped} seasons={dict(sc)}")
print("top:",[(x["name"],x["club"],x["rating"],x["hit"]) for x in top])
if MODE!="load": raise SystemExit(0)

URL=os.environ["SUPABASE_URL"].rstrip("/"); KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json"}
def rest(m,p,params=None,body=None,prefer=None):
    h=dict(H); h.update({"Prefer":prefer} if prefer else {})
    r=requests.request(m,f"{URL}/rest/v1/{p}",headers=h,params=params,data=json.dumps(body) if body is not None else None,timeout=120)
    if r.status_code>=300: raise SystemExit(f"{m} {p} {r.status_code}: {r.text[:300]}")
    return r
lid=rest("GET","leagues",params={"select":"id","slug":f"eq.{LSLUG}"}).json()[0]["id"]
cbody={x["cslug"]:dict(slug=x["cslug"],name=x["club"],country=COUNTRY,league_id=lid) for x in recs}
rest("POST","clubs",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",body=list(cbody.values()))
cid={r["slug"]:r["id"] for r in rest("GET","clubs",params={"select":"id,slug","slug":f"in.({','.join(cbody)})"}).json()}
latest={}
for x in recs:
    if x["pslug"] not in latest or int(x["season"][:4])>int(latest[x["pslug"]]["season"][:4]): latest[x["pslug"]]=x
pbody=[dict(slug=x["pslug"],full_name=x["name"],current_club_id=cid.get(x["cslug"]),position=x["pos"]) for x in latest.values()]
if PC=="keep":
    rest("POST","players",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",
         body=[dict(slug=b["slug"],full_name=b["full_name"]) for b in pbody])  # don't overwrite club/pos
else:
    rest("POST","players",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",body=pbody)
pid={}
sl=list(latest.keys())
for i in range(0,len(sl),150):
    for r in rest("GET","players",params={"select":"id,slug","slug":f"in.({','.join(sl[i:i+150])})"}).json(): pid[r["slug"]]=r["id"]
ps=[dict(player_id=pid[x["pslug"]],league_id=lid,club_id=cid.get(x["cslug"]),season=x["season"],competition="league",
         matches=x["matches"],attempts=x["attempts"],kills=x["kills"],attack_errors=x["aerr"],blocks=x["blocks"],aces=x["aces"],
         serve_errors=x["serr"],receptions=x["recs"],reception_pos=(round(x["rcp"]/100.0,4) if x["rcp"] is not None else None),reception_exc=(round(x["rce"]/100.0,4) if x["rce"] is not None else None),hit_pct=x["hit"],
         points=x["points"]) for x in recs if x["pslug"] in pid]
for i in range(0,len(ps),300):
    rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},prefer="resolution=merge-duplicates,return=minimal",body=ps[i:i+300])
rt=[dict(player_id=pid[x["pslug"]],season=x["season"],rating=x["rating"],rating_low=max(1,x["rating"]-6),rating_high=min(99,x["rating"]+6),method_version="pos-v1") for x in recs if x["pslug"] in pid]
for i in range(0,len(rt),300):
    rest("POST","ratings",params={"on_conflict":"player_id,season"},prefer="resolution=merge-duplicates,return=minimal",body=rt[i:i+300])
print(f"loaded {LSLUG} players={len(latest)} rows={len(ps)} clubs={len(cbody)}")
