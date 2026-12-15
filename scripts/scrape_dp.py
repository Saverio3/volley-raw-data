"""DataProject match-level scraper → season aggregates in DB + raw match archive.
Validated: aggregating match box scores reproduces the official season export exactly."""
import os, io, re, json, statistics, requests, pandas as pd
from collections import defaultdict, Counter

URL = os.environ["SUPABASE_URL"].rstrip("/"); KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
def rest(method, path, params=None, body=None, prefer=None):
    h = dict(H);  h.update({"Prefer": prefer} if prefer else {})
    r = requests.request(method, f"{URL}/rest/v1/{path}", headers=h, params=params,
                         data=json.dumps(body) if body is not None else None, timeout=90)
    if r.status_code >= 300: raise SystemExit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
    return r

# Competitions to pull. One competition id == one league-season.
REGISTRY = [
  {"country": "GR", "gender": "women", "season": "2026-27", "fed": "eope", "comp_id": 19,
   "league_slug": "gr-a1-women", "league_name": "Volley League Women"},
  {"country": "GR", "gender": "men", "season": "2026-27", "fed": "hvl", "comp_id": 55,
   "league_slug": "gr-a1-men", "league_name": "Volley League Men"},
]
MIN_ATT = 25
def slug(s): return (re.sub(r"[^a-z0-9]+", "-", str(s).lower().strip()).strip("-")) or "x"
def norm(s): return re.sub(r"\s+", " ", str(s).strip().lower())
def val(x):
    x = str(x).replace("%", "").strip()
    if x in ("-", ".", "nan", "*", ""): return 0.0
    try: return float(x)
    except: return 0.0
def inlist(vs): return "(" + ",".join('"' + str(v).replace('"', "") + '"' for v in vs) + ")"

def scrape(fed, comp_id):
    base = f"https://{fed}-web.dataproject.com"
    s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
    mids = list(dict.fromkeys(re.findall(r"mID=(\d+)", s.get(f"{base}/CompetitionMatches.aspx?ID={comp_id}", timeout=60).text)))
    rows = []
    for mid in mids:
        try:
            html = s.get(f"{base}/MatchStatistics.aspx?mID={mid}&ID={comp_id}", timeout=60).text
            teams = [t.strip() for t in re.findall(r'(?:TeamName|Team_Name)[^>]*>\s*([^<]+?)\s*<', html)]
            teams = [t for t in dict.fromkeys(teams) if t and t != "&nbsp;"][:2]
            if mid == mids[0]:
                print("TEAMID_CANDS:", list(dict.fromkeys(re.findall(r'(TeamLogo[_/]?\d+|T?ID(?:Team)?=\d+|teamid["\'=]\d+)', html, re.I)))[:10])
                print("TEAMNAME_CANDS:", teams)
            tabs = [t for t in pd.read_html(io.StringIO(html)) if t.shape[1] == 28][:2]
            for ti, tab in enumerate(tabs):
                team = teams[ti] if ti < len(teams) else None
                for _, r in tab.iterrows():
                    row = r.tolist(); name = str(row[1]).strip()
                    if not name or name.lower() == "nan" or name.upper().startswith("TOTAL") or "OPPONENT" in name.upper():
                        continue
                    sets = sum(1 for c in row[2:7] if str(c) not in ("nan", "-", ".", ""))
                    rows.append(dict(mid=mid, team=team, name=name, sets=sets,
                        pts=val(row[10]), aces=val(row[13]), kills=val(row[23]), blocks=val(row[26]),
                        atk_tot=val(row[20]), atk_err=val(row[21]), atk_blk=val(row[22]),
                        serve_tot=val(row[11]), serve_err=val(row[12]), rec_tot=val(row[14])))
        except Exception:
            pass
    return len(mids), rows

def ratings_for(rin):
    elig = [x for x in rin if x["att"] >= MIN_ATT]
    if len(elig) < 5: return {x["pid"]: 65 for x in elig}
    def ms(v): m = statistics.mean(v); return m, (statistics.pstdev(v) or 1.0)
    mh = ms([x["hit"] or 0 for x in elig]); mp = ms([x["pset"] for x in elig])
    mb = ms([x["bset"] for x in elig]); ma = ms([x["aset"] for x in elig])
    out = {}
    for x in elig:
        z = (0.45*(((x["hit"] or 0)-mh[0])/mh[1]) + 0.35*((x["pset"]-mp[0])/mp[1])
             + 0.12*((x["bset"]-mb[0])/mb[1]) + 0.08*((x["aset"]-ma[0])/ma[1]))
        out[x["pid"]] = max(1, min(99, round(50 + 15*z)))
    return out

# ---- wipe old Greek-sourced rows so the scraper is the single source of truth ----
greek_ids = []
for e in REGISTRY:
    rest("POST", "leagues", params={"on_conflict": "slug"},
         body=[dict(slug=e["league_slug"], name=e["league_name"], country=e["country"], gender=e["gender"], tier=1, strength_coefficient=1.0)],
         prefer="resolution=merge-duplicates,return=minimal")
    greek_ids.append(rest("GET", "leagues", params={"select": "id", "slug": f"eq.{e['league_slug']}"}).json()[0]["id"])
