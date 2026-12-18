import re, os, json, requests, collections, time
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
SU=os.environ["SUPABASE_URL"]; KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H={"apikey":KEY,"Authorization":f"Bearer {KEY}"}
LO=int(os.environ.get("LO","980")); HI=int(os.environ.get("HI","1320"))
def get(u):
    for _ in range(3):
        try:
            r=S.get(u,timeout=60); r.encoding="utf-8"; return r.text
        except Exception: time.sleep(2)
    return ""
def hidden(h,n):
    m=re.search(r'id="%s"[^>]*value="([^"]*)"'%n,h)
    return m.group(1) if m else ""
def tok(s):
    return {w for w in re.findall(r'[A-Za-zÀ-ÿ]{4,}',s.lower()) if w not in
            {"itas","volley","club","women","womens","ladies","team","sport"}}
lg=requests.get(f"{SU}/rest/v1/leagues?select=id,gender",headers=H,timeout=60).json()
gmap={r["id"]:r["gender"] for r in lg}
cl=requests.get(f"{SU}/rest/v1/clubs?select=name,league_id",headers=H,timeout=60).json()
MEN=set(); WOM=set()
for c in cl:
    g=gmap.get(c["league_id"])
    if g=="men": MEN|=tok(c["name"])
    elif g=="women": WOM|=tok(c["name"])
def ranking(cid,rk="BestScorer"):
    h=get(f"{OLD}/Statistics.aspx?ID={cid}")
    if "DDL_PlayerRanking" not in h: return None,h
    sel="ctl00$Content_Left$DDL_PlayerRanking"
    data={"__EVENTTARGET":sel,"__EVENTARGUMENT":"","__VIEWSTATE":hidden(h,"__VIEWSTATE"),
          "__VIEWSTATEGENERATOR":hidden(h,"__VIEWSTATEGENERATOR"),"__EVENTVALIDATION":hidden(h,"__EVENTVALIDATION"),sel:rk}
    try:
        r=S.post(f"{OLD}/Statistics.aspx?ID={cid}",data=data,timeout=60); r.encoding="utf-8"; return r.text,h
    except Exception: return None,h
def teams_from_ranking(html):
    # ranking table: col order Rank, Player, Team, ...
    rows=re.findall(r'<td[^>]*>\s*([^<]{2,40}?)\s*</td>',html)
    # better: grab the Team column cells near player rows via a club-ish token heuristic
    cells=[re.sub(r'\s+',' ',c).strip() for c in rows]
    return cells
def season_from(dates):
    if not dates: return None
    ymax=max(int(y) for _,_,y in dates)
    months=[int(mm) for dd,mm,y in dates if int(y)==ymax]
    med=sorted(int(mm) for _,mm,_ in dates)[len(dates)//2]
    if med in (7,8): return "SUMMER"
    return f"{ymax-1}-{str(ymax)[2:]}" if max(months)<=6 else f"{ymax}-{str(ymax+1)[2:]}"
rows=[]
for cid in range(LO,HI+1):
    h=get(f"{OLD}/CompetitionMatches.aspx?ID={cid}")
    mids=set(re.findall(r'mID=(\d+)',h))
    if len(mids)<8: continue
    dates=re.findall(r'\b(\d{1,2})/(\d{1,2})/(20\d\d)\b',h)
    seas=season_from(dates)
    if seas in (None,"SUMMER"): continue
    # gender via BestSpiker ranking Team column
    rh,_=ranking(cid,"BestScorer")
    g="?"; mh=wh=0
    if rh:
        cells=teams_from_ranking(rh)
        for c in cells:
            tt=tok(c)
            if tt & MEN: mh+=1
            if tt & WOM: wh+=1
        g="men" if mh>=wh and (mh+wh)>0 else ("women" if wh>mh else "?")
    rows.append(dict(id=cid,season=seas,nmatches=len(mids),gender=g,mh=mh,wh=wh))
    print(f"  scanned {cid}: {seas} {g} ({len(mids)}m, mh{mh}/wh{wh})",flush=True)
by=collections.defaultdict(list)
for r in rows:
    if r["gender"] in ("men","women"): by[(r["season"],r["gender"])].append(r)
CUPS=["champions-league","cev-cup","challenge-cup"]
mapping={}
print(f"\n=== {len(rows)} club-cup comps in [{LO},{HI}] ===")
for (seas,g),lst in sorted(by.items()):
    lst.sort(key=lambda r:r["id"]); parts=[]
    for i,r in enumerate(lst):
        cup=CUPS[i] if i<3 else "extra%d"%i
        mapping[r["id"]]=dict(cup=cup,gender=g,season=seas)
        parts.append("%s:%s(%dm)"%(r["id"],cup,r["nmatches"]))
    print("%-9s %-5s -> %s"%(seas,g," | ".join(parts)))
open("cev_map.json","w").write(json.dumps(mapping))
print("\nunknowns:",[(r["id"],r["season"],r["mh"],r["wh"]) for r in rows if r["gender"]=="?"])
print("map size:",len(mapping))
