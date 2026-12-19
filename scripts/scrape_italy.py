"""Italy Lega Volley stats (legacy ASP / WordPress-fronted, server-rendered). Runs in GitHub Actions.
Women: ww5.legavolleyfemminile.it/Statistiche_i.asp  -> it-a1-women
Men:   www.legavolley.it/statistiche/ (SuperLega)     -> it-superlega-men
Params: TipoStat=2.4 (player summary), Serie=1 (top div), Ruolo (position), AnnoInizio/AnnoFine (season year).
Scrape per Ruolo x season; parse full stats incl reception; pos-v1; load.
Flags: --men (men's SuperLega; default women) | --diag | --dry | (none)=load
Club not in this view -> loaded null, backfilled later from roster pages.
"""
import sys, os, re, io, json, statistics, unicodedata, collections
import requests
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
MEN = "--men" in sys.argv
if MEN:
    BASE   = "https://www.legavolley.it/statistiche/"
    LSLUG, GENDER, LNAME = "it-superlega-men", "men", "Italy — Men (SuperLega)"
else:
    BASE   = "https://ww5.legavolleyfemminile.it/Statistiche_i.asp"
    LSLUG, GENDER, LNAME = "it-a1-women", "women", "Italy — Women (Serie A1)"
COUNTRY = "IT"
ROLES = {5: "OPP", 1: "MB", 2: "L", 3: "S", 4: "OH", 6: "OPP"}  # confirmed women; men checked via --diag
SEASONS = {2026: "2026-27", 2025: "2025-26", 2024: "2024-25", 2023: "2023-24", 2022: "2022-23"}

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
        f = float(x); return 0.0 if (f != f) else f
    except: return 0.0
def url_for(rid, yr):
    sep = "&" if "?" in BASE else "?"
    return f"{BASE}{sep}TipoStat=2.4&Serie=1&Ruolo={rid}&AnnoInizio={yr}&AnnoFine={yr}"
def get(url):
    r = requests.get(url, headers=UA, timeout=60); r.encoding = r.apparent_encoding or "utf-8"
    return r.text

def colidx(cols, grp, sub):
    """Positional index of the column whose top-group contains grp and subheader == sub."""
    for i, c in enumerate(cols):
        g = str(c[0]) if isinstance(c, tuple) else str(c)
        s = str(c[1]) if isinstance(c, tuple) else str(c)
        if grp in g and s.strip() == sub: return i
    return None

