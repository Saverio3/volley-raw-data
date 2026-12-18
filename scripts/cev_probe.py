import re, io, requests, pandas as pd
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
def get(u):
    r=S.get(u,timeout=60); r.encoding="utf-8"; return r.text
def hid(h,n):
    m=re.search(r'id="%s"[^>]*value="([^"]*)"'%n,h); return m.group(1) if m else ""
def rankpage(cid,rk):
    h=get(f"{OLD}/Statistics.aspx?ID={cid}")
    sel="ctl00$Content_Left$DDL_PlayerRanking"
    d={"__EVENTTARGET":sel,"__EVENTARGUMENT":"","__VIEWSTATE":hid(h,"__VIEWSTATE"),
       "__VIEWSTATEGENERATOR":hid(h,"__VIEWSTATEGENERATOR"),"__EVENTVALIDATION":hid(h,"__EVENTVALIDATION"),sel:rk}
    r=S.post(f"{OLD}/Statistics.aspx?ID={cid}",data=d,timeout=60); r.encoding="utf-8"; return r.text
for rk in ["BestScorer","BestSpiker","BestBlocker","BestServer","BestReceiver"]:
    h=rankpage(1259,rk)
    try:
        tabs=[t for t in pd.read_html(io.StringIO(h)) if t.shape[0]>=3]
        big=max(tabs,key=lambda t:t.shape[0]*t.shape[1])
        print(f"\n[{rk}] shape {big.shape} cols={[str(c) for c in big.columns]}")
        print(big.head(3).to_string())
    except Exception as e: print(f"[{rk}] ERR {str(e)[:80]}")
