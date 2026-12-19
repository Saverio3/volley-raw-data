import re, io, requests, pandas as pd
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
def hid(h,n):
    m=re.search(r'id="%s"[^>]*value="([^"]*)"'%n,h); return m.group(1) if m else ""
for cid in [1441,1580,1553,1648,1652]:
    h=S.get(f"{OLD}/Statistics.aspx?ID={cid}",timeout=60).text
    base=[t.shape for t in pd.read_html(io.StringIO(h)) if "Player" in [str(c) for c in t.columns]]
    pb=[]
    if "DDL_PlayerRanking" in h:
        sel="ctl00$Content_Left$DDL_PlayerRanking"
        d={"__EVENTTARGET":sel,"__EVENTARGUMENT":"","__VIEWSTATE":hid(h,"__VIEWSTATE"),"__VIEWSTATEGENERATOR":hid(h,"__VIEWSTATEGENERATOR"),"__EVENTVALIDATION":hid(h,"__EVENTVALIDATION"),sel:"BestBlocker"}
        r=S.post(f"{OLD}/Statistics.aspx?ID={cid}",data=d,timeout=60); r.encoding="utf-8"
        pb=[t.shape for t in pd.read_html(io.StringIO(r.text)) if "Player" in [str(c) for c in t.columns]]
    print(f"ID={cid}: base_tables={base} has_DDL={'DDL_PlayerRanking' in h} postback={pb}",flush=True)