def scrape():
    recs = []
    for yr, slabel in SEASONS.items():
        for rid, pos in ROLES.items():
            try:
                tabs = pd.read_html(io.StringIO(get(url_for(rid, yr))), decimal=",", thousands=".")
            except Exception:
                continue
            big = max(tabs, key=lambda t: t.shape[0]*t.shape[1]) if tabs else None
            if big is None or big.shape[1] < 20: continue
            C = big.columns
            ix = dict(mat=colidx(C,"Part. Gioc.","Part. Gioc."), set=colidx(C,"Set Gioc.","Set Gioc."),
                      pts=colidx(C,"PUNTI","Tot"), ace=colidx(C,"BATTUTA","Ace"), serr=colidx(C,"BATTUTA","Err."),
                      rtot=colidx(C,"RICEZIONE","Tot"), rerr=colidx(C,"RICEZIONE","Err."),
                      rneg=colidx(C,"RICEZIONE","Neg."), rpct=colidx(C,"RICEZIONE","Prf. %"),
                      atot=colidx(C,"ATTACCO","Tot"), aerr=colidx(C,"ATTACCO","Err."),
                      akil=colidx(C,"ATTACCO","Prf."), blk=colidx(C,"MURO","Prf."))
            if ix["mat"] is None or ix["atot"] is None: continue   # unexpected layout
            def g(v, key): return num(v[ix[key]]) if ix[key] is not None else 0.0
            for row in big.itertuples(index=False):
                v = list(row)
                name = str(v[0]).strip()
                if not name or name.lower().startswith("atleta"): continue
                matches, sets_, points = g(v,"mat"), g(v,"set"), g(v,"pts")
                if sets_ < 1: continue
                aces, serr = g(v,"ace"), g(v,"serr")
                recs_, rerr, neg = g(v,"rtot"), g(v,"rerr"), g(v,"rneg")
                a_att, aerr, kills = g(v,"atot"), g(v,"aerr"), g(v,"akil")
                blkpts = g(v,"blk"); rce_val = g(v,"rpct")
                rcv = ((recs_-rerr-neg)/recs_*100) if recs_ > 0 else None
                eff = ((kills-aerr)/a_att) if a_att > 0 else None
                recs.append(dict(
                    pslug=f"{keyify(name)}-{GENDER}", name=name, pos=pos, season=slabel,
                    sets=sets_, matches=int(matches), attempts=int(a_att), kills=int(kills),
                    aerr=int(aerr), blocks=int(blkpts), aces=int(aces), serr=int(serr),
                    recs=int(recs_), rcp=(round(rcv,1) if rcv is not None else 0.0),
                    rce=rce_val, hit=(round(eff,3) if eff is not None else None),
                    points=int(points),
                    atk=kills/sets_, blk=blkpts/sets_, srv=aces/sets_, rvol=recs_/sets_,
                    eff=eff, rcv=rcv))
    best = {}
    for x in recs:
        k = (x["pslug"], x["season"])
        if k not in best or x["sets"] > best[k]["sets"]: best[k] = x
    recs = list(best.values())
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
    return [x for x in recs if "rating" in x]

def load(recs):
    URL = os.environ["SUPABASE_URL"].rstrip("/"); KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    H = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
    def rest(method, path, params=None, body=None, prefer=None):
        h = dict(H)
        if prefer: h["Prefer"] = prefer
        r = requests.request(method, f"{URL}/rest/v1/{path}", headers=h, params=params,
                             data=json.dumps(body) if body is not None else None, timeout=120)
        if r.status_code >= 300: raise SystemExit(f"{method} {path} {r.status_code}: {r.text[:300]}")
        return r
    rest("POST","leagues",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",
         body=[dict(slug=LSLUG,name=LNAME,country=COUNTRY,gender=GENDER,tier=1,strength_coefficient=1.0)])
    lid = rest("GET","leagues",params={"select":"id","slug":f"eq.{LSLUG}"}).json()[0]["id"]
    latest = {}
    for x in recs:
        k = x["pslug"]
        if k not in latest or x["season"] > latest[k]["season"]: latest[k] = x
    rest("POST","players",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",
         body=[dict(slug=x["pslug"],full_name=x["name"],position=x["pos"]) for x in latest.values()])
    pid = {p["slug"]:p["id"] for p in rest("GET","players",params={"select":"id,slug","slug":f"in.({','.join(latest)})"}).json()}
    ps = [dict(player_id=pid[x["pslug"]],league_id=lid,season=x["season"],competition="league",
               matches=x["matches"],sets_played=int(round(x["sets"])),attempts=x["attempts"],kills=x["kills"],
               attack_errors=x["aerr"],blocks=x["blocks"],aces=x["aces"],serve_errors=x["serr"],
               receptions=x["recs"],reception_pos=(round(x["rcp"]/100.0,4) if x["rcp"] is not None else None),reception_exc=(round(x["rce"]/100.0,4) if x["rce"] is not None else None),hit_pct=x["hit"],
               points=x["points"]) for x in recs]
    for i in range(0,len(ps),200):
        rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},
             prefer="resolution=merge-duplicates,return=minimal",body=ps[i:i+200])
    rt = [dict(player_id=pid[x["pslug"]],season=x["season"],rating=x["rating"],
               rating_low=max(1,x["rating"]-6),rating_high=min(99,x["rating"]+6),method_version="pos-v1") for x in recs]
    for i in range(0,len(rt),200):
        rest("POST","ratings",params={"on_conflict":"player_id,season"},
             prefer="resolution=merge-duplicates,return=minimal",body=rt[i:i+200])
    print("loaded", LSLUG, "players", len(latest), "seasons rows", len(ps))

