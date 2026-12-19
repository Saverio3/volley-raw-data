"""Load SV.League (Japan) from data/japan/rows.jsonl into Supabase.
One row per player-season (top division). Columns in v[] (0-indexed):
 0 played(matches) 1 atk_sets 2 atk_att 3 atk_pts(kills) 4 atk_err 5 atk_succ%
 6 back_att 7 back_pts 8 back_err 9 back_succ% 10 succatk_setavg
 11 blk_pts 12 blk_setavg 13 srv_att 14 srv_aces 15 srv_err 16 srv_eff 17 srv_eff%
 18 rec 19 rec_exc 20 rec_good 21 rec_succ% 22 tot_atk 23 tot_blk 24 tot_srv 25 tot_total
Uses the same pos-v1 rating as load_clean. --dry prints a summary.
"""
import os, re, json, statistics, argparse, unicodedata
ap = argparse.ArgumentParser(); ap.add_argument("--dry", action="store_true"); args = ap.parse_args()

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

POSMAP = {"outside hitter": "OH", "opposite": "OPP", "middle blocker": "MB", "setter": "S", "libero": "L"}
def club_key(name):
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    return "-".join(re.findall(r"[a-z0-9]+", s))
def g(v, i): return float(v[i]) if i < len(v) and v[i] is not None else 0.0

JP_ALIAS = {
    "QUEENSEIS KARIYA": "ALEEZA AICHI",
    "Aranmare YAMAGATA": "Aranmare AKITA SHONAI",
    "KUROBE AQUA FAIRIES": "KUROBE AQUAFAIRIES TOYAMA",
    "SUNTORY Sunbirds": "SUNTORY SUNBIRDS OSAKA",
    "VC NAGANO TRIDENTS": "SHINSHU MATSUMOTO TRIDENTS",
}
rows = [json.loads(l) for l in open("data/japan/rows.jsonl") if l.strip()]
for r in rows:
    if r.get("team"): r["team"] = JP_ALIAS.get(r["team"].strip(), r["team"].strip())
LG = {"women": ("jp-sv-women", "Japan — SV.League (Women)"), "men": ("jp-sv-men", "Japan — SV.League (Men)")}

