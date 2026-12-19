import os, glob, re, json, statistics, requests, pandas as pd

URL = os.environ["SUPABASE_URL"].rstrip("/")
KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}

def rest(method, path, params=None, body=None, prefer=None):
    h = dict(H)
    if prefer: h["Prefer"] = prefer
    r = requests.request(method, f"{URL}/rest/v1/{path}", headers=h, params=params,
                         data=json.dumps(body) if body is not None else None, timeout=90)
    if r.status_code >= 300:
        raise SystemExit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
    return r

CANON = ["surname","name","team","matches","sets","points","bp","wp",
 "s_err","s_ex","s_half","s_neg","s_pos","s_ace",
 "r_err","r_ex","r_half","r_neg","r_pos","r_perf","r_pos_pct","r_exc_pct",
 "a_err","a_ex","a_blocked","a_neg","a_pos","a_kill","a_exc_pct",
 "b_err","b_ex","b_half","b_neg","b_pos","b_point"]
NUM = [c for c in CANON if c not in ("surname","name","team","r_pos_pct","r_exc_pct","a_exc_pct")]
MIN_ATT = 25

def slug(s): return (re.sub(r"[^a-z0-9]+","-", str(s).lower().strip()).strip("-")) or "x"
def norm(s): return re.sub(r"\s+"," ", str(s).strip().lower())
def pct(v):
    try: return round(float(str(v).replace("%","").strip())/100,3)
    except: return None
def num(v): return 0 if pd.isna(v) else float(v)

def load_file(p):
    parts = os.path.basename(p)[:-4].split("__")
    meta = dict(country=parts[0], gender=parts[1], comp=parts[2], season=parts[3],
                team_token=parts[4] if len(parts) > 4 else None)
    df = pd.read_excel(p, engine="xlrd", header=None).iloc[1:].copy()
    df.columns = CANON[:df.shape[1]]
    for c in NUM: df[c] = pd.to_numeric(df[c], errors="coerce")
    df["surname"] = df["surname"].astype(str).str.strip()
    df = df[df["surname"].ne("") & df["surname"].str.lower().ne("nan")]
    return meta, df

def fullname(r): return f"{str(r['surname']).strip().title()} {str(r['name']).strip()}".strip()
def rawdict(r): return {k:(None if pd.isna(r[k]) else (float(r[k]) if k in NUM else str(r[k]))) for k in CANON}
def inlist(vals): return "(" + ",".join('"'+str(v).replace('"','')+'"' for v in vals) + ")"

files = sorted(glob.glob("raw/**/*.xls", recursive=True))
parsed = [(*load_file(p), p) for p in files]
print("files:", len(files))

# 1) ARCHIVE every row of every file (full fidelity, nothing lost)
rest("DELETE", "stat_imports", params={"id":"not.is.null"}, prefer="return=minimal")
arch = []
for meta, df, _ in parsed:
    for _, r in df.iterrows():
        tt = meta["team_token"] or (None if pd.isna(r["team"]) else str(r["team"]).strip())
        arch.append(dict(country=meta["country"], gender=meta["gender"], competition=meta["comp"],
            season=meta["season"], team=tt, player_name=fullname(r), stats=rawdict(r)))
for i in range(0, len(arch), 500):
    rest("POST", "stat_imports", body=arch[i:i+500], prefer="return=minimal")
print("archived:", len(arch))

# 2) Build app tables from LEAGUE files only
def ratings_for(rows):
    elig = [x for x in rows if x["att"] >= MIN_ATT]
    if len(elig) < 5: return {x["pid"]: 65 for x in elig}
    def ms(vals):
        m = statistics.mean(vals); sd = statistics.pstdev(vals) or 1.0; return m, sd
    mh = ms([x["hit"] or 0 for x in elig]); mp = ms([x["pset"] for x in elig])
    mb = ms([x["bset"] for x in elig]); ma = ms([x["aset"] for x in elig])
    out = {}
    for x in elig:
        s = (0.45*(((x["hit"] or 0)-mh[0])/mh[1]) + 0.35*((x["pset"]-mp[0])/mp[1])
             + 0.12*((x["bset"]-mb[0])/mb[1]) + 0.08*((x["aset"]-ma[0])/ma[1]))
        out[x["pid"]] = max(1, min(99, round(50 + 15*s)))
    return out

