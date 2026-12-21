"""Load the 4 NCAA datasets we DON'T yet have, each into its own new league,
leaving the existing D1-Women league (and its ncaa_prospect links) untouched.

Datasets (from the MIT-licensed ncaavolleyballr Git-LFS CSVs, 2020-2025):
  wvb div2  -> USA — NCAA Division II (Women)
  wvb div3  -> USA — NCAA Division III (Women)
  mvb div1  -> USA — NCAA Men (National Collegiate: NCAA combines D1+D2 men)
  mvb div3  -> USA — NCAA Division III (Men)

NOTE men's volleyball has no separate D2 (NCAA merges D1+D2 into "National Collegiate").
Player slugs are prefixed with the league slug so a same-name player in two
leagues stays two records (no cross-league ID collision, no touch to D1-Women).

MODE=dry  : download + parse + print summary, NO DB writes.
MODE=load : create each league, load clubs/players/player_seasons via Supabase REST.
Reuses the exact schema mapping + per-(player,season) aggregation from load_ncaa.py.
"""
import os, re, csv, io, json, unicodedata, urllib.request
from collections import Counter

BASE = "https://media.githubusercontent.com/media/JeffreyRStevens/ncaavolleyballr/main/data-csv/{sport}_playerseason_div{div}_{y}.csv"
YEARS = range(2020, 2026)
MODE = os.environ.get("MODE", "dry")

# (sport, div, league slug, league name, gender, tier)
SOURCES = [
    ("wvb", "2", "ncaa-d2-women", "USA — NCAA Division II (Women)",            "women", 2),
    ("wvb", "3", "ncaa-d3-women", "USA — NCAA Division III (Women)",           "women", 3),
    ("mvb", "1", "ncaa-nc-men",   "USA — NCAA Men (National Collegiate)",       "men",   1),
    ("mvb", "3", "ncaa-d3-men",   "USA — NCAA Division III (Men)",             "men",   3),
]

def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()
def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", norm(s)).strip("-")
def num(v):
    if v is None: return None
    v = str(v).strip()
    if v in ("", "NA", "N/A", "-", "nan"): return None
    try: return float(v)
    except ValueError: return None
def inti(v):
    f = num(v); return int(round(f)) if f is not None else None
def height_cm(v):
    m = re.match(r"^(\d)-(\d{1,2})$", str(v or "").strip())
    return round((int(m.group(1)) * 12 + int(m.group(2))) * 2.54) if m else None
POSMAP = {"OH":"OH","MB":"MB","MH":"MB","S":"S","L":"L","L/DS":"L","DS":"L","RS":"OPP","OPP":"OPP"}
def mappos(p): return POSMAP.get(str(p or "").strip().upper())

def fetch(sport, div, y):
    url = BASE.format(sport=sport, div=div, y=y)
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            return r.read().decode("utf-8", "replace") if r.status == 200 else None
    except Exception as e:
        print(f"    {sport} d{div} {y}: fetch failed {e}"); return None

