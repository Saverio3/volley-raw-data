"""DataProject scraper with AUTO season discovery by competition-name pattern.
Finds the top-division regular-season comp per season for a federation, scrapes match box
scores -> season aggregates -> dp-match-v1 ratings -> Supabase. DRY mode shows the season→id
map + sample players before loading.

Env: FED, NAME_RE (regex the comp label must match), EXCLUDE_RE (optional, label must NOT match),
     GENDER, LSLUG, LNAME, COUNTRY, MAXSEASONS(=8), MODE(dry|load)
"""
import os, io, re, json, statistics, requests, pandas as pd
from collections import defaultdict, Counter

FED=os.environ["FED"]; NAME_RE=os.environ["NAME_RE"]; EXCL=os.environ.get("EXCLUDE_RE","")
GENDER=os.environ["GENDER"]; LSLUG=os.environ["LSLUG"]; LNAME=os.environ["LNAME"]
COUNTRY=os.environ["COUNTRY"]; MAXS=int(os.environ.get("MAXSEASONS","8")); MODE=os.environ.get("MODE","dry")
BASE=f"https://{FED}-web.dataproject.com"; MIN_ATT=25
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64)"
def val(x):
    x=str(x).replace("%","").strip()
    if x in ("-",".","nan","*",""): return 0.0
    try: return float(x)
    except: return 0.0
def slug(s): return (re.sub(r"[^a-z0-9]+","-",str(s).lower().strip()).strip("-")) or "x"
def inlist(vs): return "("+",".join('"'+str(v).replace('"',"")+'"' for v in vs)+")"

def season_from_label(lbl):
    m=re.search(r"(20\d\d)\s*[-/]\s*(20\d\d)",lbl)
    if m: return f"{m.group(1)}-{m.group(2)[2:]}"
    m=re.search(r"\b(\d\d)\s*[-/]\s*(\d\d)\b",lbl)
    if m: return f"20{m.group(1)}-{m.group(2)}"
    return None

def discover():
    html=S.get(f"{BASE}/MainHome.aspx",timeout=60).text
    pairs=re.findall(r'(?:CompetitionHome|CompetitionMatches)\.aspx\?ID=(\d+)[^>]*>\s*([^<]{2,70}?)\s*<',html)
    seen={}
    for cid,lbl in pairs:
        lbl=re.sub(r"\s+"," ",lbl).strip(); seen.setdefault(cid,lbl)
    # NAME_RE / EXCLUDE_RE are pipe-separated case-insensitive LITERAL substrings
    inc=[t for t in NAME_RE.lower().split("|") if t]
    exc=[t for t in EXCL.lower().split("|") if t]
    cand={}
    for cid,lbl in seen.items():
        low=lbl.lower()
        if not any(t in low for t in inc): continue
        if exc and any(t in low for t in exc): continue
        cand[cid]=lbl
    # map season -> comp id
    out={}
    for cid,lbl in cand.items():
        se=season_from_label(lbl)
        if not se:  # infer from match dates
            try:
                mh=S.get(f"{BASE}/CompetitionMatches.aspx?ID={cid}",timeout=60).text
                ds=re.findall(r"(\d{2}/\d{2}/(20\d\d))",mh)
                if ds:
                    import collections as _c
                    mons=[(int(d[0][3:5]),int(d[1])) for d in ds]
                    starts=[y if mo>=8 else y-1 for mo,y in mons]
                    y=_c.Counter(starts).most_common(1)[0][0]; se=f"{y}-{str(y+1)[2:]}"
            except Exception: pass
        if se: out.setdefault(se,(cid,lbl))
    items=sorted(out.items(),key=lambda kv:kv[0],reverse=True)[:MAXS]
    return [(se,cid,lbl) for se,(cid,lbl) in items]

