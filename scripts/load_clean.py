"""Clean loader: official .xls stats (downloaded) + team mapping
   (men from the file's Team column; women from the archived match CSV, by most-common team name).
   Wipes prior Greek data so this is the single clean source."""
import os, io, re, json, statistics, unicodedata, requests, pandas as pd
from collections import defaultdict, Counter

URL = os.environ["SUPABASE_URL"].rstrip("/"); KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
def rest(method, path, params=None, body=None, prefer=None):
    h = dict(H); h.update({"Prefer": prefer} if prefer else {})
    r = requests.request(method, f"{URL}/rest/v1/{path}", headers=h, params=params,
                         data=json.dumps(body) if body is not None else None, timeout=90)
    if r.status_code >= 300: raise SystemExit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
    return r

CANON = ["surname","name","team","matches","sets","points","bp","wp",
 "s_err","s_ex","s_half","s_neg","s_pos","s_ace",
 "r_err","r_ex","r_half","r_neg","r_pos","r_perf","r_pos_pct","r_exc_pct",
 "a_err","a_ex","a_blocked","a_neg","a_pos","a_kill","a_exc_pct",
 "b_err","b_ex","b_half","b_neg","b_pos","b_point"]
NUM = [c for c in CANON if c not in ("surname","name","team","r_pos_pct","r_exc_pct","a_exc_pct")]
CC = {"greece": "gr", "italy": "it", "france": "fr", "poland": "pl", "turkey": "tr",
      "serbia": "rs", "bulgaria": "bg", "spain": "es", "czechia": "cz", "croatia": "hr",
      "portugal": "pt", "finland": "fi", "hungary": "hu", "slovakia": "sk", "romania": "ro",
      "sweden": "se", "switzerland": "ch", "brazil": "br", "norway": "no", "latvia": "lv",
      "lithuania": "lt", "iceland": "is", "israel": "il", "bosnia": "ba", "ukraine": "ua",
      "germany": "de", "belgium": "be", "slovenia": "si", "estonia": "ee", "argentina": "ar"}
MIN_ATT = 25
# Canonical club identity: strip punctuation, generic org abbreviations, sponsors and years,
# so "G.S. PANIONIOS", "PANIONIOS BETSSON" and "Panionios" all map to one club.
CLUB_STOP = {"GS","GSS","AO","AON","AS","ASP","AC","PAE","APS","GAS","OAA","OFA","OF","SFP",
    "NO","VC","BC","SC","PVC","VBC","VK","OK","ZOK","OKS","GKS","KS","MKS","UKS","TS","CV","CF","CD",
    "CLUB","VOLLEY","VOLLEYBALL","VOLEY","VOLEI","PALLAVOLO","ODBOJKA","ODBOJKASKI","KLUB","TSV","SV","VFB"}
SPONSORS = {"BETSSON","REVOIL"}  # extend as sponsor names surface
def club_key(name):
    m = re.match(r"^\s*team\s+(\d+)\s*$", str(name), re.I)   # unnamed-team fallback: keep its id distinct
    if m: return f"team-{m.group(1)}"
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().upper()
    s = s.replace(".", "").replace("'", "")        # A.E.K. -> AEK (keep acronyms whole)
    toks = re.findall(r"[A-Z0-9]+", s)
    core = [t for t in toks if t not in CLUB_STOP and t not in SPONSORS and not t.isdigit()]
    if not core: core = toks
    return "-".join(sorted(set(core))).lower() or "club"

def load_overrides():
    """Manual club de-dup map from club_overrides.csv (human-reviewed). Columns:
    country, gender, club (raw name), MERGE_INTO (canonical name). Rows with MERGE_INTO set
    force that raw name to the canonical club, catching variants the auto-clustering misses."""
    p = "club_overrides.csv"
    if not os.path.exists(p): return {}
    out = {}
    for _, r in pd.read_csv(p, dtype=str, keep_default_na=False).iterrows():
        raw = (r.get("club") or r.get("raw_name") or "").strip()
        canon = (r.get("MERGE_INTO") or r.get("merge_into") or r.get("canonical_name") or "").strip()
        if raw and canon:
            out[((r.get("country") or "").strip().lower(), (r.get("gender") or "").strip().lower(), raw.lower())] = canon
    return out