def parse(sport, div, lslug):
    players, pos_votes, rows, teams = {}, {}, [], set()
    for y in YEARS:
        txt = fetch(sport, div, y)
        if not txt:
            print(f"    {y}: MISSING"); continue
        for r in csv.DictReader(io.StringIO(txt)):
            name = (r.get("Player") or "").strip()
            if not name: continue
            pkey = norm(name)
            home = (r.get("Hometown") or "").strip()
            team = (r.get("Team") or "").strip(); teams.add(team)
            pos = mappos(r.get("Pos"))
            if pos: pos_votes.setdefault(pkey, {})[pos] = pos_votes.get(pkey, {}).get(pos, 0) + 1
            if pkey not in players:
                players[pkey] = dict(full_name=name, slug=f"{lslug}-{slug(name)}",
                                     height_cm=height_cm(r.get("Ht")), home=home)
            elif players[pkey]["height_cm"] is None:
                players[pkey]["height_cm"] = height_cm(r.get("Ht"))
            bs, ba = num(r.get("Block Solos")) or 0, num(r.get("Block Assists")) or 0
            ret, rerr = num(r.get("RetAtt")), num(r.get("RErr"))
            recpos = (ret - rerr) if (ret is not None and rerr is not None) else None
            rows.append(dict(pkey=pkey, season=str(y), team=team,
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
    for pkey, p in players.items():
        v = pos_votes.get(pkey); p["position"] = max(v, key=v.get) if v else None
    # aggregate to one row per (player, season) — sum transfer stints, recompute hit%
    SUMF = ["attempts","kills","attack_errors","aces","serve_errors","digs",
            "receptions","reception_pos","blocks","sets_played","matches","points"]
    agg = {}
    for r in rows:
        k = (r["pkey"], r["season"]); a = agg.get(k)
        if a is None:
            a = {kk: (r[kk] if kk != "raw" else dict(r["raw"])) for kk in r}
            a["_top"] = r["sets_played"] or 0; agg[k] = a; continue
        for f in SUMF:
            if r[f] is not None: a[f] = (a[f] or 0) + r[f]
        if r["raw"].get("assists") is not None:
            a["raw"]["assists"] = (a["raw"].get("assists") or 0) + r["raw"]["assists"]
        if (r["sets_played"] or 0) > a["_top"]:
            a["_top"] = r["sets_played"] or 0; a["team"] = r["team"]
            for mk in ("class_year","conference","hometown","high_school","number","pos_raw"):
                a["raw"][mk] = r["raw"][mk]
    for a in agg.values():
        a["hit_pct"] = round((a["kills"] - a["attack_errors"]) / a["attempts"], 3) \
            if (a.get("attempts") and a.get("kills") is not None and a.get("attack_errors") is not None) else None
        a.pop("_top", None)
    return players, list(agg.values()), sorted(t for t in teams if t)

def rest(method, path, params=None, body=None, prefer=None):
    import requests
    URL = os.environ["SUPABASE_URL"].rstrip("/"); KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    h = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
    if prefer: h["Prefer"] = prefer
    r = requests.request(method, f"{URL}/rest/v1/{path}", headers=h, params=params,
                         data=json.dumps(body) if body is not None else None, timeout=180)
    if r.status_code >= 300: raise SystemExit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
    return r

def load(lslug, lname, gender, tier, players, rows, teams):
    rest("POST", "leagues", params={"on_conflict": "slug"},
         body=[dict(slug=lslug, name=lname, country="US", gender=gender, tier=tier)],
         prefer="resolution=merge-duplicates,return=minimal")
    lid = rest("GET", "leagues", params={"select": "id", "slug": f"eq.{lslug}"}).json()[0]["id"]
    # idempotent: wipe only THIS new league (safe — not D1-women)
    old = list({x["player_id"] for x in rest("GET","player_seasons",
               params={"select":"player_id","league_id":f"eq.{lid}"}).json()})
    for i in range(0, len(old), 100):
        rest("DELETE","ratings",params={"player_id":f"in.({','.join(old[i:i+100])})"},prefer="return=minimal")
    rest("DELETE","player_seasons",params={"league_id":f"eq.{lid}"},prefer="return=minimal")
    rest("DELETE","clubs",params={"league_id":f"eq.{lid}"},prefer="return=minimal")
    cslug = {t: f"{lslug}-{slug(t)}" for t in teams}
    for i in range(0, len(teams), 200):
        rest("POST","clubs",params={"on_conflict":"slug"},
             body=[dict(slug=cslug[t],name=t,country="US",league_id=lid) for t in teams[i:i+200]],
             prefer="resolution=merge-duplicates,return=minimal")
    cid = {c["slug"]: c["id"] for c in rest("GET","clubs",params={"select":"id,slug","league_id":f"eq.{lid}"}).json()}
    plist = list(players.values())
    for i in range(0, len(plist), 300):
        rest("POST","players",params={"on_conflict":"slug"},
             body=[dict(full_name=p["full_name"],slug=p["slug"],height_cm=p["height_cm"],position=p["position"]) for p in plist[i:i+300]],
             prefer="resolution=merge-duplicates,return=minimal")
    pid = {p["slug"]: p["id"] for p in rest("GET","players",params={"select":"id,slug","slug":f"in.({','.join(p['slug'] for p in plist)})"}).json()} \
          if len(plist) < 150 else {}
    if not pid:  # chunk the lookup for big leagues
        for i in range(0, len(plist), 150):
            chunk = plist[i:i+150]
            for p in rest("GET","players",params={"select":"id,slug","slug":f"in.({','.join(x['slug'] for x in chunk)})"}).json():
                pid[p["slug"]] = p["id"]
    body = []
    for r in rows:
        p = players[r["pkey"]]; player_id = pid.get(p["slug"])
        if not player_id: continue
        body.append(dict(player_id=player_id, league_id=lid,
            club_id=cid.get(cslug.get(r["team"])), season=r["season"],
            kills=r["kills"], attack_errors=r["attack_errors"], attempts=r["attempts"],
            hit_pct=r["hit_pct"], aces=r["aces"], serve_errors=r["serve_errors"],
            digs=r["digs"], receptions=r["receptions"], reception_pos=r["reception_pos"],
            blocks=r["blocks"], sets_played=r["sets_played"], matches=r["matches"],
            points=r["points"], raw=r["raw"]))
    for i in range(0, len(body), 500):
        rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},
             body=body[i:i+500], prefer="resolution=merge-duplicates,return=minimal")
    print(f"    LOADED {lname}: league {lid}, {len(cid)} clubs, {len(plist)} players, {len(body)} season-rows")

grand = 0
for sport, div, lslug, lname, gender, tier in SOURCES:
    print(f"\n=== {lname}  ({sport} div{div}) ===")
    players, rows, teams = parse(sport, div, lslug)
    print(f"  parsed: {len(rows)} season-rows, {len(players)} players, {len(teams)} teams")
    sc = Counter(r["season"] for r in rows)
    print("  per season:", dict(sorted(sc.items())))
    print("  w/ assists:", sum(1 for r in rows if r["raw"]["assists"]),
          " w/ height:", sum(1 for p in players.values() if p["height_cm"]),
          " w/ hometown:", sum(1 for r in rows if r["raw"]["hometown"]))
    grand += len(rows)
    if MODE == "dry":
        ex = rows[0] if rows else {}
        print("  sample:", {k: v for k, v in ex.items() if k != "raw"})
    else:
        load(lslug, lname, gender, tier, players, rows, teams)
print(f"\nTOTAL new NCAA season-rows across 4 datasets: {grand}")
if MODE == "dry":
    print("DRY RUN — nothing written to the DB.")
