"""Italy Lega Volley stats (legacy ASP, server-rendered). Runs in GitHub Actions.
Women: ww5.legavolleyfemminile.it/Statistiche_i.asp  (TipoStat=2.4 player summary)
Scrape per Ruolo (position) x season; parse full stats incl reception; pos-v1; load.
  --diag : dump filter values + table columns
  --dry  : scrape + print summary, no DB
  (full) : scrape + load to Supabase (it-a1-women)
Club is not in this view -> loaded null, backfilled later from roster pages.
"""
import sys, os, re, io, json, statistics, unicodedata, collections
import requests
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
BASE_W = "https://ww5.legavolleyfemminile.it/Statistiche_i.asp"
LSLUG, GENDER, COUNTRY = "it-a1-women", "women", "IT"
# Ruolo id -> our position
ROLES = {5: "OPP", 1: "MB", 2: "L", 3: "S", 4: "OH", 6: "OPP"}
# season year param -> our season label (default/no-param == current 2026/27)
SEASONS = {2026: "2026-27", 2025: "2025-26", 2024: "2024-25"}

POS_W = {
 "OH":dict(atk=.32,eff=.18,blk=.12,srv=.10,rcv=.18,rvol=.10),
 "OPP":dict(atk=.42,eff=.20,blk=.18,srv=.15,rcv=.03,rvol=.02),
 "MB":dict(atk=.20,eff=.18,blk=.42,srv=.10,rcv=.06,rvol=.04),
 "S":dict(atk=.14,eff=.10,blk=.26,srv=.26,rcv=.12,rvol=.12),
 "L":dict(atk=.00,eff=.00,blk=.00,srv=.05,rcv=.45,rvol=.50)}
FACETS = ["atk","eff","blk","srv","rcv","rvol"]

