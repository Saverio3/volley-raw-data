import requests, re
base = "https://eope-web.dataproject.com"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
u = f"{base}/Statistics_AllPlayers.aspx?ID=19&PID=20"
html = s.get(u, timeout=60).text

def hid(name):
    m = re.search(r'id="%s"[^>]*value="([^"]*)"' % name, html)
    return m.group(1) if m else None
for k in ("__VIEWSTATE", "__VIEWSTATEGENERATOR", "__EVENTVALIDATION"):
    v = hid(k); print(k, "len", len(v) if v else "MISSING")

# context around the export icon to reveal the control that triggers it
i = html.find("export_excel")
print("CTX:", re.sub(r"\s+", " ", html[max(0, i-400):i+80]))

# all distinct __doPostBack targets, flag export-ish ones
targets = sorted(set(re.findall(r"__doPostBack\('([^']*)'", html)))
print("postback targets:", len(targets))
for t in targets:
    if re.search(r"xcel|xport|xls|LV_|Ranking|Export", t, re.I): print("  T:", t)
