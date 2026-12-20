"""Load NCAA D1 Women player-season stats 2020-2025 from the MIT-licensed
ncaavolleyballr repo (Git-LFS CSVs via the media.githubusercontent endpoint).

Replaces the old single-season (2024) play-by-play NCAA rows, which lacked
attack errors and sets. This source has full box-score totals + class year,
position, height, conference, hometown and ASSISTS (setter stat).

MODE=dry  : download, parse, print summary, NO DB writes (local validation).
MODE=load : wipe ncaa-d1-women data then reload all seasons.

Schema mapping (CSV -> player_seasons):
  Total Attacks->attempts, Kills->kills, Errors->attack_errors, Hit Pct->hit_pct,
  Aces->aces, SErr->serve_errors, Digs->digs, RetAtt->receptions,
  RetAtt-RErr->reception_pos (good-pass proxy; no quality breakdown in source),
  Block Solos+Block Assists->blocks, S->sets_played, GP->matches, PTS->points.
  Assists/class year/conference/hometown/HS/GS/raw Pos -> player_seasons.raw (jsonb).
Players keyed by (normalised name | hometown) to dedupe across seasons; slug
prefixed 'ncaa-' so it never collides with pro-league player slugs.
Per-season rating left null (the player_ratings pipeline is computed separately).
"""
import os, re, csv, io, json, unicodedata
import urllib.request

LSLUG, LNAME = "ncaa-d1-women", "USA — NCAA Division I (Women)"
BASE = "https://media.githubusercontent.com/media/JeffreyRStevens/ncaavolleyballr/main/data-csv/wvb_playerseason_div1_{y}.csv"
YEARS = range(2020, 2026)
MODE = os.environ.get("MODE", "dry")

def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()
def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", norm(s)).strip("-")
def num(v):
    if v is None: return None
    v = str(v).strip()
    if v in ("", "NA", "N/A", "-", "nan"): return None
    try:
        f = float(v); return f
    except ValueError:
        return None
def inti(v):
    f = num(v); return int(round(f)) if f is not None else None
def height_cm(v):
    v = str(v or "").strip()
    m = re.match(r"^(\d)-(\d{1,2})$", v)
    if not m: return None
    return round((int(m.group(1)) * 12 + int(m.group(2))) * 2.54)
POSMAP = {"OH": "OH", "MB": "MB", "MH": "MB", "S": "S", "L": "L", "L/DS": "L",
          "DS": "L", "RS": "OPP", "OPP": "OPP"}
def mappos(p):
    p = str(p or "").strip().upper()
    return POSMAP.get(p)

def fetch(y):
    url = BASE.format(y=y)
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            if r.status != 200: return None
            return r.read().decode("utf-8", "replace")
    except Exception as e:
        print(f"  {y}: fetch failed {e}"); return None