def scrape(comp_id):
    mids=list(dict.fromkeys(re.findall(r"mID=(\d+)",S.get(f"{BASE}/CompetitionMatches.aspx?ID={comp_id}",timeout=60).text)))
    rows=[]
    for mid in mids:
        try:
            html=S.get(f"{BASE}/MatchStatistics.aspx?mID={mid}&ID={comp_id}",timeout=60).text
            names=[t for t in dict.fromkeys(t.strip() for t in re.findall(r'(?:TeamName|Team_Name)[^>]*>\s*([^<]+?)\s*<',html)) if t and t!="&nbsp;"][:2]
            alltid=re.findall(r"TeamLogo_(\d+)",html); tids=[t for t,_ in Counter(alltid).most_common(2)]; tids.sort(key=lambda t:alltid.index(t))
            tabs=[t for t in pd.read_html(io.StringIO(html)) if t.shape[1]==28][:2]
            for ti,tab in enumerate(tabs):
                tid=tids[ti] if ti<len(tids) else None; tname=names[ti] if ti<len(names) else None
                for _,r in tab.iterrows():
                    row=r.tolist(); name=str(row[1]).strip()
                    if not name or name.lower()=="nan" or name.upper().startswith("TOTAL") or "OPPONENT" in name.upper(): continue
                    sets=sum(1 for cx in row[2:7] if str(cx) not in ("nan","-",".",""))
                    rows.append(dict(mid=mid,tid=tid,tname=tname,name=name,sets=sets,pts=val(row[10]),aces=val(row[13]),
                        kills=val(row[23]),blocks=val(row[26]),atk_tot=val(row[20]),atk_err=val(row[21]),atk_blk=val(row[22]),
                        serve_tot=val(row[11]),serve_err=val(row[12]),rec_tot=val(row[14]),
                        rec_pos=round(val(row[16])/100.0*val(row[14])),rec_prf=round(val(row[17])/100.0*val(row[14]))))
        except Exception: pass
    return len(mids),rows

def ratings_for(rin):
    elig=[x for x in rin if x["att"]>=MIN_ATT]
    if len(elig)<5: return {x["pid"]:65 for x in elig}
    def ms(v): m=statistics.mean(v); return m,(statistics.pstdev(v) or 1.0)
    mh=ms([x["hit"] or 0 for x in elig]); mp=ms([x["pset"] for x in elig]); mb=ms([x["bset"] for x in elig]); ma=ms([x["aset"] for x in elig])
    out={}
    for x in elig:
        z=(0.45*(((x["hit"] or 0)-mh[0])/mh[1])+0.35*((x["pset"]-mp[0])/mp[1])+0.12*((x["bset"]-mb[0])/mb[1])+0.08*((x["aset"]-ma[0])/ma[1]))
        out[x["pid"]]=max(1,min(99,round(50+15*z)))
    return out

