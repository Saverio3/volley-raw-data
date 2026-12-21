"""Load US pro women's volleyball (MLV, LOVB, Athletes Unlimited) into Supabase as 3 new
leagues. Data = clean Parquet from the awosoga/volleydata GitHub releases (no scrape, no
browser). Per-set player boxscores are aggregated to one row per (league, season, player);
bio (position, is_foreign) comes from player-info. All seasons each league has ever played.

MODE=dry  : fetch + aggregate + print summary, NO DB writes.
MODE=load : upsert leagues/clubs/players/player_seasons via Supabase REST (service-key secret).
Mirrors load_ncaa_all.py's schema mapping, slug-prefixing and REST loader. New leagues only —
touches nothing existing.
"""
import os, re, json, unicodedata, urllib.request
import pandas as pd
from collections import defaultdict

MODE = os.environ.get("MODE", "dry")
REL = "https://github.com/awosoga/volleydata/releases/download"
DD = os.environ.get("USPRO_DIR", "/tmp/uspro/")
os.makedirs(DD, exist_ok=True)
LEAGUES = {
    "mlv":   ("us-mlv-women",  "USA — Major League Volleyball (Women)"),
    "lovb":  ("us-lovb-women", "USA — League One Volleyball Pro (Women)"),
    "aupvb": ("us-au-women",   "USA — Athletes Unlimited Pro Volleyball (Women)"),
}
POS = {"outside hitter":"OH","middle blocker":"MB","setter":"S","opposite":"OPP","libero":"L"}
SUM = ["serves","serve_errors","serve_aces","attack_attempts","attack_errors","attack_kills",
       "receptions","reception_errors","block_points","block_touches","successful_digs",
       "assists","earned_points","points","net_points"]

