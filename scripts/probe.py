import requests, re
base = "https://eope-web.dataproject.com"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
u = f"{base}/Statistics_AllPlayers.aspx?ID=19&PID=70"
html = s.get(u, timeout=60).text

def field(n):
    m = re.search(r'id="%s"\s+value="([^"]*)"' % re.escape(n), html)
    return m.group(1) if m else None
for k in ("__VIEWSTATE", "__VIEWSTATEGENERATOR", "__EVENTVALIDATION"):
    v = field(k); print(k, "len", len(v) if v else "MISSING")

# raw markup around the excel export control
m = re.search(r"export_excel", html)
if m:
    print("EXPORT_MARKUP:", repr(html[m.start()-320:m.start()+120]))
# all form field names (so we can build the POST)
names = re.findall(r'name="(ctl00[^"]*)"', html)
print("sample field names:", list(dict.fromkeys(names))[:8])
