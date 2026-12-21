"""Load US women's pro leagues (LOVB, MLV, Athletes Unlimited) from the open
volleydata repo via pyvolleydata. Aggregates per-set boxscores to season totals,
maps positions, computes the SAME pos-v1 rating as load_clean, inserts to Supabase.

--dry : compute + print summary, no DB writes (for local validation).
"""
import os, re, json, statistics, argparse, unicodedata
import pyvolleydata as v
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--dry", action="store_true")
ap.add_argument("--only", nargs="*", help="subset of league codes: lovb mlv aupvb")
args = ap.parse_args()

if not args.dry:
    import requests
    URL = os.environ["SUPABASE_URL"].rstrip("/"); KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    H = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
    def rest(method, path, params=None, body=None, prefer=None):
        h = dict(H); h.update({"Prefer": prefer} if prefer else {})
        r = requests.request(method, f"{URL}/rest/v1/{path}", headers=h, params=params,
                             data=json.dumps(body) if body is not None else None, timeout=120)
        if r.status_code >= 300: raise SystemExit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
        return r

# ---- pos-v1 rating (identical to load_clean) ----
POS_W = {
    "OH":  dict(atk=.32, eff=.18, blk=.12, srv=.10, rcv=.18, rvol=.10),
    "OPP": dict(atk=.42, eff=.20, blk=.18, srv=.15, rcv=.03, rvol=.02),
    "MB":  dict(atk=.20, eff=.18, blk=.42, srv=.10, rcv=.06, rvol=.04),
    "S":   dict(atk=.14, eff=.10, blk=.26, srv=.26, rcv=.12, rvol=.12),
    "L":   dict(atk=.00, eff=.00, blk=.00, srv=.05, rcv=.45, rvol=.50),
}
FACETS = ["atk", "eff", "blk", "srv", "rcv", "rvol"]
def ratings_for(rin):
    pool = [x for x in rin if (x["sets"] or 0) >= 4]
    if len(pool) < 6: return {x["pid"]: 60 for x in pool}
    stats = {}
    for fct in FACETS:
        vals = [x[fct] for x in pool if x[fct] is not None]
        m, sd = (statistics.mean(vals), statistics.pstdev(vals) or 1.0) if vals else (0.0, 1.0)
        stats[fct] = (m, sd)
    out = {}
    for x in pool:
        w = POS_W.get(x["pos"], POS_W["OH"]); z = 0.0
        for fct in FACETS:
            if x[fct] is None: continue
            m, sd = stats[fct]; z += w[fct] * ((x[fct] - m) / sd)
        out[x["pid"]] = max(1, min(99, round(58 + 16 * z)))
    return out

POSMAP = {"libero": "L", "middle blocker": "MB", "opposite": "OPP",
          "outside hitter": "OH", "setter": "S"}