def nkey(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii","ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+"," ",s).strip()
def slug(s): return re.sub(r"[^a-z0-9]+","-",nkey(s)).strip("-")

def fetch(kind, code):
    fn = f"{DD}{code}_{kind.replace('-','_')}.parquet"
    if not os.path.exists(fn):
        urllib.request.urlretrieve(f"{REL}/{kind}/{code}_{kind.replace('-','_')}.parquet", fn)
    return pd.read_parquet(fn)

def build():
    rows = []
    for code,(lslug,lname) in LEAGUES.items():
        box, info = fetch("player-boxscore", code), fetch("player-info", code)
        for c in SUM: box[c] = pd.to_numeric(box[c], errors="coerce").fillna(0)
        bio = {}
        for (pid,season),g in info.groupby(["player_id","season"]):
            pos = g["primary_position"].dropna()
            bio[(str(pid),int(season))] = dict(
                name=g["player_name"].iloc[-1],
                position=POS.get(pos.mode().iloc[0]) if len(pos) else None,
                is_foreign=bool(g["is_foreign"].dropna().iloc[-1]) if g["is_foreign"].notna().any() else None,
                is_libero=bool(g["is_libero"].dropna().iloc[-1]) if g["is_libero"].notna().any() else None,
                team=g["team_name"].iloc[-1])
        for (pid,season),g in box.groupby(["player_id","season"]):
            pid=str(pid); season=int(season); b=bio.get((pid,season),{})
            name=b.get("name") or f"{g['first_name'].iloc[0]} {g['last_name'].iloc[0]}"
            team=b.get("team") or g["team_name"].iloc[-1]
            s={c:int(g[c].sum()) for c in SUM}
            att,kills,errs=s["attack_attempts"],s["attack_kills"],s["attack_errors"]
            rows.append(dict(lslug=lslug,lname=lname,season=str(season),
                pslug=f"{lslug}-{slug(name)}",full_name=name,position=b.get("position"),
                tslug=f"{lslug}-{slug(team)}",team=team,
                kills=kills,attack_errors=errs,attempts=att,
                hit_pct=round((kills-errs)/att,3) if att else None,
                aces=s["serve_aces"],serve_errors=s["serve_errors"],digs=s["successful_digs"],
                receptions=s["receptions"],reception_pos=s["receptions"]-s["reception_errors"],
                blocks=s["block_points"],
                sets_played=int(g.drop_duplicates(["match_id","set_number"]).shape[0]),
                matches=int(g["match_id"].nunique()),points=s["points"],
                raw=dict(assists=s["assists"],block_touches=s["block_touches"],
                    reception_errors=s["reception_errors"],serves=s["serves"],
                    earned_points=s["earned_points"],net_points=s["net_points"],
                    is_foreign=b.get("is_foreign"),is_libero=b.get("is_libero"),
                    native_player_id=pid,source="rvolleydata/volleydata")))
    return rows

def rest(method, path, params=None, body=None, prefer=None):
    import requests
    URL=os.environ["SUPABASE_URL"].rstrip("/"); KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    h={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json"}
    if prefer: h["Prefer"]=prefer
    r=requests.request(method,f"{URL}/rest/v1/{path}",headers=h,params=params,
                       data=json.dumps(body) if body is not None else None,timeout=180)
    if r.status_code>=300: raise SystemExit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
    return r

def load(rows):
    for lslug,lname in {(r["lslug"],r["lname"]) for r in rows}:
        rest("POST","leagues",params={"on_conflict":"slug"},
             body=[dict(slug=lslug,name=lname,country="US",gender="women",tier=None)],
             prefer="resolution=merge-duplicates,return=minimal")
    lid={l["slug"]:l["id"] for l in rest("GET","leagues",params={"select":"id,slug","slug":"like.us-*-women"}).json()}
    cl=list({(r["tslug"],r["team"],r["lslug"]) for r in rows})
    for i in range(0,len(cl),200):
        rest("POST","clubs",params={"on_conflict":"slug"},
             body=[dict(slug=ts,name=nm,country="US",league_id=lid[ls]) for ts,nm,ls in cl[i:i+200]],
             prefer="resolution=merge-duplicates,return=minimal")
    cid={c["slug"]:c["id"] for c in rest("GET","clubs",params={"select":"id,slug","league_id":f"in.({','.join(str(v) for v in lid.values())})"}).json()}
    players={(r["pslug"],r["full_name"],r["position"]) for r in rows}
    pl=list(players)
    for i in range(0,len(pl),300):
        rest("POST","players",params={"on_conflict":"slug"},
             body=[dict(full_name=nm,slug=ps,position=pos,height_cm=None) for ps,nm,pos in pl[i:i+300]],
             prefer="resolution=merge-duplicates,return=minimal")
    pid={}
    allslugs=sorted({r["pslug"] for r in rows})
    for i in range(0,len(allslugs),150):
        for p in rest("GET","players",params={"select":"id,slug","slug":f"in.({','.join(allslugs[i:i+150])})"}).json():
            pid[p["slug"]]=p["id"]
    body=[dict(player_id=pid[r["pslug"]],league_id=lid[r["lslug"]],club_id=cid.get(r["tslug"]),
               season=r["season"],kills=r["kills"],attack_errors=r["attack_errors"],attempts=r["attempts"],
               hit_pct=r["hit_pct"],aces=r["aces"],serve_errors=r["serve_errors"],digs=r["digs"],
               receptions=r["receptions"],reception_pos=r["reception_pos"],blocks=r["blocks"],
               sets_played=r["sets_played"],matches=r["matches"],points=r["points"],raw=r["raw"]) for r in rows]
    for i in range(0,len(body),500):
        rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},
             body=body[i:i+500],prefer="resolution=merge-duplicates,return=minimal")
    print(f"LOADED {len(lid)} leagues, {len(cid)} clubs, {len(pl)} players, {len(body)} player-seasons")

rows = build()
agg=defaultdict(lambda: defaultdict(int))
for r in rows: agg[r["lslug"]][r["season"]]+=1
print(f"player-season rows: {len(rows)}")
for lg,ss in sorted(agg.items()):
    pl=len({r['pslug'] for r in rows if r['lslug']==lg}); tm=len({r['tslug'] for r in rows if r['lslug']==lg})
    print(f"  {lg}: {sum(ss.values())} rows, {pl} players, {tm} teams, seasons={dict(sorted(ss.items()))}")
if MODE=="load": load(rows)
else: print("DRY RUN — nothing written.")
