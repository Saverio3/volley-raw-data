"""Dump the DataProject 28-col box-score layout so we can map reception components.
Env: FED, COMP. Prints column headers in index order + a libero-like and attacker-like sample row."""
import os, io, re, requests, pandas as pd
fed=os.environ.get("FED","lnv"); comp=os.environ.get("COMP","135")
base=f"https://{fed}-web.dataproject.com"
s=requests.Session(); s.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64)"
mids=list(dict.fromkeys(re.findall(r"mID=(\d+)", s.get(f"{base}/CompetitionMatches.aspx?ID={comp}",timeout=60).text)))
print("comp",comp,"mids",len(mids),"first",mids[:3])
for mid in mids[:1]:
    html=s.get(f"{base}/MatchStatistics.aspx?mID={mid}&ID={comp}",timeout=60).text
    tabs=[t for t in pd.read_html(io.StringIO(html)) if t.shape[1]==28]
    print("28-col tables:",len(tabs))
    if not tabs: 
        allt=[t.shape for t in pd.read_html(io.StringIO(html))]; print("shapes seen:",allt); break
    tab=tabs[0]
    print("\n=== COLUMN HEADERS (index: label) ===")
    for i,c in enumerate(tab.columns): print(f"  {i}: {c!r}")
    print("\n=== SAMPLE ROWS (index-tagged values) ===")
    for _,r in tab.iterrows():
        row=r.tolist(); nm=str(row[1]).strip()
        if not nm or nm.lower()=="nan" or nm.upper().startswith(("TOTAL","OPPONENT")): continue
        atk=str(row[20]); 
        print(f"\n  PLAYER: {nm}  (col20 atk_tot={atk}, col23 kills={row[23]}, col14 rec_tot={row[14]}, col26 blk={row[26]})")
        print("   full:", " ".join(f"{i}={row[i]}" for i in range(28)))
