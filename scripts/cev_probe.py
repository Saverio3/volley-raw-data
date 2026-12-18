"""Probe CEV stats sources to find a scrapable path. Runs in Actions.
Old site: www-old.cev.eu/Competition-Area/*.aspx (DataProject ASP).
Modern:  www.cev.eu/match-centres/... (SPA, maybe JSON API)."""
import re, io, requests, pandas as pd
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
def get(u):
    try:
        r=S.get(u,timeout=60); r.encoding=r.apparent_encoding or "utf-8"
        print("GET",u,"->",r.status_code,"len",len(r.text)); return r.text
    except Exception as e:
        print("GET",u,"ERR",str(e)[:60]); return ""

print("\n### 1) Statistics.aspx?ID=1259 structure")
h=get(f"{OLD}/Statistics.aspx?ID=1259")
print("has __VIEWSTATE:", "__VIEWSTATE" in h, "| has __EVENTTARGET:", "__EVENTTARGET" in h)
aspx=sorted(set(re.findall(r'([A-Za-z]+\.aspx\?[A-Za-z0-9=&;%]+)',h)))
print("aspx links sample:", aspx[:15])
# dropdowns / ranking selectors
for m in re.finditer(r'<select[^>]*(?:name|id)="([^"]+)"[^>]*>(.*?)</select>',h,re.S|re.I):
    opts=re.findall(r'<option[^>]*value="([^"]*)"[^>]*>\s*([^<]{0,30})',m.group(2))
    print("SELECT",m.group(1),opts[:6])
# postback targets
pbs=sorted(set(re.findall(r"__doPostBack\('([^']+)'",h)))
print("postback targets:", pbs[:10])

print("\n### 2) CompetitionMatches.aspx?ID=1259 (standard DP match list?)")
hm=get(f"{OLD}/CompetitionMatches.aspx?ID=1259")
mids=sorted(set(re.findall(r"mID=(\d+)",hm)))
print("mIDs found:", len(mids), mids[:5])
if mids:
    print("\n### 3) MatchStatistics.aspx?mID=%s&ID=1259 (box score?)"%mids[0])
    hs=get(f"{OLD}/MatchStatistics.aspx?mID={mids[0]}&ID=1259")
    try:
        tabs=pd.read_html(io.StringIO(hs)); print("tables:",[t.shape for t in tabs][:8])
    except Exception as e: print("read_html:",str(e)[:80])
    print("has TeamName:", bool(re.search(r'TeamName|Team_Name',hs)))

print("\n### 4) competition.aspx?ID=1259 (season nav / all comp IDs)")
hc=get(f"{OLD}/competition.aspx?ID=1259") or get(f"https://www-old.cev.eu/competition.aspx?ID=1259")
yrs=sorted(set(re.findall(r'(ID=\d+)[^>]*>\s*([^<]*20\d\d[^<]*)',hc)))
print("season-ish links:", yrs[:20])

print("\n### 5) BOX.aspx player box score structure")
if mids:
    hb=get(f"{OLD}/BOX.aspx?ID=1259&mID={mids[0]}")
    try:
        tabs=pd.read_html(io.StringIO(hb)); print("box tables:",[t.shape for t in tabs])
        big=max(tabs,key=lambda t:t.shape[0]*t.shape[1]) if tabs else None
        if big is not None:
            print("BIG cols:",[str(c) for c in big.columns]); print(big.head(4).to_string()[:1200])
    except Exception as e: print("box read:",str(e)[:100])
    names=re.findall(r'PlayerDetail\.aspx\?[^>]*>\s*([^<]{3,30})',hb)
    print("player names sample:", names[:6])

print("\n### 6) ASP.NET postback: switch ranking to Spiker / Receiver")
def hidden(h,n):
    m=re.search(r'id="%s"[^>]*value="([^"]*)"'%n,h) or re.search(r'name="%s"[^>]*value="([^"]*)"'%n,h)
    return m.group(1) if m else ""
selname=re.search(r'<select[^>]*name="([^"]*DDL_PlayerRanking[^"]*)"',h)
selname=selname.group(1) if selname else "ctl00$Content_Left$DDL_PlayerRanking"
print("select POST name:", selname)
for rk in ["BestSpiker","BestReceiver","BestServer"]:
    data={"__EVENTTARGET":selname,"__EVENTARGUMENT":"",
          "__VIEWSTATE":hidden(h,"__VIEWSTATE"),"__VIEWSTATEGENERATOR":hidden(h,"__VIEWSTATEGENERATOR"),
          "__EVENTVALIDATION":hidden(h,"__EVENTVALIDATION"), selname:rk}
    try:
        r=S.post(f"{OLD}/Statistics.aspx?ID=1259",data=data,timeout=60); r.encoding="utf-8"
        tabs=[t for t in pd.read_html(io.StringIO(r.text)) if t.shape[0]>=3]
        big=max(tabs,key=lambda t:t.shape[0]*t.shape[1]) if tabs else None
        print(f"  [{rk}] status {r.status_code}, cols:",[str(c) for c in big.columns] if big is not None else None)
        if big is not None: print("    row0:", big.iloc[0].tolist())
    except Exception as e:
        print(f"  [{rk}] ERR",str(e)[:90])