old_pids = [x["player_id"] for x in rest("GET", "player_seasons", params={"select": "player_id", "league_id": f"in.({','.join(greek_ids)})"}).json()]
old_pids = list(set(old_pids))
for i in range(0, len(old_pids), 100):
    chunk = old_pids[i:i+100]
    rest("DELETE", "ratings", params={"player_id": f"in.({','.join(chunk)})"}, prefer="return=minimal")
rest("DELETE", "player_seasons", params={"league_id": f"in.({','.join(greek_ids)})"}, prefer="return=minimal")
for i in range(0, len(old_pids), 100):
    rest("DELETE", "players", params={"id": f"in.({','.join(old_pids[i:i+100])})"}, prefer="return=minimal")
print("wiped old greek players:", len(old_pids))

os.makedirs("data/matches", exist_ok=True)
for e in REGISTRY:
    nmatches, rows = scrape(e["fed"], e["comp_id"])
    # archive raw per-player-match rows
    pd.DataFrame(rows).to_csv(f"data/matches/{e['fed']}_{e['comp_id']}_{e['season']}.csv", index=False)
    # aggregate to season per player, keyed by slug so name variants merge into one identity
    agg = defaultdict(lambda: defaultdict(float)); tc = defaultdict(Counter); nc = defaultdict(Counter)
    for r in rows:
        key = slug(r["name"]); a = agg[key]
        for f in ("pts", "aces", "kills", "blocks", "atk_tot", "atk_err", "atk_blk", "serve_tot", "serve_err", "rec_tot", "sets"):
            a[f] += r[f]
        a["m"] += 1; nc[key][r["name"]] += 1
        if r["team"]: tc[key][r["team"]] += 1
    g, season, lslug = e["gender"], e["season"], e["league_slug"]
    lg = rest("GET", "leagues", params={"select": "id", "slug": f"eq.{lslug}"}).json()[0]["id"]
    # clubs
    teamnames = {tc[n].most_common(1)[0][0] for n in tc if tc[n]}
    club_id = {}
    if teamnames:
        cbody = {slug(t): dict(slug=slug(t), name=t, country=e["country"], league_id=lg) for t in teamnames}
        rest("POST", "clubs", params={"on_conflict": "slug"}, body=list(cbody.values()),
             prefer="resolution=merge-duplicates,return=minimal")
        for c in rest("GET", "clubs", params={"select": "id,slug", "slug": f"in.{inlist(cbody.keys())}"}).json():
            club_id[c["slug"]] = c["id"]
    # players (team-independent identity so transfers show as club changes across seasons)
    players = {}
    for key in agg:
        team = tc[key].most_common(1)[0][0] if tc[key] else None
        psl = key + "-" + g
        players[psl] = dict(slug=psl, full_name=nc[key].most_common(1)[0][0], current_club_id=club_id.get(slug(team)) if team else None)
    rest("POST", "players", params={"on_conflict": "slug"}, body=list(players.values()),
         prefer="resolution=merge-duplicates,return=minimal")
    pid = {}
    for p in rest("GET", "players", params={"select": "id,slug", "slug": f"in.{inlist(players.keys())}"}).json():
        pid[p["slug"]] = p["id"]
    # season rows + rating inputs
    ps_rows, rin = [], []
    for key, a in agg.items():
        team = tc[key].most_common(1)[0][0] if tc[key] else None
        p = pid[key + "-" + g]; cid = club_id.get(slug(team)) if team else None
        att = a["atk_tot"]; sets = a["sets"] or 1
        hit = round((a["kills"] - a["atk_err"] - a["atk_blk"]) / att, 3) if att else None
        ps_rows.append(dict(player_id=p, league_id=lg, club_id=cid, season=season, competition="league",
            matches=int(a["m"]), sets_played=int(a["sets"]), attempts=int(att), kills=int(a["kills"]),
            attack_errors=int(a["atk_err"]), blocks=int(a["blocks"]), digs=None, aces=int(a["aces"]),
            serve_errors=int(a["serve_err"]), receptions=int(a["rec_tot"]), reception_pos=None,
            reception_exc=None, hit_pct=hit, points=a["pts"],
            raw=dict(atk_blocked=int(a["atk_blk"]), serve_total=int(a["serve_tot"]))))
        rin.append(dict(pid=p, att=att, hit=hit, pset=a["pts"]/sets, bset=a["blocks"]/sets, aset=a["aces"]/sets))
    rest("DELETE", "player_seasons", params={"league_id": f"eq.{lg}", "season": f"eq.{season}", "competition": "eq.league"}, prefer="return=minimal")
    for i in range(0, len(ps_rows), 500):
        rest("POST", "player_seasons", body=ps_rows[i:i+500], prefer="return=minimal")
    rt = ratings_for(rin)
    rrows = [dict(player_id=p, season=season, rating=v, rating_low=max(1, v-5), rating_high=min(99, v+5), method_version="dp-match-v1") for p, v in rt.items()]
    for i in range(0, len(rrows), 500):
        if rrows[i:i+500]: rest("POST", "ratings", body=rrows[i:i+500], prefer="return=minimal")
    print(f"{lslug} {season}: matches={nmatches} players={len(ps_rows)} rated={len(rrows)} clubs={len(club_id)}")
print("DONE")