# ---- parse all seasons ----
players = {}          # pkey -> dict
pos_votes = {}        # pkey -> {pos:count}
rows = []             # (pkey, season, mapped season row)
teams = set()
for y in YEARS:
    txt = fetch(y)
    if not txt:
        print(f"season {y}: MISSING"); continue
    rdr = list(csv.DictReader(io.StringIO(txt)))
    season = str(y)
    for r in rdr:
        name = (r.get("Player") or "").strip()
        if not name: continue
        home = (r.get("Hometown") or "").strip()
        pkey = norm(name)   # name-only: hometown is only ~17% filled, so keying on it splits one player across seasons
        team = (r.get("Team") or "").strip()
        teams.add(team)
        pos = mappos(r.get("Pos"))
        if pos:
            pos_votes.setdefault(pkey, {}).update()
            pos_votes.setdefault(pkey, {})[pos] = pos_votes.get(pkey, {}).get(pos, 0) + 1
        if pkey not in players:
            players[pkey] = dict(full_name=name, slug=f"ncaa-{slug(name)}",
                                 height_cm=height_cm(r.get("Ht")), home=home)
        else:
            if players[pkey]["height_cm"] is None:
                players[pkey]["height_cm"] = height_cm(r.get("Ht"))
        bs, ba = num(r.get("Block Solos")) or 0, num(r.get("Block Assists")) or 0
        ret, rerr = num(r.get("RetAtt")), num(r.get("RErr"))
        recpos = (ret - rerr) if (ret is not None and rerr is not None) else None
        rows.append(dict(pkey=pkey, season=season, team=team,
            attempts=inti(r.get("Total Attacks")), kills=inti(r.get("Kills")),
            attack_errors=inti(r.get("Errors")), hit_pct=num(r.get("Hit Pct")),
            aces=inti(r.get("Aces")), serve_errors=inti(r.get("SErr")),
            digs=inti(r.get("Digs")), receptions=inti(ret),
            reception_pos=inti(recpos) if recpos is not None else None,
            blocks=int(bs + ba), sets_played=inti(r.get("S")),
            matches=inti(r.get("GP")), points=inti(r.get("PTS")),
            raw=dict(assists=inti(r.get("Assists")), class_year=(r.get("Yr") or "").strip(),
                     conference=(r.get("Conference") or "").strip(), hometown=home,
                     high_school=(r.get("High School") or "").strip(),
                     games_started=inti(r.get("GS")), pos_raw=(r.get("Pos") or "").strip(),
                     number=(r.get("Number") or "").strip())))
# resolve modal position per player
for pkey, p in players.items():
    votes = pos_votes.get(pkey)
    p["position"] = max(votes, key=votes.get) if votes else None

# aggregate to ONE row per (player, season): mid-season transfers / rare same-name
# collisions produce >1 CSV row per player-season, which would violate the
# (player_id, league_id, season) unique key. Sum counting stats; recompute hit%.
SUMF = ["attempts", "kills", "attack_errors", "aces", "serve_errors", "digs",
        "receptions", "reception_pos", "blocks", "sets_played", "matches", "points"]
agg = {}
for r in rows:
    k = (r["pkey"], r["season"])
    a = agg.get(k)
    if a is None:
        a = {kk: (r[kk] if kk != "raw" else dict(r["raw"])) for kk in r}
        a["_topsets"] = r["sets_played"] or 0
        agg[k] = a; continue
    for f in SUMF:
        if r[f] is not None:
            a[f] = (a[f] or 0) + r[f]
    if (r["raw"].get("assists")) is not None:
        a["raw"]["assists"] = (a["raw"].get("assists") or 0) + r["raw"]["assists"]
    if (r["sets_played"] or 0) > a["_topsets"]:   # keep the bigger stint's team/meta
        a["_topsets"] = r["sets_played"] or 0
        a["team"] = r["team"]
        for mk in ("class_year", "conference", "hometown", "high_school", "number", "pos_raw"):
            a["raw"][mk] = r["raw"][mk]
for a in agg.values():
    a["hit_pct"] = round((a["kills"] - a["attack_errors"]) / a["attempts"], 3) \
        if (a.get("attempts") and a.get("kills") is not None and a.get("attack_errors") is not None) else None
    a.pop("_topsets", None)
rows = list(agg.values())

print(f"\nPARSED: {len(rows)} season-rows, {len(players)} unique players, {len(teams)} teams")
from collections import Counter
pc = Counter(p["position"] for p in players.values())
print("positions:", dict(pc))
sc = Counter(r["season"] for r in rows)
print("per-season rows:", dict(sorted(sc.items())))
nset = sum(1 for r in rows if r["raw"]["assists"])
print(f"rows with assists (setter stat): {nset}; players with height: {sum(1 for p in players.values() if p['height_cm'])}")

if MODE == "dry":
    print("\nDRY RUN — no DB writes. Sample players:")
    for pkey in list(players)[:3]:
        print(" ", players[pkey])
    for r in rows[:2]:
        print("  SEASON", {k: v for k, v in r.items() if k != "raw"}, "| raw:", r["raw"])
    raise SystemExit(0)