def slugify(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
def club_key(name):
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    toks = re.findall(r"[a-z0-9]+", s)
    return "-".join(toks)

LEAGUES = {
    "lovb":  ("us-lovb-women", "USA — LOVB (Women)"),
    "mlv":   ("us-mlv-women",  "USA — Major League Volleyball (Women)"),
    "aupvb": ("us-au-women",   "USA — Athletes Unlimited (Women)"),  # draft format, no stable franchises — flagged per-row in raw.draft_format
}
codes = args.only or list(LEAGUES)

AGG = dict(serves="sum", serve_errors="sum", serve_aces="sum",
           attack_attempts="sum", attack_errors="sum", attack_kills="sum",
           receptions="sum", reception_errors="sum", block_points="sum",
           block_touches="sum", points="sum", successful_digs="sum", assists="sum")

for code in codes:
    lslug, lname = LEAGUES[code]
    bx = v.load_player_boxscore(league=code)
    pi = v.load_player_info(league=code)
    pos_of = (pi.dropna(subset=["primary_position"]).groupby("player_id")["primary_position"]
              .agg(lambda s: s.mode().iloc[0] if len(s.mode()) else s.iloc[0]).to_dict())
    name_of = bx.dropna(subset=["player_name"]).groupby("player_id")["player_name"].agg(
        lambda s: s.mode().iloc[0] if len(s.mode()) else s.iloc[0]).to_dict()

    if not args.dry:
        rest("POST", "leagues", params={"on_conflict": "slug"},
             body=[dict(slug=lslug, name=lname, country="US", gender="women", tier=1)],  # strength_coefficient omitted: preserve any calibrated value (set by the ratings pipeline, not here)
             prefer="resolution=merge-duplicates,return=minimal")
        lid = rest("GET", "leagues", params={"select": "id", "slug": f"eq.{lslug}"}).json()[0]["id"]
        # wipe this league's data for a clean reload
        old = list({x["player_id"] for x in rest("GET", "player_seasons", params={"select": "player_id", "league_id": f"eq.{lid}"}).json()})
        for i in range(0, len(old), 100): rest("DELETE", "ratings", params={"player_id": f"in.({','.join(old[i:i+100])})"}, prefer="return=minimal")
        rest("DELETE", "player_seasons", params={"league_id": f"eq.{lid}"}, prefer="return=minimal")
        rest("DELETE", "clubs", params={"league_id": f"eq.{lid}"}, prefer="return=minimal")

    seasons = sorted(bx["season"].dropna().unique().tolist())
    for season in seasons:
        sub = bx[bx["season"] == season]
        grp = sub.groupby("player_id")
        tot = grp.agg(AGG)
        tot["sets"] = grp.size()
        tot["matches"] = grp["match_id"].nunique()
        tot["team"] = grp["team_name"].agg(lambda s: s.mode().iloc[0] if len(s.mode()) else s.iloc[0])

        teams = sorted(tot["team"].dropna().unique().tolist())
        club_slug = {t: f"{lslug}-{club_key(t)}" for t in teams}
        if not args.dry and teams:
            cb = {club_slug[t]: dict(slug=club_slug[t], name=t, country="US", league_id=lid) for t in teams}
            rest("POST", "clubs", params={"on_conflict": "slug"}, body=list(cb.values()),
                 prefer="resolution=merge-duplicates,return=minimal")
            cid = {c["slug"]: c["id"] for c in rest("GET", "clubs", params={"select": "id,slug", "league_id": f"eq.{lid}"}).json()}
        else:
            cid = {s: None for s in club_slug.values()}

        players, pslist, rin = {}, [], {}
        for pidv, row in tot.iterrows():
            name = name_of.get(pidv, str(pidv))
            pos = POSMAP.get(str(pos_of.get(pidv, "")).lower(), None)
            pslug = f"{code}-{pidv}"
            team = row["team"]; csl = club_slug.get(team)
            att = float(row["attack_attempts"]); kills = float(row["attack_kills"])
            aerr = float(row["attack_errors"]); blk = float(row["block_points"])
            aces = float(row["serve_aces"]); serr = float(row["serve_errors"])
            rec = float(row["receptions"]); rerr = float(row["reception_errors"])
            sets = int(row["sets"]); s1 = sets or 1
            hit = round((kills - aerr) / att, 3) if att else None
            rcv = round((rec - rerr) / rec, 3) if rec > 0 else None
            if pos is None:  # fall back to stat-based if position missing
                a, b, rc = kills / s1, blk / s1, rec / s1
                pos = "L" if (a < 1 and rc > 2) else "S" if (a < 2 and b < .4 and rc < 2) else "MB" if (b >= .7 and a < 4.5) else "OH"
            players[pslug] = dict(slug=pslug, full_name=name, current_club_id=cid.get(csl), position=pos)
            pslist.append(dict(pslug=pslug, club_slug=csl, season=str(season), competition="league",
                matches=int(row["matches"]), sets_played=sets, attempts=int(att), kills=int(kills),
                attack_errors=int(aerr), blocks=int(blk), digs=int(row["successful_digs"]), aces=int(aces), serve_errors=int(serr),
                receptions=int(rec), reception_pos=rcv,
                reception_exc=None, hit_pct=hit, points=float(row["points"]),
                raw=dict(block_touches=int(row["block_touches"]), serve_total=int(row["serves"]),
                         assists=int(row["assists"]), **({"draft_format": True} if code == "aupvb" else {}))))
            rin[pslug] = dict(pid=pslug, pos=pos, sets=sets,
                atk=kills / s1, eff=hit, blk=blk / s1, srv=aces / s1, rcv=rcv, rvol=rec / s1)

        rt = ratings_for(list(rin.values()))

        if args.dry:
            posdist = pd.Series([p["position"] for p in players.values()]).value_counts().to_dict()
            rv = sorted(rt.values())
            print(f"[dry] {lslug} {season}: players={len(players)} teams={len(teams)} rated={len(rt)} "
                  f"pos={posdist} rating[min/med/max]={rv[0] if rv else '-'}/{rv[len(rv)//2] if rv else '-'}/{rv[-1] if rv else '-'}")
            top = sorted(((rt.get(k, 0), players[k]['full_name'], players[k]['position']) for k in players), reverse=True)[:3]
            print(f"       top: {[(n,p,r) for r,n,p in top]}")
            continue

        # insert players
        rest("POST", "players", params={"on_conflict": "slug"}, body=list(players.values()),
             prefer="resolution=merge-duplicates,return=minimal")
        pid = {p["slug"]: p["id"] for p in rest("GET", "players", params={"select": "id,slug", "slug": f"in.({','.join(players.keys())})"}).json()}
        # player_seasons
        psrows = []
        for r in pslist:
            psrows.append(dict(player_id=pid[r["pslug"]], league_id=lid, club_id=cid.get(r["club_slug"]),
                season=r["season"], competition="league", matches=r["matches"], sets_played=r["sets_played"],
                attempts=r["attempts"], kills=r["kills"], attack_errors=r["attack_errors"], blocks=r["blocks"],
                digs=r["digs"], aces=r["aces"], serve_errors=r["serve_errors"], receptions=r["receptions"],
                reception_pos=r["reception_pos"], reception_exc=r["reception_exc"], hit_pct=r["hit_pct"],
                points=r["points"], raw=r["raw"]))
        for i in range(0, len(psrows), 500): rest("POST", "player_seasons", body=psrows[i:i+500], prefer="return=minimal")
        # ratings
        rr = [dict(player_id=pid[k], season=str(season), rating=rv, rating_low=max(1, rv - 5),
                   rating_high=min(99, rv + 5), method_version="pos-v1") for k, rv in rt.items()]
        for i in range(0, len(rr), 500):
            if rr[i:i+500]: rest("POST", "ratings", body=rr[i:i+500], prefer="return=minimal")
        print(f"{lslug} {season}: players={len(players)} clubs={len(teams)} rated={len(rr)}")

print("USA LOAD DONE" if not args.dry else "DRY DONE")