for meta, df, _ in [x for x in parsed if x[0]["comp"] == "league"]:
    g, season = meta["gender"], meta["season"]
    lslug = f"gr-a1-{g}"; lname = "Volley League " + ("Women" if g == "women" else "Men")
    rest("POST", "leagues", params={"on_conflict":"slug"},
         body=[dict(slug=lslug, name=lname, country="GR", gender=g, tier=1, strength_coefficient=1.0)],
         prefer="resolution=merge-duplicates,return=minimal")
    lg = rest("GET", "leagues", params={"select":"id","slug":f"eq.{lslug}"}).json()[0]["id"]

    rows = list(df.iterrows())
    names = [fullname(r) for _, r in rows]
    # existing players by name (so we reuse club + id; matches our earlier Greek load)
    ex = rest("GET", "players", params={"select":"id,slug,full_name,current_club_id",
              "full_name": f"in.{inlist(set(names))}"}).json() if names else []
    byname = {norm(x["full_name"]): x for x in ex}

    # clubs (men files carry team; women don't)
    teams = sorted({str(r["team"]).strip() for _, r in rows if not pd.isna(r["team"])} |
                   ({meta["team_token"]} if meta["team_token"] else set()))
    club_id = {}
    if teams:
        cbody = {slug(t): dict(slug=slug(t), name=t, country="GR", league_id=lg) for t in teams}
        rest("POST", "clubs", params={"on_conflict":"slug"}, body=list(cbody.values()),
             prefer="resolution=merge-duplicates,return=minimal")
        for c in rest("GET","clubs",params={"select":"id,slug","slug":f"in.{inlist(cbody.keys())}"}).json():
            club_id[c["slug"]] = c["id"]

    # new players -> upsert (deduped by slug), then fetch ids by slug
    npd = {}
    for _, r in rows:
        if norm(fullname(r)) in byname: continue
        t = meta["team_token"] or (None if pd.isna(r["team"]) else str(r["team"]).strip())
        cid = club_id.get(slug(t)) if t else None
        psl = slug(fullname(r)) + "-" + (slug(t) if t else g)
        npd.setdefault(psl, dict(slug=psl, full_name=fullname(r), current_club_id=cid))
    new_players = list(npd.values())
    if new_players:
        rest("POST", "players", params={"on_conflict":"slug"}, body=new_players,
             prefer="resolution=merge-duplicates,return=minimal")
        got = rest("GET","players",params={"select":"id,slug,full_name,current_club_id",
                   "slug":f"in.{inlist(x['slug'] for x in new_players)}"}).json()
        for p in got: byname[norm(p["full_name"])] = p

    ps_rows, rin = [], []
    for _, r in rows:
        p = byname[norm(fullname(r))]; pid = p["id"]
        t = meta["team_token"] or (None if pd.isna(r["team"]) else str(r["team"]).strip())
        cid = club_id.get(slug(t)) if t else p.get("current_club_id")
        att = sum(num(r[c]) for c in ["a_err","a_ex","a_blocked","a_neg","a_pos","a_kill"])
        sets = num(r["sets"]); kills = int(num(r["a_kill"])); blocks = int(num(r["b_point"])); aces = int(num(r["s_ace"]))
        rec = sum(num(r[c]) for c in ["r_err","r_ex","r_half","r_neg","r_pos","r_perf"])
        hit = round((kills - num(r["a_err"]) - num(r["a_blocked"]))/att, 3) if att else None
        ps_rows.append(dict(player_id=pid, league_id=lg, club_id=cid, season=season, competition="league",
            matches=int(num(r["matches"])), sets_played=int(sets), attempts=int(att), kills=kills,
            attack_errors=int(num(r["a_err"])), blocks=blocks, digs=None, aces=aces,
            serve_errors=int(num(r["s_err"])), receptions=int(rec), reception_pos=(round((num(r["r_pos"])+num(r["r_perf"]))/rec,4) if rec>0 else None),
            reception_exc=pct(r["r_exc_pct"]), hit_pct=hit, points=num(r["points"]), raw=rawdict(r)))
        rin.append(dict(pid=pid, att=att, hit=hit, pset=(num(r["points"])/sets if sets else 0),
            bset=(blocks/sets if sets else 0), aset=(aces/sets if sets else 0)))

    ps_rows = list({x["player_id"]: x for x in ps_rows}.values())
    rin = list({x["pid"]: x for x in rin}.values())
    rest("DELETE","player_seasons",params={"league_id":f"eq.{lg}","season":f"eq.{season}","competition":"eq.league"},prefer="return=minimal")
    for i in range(0,len(ps_rows),500):
        rest("POST","player_seasons",body=ps_rows[i:i+500],prefer="return=minimal")
    rt = ratings_for(rin)
    rest("DELETE","ratings",params={"season":f"eq.{season}","player_id":f"in.({','.join(x['pid'] for x in rin)})"},prefer="return=minimal")
    rrows = [dict(player_id=pid,season=season,rating=v,rating_low=max(1,v-5),rating_high=min(99,v+5),method_version="dp-v2")
             for pid,v in rt.items()]
    for i in range(0,len(rrows),500):
        if rrows[i:i+500]: rest("POST","ratings",body=rrows[i:i+500],prefer="return=minimal")
    print(f"LEAGUE {g} {season}: players={len(ps_rows)} rated={len(rrows)} teams={len(club_id)}")

print("DONE")
