"""Load USA high-school girls volleyball (MaxPreps) into Supabase from data/hs_players.jsonl.
New league hs-usa-women only — touches nothing existing. Players keyed by name+school+state
(MaxPreps athlete_id is NOT stable across seasons, so it is not used as identity — stored in raw).
Position inferred from the player's aggregate stat mix (overridable later). QA fixes baked in:
hit_pct nulled outside [-1,1]; kills>attempts -> hit_pct & attempts nulled; negatives nulled.

MODE=dry  : parse + print summary + position distribution, no writes.
MODE=load : REST-upsert league/clubs/players/player_seasons (service-key secret).
"""
import os, json, re, unicodedata
from collections import defaultdict
import requests

SRC  = os.environ.get("HS_FILE", "data/hs_players.jsonl")
MODE = os.environ.get("MODE", "dry")
LSLUG, LNAME = "hs-usa-women", "USA — High School (Girls)"

def sslug(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii","ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+","-",s).strip("-")
def pretty(slug):
    return " ".join(w.capitalize() for w in str(slug or "").split("-")) or None
def num(v):
    return v if isinstance(v,(int,float)) else None
def I(v):
    return int(v) if isinstance(v,(int,float)) else None   # integer columns: MaxPreps gives floats

def rest(method, path, params=None, body=None, prefer=None):
    URL=os.environ["SUPABASE_URL"].rstrip("/"); KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    h={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json"}
    if prefer: h["Prefer"]=prefer
    r=requests.request(method,f"{URL}/rest/v1/{path}",headers=h,params=params,
                       data=json.dumps(body) if body is not None else None,timeout=180)
    if r.status_code>=300: raise SystemExit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
    return r

# ---- read + clean ----
rows=[]
for line in open(SRC, encoding="utf-8", errors="replace"):
    if not line.strip(): continue
    d=json.loads(line)
    name=d.get("name"); school=d.get("school_slug"); state=(d.get("state") or "").lower()
    if not name or not school: continue
    sp=num(d.get("sets_played")); k=num(d.get("kills")); att=num(d.get("attack_attempts"))
    hp=num(d.get("hit_pct"))
    if hp is not None and (hp>1 or hp<-1): hp=None               # 10 bad rows
    if k is not None and att is not None and k>att:              # 307 impossible
        hp=None; att=None
    blk=num(d.get("blocks"));
    if blk is not None and blk<0: blk=None                        # 1 neg
    pslug=f"hs-{state}-{sslug(school)}-{sslug(name)}"
    cslug=f"hs-{state}-{sslug(school)}"
    rows.append(dict(pslug=pslug,cslug=cslug,school=school,state=state,name=name,
        season=str(d.get("season_end")),sp=sp,k=k,att=att,ae=num(d.get("attack_errors")),
        blk=blk,digs=num(d.get("digs")),aces=num(d.get("aces")),se=num(d.get("serve_errors")),
        rec=num(d.get("receptions")),hp=hp,ast=num(d.get("assists")),
        bsolo=num(d.get("block_solo")),bast=num(d.get("block_assists")),
        recerr=num(d.get("reception_errors")),digerr=num(d.get("dig_errors")),
        svpts=num(d.get("serve_points")),tsv=num(d.get("total_serves")),bhe=num(d.get("bhe")),
        jersey=d.get("jersey"),city=d.get("city"),cls=d.get("class_year"),aid=d.get("athlete_id")))

# ---- aggregate per player -> infer position ----
agg=defaultdict(lambda: defaultdict(float))
for r in rows:
    a=agg[r["pslug"]]
    for f in ("sp","k","att","blk","digs","rec","ast"):
        if r[f] is not None: a[f]+=r[f]
def infer_pos(a):
    # Provisional default only. OPP is not distinguishable from OH on a box score
    # (we measured ~1% recall), so attackers default to OH; real college position
    # and user input override this later.
    sp=a["sp"] or 0
    if sp<3: return None
    ks,ast,blk,dig = a["k"]/sp,a["ast"]/sp,a["blk"]/sp,a["digs"]/sp
    if ast>=2.0: return "S"                     # setters sit ~5+/set; secondaries ~2
    if dig>=2.5 and ks<0.8 and blk<0.2: return "L"   # true libero: digs, ~no kills/blocks
    if blk>=0.45 and ks>=0.4: return "MB"
    if ks>=0.8: return "OH"                     # clear attacker (OPP folded in)
    return None                                 # ambiguous -> unknown, overridable
pos={ps:infer_pos(a) for ps,a in agg.items()}

# ---- dedup player_seasons by (pslug,season) keep max sets ----
best={}
for r in rows:
    key=(r["pslug"],r["season"])
    if key not in best or (r["sp"] or 0)>(best[key]["sp"] or 0): best[key]=r
ps_rows=list(best.values())

clubs={r["cslug"]:r["school"] for r in rows}
players={r["pslug"]:r["name"] for r in rows}
from collections import Counter
print(f"league 1  clubs {len(clubs)}  players {len(players)}  player_seasons {len(ps_rows)}")
print("  seasons:", dict(sorted(Counter(r['season'] for r in ps_rows).items())))
print("  inferred position dist:", dict(Counter(pos.values())))
if MODE!="load":
    print("DRY — no writes."); raise SystemExit

# league
rest("POST","leagues",params={"on_conflict":"slug"},
     body=[dict(slug=LSLUG,name=LNAME,country="US",gender="women",tier=4)],
     prefer="resolution=merge-duplicates,return=minimal")
lid=rest("GET","leagues",params={"select":"id","slug":f"eq.{LSLUG}"}).json()[0]["id"]
# clubs
cl=list(clubs.items())
for i in range(0,len(cl),400):
    rest("POST","clubs",params={"on_conflict":"slug"},
         body=[dict(slug=cs,name=pretty(nm),country="US",league_id=lid) for cs,nm in cl[i:i+400]],
         prefer="resolution=merge-duplicates,return=minimal")
cid={}
for i in range(0,len(cl),120):
    ch=[cs for cs,_ in cl[i:i+120]]
    for c in rest("GET","clubs",params={"select":"id,slug","slug":f"in.({','.join(ch)})"}).json(): cid[c["slug"]]=c["id"]
# players
pl=list(players.items())
for i in range(0,len(pl),500):
    rest("POST","players",params={"on_conflict":"slug"},
         body=[dict(full_name=nm,slug=sl,position=pos.get(sl)) for sl,nm in pl[i:i+500]],
         prefer="resolution=merge-duplicates,return=minimal")
pid={}
for i in range(0,len(pl),120):
    ch=[sl for sl,_ in pl[i:i+120]]
    for p in rest("GET","players",params={"select":"id,slug","slug":f"in.({','.join(ch)})"}).json(): pid[p["slug"]]=p["id"]
# player_seasons
body=[]
for r in ps_rows:
    pts=None
    if r["k"] is not None or r["aces"] is not None or r["bsolo"] is not None:
        pts=(r["k"] or 0)+(r["aces"] or 0)+(r["bsolo"] or 0)+0.5*(r["bast"] or 0)
    body.append(dict(player_id=pid[r["pslug"]],league_id=lid,club_id=cid.get(r["cslug"]),
        season=r["season"],competition="high-school",sets_played=I(r["sp"]),attempts=I(r["att"]),
        kills=I(r["k"]),attack_errors=I(r["ae"]),blocks=I(r["blk"]),digs=I(r["digs"]),aces=I(r["aces"]),
        serve_errors=I(r["se"]),receptions=I(r["rec"]),hit_pct=r["hp"],points=pts,
        raw=dict(assists=r["ast"],reception_errors=r["recerr"],dig_errors=r["digerr"],
                 block_solo=r["bsolo"],block_assists=r["bast"],serve_points=r["svpts"],
                 total_serves=r["tsv"],ball_handling_errors=r["bhe"],jersey=r["jersey"],
                 city=r["city"],class_year=r["cls"],maxpreps_athlete_id=r["aid"],source="maxpreps")))
for i in range(0,len(body),500):
    rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},
         body=body[i:i+500],prefer="resolution=merge-duplicates,return=minimal")
print(f"LOADED: 1 league, {len(cid)} clubs, {len(pl)} players, {len(body)} player-seasons")
