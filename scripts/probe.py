import requests, re
base = "https://eope-web.dataproject.com"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"

def get(u):
    try:
        r = s.get(u, timeout=60); return r
    except Exception as e:
        print("ERR", u, str(e)[:80]); return None

# 1) All-Players page — look for an Excel export link/handler
for pid in ("20", "70"):
    u = f"{base}/Statistics_AllPlayers.aspx?ID=19&PID={pid}"
    r = get(u)
    if not r: continue
    print(f"ALLPLAYERS pid={pid}: {r.status_code} len={len(r.text)}")
    hits = set(re.findall(r'["\'(]([^"\'()]*(?:xcel|\.xls|xport|Download|ToExcel)[^"\'()]*)["\')]', r.text, re.I))
    for h in list(hits)[:12]:
        print("  EXPORT?:", h[:140])
    if r.status_code == 200: break

# 2) Competition matches — can we list match IDs (volleystats route)?
r2 = get(f"{base}/CompetitionMatches.aspx?ID=19")
if r2:
    mids = set(re.findall(r'mID=(\d+)', r2.text))
    print(f"MATCHES: {r2.status_code} len={len(r2.text)} match_ids={len(mids)} sample={list(mids)[:3]}")

# 3) Does volleystats import/run?
try:
    import volleystats  # noqa
    print("volleystats: importable")
except Exception as e:
    print("volleystats import:", str(e)[:80])
