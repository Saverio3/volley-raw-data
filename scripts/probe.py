import requests, re
base = "https://vbl-web.dataproject.com"
html = requests.get(f"{base}/MainHome.aspx", headers={"User-Agent": "Mozilla/5.0"}, timeout=60).text
print("len", len(html))
# season labels in the menu
seasons = re.findall(r'>\s*(20\d\d\s*[/-]\s*\d{2,4})\s*<', html)
print("season labels:", list(dict.fromkeys(seasons))[:12])
# dump structure around the first season label to see how competitions nest under it
m = re.search(r'>\s*20\d\d\s*[/-]\s*\d{2,4}\s*<', html)
if m:
    seg = html[m.start()-60:m.start()+700]
    seg = re.sub(r'<', '\n<', seg)
    seg = re.sub(r'\s*\n\s*', '\n', seg)
    print("CTX:\n" + seg[:1400])