def summary(recs):
    sc = collections.Counter(x["season"] for x in recs)
    pc = collections.Counter(x["pos"] for x in recs if x["season"]=="2026-27")
    top = sorted([x for x in recs if x["season"]=="2026-27"], key=lambda x:-x["rating"])[:8]
    print(LSLUG, "rows", len(recs), "by season", dict(sc), "| 2026-27 positions", dict(pc))
    print("top 2026-27:", [(x["name"],x["pos"],x["rating"]) for x in top])

def diag():
    html = get(url_for(5, 2025))
    print("LEN", len(html), "url", url_for(5,2025))
    for m in re.finditer(r'(<select[^>]*>)(.*?)</select>', html, re.S|re.I):
        tag = re.sub(r'\s+',' ',m.group(1))[:120]
        opts = re.findall(r'<option[^>]*value="?([^">]*)"?[^>]*>\s*([^<]{0,22})', m.group(2), re.I)
        print("SELECT", tag, "opts[:8]", opts[:8])
    try:
        tabs = pd.read_html(io.StringIO(html), decimal=",", thousands=".")
        print("ntables", len(tabs))
        if tabs:
            big = max(tabs, key=lambda t: t.shape[0]*t.shape[1])
            print("big", big.shape, "cols", [str(c) for c in big.columns][:5], "...tail", [str(c) for c in big.columns][-4:])
            print(big.head(2).to_string()[:900])
    except Exception as e:
        print("read_html fail:", str(e)[:150])
        i = html.lower().find("ricezione")
        print("ricezione ctx:", html[max(0,i-100):i+300] if i>=0 else "NONE; first 400:", html[:400])

def parse_squadra(html):
    m = re.search(r'<select[^>]*id="Squadra"[^>]*>(.*?)</select>', html, re.S|re.I)
    if not m: return []
    out = []
    for code, name in re.findall(r'<option[^>]*value="?([^">]*)"?[^>]*>\s*([^<]{0,40})', m.group(1), re.I):
        code = code.strip(); name = re.sub(r'\s+',' ',name).strip()
        if code and code != "0" and name: out.append((code, name))
    return out

def club_players(html):
    try:
        tabs = pd.read_html(io.StringIO(html), decimal=",", thousands=".")
    except Exception:
        return []
    if not tabs: return []
    big = max(tabs, key=lambda t: t.shape[0]*t.shape[1])
    names = []
    for row in big.itertuples(index=False):
        nm = re.sub(r'\s+\d+$','',str(row[0])).strip()
        if nm and not nm.lower().startswith(("atleta","total","nan")) and " " in nm:
            names.append(nm)
    return names

