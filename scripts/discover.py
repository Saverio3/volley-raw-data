import sys, re, requests
fed = (sys.argv[1] if len(sys.argv) > 1 else "eope").strip()
base = f"https://{fed}-web.dataproject.com"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
try:
    html = s.get(f"{base}/MainHome.aspx", timeout=60).text
except Exception as e:
    print(f"Could not reach {base} — check the federation code. ({str(e)[:60]})"); sys.exit(0)
pairs = re.findall(r'(?:CompetitionHome|CompetitionMatches)\.aspx\?ID=(\d+)[^>]*>\s*([^<]{2,55}?)\s*<', html)
seen = {}
for cid, lbl in pairs:
    seen.setdefault(cid, lbl.strip())
print(f"Competitions for fed '{fed}'  ({len(seen)} found):")
for cid, lbl in sorted(seen.items(), key=lambda x: int(x[0])):
    print(f"  ID={cid}\t{lbl}")
print("\nUse these IDs in config.json. Each league/cup/supercup season is a separate ID.")
