"""Fix gr-a1-women club assignments from roster-derived mapping (data/gr_fix.json).
Root cause: load.py had no per-player team for women's stats files, collapsing most
players onto one club. Rosters carry the real team; this remaps club_id. Idempotent.
MODE=load to write."""
import os, json, re, unicodedata, requests
from collections import defaultdict
MODE=os.environ.get("MODE","dry")
def slug(s): return re.sub(r"[^a-z0-9]+","-",unicodedata.normalize("NFKD",str(s)).encode("ascii","ignore").decode().lower()).strip("-")
def rest(m,p,params=None,body=None,prefer=None):
    U=os.environ["SUPABASE_URL"].rstrip("/");K=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    h={"apikey":K,"Authorization":f"Bearer {K}","Content-Type":"application/json"}
    if prefer:h["Prefer"]=prefer
    r=requests.request(m,f"{U}/rest/v1/{p}",headers=h,params=params,data=json.dumps(body) if body is not None else None,timeout=120)
    if r.status_code>=300: raise SystemExit(f"{m} {p} -> {r.status_code}: {r.text[:300]}")
    return r
rows=json.load(open("data/gr_fix.json"))
by_team=defaultdict(list)
for r in rows: by_team[r["team"]].append(r["ps"])
print(f"rows {len(rows)}  teams {len(by_team)}")
if MODE!="load":
    print("DRY"); raise SystemExit
L=rest("GET","leagues",params={"select":"id","slug":"eq.gr-a1-women"}).json()[0]["id"]
# ensure clubs exist (by name within league); insert missing with a league-scoped slug
existing={c["name"]:c["id"] for c in rest("GET","clubs",params={"select":"id,name","league_id":f"eq.{L}"}).json()}
missing=[t for t in by_team if t not in existing]
if missing:
    rest("POST","clubs",params={"on_conflict":"slug"},
         body=[dict(slug="gra1w-"+slug(t),name=t,country="GR",league_id=L) for t in missing],
         prefer="resolution=merge-duplicates,return=minimal")
    existing={c["name"]:c["id"] for c in rest("GET","clubs",params={"select":"id,name","league_id":f"eq.{L}"}).json()}
# repoint player_seasons, one PATCH per team (chunk ids)
for t,ids in by_team.items():
    cid=existing[t]
    for i in range(0,len(ids),40):
        chunk=ids[i:i+40]
        rest("PATCH","player_seasons",params={"id":f"in.({','.join(chunk)})"},
             body={"club_id":cid},prefer="return=minimal")
print(f"FIXED {len(rows)} player-seasons across {len(by_team)} teams")
