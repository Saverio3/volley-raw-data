import re, io, os, json, requests, collections, time
import pandas as pd
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
SU=os.environ["SUPABASE_URL"]; KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H={"apikey":KEY,"Authorization":f"Bearer {KEY}"}
LO=int(os.environ.get("LO","1321")); HI=int(os.environ.get("HI","1780"))
def get(u):
    for _ in range(3):
        try:
            r=S.get(u,timeout=50); r.encoding="utf-8"; return r.text
        except Exception: time.sleep(2)
    return ""
def hid(h,n):
    m=re.search(r'id="%s"[^>]*value="([^"]*)"'%n,h); return m.group(1) if m else ""
def tok(s):
    return {w for w in re.findall(r'[A-Za-zÀ-ÿ]{4,}',str(s).lower()) if w not in
            {"itas","volley","club","women","womens","ladies","team","sport"}}
lg=requests.get(f"{SU}/rest/v1/leagues?select=id,gender",headers=H,timeout=60).json()
gmap={r["id"]:r["gender"] for r in lg}
cl=requests.get(f"{SU}/rest/v1/clubs?select=name,league_id",headers=H,timeout=60).json()
MEN=set();WOM=set()
for c in cl:
    g=gmap.get(c["league_id"])
    if g=="men": MEN|=tok(c["name"])
    elif g=="women": WOM|=tok(c["name"])
def tbl(html):
    try:
        tabs=[t for t in pd.read_html(io.StringIO(html)) if "Team" in [str(c) for c in t.columns]]
        return tabs[0] if tabs else None
    except Exception: return None
def ranking(cid):
    h=get(f"{OLD}/Statistics.aspx?ID={cid}")           # base page default ranking (reliable)
    t=tbl(h)
    if t is not None and t.shape[0]>=3: return t
    if "DDL_PlayerRanking" not in h: return None
    sel="ctl00$Content_Left$DDL_PlayerRanking"
    for rk in ("BestBlocker","BestServer","BestSpiker"):
        d={"__EVENTTARGET":sel,"__EVENTARGUMENT":"","__VIEWSTATE":hid(h,"__VIEWSTATE"),
           "__VIEWSTATEGENERATOR":hid(h,"__VIEWSTATEGENERATOR"),"__EVENTVALIDATION":hid(h,"__EVENTVALIDATION"),sel:rk}
        try:
            r=S.post(f"{OLD}/Statistics.aspx?ID={cid}",data=d,timeout=50); r.encoding="utf-8"
            t=tbl(r.text)
            if t is not None and t.shape[0]>=3: return t
        except Exception: pass
        h=get(f"{OLD}/Statistics.aspx?ID={cid}")
    return None
def season_from(dates):
    if not dates: return None
    ymax=max(int(y) for y in dates); mo=[int(m) for m,y in zip([d[0] for d in raw],[d[1] for d in raw])] if False else None
    return ymax
rows=[]
for cid in range(LO,HI+1):
    h=get(f"{OLD}/CompetitionMatches.aspx?ID={cid}")
    mids=set(re.findall(r'mID=(\d+)',h))
    if len(mids)<8: continue
    dd=re.findall(r'\b(\d{1,2})/(\d{1,2})/(20\d\d)\b',h)
    if not dd: continue
    ymax=max(int(y) for _,_,y in dd)
    mths=[int(m) for _,m,y in dd if int(y)==ymax]
    med=sorted(int(m) for _,m,_ in dd)[len(dd)//2]
    if med in (7,8): continue  # national-team summer
    seas=f"{ymax-1}-{str(ymax)[2:]}" if max(mths)<=6 else f"{ymax}-{str(ymax+1)[2:]}"
    df=ranking(cid)
    g="?"; top=""
    if df is not None and df.shape[0]>=3:
        teams=[str(t) for t in df["Team"].dropna().tolist()]
        m=sum(1 for t in set(teams) if tok(t)&MEN); w=sum(1 for t in set(teams) if tok(t)&WOM)
        g="men" if m>w else ("women" if w>m else "?")
        top=teams[0] if teams else ""
        nteams=len(set(teams))
    rows.append(dict(id=cid,season=seas,gender=g,nm=len(mids),top=top,nt=(nteams if df is not None and df.shape[0]>=3 else 0)))
    print(f"  {cid} {seas} {g} nm{len(mids)} nt{(nteams if df is not None and df.shape[0]>=3 else 0)} top={top[:24]}",flush=True)
by=collections.defaultdict(list)
for r in rows:
    if r["gender"] in ("men","women"): by[(r["season"],r["gender"])].append(r)
print("\n===== CLUB-CUP CANDIDATES (filter country tops manually) =====")
for (s,g),lst in sorted(by.items()):
    lst.sort(key=lambda r:r["id"])
    print(f"{s} {g}: "+" | ".join(f"{r['id']}(nm{r['nm']},nt{r['nt']},{r['top'][:14]})" for r in lst))
print("\nunknown-gender (id,season,nm):",[(r["id"],r["season"],r["nm"]) for r in rows if r["gender"]=="?"])