ALIAS = load_overrides()
def canon_name(country, gender, t):
    return ALIAS.get((country.lower(), gender.lower(), str(t).lower()), t) if t else t

def all_rows(path, params):  # paginate past PostgREST's 1000-row cap
    out, off = [], 0
    while True:
        r = rest("GET", path, params={**params, "offset": str(off), "limit": "1000"}).json()
        out += r
        if len(r) < 1000: break
        off += 1000
    return out
def slug(s): return (re.sub(r"[^a-z0-9]+", "-", str(s).lower().strip()).strip("-")) or "x"
def norm(s): return re.sub(r"\s+", " ", str(s).strip().lower())
def num(v): return 0 if pd.isna(v) else float(v)
def pct(v):
    try: return round(float(str(v).replace("%", "").strip())/100, 3)
    except: return None
def inlist(vs): return "(" + ",".join('"'+str(v).replace('"', "")+'"' for v in vs) + ")"
def fullname(r): return f"{str(r['surname']).strip().title()} {str(r['name']).strip()}".strip()

def load_xls(path):
    df = pd.read_excel(path, engine="xlrd", header=None).iloc[1:].copy()
    df.columns = CANON[:df.shape[1]]
    for c in NUM: df[c] = pd.to_numeric(df[c], errors="coerce")
    df["surname"] = df["surname"].astype(str).str.strip()
    # drop the sort-header row that xls export leaks ("SurnameSorted asc...", team "TeamSorted asc...")
    return df[df["surname"].ne("") & df["surname"].str.lower().ne("nan") & ~df["surname"].str.contains("Sorted", na=False)]

def women_teammap(fed, cid, season):
    p = f"data/matches/{fed}_{cid}_{season}.csv"
    if not os.path.exists(p): return {}
    m = pd.read_csv(p); bn = defaultdict(Counter)
    for _, r in m.iterrows():
        if pd.notna(r.get("tname")): bn[norm(r["name"])][str(r["tname"]).strip()] += 1
    return {k: v.most_common(1)[0][0] for k, v in bn.items() if v}

def nkey(s):  # accent/order/case-insensitive name key — matches scrape_rosters.py
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return " ".join(sorted(re.findall(r"[a-z]+", s.lower())))

def load_roster(fed, cid, season):
    """Official squad from DataProject team pages: {nkey: (team_name, position_or_None)}."""
    p = f"data/rosters/{fed}__{cid}__{season}.csv"
    if not os.path.exists(p): return {}
    out = {}
    df = pd.read_csv(p, dtype=str, keep_default_na=False)  # keep blanks as "", never NaN/"nan"
    for _, r in df.iterrows():
        k = str(r.get("nkey") or "").strip()
        if not k: continue
        team = str(r.get("team") or "").strip()
        pos = str(r.get("pos") or "").strip()
        pos = pos if pos in ("L", "OH", "MB", "OPP", "S") else None  # only valid codes
        if team: out[k] = (team, pos)
    return out

def infer_pos(att, blocks, rec, sets):
    s = sets or 1
    a, b, rc = att / s, blocks / s, rec / s
    if a < 1.0 and rc > 2.0: return "L"      # libero
    if a < 2.0 and b < 0.4 and rc < 2.0: return "S"   # setter (low attack/block/reception)
    if b >= 0.7 and a < 4.5: return "MB"     # middle blocker
    return "OH"                              # outside / opposite hitter

