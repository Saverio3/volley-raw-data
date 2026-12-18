import re, io, requests, pandas as pd
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
def get(u):
    try:
        r=S.get(u,timeout=60); r.encoding="utf-8"; return r.status_code,r.text
    except Exception as e: return "ERR",str(e)

print("### A) title/header of known comps")
for cid in [1259,1260,1261,1262,1263,1264]:
    sc,h=get(f"{OLD}/Statistics.aspx?ID={cid}")
    t=re.search(r"<title>(.*?)</title>",h,re.S)
    h1=re.findall(r'(?:Competition_Title|PageTitle|lbl_?Title|Content_Left_Label)[^>]*>([^<]{4,80})',h)
    seas=re.findall(r'(20\d\d\s*[/-]?\s*20?\d\d|20\d\d)',(t.group(1) if t else ""))
    print(f"  ID={cid} [{sc}] title={ (t.group(1).strip()[:70] if t else None) } | hdr={h1[:3]}")

print("\n### B) competition list / season nav on old site")
for u in ["https://www-old.cev.eu/en/","https://www-old.cev.eu/Competition-Area/Home.aspx",
          f"{OLD}/competition.aspx?ID=1259","https://www-old.cev.eu/","https://www-old.cev.eu/competitions/"]:
    sc,h=get(u)
    links=re.findall(r'(?:competition|Statistics|CompetitionHome|CompetitionMatches)\.aspx\?ID=(\d+)',h)
    labels=re.findall(r'(?:competition|Statistics)\.aspx\?ID=(\d+)"[^>]*>\s*([^<]{4,60}?)\s*<',h)
    print(f"  {u} [{sc}] {len(set(links))} comp-ids; labels:", [(i,re.sub(r'\s+',' ',l).strip()) for i,l in labels[:12]])

print("\n### C) scan ID range for CL/Cup/Challenge titles (cheap head)")
S.headers["Range"]="bytes=0-4000"
hits=[]
for cid in list(range(1255,1475,1)):
    sc,h=get(f"{OLD}/Statistics.aspx?ID={cid}")
    t=re.search(r"<title>(.*?)</title>",h,re.S)
    tt=re.sub(r'\s+',' ',t.group(1)).strip() if t else ""
    if re.search(r'champions|cev cup|challenge',tt,re.I):
        hits.append((cid,tt[:60]))
del S.headers["Range"]
for c,t in hits: print(f"  {c}: {t}")
print("total hits:",len(hits))
