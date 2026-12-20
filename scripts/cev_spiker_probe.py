"""Probe: does the old CEV stats site still serve a BestSpiker ranking WITH attack
attempts? Lists the ranking dropdown options per comp and dumps the BestSpiker
table's columns + first rows. Read-only, prints only. No DB writes.
"""
import re, io, requests, pandas as pd
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD = "https://www-old.cev.eu/Competition-Area"
def hid(h, n):
    m = re.search(r'id="%s"[^>]*value="([^"]*)"' % n, h); return m.group(1) if m else ""
def tables_with_player(h):
    try: return [t for t in pd.read_html(io.StringIO(h)) if "Player" in [str(c) for c in t.columns]]
    except Exception: return []

for cid in [1316, 1551, 1647, 1442]:
    try:
        h = S.get(f"{OLD}/Statistics.aspx?ID={cid}", timeout=60).text
    except Exception as e:
        print(f"ID={cid}: GET FAILED {e}\n"); continue
    opts = sorted(set(re.findall(r'<option[^>]*value="(Best[A-Za-z]+)"', h)))
    print(f"ID={cid}: reachable={len(h)>500} ranking_options={opts}")
    if "DDL_PlayerRanking" not in h:
        print("  no ranking dropdown\n"); continue
    sel = "ctl00$Content_Left$DDL_PlayerRanking"
    for rk in ("BestSpiker", "BestAttacker"):
        if f'value="{rk}"' not in h: continue
        d = {"__EVENTTARGET": sel, "__EVENTARGUMENT": "", "__VIEWSTATE": hid(h, "__VIEWSTATE"),
             "__VIEWSTATEGENERATOR": hid(h, "__VIEWSTATEGENERATOR"), "__EVENTVALIDATION": hid(h, "__EVENTVALIDATION"), sel: rk}
        try:
            r = S.post(f"{OLD}/Statistics.aspx?ID={cid}", data=d, timeout=60); r.encoding = "utf-8"
            tabs = tables_with_player(r.text)
            if tabs:
                t = tabs[0]
                print(f"  {rk}: cols={list(t.columns)}")
                print(t.head(3).to_string())
            else:
                print(f"  {rk}: no player table")
        except Exception as e:
            print(f"  {rk}: POST failed {e}")
    print()