# Every facet is computed for EVERY player (full stats kept); the SCORE blends them with
# position weights so relevant facets dominate and off-position ones still count a little.
# Facets: atk=kills/set, eff=hit%, blk=blocks/set, srv=aces/set, rcv=reception positivity, rvol=rec/set
POS_W = {   #        atk   eff   blk   srv   rcv   rvol
    "OH":  dict(atk=.32, eff=.18, blk=.12, srv=.10, rcv=.18, rvol=.10),
    "OPP": dict(atk=.42, eff=.20, blk=.18, srv=.15, rcv=.03, rvol=.02),
    "MB":  dict(atk=.20, eff=.18, blk=.42, srv=.10, rcv=.06, rvol=.04),
    "S":   dict(atk=.14, eff=.10, blk=.26, srv=.26, rcv=.12, rvol=.12),
    "L":   dict(atk=.00, eff=.00, blk=.00, srv=.05, rcv=.45, rvol=.50),
}
FACETS = ["atk", "eff", "blk", "srv", "rcv", "rvol"]
def ratings_for(rin):
    pool = [x for x in rin if (x["sets"] or 0) >= 4]  # need minimal court time
    if len(pool) < 6: return {x["pid"]: 60 for x in pool}
    # league-wide mean/std per facet (missing facet -> neutral, contributes 0)
    stats = {}
    for fct in FACETS:
        vals = [x[fct] for x in pool if x[fct] is not None]
        if vals:
            m = statistics.mean(vals); sd = statistics.pstdev(vals) or 1.0
        else:
            m, sd = 0.0, 1.0
        stats[fct] = (m, sd)
    out = {}
    for x in pool:
        w = POS_W.get(x["pos"], POS_W["OH"])
        z = 0.0
        for fct in FACETS:
            if x[fct] is None: continue
            m, sd = stats[fct]
            z += w[fct] * ((x[fct] - m) / sd)
        out[x["pid"]] = max(1, min(99, round(58 + 16 * z)))  # 58 baseline so mid players sit ~50-65
    return out
    return out

import argparse
_ap = argparse.ArgumentParser(); _ap.add_argument("--only", nargs="*"); _args = _ap.parse_args()
cfg = {k: v for k, v in json.load(open("config.json")).items() if not k.startswith("_")}
if _args.only: cfg = {k: v for k, v in cfg.items() if k in _args.only}

# build job list
jobs = []
for key, entry in cfg.items():
    country, gender = key.rsplit("-", 1)
    lslug = f"{CC.get(country, country[:2])}-a1-{gender}"
    lname = f"{country.title()} — {'Women' if gender == 'women' else 'Men'}"
    for comp, seasons in entry["competitions"].items():
        if comp != "league": continue  # load league into the app; cups archived only for now
        for season, cid in sorted(seasons.items()):  # oldest first so newest season sets current_club_id last
            jobs.append(dict(country=country, gender=gender, fed=entry["fed"], comp=comp, season=season, cid=cid, lslug=lslug, lname=lname))

# wipe existing data for the leagues we're about to load
lslugs = list({j["lslug"] for j in jobs})
for j in jobs[:]:
    rest("POST", "leagues", params={"on_conflict": "slug"},
         body=[dict(slug=j["lslug"], name=j["lname"], country=CC.get(j["country"], j["country"][:2]).upper(), gender=j["gender"], tier=1, strength_coefficient=1.0)],
         prefer="resolution=merge-duplicates,return=minimal")
lids = list({rest("GET", "leagues", params={"select": "id", "slug": f"eq.{s}"}).json()[0]["id"] for s in lslugs})
# Purge stale leagues from past experiments/old slug schemes (not in current config), keep NCAA.
KEEP = set(lslugs) | {"ncaa-d1-women", "us-lovb-women", "us-mlv-women", "jp-sv-women", "jp-sv-men", "tr-sultanlar-women", "tr-efeler-men"}
stale_purged = 0
for L in rest("GET", "leagues", params={"select": "id,slug"}).json():
    if L["slug"] in KEEP: continue
    rest("DELETE", "player_seasons", params={"league_id": f"eq.{L['id']}"}, prefer="return=minimal")
    rest("DELETE", "clubs", params={"league_id": f"eq.{L['id']}"}, prefer="return=minimal")
    rest("DELETE", "leagues", params={"id": f"eq.{L['id']}"}, prefer="return=minimal")
    stale_purged += 1
print(f"stale leagues purged: {stale_purged}")
old = list({x["player_id"] for x in rest("GET", "player_seasons", params={"select": "player_id", "league_id": f"in.({','.join(lids)})"}).json()})
for i in range(0, len(old), 100): rest("DELETE", "ratings", params={"player_id": f"in.({','.join(old[i:i+100])})"}, prefer="return=minimal")
rest("DELETE", "player_seasons", params={"league_id": f"in.({','.join(lids)})"}, prefer="return=minimal")
for i in range(0, len(old), 100): rest("DELETE", "players", params={"id": f"in.({','.join(old[i:i+100])})"}, prefer="return=minimal")
print("wiped players:", len(old))