for gender in ("women", "men"):
    lslug, lname = LG[gender]
    grows = [r for r in rows if r["gender"] == gender]
    if not grows: continue
    seasons = sorted({r["season"] for r in grows})
    if not args.dry:
        rest("POST", "leagues", params={"on_conflict": "slug"},
             body=[dict(slug=lslug, name=lname, country="JP", gender=gender, tier=1, strength_coefficient=1.0)],
             prefer="resolution=merge-duplicates,return=minimal")
        lid = rest("GET", "leagues", params={"select": "id", "slug": f"eq.{lslug}"}).json()[0]["id"]
        old = list({x["player_id"] for x in rest("GET", "player_seasons", params={"select": "player_id", "league_id": f"eq.{lid}"}).json()})
        for i in range(0, len(old), 100): rest("DELETE", "ratings", params={"player_id": f"in.({','.join(old[i:i+100])})"}, prefer="return=minimal")
        rest("DELETE", "player_seasons", params={"league_id": f"eq.{lid}"}, prefer="return=minimal")
        rest("DELETE", "clubs", params={"league_id": f"eq.{lid}"}, prefer="return=minimal")

    for season in seasons:                 # oldest first so newest sets current_club last
        srows = [r for r in grows if r["season"] == season]
        teams = sorted({r["team"] for r in srows if r["team"]})
        club_slug = {t: f"{lslug}-{club_key(t)}" for t in teams}
        if not args.dry and teams:
            cb = {club_slug[t]: dict(slug=club_slug[t], name=t, country="JP", league_id=lid) for t in teams}
            rest("POST", "clubs", params={"on_conflict": "slug"}, body=list(cb.values()), prefer="resolution=merge-duplicates,return=minimal")
            cid = {c["slug"]: c["id"] for c in rest("GET", "clubs", params={"select": "id,slug", "league_id": f"eq.{lid}"}).json()}
        else:
            cid = {s: None for s in club_slug.values()}

        players, pslist, rin = {}, [], {}
        for r in srows:
            v = r["v"]; pslug = f"jp-{r['pid']}"
            pos = POSMAP.get((r.get("pos") or "").lower())
            sets = int(g(v, 1)); s1 = sets or 1
            kills, att, aerr = g(v, 3), g(v, 2), g(v, 4)
            blk, aces = g(v, 11), g(v, 14)
            rec, exc, good = g(v, 18), g(v, 19), g(v, 20)
            hit = round((kills - aerr) / att, 3) if att else None
            rcv = round((exc + good) / rec, 3) if rec > 0 else None
            if pos is None:
                a, bb, rc = kills / s1, blk / s1, rec / s1
                pos = "L" if (a < 1 and rc > 2) else "S" if (a < 2 and bb < .4 and rc < 2) else "MB" if (bb >= .7 and a < 4.5) else "OH"
            csl = club_slug.get(r["team"])
            players[pslug] = dict(slug=pslug, full_name=r["name"], current_club_id=cid.get(csl), position=pos)
            pslist.append(dict(pslug=pslug, csl=csl, matches=int(g(v, 0)), sets=sets, att=int(att), kills=int(kills),
                aerr=int(aerr), blk=int(blk), aces=int(aces), serr=int(g(v, 15)), rec=int(rec),
                recpos=(round((exc+good)/rec,4) if rec>0 else None), hit=hit, points=g(v, 25)))
            rin[pslug] = dict(pid=pslug, pos=pos, sets=sets, atk=kills/s1, eff=hit, blk=blk/s1, srv=aces/s1, rcv=rcv, rvol=rec/s1)
        rt = ratings_for(list(rin.values()))

        if args.dry:
            import collections
            pd = collections.Counter(p["position"] for p in players.values())
            rv = sorted(rt.values())
            top = sorted(((rt.get(k, 0), players[k]["full_name"], players[k]["position"]) for k in players), reverse=True)[:3]
            print(f"[dry] {lslug} {season}: players={len(players)} teams={len(teams)} rated={len(rt)} pos={dict(pd)} "
                  f"r[min/med/max]={rv[0] if rv else '-'}/{rv[len(rv)//2] if rv else '-'}/{rv[-1] if rv else '-'} top={[(n,p,r) for r,n,p in top]}")
            continue

        rest("POST", "players", params={"on_conflict": "slug"}, body=list(players.values()), prefer="resolution=merge-duplicates,return=minimal")
        pid = {p["slug"]: p["id"] for p in rest("GET", "players", params={"select": "id,slug", "slug": f"in.({','.join(players.keys())})"}).json()}
        psrows = [dict(player_id=pid[r["pslug"]], league_id=lid, club_id=cid.get(r["csl"]), season=season, competition="league",
            matches=r["matches"], sets_played=r["sets"], attempts=r["att"], kills=r["kills"], attack_errors=r["aerr"],
            blocks=r["blk"], digs=None, aces=r["aces"], serve_errors=r["serr"], receptions=r["rec"],
            reception_pos=r["recpos"], reception_exc=None, hit_pct=r["hit"], points=r["points"], raw={}) for r in pslist]
        for i in range(0, len(psrows), 500): rest("POST", "player_seasons", body=psrows[i:i+500], prefer="return=minimal")
        rr = [dict(player_id=pid[k], season=season, rating=rv, rating_low=max(1, rv-5), rating_high=min(99, rv+5), method_version="pos-v1") for k, rv in rt.items()]
        for i in range(0, len(rr), 500):
            if rr[i:i+500]: rest("POST", "ratings", body=rr[i:i+500], prefer="return=minimal")
        print(f"{lslug} {season}: players={len(players)} clubs={len(teams)} rated={len(rr)}")

print("JAPAN LOAD DONE" if not args.dry else "DRY DONE")
