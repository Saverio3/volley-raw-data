import requests, re
for fed in ("eope", "hvl"):
    base = f"https://{fed}-web.dataproject.com"
    s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
    html = s.get(f"{base}/MainHome.aspx", timeout=60).text
    pairs = re.findall(r'(?:CompetitionHome|CompetitionMatches)\.aspx\?ID=(\d+)[^>]*>\s*([^<]{2,45}?)\s*<', html)
    seen = {}
    for cid, lbl in pairs:
        seen.setdefault(cid, lbl.strip())
    print(f"== {fed}: {len(seen)} competitions")
    for cid, lbl in sorted(seen.items(), key=lambda x: int(x[0])):
        print(f"   ID={cid}  {lbl}")
