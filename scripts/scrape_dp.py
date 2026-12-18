"""DataProject match-level scraper -> season aggregates in DB + raw match archive.
Validated: aggregating match box scores reproduces the official season export exactly.
Clubs are keyed by DataProject team ID (stable across seasons); players by name (so
club changes across seasons read as transfers)."""
import os, io, re, json, statistics, requests, pandas as pd
from collections import defaultdict, Counter

URL = os.environ["SUPABASE_URL"].rstrip("/"); KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
def rest(method, path, params=None, body=None, prefer=None):
    h = dict(H); h.update({"Prefer": prefer} if prefer else {})
    r = requests.request(method, f"{URL}/rest/v1/{path}", headers=h, params=params,
                         data=json.dumps(body) if body is not None else None, timeout=90)
    if r.status_code >= 300: raise SystemExit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
    return r

REGISTRY = [
  {"country": "TR", "gender": "women", "season": "2016-17", "fed": "tvf", "comp_id": 19, "league_slug": "tr-a1-women", "league_name": "Sultanlar Ligi"},
  {"country": "TR", "gender": "women", "season": "2017-18", "fed": "tvf", "comp_id": 25, "league_slug": "tr-a1-women", "league_name": "Sultanlar Ligi"},
  {"country": "TR", "gender": "women", "season": "2018-19", "fed": "tvf", "comp_id": 31, "league_slug": "tr-a1-women", "league_name": "Sultanlar Ligi"},
  {"country": "TR", "gender": "women", "season": "2019-20", "fed": "tvf", "comp_id": 42, "league_slug": "tr-a1-women", "league_name": "Sultanlar Ligi"},
  {"country": "TR", "gender": "women", "season": "2020-21", "fed": "tvf", "comp_id": 50, "league_slug": "tr-a1-women", "league_name": "Sultanlar Ligi"},
  {"country": "TR", "gender": "women", "season": "2021-22", "fed": "tvf", "comp_id": 62, "league_slug": "tr-a1-women", "league_name": "Sultanlar Ligi"},
  {"country": "TR", "gender": "women", "season": "2022-23", "fed": "tvf", "comp_id": 74, "league_slug": "tr-a1-women", "league_name": "Sultanlar Ligi"},
  {"country": "TR", "gender": "women", "season": "2023-24", "fed": "tvf", "comp_id": 87, "league_slug": "tr-a1-women", "league_name": "Sultanlar Ligi"},
]
MIN_ATT = 25
def slug(s): return (re.sub(r"[^a-z0-9]+", "-", str(s).lower().strip()).strip("-")) or "x"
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
            names = [t for t in dict.fromkeys(t.strip() for t in re.findall(r'(?:TeamName|Team_Name)[^>]*>\s*([^<]+?)\s*<', html)) if t and t != "&nbsp;"][:2]
            alltid = re.findall(r"TeamLogo_(\d+)", html)
            tids = [t for t, _ in Counter(alltid).most_common(2)]
            tids.sort(key=lambda t: alltid.index(t))
            tabs = [t for t in pd.read_html(io.StringIO(html)) if t.shape[1] == 28][:2]
            for ti, tab in enumerate(tabs):
                tid = tids[ti] if ti < len(tids) else None
                tname = names[ti] if ti < len(names) else None
                for _, r in tab.iterrows():
                    row = r.tolist(); name = str(row[1]).strip()
                    if not name or name.lower() == "nan" or name.upper().startswith("TOTAL") or "OPPONENT" in name.upper():
                        continue
                    sets = sum(1 for c in row[2:7] if str(c) not in ("nan", "-", ".", ""))
                    rows.append(dict(mid=mid, tid=tid, tname=tname, name=name, sets=sets,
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
    mh = ms([x["hit"] or 0 for x in elig]); mp = ms([x["pset"] for x in elig]); mb = ms([x["bset"] for x in elig]); ma = ms([x["aset"] for x in elig])
    out = {}
    for x in elig:
        z = (0.45*(((x["hit"] or 0)-mh[0])/mh[1]) + 0.35*((x["pset"]-mp[0])/mp[1]) + 0.12*((x["bset"]-mb[0])/mb[1]) + 0.08*((x["aset"]-ma[0])/ma[1]))
        out[x["pid"]] = max(1, min(99, round(50 + 15*z)))
    return out

# wipe old Greek-sourced data so the scraper is the single source of truth
greek_ids = []
for e in REGISTRY:
    rest("POST", "leagues", params={"on_conflict": "slug"},
         body=[dict(slug=e["league_slug"], name=e["league_name"], country=e["country"], gender=e["gender"], tier=1, strength_coefficient=1.0)],
         prefer="resolution=merge-duplicates,return=minimal")
greek_ids = list({rest("GET", "leagues", params={"select": "id", "slug": f"eq.{e['league_slug']}"}).json()[0]["id"] for e in REGISTRY})
old_pids = list({x["player_id"] for x in rest("GET", "player_seasons", params={"select": "player_id", "league_id": f"in.({','.join(greek_ids)})"}).json()})
for i in range(0, len(old_pids), 100):
    rest("DELETE", "ratings", params={"player_id": f"in.({','.join(old_pids[i:i+100])})"}, prefer="return=minimal")
rest("DELETE", "player_seasons", params={"league_id": f"in.({','.join(greek_ids)})"}, prefer="return=minimal")
for i in range(0, len(old_pids), 100):
    rest("DELETE", "players", params={"id": f"in.({','.join(old_pids[i:i+100])})"}, prefer="return=minimal")
print("wiped old greek players:", len(old_pids))

os.makedirs("data/matches", exist_ok=True)
for e in REGISTRY:
    nmatches, rows = scrape(e["fed"], e["comp_id"])
    pd.DataFrame(rows).to_csv(f"data/matches/{e['fed']}_{e['comp_id']}_{e['season']}.csv", index=False)
    g, season, lslug, country = e["gender"], e["season"], e["league_slug"], e["country"]
    lg = rest("GET", "leagues", params={"select": "id", "slug": f"eq.{lslug}"}).json()[0]["id"]

    # aggregate by player-slug; track dominant team id; canonical club name per id
    agg = defaultdict(lambda: defaultdict(float)); ptid = defaultdict(Counter); pname = defaultdict(Counter); idname = defaultdict(Counter)
    for r in rows:
        k = slug(r["name"]); a = agg[k]
        for f in ("pts", "aces", "kills", "blocks", "atk_tot", "atk_err", "atk_blk", "serve_tot", "serve_err", "rec_tot", "sets"): a[f] += r[f]
        a["m"] += 1; pname[k][r["name"]] += 1
        if r["tid"]: ptid[k][r["tid"]] += 1
        if r["tid"] and r["tname"]: idname[r["tid"]][r["tname"]] += 1

    # clubs keyed by team id (stable), slug per league+id
    club_id = {}
    tids = {t for k in ptid for t in ptid[k]}
    if tids:
        cbody = {}
        for t in tids:
            nm = idname[t].most_common(1)[0][0] if idname[t] else f"Team {t}"
            cbody[t] = dict(slug=f"{lslug}-t{t}", name=nm, country=country, league_id=lg)
        rest("POST", "clubs", params={"on_conflict": "slug"}, body=list(cbody.values()), prefer="resolution=merge-duplicates,return=minimal")
        got = rest("GET", "clubs", params={"select": "id,slug", "slug": f"in.{inlist(c['slug'] for c in cbody.values())}"}).json()
        slug2id = {c["slug"]: c["id"] for c in got}
        club_id = {t: slug2id[f"{lslug}-t{t}"] for t in tids if f"{lslug}-t{t}" in slug2id}

    # players (team-independent identity)
    players = {}
    for k in agg:
        t = ptid[k].most_common(1)[0][0] if ptid[k] else None
        players[k + "-" + g] = dict(slug=k + "-" + g, full_name=pname[k].most_common(1)[0][0], current_club_id=club_id.get(t))
    rest("POST", "players", params={"on_conflict": "slug"}, body=list(players.values()), prefer="resolution=merge-duplicates,return=minimal")
    pid = {p["slug"]: p["id"] for p in rest("GET", "players", params={"select": "id,slug", "slug": f"in.{inlist(players.keys())}"}).json()}

    ps_rows, rin = [], []
    for k, a in agg.items():
        t = ptid[k].most_common(1)[0][0] if ptid[k] else None
        p = pid[k + "-" + g]; cid = club_id.get(t); att = a["atk_tot"]; sets = a["sets"] or 1
        hit = round((a["kills"] - a["atk_err"] - a["atk_blk"]) / att, 3) if att else None
        ps_rows.append(dict(player_id=p, league_id=lg, club_id=cid, season=season, competition="league",
            matches=int(a["m"]), sets_played=int(a["sets"]), attempts=int(att), kills=int(a["kills"]),
            attack_errors=int(a["atk_err"]), blocks=int(a["blocks"]), digs=None, aces=int(a["aces"]),
            serve_errors=int(a["serve_err"]), receptions=int(a["rec_tot"]), reception_pos=None, reception_exc=None,
            hit_pct=hit, points=a["pts"], raw=dict(atk_blocked=int(a["atk_blk"]), serve_total=int(a["serve_tot"]))))
        rin.append(dict(pid=p, att=att, hit=hit, pset=a["pts"]/sets, bset=a["blocks"]/sets, aset=a["aces"]/sets))
    rest("DELETE", "player_seasons", params={"league_id": f"eq.{lg}", "season": f"eq.{season}", "competition": "eq.league"}, prefer="return=minimal")
    for i in range(0, len(ps_rows), 500):
        rest("POST", "player_seasons", body=ps_rows[i:i+500], prefer="return=minimal")
    pids_now = [x["pid"] for x in rin]
    for i in range(0, len(pids_now), 100):
        rest("DELETE", "ratings", params={"season": f"eq.{season}", "player_id": f"in.({','.join(pids_now[i:i+100])})"}, prefer="return=minimal")
    rt = ratings_for(rin)
    rrows = [dict(player_id=p, season=season, rating=v, rating_low=max(1, v-5), rating_high=min(99, v+5), method_version="dp-match-v1") for p, v in rt.items()]
    for i in range(0, len(rrows), 500):
        if rrows[i:i+500]: rest("POST", "ratings", body=rrows[i:i+500], prefer="return=minimal")
    print(f"{lslug} {season} (ID={e['comp_id']}): matches={nmatches} players={len(ps_rows)} rated={len(rrows)} clubs={len(club_id)}")
print("DONE")