def rest(method,path,params=None,body=None,prefer=None):
    URL=os.environ["SUPABASE_URL"].rstrip("/"); KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    h={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json"}
    if prefer: h["Prefer"]=prefer
    r=requests.request(method,f"{URL}/rest/v1/{path}",headers=h,params=params,data=json.dumps(body) if body is not None else None,timeout=120)
    if r.status_code>=300: raise SystemExit(f"{method} {path} {r.status_code}: {r.text[:300]}")
    return r

def infer_season(cid):
    try:
        mh=S.get(f"{BASE}/CompetitionMatches.aspx?ID={cid}",timeout=60).text
        import collections as _c
        pairs=re.findall(r"\d{2}/(\d{2})/(20\d\d)",mh)
        starts=[int(y) if int(mo)>=8 else int(y)-1 for mo,y in pairs]
        if starts:
            y=_c.Counter(starts).most_common(1)[0][0]; return f"{y}-{str(y+1)[2:]}"
    except Exception: pass
    return "unknown"

def main():
    cids=os.environ.get("COMP_IDS","").strip()
    if cids:
        seasons=[(infer_season(c.strip()),c.strip(),f"explicit {c.strip()}") for c in cids.split(",") if c.strip()]
    else:
        seasons=discover()
    print(f"{LSLUG}: discovered {len(seasons)} seasons:")
    for se,cid,lbl in seasons: print(f"   {se}  id={cid}  {lbl!r}")
    if MODE=="dry":
        se,cid,lbl=seasons[0]
        n,rows=scrape(cid)
        agg=defaultdict(lambda: defaultdict(float)); nm=defaultdict(Counter)
        for r in rows:
            k=slug(r["name"]); nm[k][r["name"]]+=1
            for f in ("atk_tot","kills","atk_err","atk_blk","pts","sets","rec_tot","rec_pos","rec_prf"): agg[k][f]+=r[f]
        samp=sorted(agg.items(),key=lambda kv:-kv[1]["kills"])[:6]
        print(f"  [{se}] {n} matches, {len(agg)} players. sample:",[(nm[k].most_common(1)[0][0],int(v['kills'])) for k,v in samp])
        # also show reception for a few liberos to sanity-check the new capture
        rs=sorted(((nm[k].most_common(1)[0][0],agg[k]["rec_tot"],agg[k].get("rec_pos",0),agg[k].get("rec_prf",0)) for k in agg if agg[k].get("rec_tot",0)>=30),key=lambda x:-x[1])[:5]
        print("   reception sample:",[(n2,int(rt),f"{rp/rt*100:.0f}%pos",f"{rx/rt*100:.0f}%prf") for n2,rt,rp,rx in rs])
        return
    if MODE=="backfill":
        # NON-DESTRUCTIVE: update reception_pos/exc/receptions on EXISTING player_seasons only.
        # Does NOT create or delete players/ratings — preserves bios/awards/career links.
        lid=rest("GET","leagues",params={"select":"id","slug":f"eq.{LSLUG}"}).json()[0]["id"]
        body=[]
        for se,cid,lbl in seasons:
            n,rows=scrape(cid)
            agg=defaultdict(lambda: defaultdict(float))
            for r in rows:
                k=slug(r["name"]); a=agg[k]
                for f in ("rec_tot","rec_pos","rec_prf"): a[f]+=r[f]
            slugs=[k+"-"+GENDER for k in agg]; pid={}
            for i in range(0,len(slugs),100):
                for p in rest("GET","players",params={"select":"id,slug","slug":f"in.{inlist(slugs[i:i+100])}"}).json(): pid[p["slug"]]=p["id"]
            for k,a in agg.items():
                rtot=a["rec_tot"]; sl=k+"-"+GENDER
                if not rtot or sl not in pid: continue
                body.append(dict(player_id=pid[sl],league_id=lid,season=se,receptions=int(rtot),
                    reception_pos=round(a["rec_pos"]/rtot,3),reception_exc=round(a["rec_prf"]/rtot,3)))
            print(f"  scraped {se}: {n} matches, {len(agg)} players")
        for i in range(0,len(body),500): rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},prefer="resolution=merge-duplicates,return=minimal",body=body[i:i+500])
        print(f"DONE backfill {LSLUG}: {len(body)} player-seasons updated")
        return
    # LOAD
    rest("POST","leagues",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",
         body=[dict(slug=LSLUG,name=LNAME,country=COUNTRY,gender=GENDER,tier=1,strength_coefficient=1.0)])
    lid=rest("GET","leagues",params={"select":"id","slug":f"eq.{LSLUG}"}).json()[0]["id"]
    # wipe this league only
    old=list({x["player_id"] for x in rest("GET","player_seasons",params={"select":"player_id","league_id":f"eq.{lid}"}).json()})
    for i in range(0,len(old),100): rest("DELETE","ratings",params={"player_id":f"in.({','.join(old[i:i+100])})"},prefer="return=minimal")
    rest("DELETE","player_seasons",params={"league_id":f"eq.{lid}"},prefer="return=minimal")
    for i in range(0,len(old),100): rest("DELETE","players",params={"id":f"in.({','.join(old[i:i+100])})"},prefer="return=minimal")
    for se,cid,lbl in seasons:
        n,rows=scrape(cid)
        agg=defaultdict(lambda: defaultdict(float)); ptid=defaultdict(Counter); pname=defaultdict(Counter); idname=defaultdict(Counter)
        for r in rows:
            k=slug(r["name"]); a=agg[k]
            for f in ("pts","aces","kills","blocks","atk_tot","atk_err","atk_blk","serve_tot","serve_err","rec_tot","rec_pos","rec_prf","sets"): a[f]+=r[f]
            a["m"]+=1; pname[k][r["name"]]+=1
            if r["tid"]: ptid[k][r["tid"]]+=1
            if r["tid"] and r["tname"]: idname[r["tid"]][r["tname"]]+=1
        club_id={}; tids={t for k in ptid for t in ptid[k]}
        if tids:
            cbody={t:dict(slug=f"{LSLUG}-t{t}",name=(idname[t].most_common(1)[0][0] if idname[t] else f"Team {t}"),country=COUNTRY,league_id=lid) for t in tids}
            rest("POST","clubs",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",body=list(cbody.values()))
            got=rest("GET","clubs",params={"select":"id,slug","slug":f"in.{inlist(c['slug'] for c in cbody.values())}"}).json()
            s2i={c["slug"]:c["id"] for c in got}; club_id={t:s2i[f"{LSLUG}-t{t}"] for t in tids if f"{LSLUG}-t{t}" in s2i}
        players={}
        for k in agg:
            t=ptid[k].most_common(1)[0][0] if ptid[k] else None
            players[k+"-"+GENDER]=dict(slug=k+"-"+GENDER,full_name=pname[k].most_common(1)[0][0],current_club_id=club_id.get(t))
        rest("POST","players",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",body=list(players.values()))
        pid={p["slug"]:p["id"] for p in rest("GET","players",params={"select":"id,slug","slug":f"in.{inlist(players.keys())}"}).json()}
        ps=[]; rin=[]
        for k,a in agg.items():
            t=ptid[k].most_common(1)[0][0] if ptid[k] else None; p=pid[k+"-"+GENDER]; cid2=club_id.get(t); att=a["atk_tot"]; sets=a["sets"] or 1
            hit=round((a["kills"]-a["atk_err"]-a["atk_blk"])/att,3) if att else None
            rtot=a["rec_tot"]; rpos=round(a["rec_pos"]/rtot,3) if rtot else None; rexc=round(a["rec_prf"]/rtot,3) if rtot else None
            ps.append(dict(player_id=p,league_id=lid,club_id=cid2,season=se,competition="league",matches=int(a["m"]),sets_played=int(a["sets"]),
                attempts=int(att),kills=int(a["kills"]),attack_errors=int(a["atk_err"]),blocks=int(a["blocks"]),aces=int(a["aces"]),
                serve_errors=int(a["serve_err"]),receptions=int(a["rec_tot"]),reception_pos=rpos,reception_exc=rexc,hit_pct=hit,points=a["pts"]))
            rin.append(dict(pid=p,att=att,hit=hit,pset=a["pts"]/sets,bset=a["blocks"]/sets,aset=a["aces"]/sets))
        for i in range(0,len(ps),500): rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},prefer="resolution=merge-duplicates,return=minimal",body=ps[i:i+500])
        rt=ratings_for(rin); rr=[dict(player_id=p,season=se,rating=v,rating_low=max(1,v-5),rating_high=min(99,v+5),method_version="dp-match-v1") for p,v in rt.items()]
        for i in range(0,len(rr),500):
            if rr[i:i+500]: rest("POST","ratings",params={"on_conflict":"player_id,season"},prefer="resolution=merge-duplicates,return=minimal",body=rr[i:i+500])
        print(f"  loaded {se}: {len(ps)} players ({n} matches)")

if __name__=="__main__": main()