for j in jobs:
    g, season, lslug = j["gender"], j["season"], j["lslug"]
    path = f"raw/{j['country']}/{j['country']}__{g}__{j['comp']}__{season}.xls"
    if not os.path.exists(path):
        print("MISSING", path); continue
    df = load_xls(path)
    wmap = women_teammap(j["fed"], j["cid"], season) if g == "women" else {}
    rmap = load_roster(j["fed"], j["cid"], season)  # official squad: {nkey: (team, pos)}
    lg = rest("GET", "leagues", params={"select": "id", "slug": f"eq.{lslug}"}).json()[0]["id"]
    print(f"  {lslug} {season}: roster players={len(rmap)}")

    def team_of(r):
        ro = rmap.get(nkey(fullname(r)))          # official roster is source of truth
        if ro: return ro[0]
        if g == "men": return None if pd.isna(r["team"]) else str(r["team"]).strip()
        return wmap.get(norm(fullname(r)))        # women fallback: match-archive guess
    teams = sorted({team_of(r) for _, r in df.iterrows() if team_of(r)})
    club_id = {}
    if teams:
        cb = {}
        for t in teams:                               # apply manual override, then canonical key
            cn = canon_name(j["country"], g, t)
            cs = f"{lslug}-{club_key(cn)}"
            cb[cs] = dict(slug=cs, name=cn, country=CC.get(j["country"], j["country"][:2]).upper(), league_id=lg)
        rest("POST", "clubs", params={"on_conflict": "slug"}, body=list(cb.values()), prefer="resolution=merge-duplicates,return=minimal")
        for c in rest("GET", "clubs", params={"select": "id,slug", "slug": f"in.{inlist(cb.keys())}"}).json():
            club_id[c["slug"]] = c["id"]
    def cid_of(t): return club_id.get(f"{lslug}-{club_key(canon_name(j['country'], g, t))}") if t else None
    def pos_of(r, att_, rec_):
        ro = rmap.get(nkey(fullname(r)))
        if ro and ro[1]: return ro[1]             # official position from the squad page
        return infer_pos(att_, num(r["b_point"]), rec_, num(r["sets"]))  # else infer from stats

    players = {}
    for _, r in df.iterrows():
        k = slug(fullname(r)) + "-" + g
        att_ = sum(num(r[c]) for c in ["a_err","a_ex","a_blocked","a_neg","a_pos","a_kill"])
        rec_ = sum(num(r[c]) for c in ["r_err","r_ex","r_half","r_neg","r_pos","r_perf"])
        players[k] = dict(slug=k, full_name=fullname(r), current_club_id=cid_of(team_of(r)), position=pos_of(r, att_, rec_))
    rest("POST", "players", params={"on_conflict": "slug"}, body=list(players.values()), prefer="resolution=merge-duplicates,return=minimal")
    pid = {p["slug"]: p["id"] for p in rest("GET", "players", params={"select": "id,slug", "slug": f"in.{inlist(players.keys())}"}).json()}

    ps, rin = {}, {}
    for _, r in df.iterrows():
        p = pid[slug(fullname(r)) + "-" + g]; t = team_of(r); cid = cid_of(t)
        att = sum(num(r[c]) for c in ["a_err","a_ex","a_blocked","a_neg","a_pos","a_kill"]); sets = num(r["sets"])
        kills = int(num(r["a_kill"])); blocks = int(num(r["b_point"])); aces = int(num(r["s_ace"]))
        rec = sum(num(r[c]) for c in ["r_err","r_ex","r_half","r_neg","r_pos","r_perf"])
        hit = round((kills - num(r["a_err"]) - num(r["a_blocked"]))/att, 3) if att else None
        ps[p] = dict(player_id=p, league_id=lg, club_id=cid, season=season, competition="league",
            matches=int(num(r["matches"])), sets_played=int(sets), attempts=int(att), kills=kills,
            attack_errors=int(num(r["a_err"])), blocks=blocks, digs=None, aces=aces, serve_errors=int(num(r["s_err"])),
            receptions=int(rec), reception_pos=(round((num(r["r_pos"])+num(r["r_perf"]))/rec,4) if rec>0 else None), reception_exc=pct(r["r_exc_pct"]),
            hit_pct=hit, points=num(r["points"]), raw=dict(atk_blocked=int(num(r["a_blocked"])), serve_total=int(sum(num(r[c]) for c in ["s_err","s_ex","s_half","s_neg","s_pos","s_ace"]))))
        s1 = sets or 1
        recq = (num(r["r_pos"]) + num(r["r_perf"])) / rec if rec > 0 else None  # reception positivity
        rin[p] = dict(pid=p, pos=pos_of(r, att, rec), sets=sets,
            atk=kills/s1, eff=hit, blk=blocks/s1, srv=aces/s1, rcv=recq, rvol=rec/s1)
    rest("DELETE", "player_seasons", params={"league_id": f"eq.{lg}", "season": f"eq.{season}", "competition": "eq.league"}, prefer="return=minimal")
    psl = list(ps.values())
    for i in range(0, len(psl), 500): rest("POST", "player_seasons", body=psl[i:i+500], prefer="return=minimal")
    pids = list(rin.keys())
    for i in range(0, len(pids), 100): rest("DELETE", "ratings", params={"season": f"eq.{season}", "player_id": f"in.({','.join(pids[i:i+100])})"}, prefer="return=minimal")
    rt = ratings_for(list(rin.values()))
    rr = [dict(player_id=p, season=season, rating=v, rating_low=max(1, v-5), rating_high=min(99, v+5), method_version="pos-v1") for p, v in rt.items()]
    for i in range(0, len(rr), 500):
        if rr[i:i+500]: rest("POST", "ratings", body=rr[i:i+500], prefer="return=minimal")
    print(f"{lslug} {season}: players={len(psl)} rated={len(rr)} clubs={len(teams)}")