def clubs():
    URL = os.environ["SUPABASE_URL"].rstrip("/"); KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    H = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
    def rest(method, path, params=None, body=None, prefer=None):
        h = dict(H)
        if prefer: h["Prefer"] = prefer
        r = requests.request(method, f"{URL}/rest/v1/{path}", headers=h, params=params,
                             data=json.dumps(body) if body is not None else None, timeout=120)
        if r.status_code >= 300: raise SystemExit(f"{method} {path} {r.status_code}: {r.text[:300]}")
        return r
    sep = "&" if "?" in BASE else "?"
    lid = rest("GET","leagues",params={"select":"id","slug":f"eq.{LSLUG}"}).json()[0]["id"]
    # (season -> {pslug: code}) and code -> name (latest season label wins)
    seasonmap = {}; code_name = {}
    for yr, slabel in SEASONS.items():
        base = get(f"{BASE}{sep}TipoStat=1.1&Serie=1&AnnoInizio={yr}&AnnoFine={yr}")
        opts = parse_squadra(base)
        pm = {}
        for code, name in opts:
            code_name[code] = name  # later seasons overwrite -> but we iterate newest first in dict? ensure newest wins below
            html = get(f"{BASE}{sep}TipoStat=1.1&Serie=1&Squadra={code}&AnnoInizio={yr}&AnnoFine={yr}")
            for nm in club_players(html):
                pm[f"{keyify(nm)}-{GENDER}"] = code
        seasonmap[slabel] = pm
        print(f"{slabel}: {len(opts)} clubs, {len(pm)} player-club links")
    # prefer the most recent season's label as the club display name
    for yr in sorted(SEASONS):  # ascending so newest applied last
        base = get(f"{BASE}{sep}TipoStat=1.1&Serie=1&AnnoInizio={yr}&AnnoFine={yr}")
        for code, name in parse_squadra(base): code_name[code] = name
    # upsert clubs (slug from stable code)
    cslug = {code: f"{LSLUG}-{keyify(code)}" for code in code_name}
    rest("POST","clubs",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",
         body=[dict(slug=cslug[c],name=code_name[c],league_id=lid,country=COUNTRY) for c in code_name])
    cid = {r["slug"]: r["id"] for r in rest("GET","clubs",
           params={"select":"id,slug","slug":f"in.({','.join(cslug.values())})"}).json()}
    # player_id by slug (chunked)
    allslugs = sorted({ps for pm in seasonmap.values() for ps in pm})
    pid = {}
    for i in range(0,len(allslugs),150):
        chunk = allslugs[i:i+150]
        for r in rest("GET","players",params={"select":"id,slug","slug":f"in.({','.join(chunk)})"}).json():
            pid[r["slug"]] = r["id"]
    # PATCH player_seasons.club_id per (season, code)
    npatched = 0
    for slabel, pm in seasonmap.items():
        bycode = collections.defaultdict(list)
        for ps, code in pm.items():
            if ps in pid and code in cslug and cslug[code] in cid:
                bycode[code].append(pid[ps])
        for code, ids in bycode.items():
            for i in range(0,len(ids),100):
                rest("PATCH","player_seasons",
                     params={"league_id":f"eq.{lid}","season":f"eq.{slabel}","player_id":f"in.({','.join(ids[i:i+100])})"},
                     prefer="return=minimal", body={"club_id":cid[cslug[code]]})
                npatched += len(ids[i:i+100])
    # current_club_id from latest season each player appears in
    latest_code = {}
    for slabel in sorted(seasonmap):  # ascending -> newest last wins
        for ps, code in seasonmap[slabel].items(): latest_code[ps] = code
    bycur = collections.defaultdict(list)
    for ps, code in latest_code.items():
        if ps in pid and code in cslug and cslug[code] in cid: bycur[code].append(pid[ps])
    for code, ids in bycur.items():
        for i in range(0,len(ids),100):
            rest("PATCH","players",params={"id":f"in.({','.join(ids[i:i+100])})"},
                 prefer="return=minimal", body={"current_club_id":cid[cslug[code]]})
    print(f"clubs upserted {len(cid)}, player_seasons club links {npatched}, current_club set for {len(latest_code)} players")

def clubs_diag():
    sep = "&" if "?" in BASE else "?"
    html = get(f"{BASE}{sep}TipoStat=1.1&Serie=1&AnnoInizio=2026&AnnoFine=2026")
    print("LEN", len(html))
    for m in re.finditer(r'(<select[^>]*>)(.*?)</select>', html, re.S|re.I):
        tag = re.sub(r'\s+',' ',m.group(1))[:110]
        opts = re.findall(r'<option[^>]*value="?([^">]*)"?[^>]*>\s*([^<]{0,28})', m.group(2), re.I)
        print("SELECT", tag, "n=", len(opts), "opts[:6]", opts[:6])

if __name__ == "__main__":
    if "--clubs" in sys.argv:
        clubs()
    elif "--clubsdiag" in sys.argv:
        clubs_diag()
    elif "--diag" in sys.argv:
        diag()
    else:
        recs = scrape(); summary(recs)
        if "--dry" not in sys.argv: load(recs)
