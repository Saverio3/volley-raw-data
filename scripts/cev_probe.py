import re, requests, json
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
def get(u):
    try:
        r=S.get(u,timeout=40); return r.status_code,r.text,r.url
    except Exception as e: return "ERR",str(e)[:90],u
# 1) modern cev.eu competition page -> find embedded stats source / iframe / api
print("### modern cev.eu match-centre")
for u in ["https://www.cev.eu/match-centres/","https://www.cev.eu/"]:
    sc,h,fu=get(u)
    ifr=re.findall(r'<iframe[^>]+src="([^"]+)"',h)
    dp=sorted(set(re.findall(r'https?://[a-z0-9.-]*dataproject[^"\'\s<>]*',h,re.I)))
    api=sorted(set(re.findall(r'https?://[a-z0-9.-]*(?:api|stats|data)[a-z0-9.-]*\.(?:cev\.eu|com)[^"\'\s<>]*',h,re.I)))
    scr=sorted(set(re.findall(r'<script[^>]+src="([^"]+)"',h)))[:6]
    print(f"[{sc}] {u} iframes={ifr[:3]} dp={dp[:3]} api={api[:3]}")
# 2) candidate DataProject hosts for CEV recent seasons
print("\n### candidate DataProject hosts")
for host in ["cev-web.dataproject.com","championsleague-web.dataproject.com","cevchampionsleague-web.dataproject.com",
             "cev.dataproject.com","ecup-web.dataproject.com","eurovolley-web.dataproject.com"]:
    sc,h,fu=get(f"https://{host}/MainHome.aspx")
    ok = isinstance(sc,int) and sc==200 and ("CompetitionHome" in h or "DataProject" in h or "Competition" in h)
    print(f"  {host}: {sc} {'DP-OK' if ok else ''} {('comps:'+str(len(re.findall(r'CompetitionHome.aspx',h)))) if isinstance(sc,int) and sc==200 else ''}")
# 3) old site recent-season comp ids? try high IDs for 2022-23+ on www-old
print("\n### www-old high comp IDs (2022-23+?)")
for cid in [1380,1420,1470,1520,1580,1640]:
    sc,h,fu=get(f"https://www-old.cev.eu/Competition-Area/CompetitionMatches.aspx?ID={cid}")
    dates=re.findall(r'\b\d{1,2}/\d{1,2}/(20\d\d)\b',h) if isinstance(sc,int) else []
    mids=len(re.findall(r'mID=(\d+)',h)) if isinstance(sc,int) else 0
    print(f"  ID={cid}: {sc} mids={mids} yrs={sorted(set(dates))[:4]}")
