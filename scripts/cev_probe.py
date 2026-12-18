import re, requests, json
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
def get(u):
    try:
        r=S.get(u,timeout=60); r.encoding="utf-8"; return r.status_code,r.text
    except Exception as e: return "ERR",str(e)[:80]
# candidate modern statistics pages
cands=[
 "https://www.cev.eu/match-centres/2024-european-cups/cev-champions-league-volley-2024-men/statistics/",
 "https://www.cev.eu/competitions/cev-champions-league-volley/2024-men/statistics/",
 "https://championsleague.cev.eu/en/statistics/",
 "https://www.cev.eu/en/competitions/",
]
for u in cands:
    sc,h=get(u)
    apis=sorted(set(re.findall(r'(https?://[^"\'\s]*?(?:/api/|\.json|/graphql|statistic)[^"\'\s]*)',h,re.I)))
    hasstat=bool(re.search(r'Winning Spikes|Kill Blocks|Positive Reception|Set Average',h,re.I))
    nd="__NEXT_DATA__" in h
    print(f"[{sc}] {u}\n   stats_in_html={hasstat} next_data={nd} apis={apis[:5]}")
# championsleague.cev.eu subdomain — DataProject?
sc,h=get("https://championsleague.cev.eu/")
print("\nchampionsleague.cev.eu root:",sc, "dataproject" if re.search(r'dataproject|DP_',h,re.I) else "", 
      re.findall(r'\.aspx',h)[:3], "nextjs" if "__NEXT_DATA__" in h else "")