# Remove orphan clubs (no player_seasons) across loaded leagues — clears old-scheme leftovers
# and any club that no longer fields players after canonicalisation.
# Reconcile clubs: name variants (sponsor/spelling/declension changes across seasons) stay
# separate under canonical naming. Merge clubs in the same league that share many players across
# seasons — the squad carries over, so overlap is a sponsor/spelling-independent identity signal.
SHARE_MIN = 5          # shared players to call two club-rows the same club
merged_total = 0
for lid in lids:
    rows = all_rows("player_seasons", {"select": "club_id,player_id,season", "league_id": f"eq.{lid}"})
    cp, cseason = defaultdict(set), defaultdict(str)
    for r in rows:
        if r["club_id"]:
            cp[r["club_id"]].add(r["player_id"])
            if r["season"] > cseason[r["club_id"]]: cseason[r["club_id"]] = r["season"]
    clubs = list(cp)
    parent = {c: c for c in clubs}
    def find(x):
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for i in range(len(clubs)):
        for jx in range(i + 1, len(clubs)):
            a, b = clubs[i], clubs[jx]
            if len(cp[a] & cp[b]) >= SHARE_MIN:
                parent[find(a)] = find(b)
    groups = defaultdict(list)
    for c in clubs: groups[find(c)].append(c)
    for members in groups.values():
        if len(members) < 2: continue
        canon = max(members, key=lambda c: (cseason[c], len(cp[c])))  # newest season, then biggest
        for o in (m for m in members if m != canon):
            rest("PATCH", "player_seasons", params={"club_id": f"eq.{o}"}, body={"club_id": canon}, prefer="return=minimal")
            rest("PATCH", "players", params={"current_club_id": f"eq.{o}"}, body={"current_club_id": canon}, prefer="return=minimal")
            merged_total += 1
print(f"club rows merged by shared squad: {merged_total}")

removed = 0
for lid in lids:
    allc = [c["id"] for c in all_rows("clubs", {"select": "id", "league_id": f"eq.{lid}"})]
    used = {x["club_id"] for x in all_rows("player_seasons", {"select": "club_id", "league_id": f"eq.{lid}"}) if x["club_id"]}
    orph = [i for i in allc if i not in used]
    for i in range(0, len(orph), 100):
        b = orph[i:i+100]
        rest("PATCH", "players", params={"current_club_id": f"in.({','.join(b)})"}, body={"current_club_id": None}, prefer="return=minimal")
        rest("DELETE", "clubs", params={"id": f"in.({','.join(b)})"}, prefer="return=minimal")
    removed += len(orph)
print(f"orphan clubs removed: {removed}")
print("DONE")
