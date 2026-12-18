"""List DataProject competitions for several federations at once.
Env: FEDS (comma-separated subdomains). Prints each comp id + label; flags likely gender + season."""
import os, re, requests
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
for fed in [f.strip() for f in os.environ["FEDS"].split(",") if f.strip()]:
    base = f"https://{fed}-web.dataproject.com"
    try:
        html = s.get(f"{base}/MainHome.aspx", timeout=60).text
    except Exception as e:
        print(f"\n=== {fed}: UNREACHABLE {str(e)[:50]} ==="); continue
    pairs = re.findall(r'(?:CompetitionHome|CompetitionMatches)\.aspx\?ID=(\d+)[^>]*>\s*([^<]{2,60}?)\s*<', html)
    seen = {}
    for cid, lbl in pairs: seen.setdefault(cid, re.sub(r'\s+',' ',lbl).strip())
    print(f"\n=== {fed}  ({len(seen)} comps) ===")
    for cid, lbl in sorted(seen.items(), key=lambda x: int(x[0])):
        low = lbl.lower()
        g = "W" if any(w in low for w in ["women","žen","zen","ženy","kobiet","dames","femm","mujer","fémin","femin","frauen","donne"]) else ("M" if any(m in low for m in ["men","muški","muski","mez","messieurs","masc","herr","uomini"]) else "?")
        print(f"  {cid}\t[{g}]\t{lbl}")
