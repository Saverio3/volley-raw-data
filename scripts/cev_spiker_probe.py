"""Diagnostic probe for CEV BestSpiker: status/length/redirect per comp, and for a
known-good comp dump the BestSpiker postback table structure. Read-only."""
import re, io, requests, pandas as pd
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD = "https://www-old.cev.eu/Competition-Area"
def hid(h, n):
    m = re.search(r'id="%s"[^>]*value="([^"]*)"' % n, h); return m.group(1) if m else ""

print("== reachability ==")
pages = {}
for cid in [1647, 1648, 1552, 1551, 1442, 1316, 1445, 1035]:
    try:
        r = S.get(f"{OLD}/Statistics.aspx?ID={cid}", timeout=60)
        pages[cid] = r.text
        has = 'value="BestSpiker"' in r.text
        print(f"ID={cid}: HTTP {r.status_code} len={len(r.text)} final={r.url.split('?')[0]} hasSpiker={has}")
    except Exception as e:
        print(f"ID={cid}: FAIL {e}")

print("\n== BestSpiker postback on 1647 ==")
h = pages.get(1647, "")
if h:
    sel = "ctl00$Content_Left$DDL_PlayerRanking"
    d = {"__EVENTTARGET": sel, "__EVENTARGUMENT": "", "__VIEWSTATE": hid(h, "__VIEWSTATE"),
         "__VIEWSTATEGENERATOR": hid(h, "__VIEWSTATEGENERATOR"), "__EVENTVALIDATION": hid(h, "__EVENTVALIDATION"), sel: "BestSpiker"}
    r = S.post(f"{OLD}/Statistics.aspx?ID=1647", data=d, timeout=60); r.encoding = "utf-8"
    print("postback len", len(r.text), "table_tags", r.text.count("<table"))
    try:
        for i, t in enumerate(pd.read_html(io.StringIO(r.text))):
            if t.shape[0] >= 2 and t.shape[1] >= 3:
                print(f"table[{i}] shape={t.shape} cols={list(t.columns)[:12]}")
                print(t.head(2).to_string()[:600])
    except Exception as e:
        print("parse err", e)
    m = re.search(r'(.{0,80}(?:Spike|Attack|Total|Point|Error|Att\.)[^<]{0,40})', r.text)
    print("snippet:", m.group(1)[:200] if m else "none")
