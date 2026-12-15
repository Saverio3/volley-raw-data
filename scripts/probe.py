import requests, re, io
base = "https://eope-web.dataproject.com"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
u = f"{base}/Statistics_AllPlayers.aspx?ID=19&PID=70"
html = s.get(u, timeout=60).text

data = {}
for m in re.finditer(r'<input\b[^>]*?>', html):
    tag = m.group(0)
    nm = re.search(r'name="([^"]+)"', tag); vl = re.search(r'value="([^"]*)"', tag)
    if nm: data.setdefault(nm.group(1), vl.group(1) if vl else "")
# simulate the Export-to-Excel image click
data.pop("ctl00$Content_Main$ImageButton1", None)
data["ctl00$Content_Main$ImageButton1.x"] = "12"
data["ctl00$Content_Main$ImageButton1.y"] = "12"
print("post fields:", len(data))

r = s.post(u, data=data, timeout=120)
print("status", r.status_code, "| ctype", r.headers.get("Content-Type"), "| disp", r.headers.get("Content-Disposition"))
print("bytes", len(r.content), "| magic", r.content[:8].hex())
try:
    import pandas as pd
    df = pd.read_excel(io.BytesIO(r.content), engine="xlrd", header=None)
    print("PARSED xls shape:", df.shape)
    # Elitsa present?
    hit = df.apply(lambda row: row.astype(str).str.contains("VASILEVA", case=False).any(), axis=1)
    print("Elitsa row found:", bool(hit.any()))
except Exception as e:
    print("parse err:", str(e)[:100])
