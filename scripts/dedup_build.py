"""Build the player dedup map (dup -> canonical) for HIGH-CONFIDENCE merges only.

Pairwise union-find within each (normalised-name, gender) cluster. Two profiles
are linked only on POSITIVE corroboration AND no same-league-season overlap:
  - shared non-null vb_pid, OR
  - equal non-null DOB, OR
  - both heights non-null within 3cm AND compatible position (equal or one null).
This keeps the Markova case correct: the two 200cm OH profiles link; the 196cm
NCAA homonym links to neither and is left alone.

Writes rows {dup, canon} to table _dedup_map (must already exist). MODE=dry prints
summary only. Nothing else is modified; the SQL apply step does the reassignment.
"""
import os, re, json, unicodedata, requests
URL = os.environ["SUPABASE_URL"].rstrip("/"); KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H = {"apikey": KEY, "Authorization": f"Bearer {KEY}"}
MODE = os.environ.get("MODE", "dry")

def get(path, params):
    rows, off = [], 0
    while True:
        p = dict(params); p["limit"] = 1000; p["offset"] = off
        r = requests.get(f"{URL}/rest/v1/{path}", headers=H, params=p, timeout=120)
        if r.status_code >= 300: raise SystemExit(f"GET {path} {r.status_code}: {r.text[:200]}")
        b = r.json(); rows += b; off += len(b)
        if len(b) < 1000: break
    return rows

def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    toks = [t for t in re.split(r"[^a-z0-9]+", s) if t]
    return " ".join(sorted(toks))

print("pulling leagues / players / seasons ...")
lg = {x["id"]: x["gender"] for x in get("leagues", {"select": "id,gender"})}
players = get("players", {"select": "id,full_name,dob,height_cm,position,vb_pid,created_at"})
seas = get("player_seasons", {"select": "player_id,league_id,season"})
print(f"players {len(players)}, seasons {len(seas)}")

gender, sset, nseas = {}, {}, {}
for s in seas:
    g = lg.get(s["league_id"])
    pid = s["player_id"]
    if g:
        gender[pid] = "women" if (gender.get(pid) == "women" or g == "women") else "men"
    sset.setdefault(pid, set()).add((s["league_id"], s["season"]))
    nseas[pid] = nseas.get(pid, 0) + 1

P = {}
for p in players:
    pid = p["id"]; g = gender.get(pid)
    if not g: continue           # no seasons -> no gender -> can't bridge, skip
    P[pid] = dict(nk=norm(p["full_name"]), g=g, dob=p["dob"], ht=p["height_cm"],
                  pos=p["position"], vb=p["vb_pid"], ns=nseas.get(pid, 0),
                  created=p.get("created_at") or "")

# cluster by (nk, gender)
from collections import defaultdict
clusters = defaultdict(list)
for pid, p in P.items():
    if p["nk"]: clusters[(p["nk"], p["g"])].append(pid)

def linked(a, b):
    pa, pb = P[a], P[b]
    if sset.get(a, set()) & sset.get(b, set()): return False      # same league-season -> different people
    if pa["vb"] and pb["vb"] and pa["vb"] == pb["vb"]: return True
    if pa["dob"] and pb["dob"] and pa["dob"] == pb["dob"]: return True
    if pa["ht"] and pb["ht"] and abs(pa["ht"] - pb["ht"]) <= 3 \
       and (not pa["pos"] or not pb["pos"] or pa["pos"] == pb["pos"]): return True
    return False

def bioscore(pid):
    p = P[pid]
    return (1 if p["vb"] else 0, 1 if p["dob"] else 0, 1 if p["ht"] else 0, p["ns"])

pairs = 0
mapping = {}   # dup -> canon
for (nk, g), ids in clusters.items():
    if len(ids) < 2: continue
    # union-find
    parent = {i: i for i in ids}
    def find(x):
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            if linked(ids[i], ids[j]):
                pairs += 1
                parent[find(ids[i])] = find(ids[j])
    comps = defaultdict(list)
    for i in ids: comps[find(i)].append(i)
    for members in comps.values():
        if len(members) < 2: continue
        canon = max(members, key=bioscore)
        for m in members:
            if m != canon: mapping[m] = canon

print(f"\nedges {pairs}; merge components {len(set(mapping.values()))}; duplicate profiles to fold {len(mapping)}")
# sample
import itertools
by_canon = defaultdict(list)
for d, c in mapping.items(): by_canon[c].append(d)
name_of = {p["id"]: p["full_name"] for p in players}
for c in itertools.islice(sorted(by_canon, key=lambda c: -len(by_canon[c])), 8):
    print(f"  canon {name_of.get(c)} <- {[name_of.get(d) for d in by_canon[c]]}")

if MODE == "dry":
    raise SystemExit(0)

# write map
rows = [{"dup": d, "canon": c} for d, c in mapping.items()]
for i in range(0, len(rows), 500):
    r = requests.post(f"{URL}/rest/v1/_dedup_map", headers={**H, "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal"}, params={"on_conflict": "dup"},
        data=json.dumps(rows[i:i+500]), timeout=120)
    if r.status_code >= 300: raise SystemExit(f"POST _dedup_map {r.status_code}: {r.text[:200]}")
print(f"wrote {len(rows)} rows to _dedup_map")