# ---- LOAD ----
import urllib.error
URL = os.environ["SUPABASE_URL"].rstrip("/"); KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
def rest(method, path, params=None, body=None, prefer=None):
    import requests
    h = dict(H);
    if prefer: h["Prefer"] = prefer
    r = requests.request(method, f"{URL}/rest/v1/{path}", headers=h, params=params,
                         data=json.dumps(body) if body is not None else None, timeout=180)
    if r.status_code >= 300: raise SystemExit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
    return r

rest("POST", "leagues", params={"on_conflict": "slug"},
     body=[dict(slug=LSLUG, name=LNAME, country="US", gender="women", tier=1)],
     prefer="resolution=merge-duplicates,return=minimal")
lid = rest("GET", "leagues", params={"select": "id", "slug": f"eq.{LSLUG}"}).json()[0]["id"]
print("league id", lid)

# wipe old league data (ratings -> player_seasons -> clubs)
old = list({x["player_id"] for x in rest("GET", "player_seasons",
           params={"select": "player_id", "league_id": f"eq.{lid}"}).json()})
for i in range(0, len(old), 100):
    rest("DELETE", "ratings", params={"player_id": f"in.({','.join(old[i:i+100])})"}, prefer="return=minimal")
rest("DELETE", "player_seasons", params={"league_id": f"eq.{lid}"}, prefer="return=minimal")
rest("DELETE", "clubs", params={"league_id": f"eq.{lid}"}, prefer="return=minimal")
print(f"wiped old NCAA data ({len(old)} player-links)")

# clubs
tlist = sorted(t for t in teams if t)
cslug = {t: f"{LSLUG}-{slug(t)}" for t in tlist}
for i in range(0, len(tlist), 200):
    rest("POST", "clubs", params={"on_conflict": "slug"},
         body=[dict(slug=cslug[t], name=t, country="US", league_id=lid) for t in tlist[i:i+200]],
         prefer="resolution=merge-duplicates,return=minimal")
cid = {c["slug"]: c["id"] for c in rest("GET", "clubs", params={"select": "id,slug", "league_id": f"eq.{lid}"}).json()}
print(f"clubs: {len(cid)}")

# players
plist = list(players.values())
for i in range(0, len(plist), 300):
    rest("POST", "players", params={"on_conflict": "slug"},
         body=[dict(slug=p["slug"], full_name=p["full_name"], position=p["position"],
                    height_cm=p["height_cm"], nationality=None) for p in plist[i:i+300]],
         prefer="resolution=merge-duplicates,return=minimal")
# fetch ids for our slugs
pid = {}
allslugs = [p["slug"] for p in plist]
for i in range(0, len(allslugs), 150):
    chunk = allslugs[i:i+150]
    got = rest("GET", "players", params={"select": "id,slug", "slug": f"in.({','.join(chunk)})"}).json()
    for g in got: pid[g["slug"]] = g["id"]
print(f"players upserted: {len(pid)}/{len(plist)}")

# player_seasons
pkey_slug = {k: v["slug"] for k, v in players.items()}
ins = []
for r in rows:
    ps = pid.get(pkey_slug[r["pkey"]])
    if not ps: continue
    ins.append(dict(player_id=ps, league_id=lid, club_id=cid.get(cslug.get(r["team"])),
        season=r["season"], attempts=r["attempts"], kills=r["kills"], attack_errors=r["attack_errors"],
        hit_pct=r["hit_pct"], aces=r["aces"], serve_errors=r["serve_errors"], digs=r["digs"],
        receptions=r["receptions"], reception_pos=r["reception_pos"], blocks=r["blocks"],
        sets_played=r["sets_played"], matches=r["matches"], points=r["points"], raw=r["raw"]))
for i in range(0, len(ins), 500):
    rest("POST", "player_seasons", body=ins[i:i+500], prefer="return=minimal")
print(f"player_seasons inserted: {len(ins)}")
print("DONE")
