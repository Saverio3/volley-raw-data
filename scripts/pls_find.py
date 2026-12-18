"""Identify PLS platform competitions by tid (content is served by tid, domain-independent).
Env: TIDS (comma list). Prints tid -> team names + match sample, to tell men/women leagues apart."""
import os, io, re, requests, pandas as pd
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64)"
BASE=os.environ.get("BASE","https://www.plusliga.pl").rstrip("/")

if os.environ.get("MODE")=="nav":
    # discover this domain's OWN current tournament id(s) from its navigation
    for path in ["/", "/statsPlayers.html", "/statystyki.html", "/statsTeams.html", "/rozgrywki.html", "/statsPlayers/type/playersTable.html"]:
        try:
            h=S.get(BASE+path,timeout=50,allow_redirects=True).text
        except Exception as e:
            print(path,"ERR",str(e)[:40]); continue
        ids=re.findall(r'tournament_1/(\d+)', h)
        from collections import Counter
        print(f"{path}: len={len(h)} tournament_ids={Counter(ids).most_common(8)}")
    import sys; sys.exit(0)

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
