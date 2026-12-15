import requests, pandas as pd, re
base = "https://eope-web.dataproject.com"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
html = s.get(f"{base}/MatchStatistics.aspx?mID=745&ID=19", timeout=60).text

# 1) any tables parseable from initial HTML?
try:
    tabs = pd.read_html(html)
    print("read_html tables:", len(tabs), "shapes:", [t.shape for t in tabs][:8])
except Exception as e:
    print("read_html err:", str(e)[:100])

# 2) is player/stat data present at all? look for stat-ish class names
for cls in ["PlayerName", "PlrName", "Ranking_Player", "stat", "BoxScore", "Fondamentali", "ctl00_Content_Main"]:
    print(f"  '{cls}':", html.count(cls))

# 3) sub-resources: excel export, iframes, ajax/webservice calls, aspx partials
for pat, lbl in [(r'[^"\']*(?:xcel|\.xls|ExportTo)[^"\']*', "excel"),
                 (r'(?:src|href)="([^"]*\.aspx[^"]*)"', "aspx"),
                 (r'(?:PageMethods|WebService|\.asmx|/api/)[^"\' ]*', "ajax"),
                 (r'<iframe[^>]*src="([^"]*)"', "iframe")]:
    hits = list(dict.fromkeys(re.findall(pat, html, re.I)))[:6]
    print(lbl, ":", [h[:90] for h in hits])
