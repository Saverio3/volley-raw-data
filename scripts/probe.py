import requests, pandas as pd, re
base = "https://eope-web.dataproject.com"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
mid = 745
html = s.get(f"{base}/MatchStatistics.aspx?mID={mid}&ID=19", timeout=60).text
print("len", len(html))

names = re.findall(r'Ranking_PlayerName[^>]*>\s*([^<]+?)\s*<', html)
print("PlayerName spans:", len(names), names[:5])
teams = re.findall(r'(?:TeamName|Team_Name)[^>]*>\s*([^<]+?)\s*<', html)
print("team spans:", list(dict.fromkeys(teams))[:6])
# sets / result
print("sets hint:", re.findall(r'SetsWon[^>]*>\s*(\d+)', html)[:4])

try:
    tabs = pd.read_html(html)
    print("tables:", len(tabs))
    for i, t in enumerate(tabs):
        if t.shape[0] >= 3 and t.shape[1] >= 6:
            print(f"T{i} {t.shape} cols={[str(c)[:8] for c in list(t.columns)[:14]]}")
            print("   r0:", [str(x)[:9] for x in t.iloc[0].tolist()[:14]])
except Exception as e:
    print("read_html err", str(e)[:120])
