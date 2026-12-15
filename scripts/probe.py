import requests, pandas as pd, io, re
from collections import defaultdict
base = "https://eope-web.dataproject.com"; comp = 19
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"

ml = s.get(f"{base}/CompetitionMatches.aspx?ID={comp}", timeout=60).text
mids = list(dict.fromkeys(re.findall(r"mID=(\d+)", ml)))
print("matches:", len(mids))

def val(x):
    x = str(x).replace("%", "").strip()
    if x in ("-", ".", "nan", "*", ""): return 0.0
    try: return float(x)
    except: return 0.0

agg = defaultdict(lambda: defaultdict(float)); errs = 0
for k, mid in enumerate(mids):
    try:
        html = s.get(f"{base}/MatchStatistics.aspx?mID={mid}&ID={comp}", timeout=60).text
        tabs = [t for t in pd.read_html(io.StringIO(html)) if t.shape[1] == 28]
        for t in tabs[:2]:
            for _, r in t.iterrows():
                row = r.tolist(); name = str(row[1]).strip()
                if not name or name.lower() == "nan": continue
                sets = sum(1 for c in row[2:7] if str(c) not in ("nan", "-", ".", ""))
                a = agg[name]
                a["pts"] += val(row[10]); a["kills"] += val(row[23]); a["aces"] += val(row[13])
                a["blocks"] += val(row[26]); a["sets"] += sets; a["m"] += 1
    except Exception as e:
        errs += 1
print("errors:", errs, "players:", len(agg))
for n in sorted(agg, key=lambda k: -agg[k]["pts"])[:4]:
    a = agg[n]; print(f"TOP {n}: pts={a['pts']:.0f} kills={a['kills']:.0f} aces={a['aces']:.0f} blocks={a['blocks']:.0f} sets={a['sets']:.0f} m={a['m']:.0f}")
for n in agg:
    if "VASIL" in n.upper() and "ATAN" in n.upper():
        a = agg[n]; print(f"ELITSA [{n}]: pts={a['pts']:.0f} kills={a['kills']:.0f} aces={a['aces']:.0f} blocks={a['blocks']:.0f} sets={a['sets']:.0f} m={a['m']:.0f}")
