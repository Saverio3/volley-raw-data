import requests, re
base = "https://vbl-web.dataproject.com"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0"
for cid in (191, 183, 10):
    for page in ("CompetitionHome", "CompetitionMatches"):
        try:
            html = s.get(f"{base}/{page}.aspx?ID={cid}", timeout=45).text
        except Exception as e:
            print(cid, page, "ERR", str(e)[:40]); continue
        yrs = re.findall(r'\b20\d\d\s*[/-]\s*(?:20)?\d\d\b', html)
        title = re.search(r'<title>([^<]*)</title>', html)
        sel = re.findall(r'selected[^>]*>\s*([^<]{3,40}?)\s*<', html)
        print(f"{cid} {page}: len={len(html)} title={title.group(1)[:40] if title else '-'} years={list(dict.fromkeys(yrs))[:4]} selected={sel[:3]}")
        break
