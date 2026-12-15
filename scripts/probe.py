import requests, pandas as pd, re, io
base = "https://eope-web.dataproject.com"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
html = s.get(f"{base}/MatchStatistics.aspx?mID=745&ID=19", timeout=60).text

tabs = pd.read_html(io.StringIO(html))
print("tables:", len(tabs))
for i, t in enumerate(tabs):
    if t.shape[1] >= 8:
        print(f"T{i} {t.shape} cols={[str(c)[:7] for c in list(t.columns)]}")
        for r in range(min(2, len(t))):
            print("   r:", [str(x)[:8] for x in t.iloc[r].tolist()])

# one PlayerName row's raw markup (compact) to map name->team->cells
i = html.find('PlayerName')
print("CTX:", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", html[max(0, i-120):i+400])))
