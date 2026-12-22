"""Load NAIA (women + men) into Supabase from data/naia_players.jsonl (scraped from the
PrestoSports feed). Players keyed by native season-specific player_id; clubs deduped by
team name per gender. Bad hit_pct (<-1 or >1) nulled; height parsed to cm. New leagues only
(naia-women, naia-men) — touches nothing existing.

MODE=dry  : parse + print summary, no writes.
MODE=load : REST-upsert leagues/clubs/players/player_seasons (service-key secret).
"""
import os, json, re, unicodedata
import requests

SRC = os.environ.get("NAIA_FILE", "data/naia_players.jsonl")
MODE = os.environ.get("MODE", "dry")
LEAGUE = {"women": ("naia-women", "USA — NAIA (Women)"), "men": ("naia-men", "USA — NAIA (Men)")}

def sslug(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii","ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+","-",s).strip("-")
def height_cm(h):
    m = re.match(r"\s*(\d)\s*[-'\u2019]\s*(\d{1,2})", str(h or ""))
    return round((int(m.group(1))*12+int(m.group(2)))*2.54) if m else None
POSMAP = {"OH":"OH","MB":"MB","MH":"MB","S":"S","L":"L","DS":"L","OPP":"OPP","RS":"OPP"}
def mappos(p):
    if not p: return None
    return POSMAP.get(str(p).upper().split("/")[0].strip())   # primary role only; column allows OH/MB/S/L/OPP

def rest(method, path, params=None, body=None, prefer=None):
    URL=os.environ["SUPABASE_URL"].rstrip("/"); KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    h={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json"}
    if prefer: h["Prefer"]=prefer
    r=requests.request(method,f"{URL}/rest/v1/{path}",headers=h,params=params,
                       data=json.dumps(body) if body is not None else None,timeout=180)
    if r.status_code>=300: raise SystemExit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
    return r

rows=[json.loads(l) for l in open(SRC,encoding="utf-8") if l.strip()]
clubs={}; players={}; ps=[]
for r in rows:
    g=r["gender"]; lslug=LEAGUE[g][0]
    cslug=f"{lslug}-{sslug(r.get('team'))}" if r.get("team") else None
    if cslug: clubs.setdefault(cslug,(r.get("team"),lslug))
    pid=r.get("player_id"); pslug=f"naia-{pid}" if pid else f"naia-{g[0]}-{sslug(r.get('name'))}"
    bio=r.get("bio") or {}
    players.setdefault(pslug,(r.get("name"),height_cm(bio.get("height")),mappos(bio.get("position"))))
    hp=r.get("hit_pct")
    if hp is not None and (hp>1 or hp<-1): hp=None
    ps.append(dict(pslug=pslug,lslug=lslug,cslug=cslug,season=r["season"],
        matches=r.get("matches"),sets=r.get("sets"),attempts=r.get("attempts"),kills=r.get("kills"),
        ae=r.get("attack_errors"),blocks=r.get("total_blocks"),digs=r.get("digs"),aces=r.get("aces"),
        se=r.get("serve_errors"),rec=r.get("receptions"),rpos=r.get("reception_pos"),hp=hp,
        pts=r.get("points"),
        raw=dict(assists=r.get("assists"),block_solos=r.get("block_solos"),
                 block_assists=r.get("block_assists"),serve_attempts=r.get("serve_attempts"),
                 ball_handling_errors=r.get("ball_handling_errors"),position=bio.get("position"),
                 class_year=bio.get("class_year"),number=bio.get("number"),height=bio.get("height"),
                 hometown=bio.get("hometown"),conference=bio.get("conference"),
                 region=bio.get("region"),native_player_id=pid,source="naia_feed")))

print(f"leagues 2  clubs {len(clubs)}  players {len(players)}  player_seasons {len(ps)}")
from collections import Counter
print("  by gender-season:", dict(Counter((r['gender'],r['season']) for r in rows)))
if MODE!="load":
    print("DRY — no writes."); raise SystemExit

# leagues
rest("POST","leagues",params={"on_conflict":"slug"},
     body=[dict(slug=s,name=n,country="US",gender=g,tier=2) for g,(s,n) in LEAGUE.items()],
     prefer="resolution=merge-duplicates,return=minimal")
lid={l["slug"]:l["id"] for l in rest("GET","leagues",params={"select":"id,slug","slug":"in.(naia-women,naia-men)"}).json()}
# clubs
cl=list(clubs.items())
for i in range(0,len(cl),300):
    rest("POST","clubs",params={"on_conflict":"slug"},
         body=[dict(slug=cs,name=nm,country="US",league_id=lid[ls]) for cs,(nm,ls) in cl[i:i+300]],
         prefer="resolution=merge-duplicates,return=minimal")
cid={}
for i in range(0,len(cl),150):
    chunk=[cs for cs,_ in cl[i:i+150]]
    for c in rest("GET","clubs",params={"select":"id,slug","slug":f"in.({','.join(chunk)})"}).json(): cid[c["slug"]]=c["id"]
# players
pl=list(players.items())
for i in range(0,len(pl),500):
    rest("POST","players",params={"on_conflict":"slug"},
         body=[dict(full_name=nm,slug=sl,height_cm=h,position=pos) for sl,(nm,h,pos) in pl[i:i+500]],
         prefer="resolution=merge-duplicates,return=minimal")
pid={}
allslugs=[sl for sl,_ in pl]
for i in range(0,len(allslugs),150):
    for p in rest("GET","players",params={"select":"id,slug","slug":f"in.({','.join(allslugs[i:i+150])})"}).json(): pid[p["slug"]]=p["id"]
# player_seasons
body=[]
for r in ps:
    body.append(dict(player_id=pid[r["pslug"]],league_id=lid[r["lslug"]],club_id=cid.get(r["cslug"]),
        season=r["season"],competition="college",matches=r["matches"],sets_played=r["sets"],
        attempts=r["attempts"],kills=r["kills"],attack_errors=r["ae"],blocks=r["blocks"],digs=r["digs"],
        aces=r["aces"],serve_errors=r["se"],receptions=r["rec"],reception_pos=r["rpos"],
        hit_pct=r["hp"],points=r["pts"],raw=r["raw"]))
for i in range(0,len(body),500):
    rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},
         body=body[i:i+500],prefer="resolution=merge-duplicates,return=minimal")
print(f"LOADED: {len(lid)} leagues, {len(cid)} clubs, {len(pl)} players, {len(body)} player-seasons")
