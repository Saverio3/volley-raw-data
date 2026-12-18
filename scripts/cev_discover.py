import re, os, json, requests, collections, time
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
SU=os.environ["SUPABASE_URL"]; KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H={"apikey":KEY,"Authorization":f"Bearer {KEY}"}
def get(u,**k):
    for _ in range(3):
        try:
            r=S.get(u,timeout=60,**k); r.encoding="utf-8"; return r.text
        except Exception: time.sleep(2)
    return ""
def tok(s):  # significant lowercase alpha tokens >=4 chars
    return {w for w in re.findall(r'[A-Za-zÀ-ÿ]{4,}',s.lower()) if w not in
            {"itas","volley","club","women","womens","ladies","team","city","sport","club."}}
# ---- DB club tokens by gender ----
lg=requests.get(f"{SU}/rest/v1/leagues?select=id,gender",headers=H,timeout=60).json()
gmap={r["id"]:r["gender"] for r in lg}
cl=requests.get(f"{SU}/rest/v1/clubs?select=name,league_id",headers=H,timeout=60).json()
men_tok=collections.Counter(); wom_tok=collections.Counter()
for c in cl:
    g=gmap.get(c["league_id"]); 
    if not g: continue
    for t in tok(c["name"]): (men_tok if g=="men" else wom_tok)[t]+=1
def gender_of(teams):
    m=w=0
    for tn in teams:
        tt=tok(tn)
        if tt & set(men_tok): m+=1
        if tt & set(wom_tok): w+=1
    return "men" if m>=w else "women", m, w
# ---- BFS comp graph ----
def related(cid):
    h=get(f"{OLD}/competition.aspx?ID={cid}")
    return [int(x) for x in re.findall(r'competition\.aspx\?ID=(\d+)',h)]
def comp_info(cid):
    h=get(f"{OLD}/CompetitionMatches.aspx?ID={cid}")
    mids=re.findall(r'mID=(\d+)',h)
    teams=list(dict.fromkeys(re.findall(r'(?:TeamName|Team_Name)[^>]*>\s*([^<]{2,40})',h)))
    if not teams:  # fallback: logo alt / anchor text near TeamLogo
        teams=list(dict.fromkeys(re.findall(r'TeamDetail\.aspx\?[^>]*>\s*([A-Za-zÀ-ÿ][^<]{2,40})',h)))
    dates=re.findall(r'\b(\d{1,2})/(\d{1,2})/(20\d\d)\b',h)
    return len(set(mids)), teams[:30], dates
def season_from(dates):
    if not dates: return None,None
    ymax=max(int(y) for _,_,y in dates)
    # latest match within that year
    months=[int(mm) for dd,mm,y in dates if int(y)==ymax]
    mlast=max(months) if months else 0
    allm=[int(mm) for *_,y in [()] ] 
    med=sorted(int(mm) for _,mm,_ in dates)[len(dates)//2]
    if med in (7,8): return "SUMMER",ymax   # national-team event -> skip
    # club cup Oct(Y-1)-May(Y): if latest match Jan-Jun -> season (ymax-1)-(ymax)
    if mlast<=6: return f"{ymax-1}-{str(ymax)[2:]}", ymax
    return f"{ymax}-{str(ymax+1)[2:]}", ymax
seen=set(); queue=[1259]; rows=[]
while queue and len(seen)<150:
    cid=queue.pop(0)
    if cid in seen: continue
    seen.add(cid)
    nm,teams,dates=comp_info(cid)
    if nm==0: continue
    seas,yr=season_from(dates)
    g,mh,wh=gender_of(teams) if teams else ("?",0,0)
    rows.append(dict(id=cid,season=seas,nmatches=nm,nteams=len(teams),gender=g,mh=mh,wh=wh,teams=teams[:4]))
    for r in related(cid):
        if r not in seen: queue.append(r)
# ---- group & assign cup ----
clubcomps=[r for r in rows if r["season"] not in (None,"SUMMER")]
by=collections.defaultdict(list)
for r in clubcomps: by[(r["season"],r["gender"])].append(r)
print(f"\nDISCOVERED {len(rows)} comps, {len(clubcomps)} club-cup comps, {len(by)} (season,gender) groups\n")
CUPS=["champions-league","cev-cup","challenge-cup"]
mapping={}
for (seas,g),lst in sorted(by.items()):
    lst.sort(key=lambda r:r["id"])
    for i,r in enumerate(lst):
        cup=CUPS[i] if i<3 else f"extra{i}"
        mapping[r["id"]]=dict(cup=cup,gender=g,season=seas)
    print(f"{seas:9} {g:5} -> "+" | ".join(f'{r["id"]}:{CUPS[i] if i<3 else \"?\"}({r[\"nteams\"]}t,{r[\"nmatches\"]}m)' for i,r in enumerate(lst)))
print("\nSUMMER/skipped:",[r["id"] for r in rows if r["season"]=="SUMMER"])
print("no-season:",[r["id"] for r in rows if r["season"] is None][:20])
open("cev_map.json","w").write(json.dumps(mapping,indent=0))
print("\nmap size:",len(mapping))
