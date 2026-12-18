"""Identify PLS platform competitions by tid (content is served by tid, domain-independent).
Env: TIDS (comma list). Prints tid -> team names + match sample, to tell men/women leagues apart."""
import os, io, re, requests, pandas as pd
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64)"
BASE="https://www.plusliga.pl"  # domain ignored; tid decides content
for tid in [t.strip() for t in os.environ["TIDS"].split(",") if t.strip()]:
    try:
        tt=S.get(f"{BASE}/statsTeams/type/teamsTable/tournament_1/{tid}.html",timeout=50).text
    except Exception as e:
        print(f"tid={tid} ERR {str(e)[:40]}"); continue
    teams=[]
    try:
        tabs=pd.read_html(io.StringIO(tt))
        if tabs:
            big=max(tabs,key=lambda t:t.shape[0]*t.shape[1])
            teams=[str(x) for x in big.iloc[:,0].tolist()][:6]
    except Exception: pass
    # season label from the dropdown selected option
    sl=re.search(r'selected[^>]*>\s*(?:Sezon\s*)?(\d{4}/\d{4})', tt) or re.search(r'(\d{4}/\d{4})', tt)
    print(f"tid={tid} season~{sl.group(1) if sl else '?'} teams={teams}")