def keyify(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii","ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+","-",s).strip("-").lower()
def num(x):
    try:
        f = float(x)
        return 0.0 if (f != f) else f   # NaN -> 0
    except: return 0.0

def get(url):
    r = requests.get(url, headers=UA, timeout=60); r.encoding = r.apparent_encoding or "utf-8"
    return r.text

def scrape():
    recs = []
    for yr, slabel in SEASONS.items():
        for rid, pos in ROLES.items():
            url = f"{BASE_W}?TipoStat=2.4&Serie=1&Ruolo={rid}&AnnoInizio={yr}&AnnoFine={yr}"
            try:
                tabs = pd.read_html(io.StringIO(get(url)), decimal=",", thousands=".")
            except Exception:
                continue
            big = max(tabs, key=lambda t: t.shape[0]*t.shape[1])
            if big.shape[1] < 26: continue
            for row in big.itertuples(index=False):
                v = list(row)
                name = str(v[0]).strip()
                if not name or name.lower().startswith("atleta"): continue
                matches, sets_, points = num(v[1]), num(v[2]), num(v[3])
                if sets_ < 1: continue
                s_att, aces, serr = num(v[6]), num(v[7]), num(v[8])
                recs_, rerr, neg, perf = num(v[11]), num(v[12]), num(v[13]), num(v[14])
                a_att, aerr, blocked, kills = num(v[17]), num(v[18]), num(v[19]), num(v[20])
                blkpts = num(v[24])
                rcv = ((recs_-rerr-neg)/recs_*100) if recs_ > 0 else None
                eff = ((kills-aerr)/a_att) if a_att > 0 else None
                recs.append(dict(
                    pslug=f"{keyify(name)}-{GENDER}", name=name, pos=pos, season=slabel,
                    sets=sets_, matches=int(matches), attempts=int(a_att), kills=int(kills),
                    aerr=int(aerr), blocks=int(blkpts), aces=int(aces), serr=int(serr),
                    recs=int(recs_), rcp=(round(rcv,1) if rcv is not None else 0.0),
                    rce=num(v[15]), hit=(round(eff*100,1) if eff is not None else None),
                    points=int(points),
                    atk=kills/sets_, blk=blkpts/sets_, srv=aces/sets_, rvol=recs_/sets_,
                    eff=eff, rcv=rcv))
    # dedupe (name, season): keep the row with more sets (main role)
    best = {}
    for x in recs:
        k = (x["pslug"], x["season"])
        if k not in best or x["sets"] > best[k]["sets"]: best[k] = x
    recs = list(best.values())
    # pos-v1 per season
    for season in set(x["season"] for x in recs):
        pool = [x for x in recs if x["season"] == season and x["sets"] >= 4]
        if len(pool) < 6:
            for x in pool: x["rating"] = 60
            continue
        st = {}
        for f in FACETS:
            vals = [x[f] for x in pool if x[f] is not None]
            st[f] = (statistics.mean(vals), statistics.pstdev(vals) or 1.0) if vals else (0.0,1.0)
        for x in pool:
            w = POS_W.get(x["pos"], POS_W["OH"]); z = 0.0
            for f in FACETS:
                if x[f] is None: continue
                m, sd = st[f]; z += w[f]*((x[f]-m)/sd)
            x["rating"] = max(1, min(99, round(58+16*z)))
    recs = [x for x in recs if "rating" in x]
    return recs

def load(recs):
    URL = os.environ["SUPABASE_URL"].rstrip("/"); KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    H = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
    def rest(method, path, params=None, body=None, prefer=None):
        h = dict(H);
        if prefer: h["Prefer"] = prefer
        r = requests.request(method, f"{URL}/rest/v1/{path}", headers=h, params=params,
                             data=json.dumps(body) if body is not None else None, timeout=120)
        if r.status_code >= 300: raise SystemExit(f"{method} {path} {r.status_code}: {r.text[:300]}")
        return r
    rest("POST","leagues",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",
         body=[dict(slug=LSLUG,name="Italy — Women (Serie A1)",country=COUNTRY,gender=GENDER,tier=1,strength_coefficient=1.0)])
    lid = rest("GET","leagues",params={"select":"id","slug":f"eq.{LSLUG}"}).json()[0]["id"]
    # players (current_club null; current = latest season's position)
    latest = {}
    for x in recs:
        k = x["pslug"]
        if k not in latest or x["season"] > latest[k]["season"]: latest[k] = x
    rest("POST","players",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",
         body=[dict(slug=x["pslug"],full_name=x["name"],position=x["pos"]) for x in latest.values()])
    pid = {p["slug"]:p["id"] for p in rest("GET","players",params={"select":"id,slug","slug":f"in.({','.join(latest)})"}).json()}
    # player_seasons + ratings in batches
    ps = [dict(player_id=pid[x["pslug"]],league_id=lid,season=x["season"],competition="league",
               matches=x["matches"],sets_played=int(round(x["sets"])),attempts=x["attempts"],kills=x["kills"],
               attack_errors=x["aerr"],blocks=x["blocks"],aces=x["aces"],serve_errors=x["serr"],
               receptions=x["recs"],reception_pos=int(round(x["rcp"])),reception_exc=x["rce"],hit_pct=x["hit"],
               points=x["points"]) for x in recs]
    for i in range(0,len(ps),200):
        rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},
             prefer="resolution=merge-duplicates,return=minimal",body=ps[i:i+200])
    rt = [dict(player_id=pid[x["pslug"]],season=x["season"],rating=x["rating"],
               rating_low=max(1,x["rating"]-6),rating_high=min(99,x["rating"]+6),method_version="pos-v1") for x in recs]
    for i in range(0,len(rt),200):
        rest("POST","ratings",params={"on_conflict":"player_id,season"},
             prefer="resolution=merge-duplicates,return=minimal",body=rt[i:i+200])
    print("loaded players", len(latest), "seasons rows", len(ps))

def summary(recs):
    sc = collections.Counter(x["season"] for x in recs)
    pc = collections.Counter(x["pos"] for x in recs if x["season"]=="2026-27")
    top = sorted([x for x in recs if x["season"]=="2026-27"], key=lambda x:-x["rating"])[:6]
    print("rows", len(recs), "by season", dict(sc), "| 2026-27 positions", dict(pc))
    print("top 2026-27:", [(x["name"],x["pos"],x["rating"]) for x in top])

def diag():
    html = get(f"{BASE_W}?TipoStat=2.4&Serie=1&Ruolo=5")
    for m in re.finditer(r'(<select[^>]*>)', html, re.I):
        print("SELECT TAG:", re.sub(r'\s+',' ',m.group(1))[:300])
    # any JS that references the stats page or param-building
    for m in re.finditer(r'(Statistiche_i\.asp[^"\'\s<)]{0,120})', html):
        print("URLREF:", m.group(1))
    for fn in ["TipoStat_onchange","AnnoInizio_onchange","Ruolo_onchange"]:
        m=re.search(re.escape(fn)+r"\(\)\s*\{(.*?)\}", html, re.S)
        if m: print(f"JS {fn}:", re.sub(r"\s+"," ",m.group(1))[:400])
    for m in re.finditer(r"Statistiche_i\.asp\?[^\"'<>]{0,160}", html):
        print("URL2:", m.group(0))

if __name__ == "__main__":
    if "--diag" in sys.argv:
        diag()
    else:
        recs = scrape(); summary(recs)
        if "--dry" not in sys.argv: load(recs)
