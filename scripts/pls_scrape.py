"""PLS platform scraper (plusliga.pl men / tauronliga.pl women) -> Supabase. Runs in Actions.
Server-rendered, no Cloudflare. Per-season player stats from /statsPlayers/tournament_1/{tid}/id/{pid}.html
table T2 (per-match rows) -> sum to season aggregate (incl reception positivity).
Club derived from the common team across a player's match rows. Rating = dp-match-v1 (no position needed).

Env: BASE (www.plusliga.pl), SEED_TID (a current/known tournament id), LSLUG, LNAME, GENDER, MAXSEASONS(=5), MODE(dry|load)
"""
import os, io, re, sys, json, time, statistics, unicodedata, requests, pandas as pd
from collections import defaultdict, Counter

BASE = os.environ["BASE"].rstrip("/")
SEED = os.environ["SEED_TID"]; LSLUG = os.environ["LSLUG"]; LNAME = os.environ["LNAME"]
GENDER = os.environ["GENDER"]; COUNTRY = "PL"; MAXS = int(os.environ.get("MAXSEASONS","5"))
MODE = os.environ.get("MODE","dry")
S = requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64)"
MIN_ATT = 25

def get(u):
    r = S.get(u, timeout=60); r.encoding = r.apparent_encoding or "utf-8"; return r.text
def keyify(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii","ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+","-",s).strip("-").lower()
def pct(x):
    x = str(x).replace("%","").replace(",",".").strip()
    try: return float(x)
    except: return None
def num(x):
    try:
        f = float(x); return 0.0 if f != f else f
    except: return 0.0

def seasons_from(tid):
    html = get(f"https://{BASE}/statsPlayers/tournament_1/{tid}/nocookies/1.html")
    dd = re.findall(r'tournament_1/(\d+)[/.]\S*?["\'][^>]*>\s*(?:Sezon\s*)?(\d{4}/\d{4})', html)
    uniq = {}
    for t,l in dd: uniq.setdefault(l, t)   # label->tid (first wins)
    items = sorted(uniq.items(), key=lambda kv: kv[0], reverse=True)[:MAXS]
    return [(t, l.replace("/","-")[:4]+"-"+l[-2:]) for l,t in items]  # (tid, "2026-27")

def player_ids(tid):
    html = get(f"https://{BASE}/statsPlayers/tournament_1/{tid}/nocookies/1.html")
    out = []
    for m in re.finditer(r'<article class="player-box[^>]*>.*?</article>', html, re.S):
        art = m.group(0)
        pid = re.search(r'/statsPlayers/id/(\d+)', art)
        nm = re.search(r'alt="([^"]{2,60})"', art) or re.search(r'<h3><a[^>]*>([^<]{2,60})', art)
        if pid and nm: out.append((pid.group(1), re.sub(r'\s+'," ",nm.group(1)).strip()))
    return list(dict.fromkeys(out))

def colmap(cols):
    ix = {}
    for i,c in enumerate(cols):
        g = str(c[0]) if isinstance(c,tuple) else str(c)
        s = str(c[1]) if isinstance(c,tuple) else str(c)
        ix[(g,s)] = i
    def find(grp, sub):
        for (g,s),i in ix.items():
            if grp in g and s.strip()==sub: return i
        return None
    return find

def grab(tid, pid):
    html = get(f"https://{BASE}/statsPlayers/tournament_1/{tid}/id/{pid}.html")
    i = html.find("Poz%")                 # uniquely marks the per-match seasonal table (T2)
    if i < 0: return None
    start = html.rfind("<table", 0, i); end = html.find("</table>", i)
    if start < 0 or end < 0: return None
    try:
        tabs = pd.read_html(io.StringIO(html[start:end+8]), decimal=",", thousands=" ")
    except Exception:
        return None
    cand = [t for t in tabs if t.shape[1] >= 20 and t.shape[0] >= 2]
    if not cand: return None
    T = cand[0]; f = colmap(T.columns)
    c = dict(sets=f("Sety","Sety") or f("Unnamed: 1_level_0","Sety"),
             pts=f("Punkty","Suma"), s_sum=f("Zagrywka","Suma"), s_err=f("Zagrywka","Błąd"), ace=f("Zagrywka","As"),
             r_sum=f("Przyjecie","Suma"), r_err=f("Przyjecie","Błąd"), r_poz=f("Przyjecie","Poz%"), r_prf=f("Przyjecie","Perf%"),
             a_sum=f("Atak","Suma"), a_err=f("Atak","Błąd"), a_blk=f("Atak","Blok"), a_pkt=f("Atak","Pkt"), b_pkt=f("Blok","Pkt"))
    agg = defaultdict(float); teams = Counter(); matches = 0
    for row in T.itertuples(index=False):
        v = list(row); label = str(v[0])
        if " - " not in label: continue   # skip Suma / Średnia meczowa
        matches += 1
        for t in label.split(" - "): teams[t.strip()] += 1
        agg["sets"] += num(v[c["sets"]]) if c["sets"] is not None else 0
        agg["pts"] += num(v[c["pts"]]); agg["s_sum"]+=num(v[c["s_sum"]]); agg["s_err"]+=num(v[c["s_err"]]); agg["ace"]+=num(v[c["ace"]])
        rs = num(v[c["r_sum"]]); agg["r_sum"]+=rs; agg["r_err"]+=num(v[c["r_err"]])
        poz = pct(v[c["r_poz"]]) if c["r_poz"] is not None else None
        prf = pct(v[c["r_prf"]]) if c["r_prf"] is not None else None
        if poz is not None: agg["r_pos"] += rs*poz/100.0
        if prf is not None: agg["r_prf"] += rs*prf/100.0
        agg["a_sum"]+=num(v[c["a_sum"]]); agg["a_err"]+=num(v[c["a_err"]]); agg["a_blk"]+=num(v[c["a_blk"]]); agg["a_pkt"]+=num(v[c["a_pkt"]])
        agg["b_pkt"]+=num(v[c["b_pkt"]])
    if matches == 0: return None
    club = teams.most_common(1)[0][0] if teams else None
    return dict(matches=matches, club=club, **agg)

def build():
    seasons = seasons_from(SEED)
    print("SEASONS:", seasons)
    recs = []
    for tid, slabel in seasons:
        pls = player_ids(tid)
        print(f"[{slabel}] tid={tid}: {len(pls)} players")
        for i,(pid,name) in enumerate(pls,1):
            d = None
            for _ in range(3):
                try: d = grab(tid, pid)
                except Exception: d=None
                if d is not None: break
                time.sleep(1)
            if not d: continue
            a_sum=d["a_sum"]
            hit = round((d["a_pkt"]-d["a_err"]-d["a_blk"])/a_sum,3) if a_sum>0 else None
            recs.append(dict(pslug=f"{keyify(name)}-{GENDER}", name=name, season=slabel, club=d["club"],
                matches=int(d["matches"]), sets=int(round(d["sets"])), points=d["pts"],
                attempts=int(a_sum), kills=int(d["a_pkt"]), aerr=int(d["a_err"]), blocks=int(d["b_pkt"]),
                aces=int(d["ace"]), serr=int(d["s_err"]),
                recs=int(d["r_sum"]), rpoz=(round(d["r_pos"]/d["r_sum"]*100,1) if d["r_sum"]>0 else 0.0),
                rprf=(round(d["r_prf"]/d["r_sum"]*100,1) if d["r_sum"]>0 else 0.0),
                hit=hit, att=a_sum))
            if i%50==0: print(f"  ..{i}/{len(pls)}")
    # dp-match-v1 ratings per season
    for slabel in set(x["season"] for x in recs):
        elig = [x for x in recs if x["season"]==slabel and x["att"]>=MIN_ATT]
        if len(elig) < 5:
            for x in elig: x["rating"]=65
            continue
        def ms(v): m=statistics.mean(v); return m,(statistics.pstdev(v) or 1.0)
        mh=ms([x["hit"] or 0 for x in elig]); mp=ms([x["points"]/(x["sets"] or 1) for x in elig])
        mb=ms([x["blocks"]/(x["sets"] or 1) for x in elig]); ma=ms([x["aces"]/(x["sets"] or 1) for x in elig])
        for x in elig:
            z=(0.45*(((x["hit"] or 0)-mh[0])/mh[1]) + 0.35*((x["points"]/(x["sets"] or 1)-mp[0])/mp[1])
               + 0.12*((x["blocks"]/(x["sets"] or 1)-mb[0])/mb[1]) + 0.08*((x["aces"]/(x["sets"] or 1)-ma[0])/ma[1]))
            x["rating"]=max(1,min(99,round(50+15*z)))
    recs = [x for x in recs if "rating" in x]
    return recs

def summary(recs):
    from collections import Counter as C
    sc = C(x["season"] for x in recs)
    top = sorted([x for x in recs if x.get("rating")], key=lambda x:-x["rating"])[:8]
    print(LSLUG, "rated rows", len(recs), "by season", dict(sc))
    print("top:", [(x["name"],x["club"],x["rating"],x["hit"]) for x in top])

def load(recs):
    URL=os.environ["SUPABASE_URL"].rstrip("/"); KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    H={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json"}
    def rest(m,p,params=None,body=None,prefer=None):
        h=dict(H); h.update({"Prefer":prefer} if prefer else {})
        r=requests.request(m,f"{URL}/rest/v1/{p}",headers=h,params=params,data=json.dumps(body) if body is not None else None,timeout=120)
        if r.status_code>=300: raise SystemExit(f"{m} {p} {r.status_code}: {r.text[:300]}")
        return r
    rest("POST","leagues",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",
         body=[dict(slug=LSLUG,name=LNAME,country=COUNTRY,gender=GENDER,tier=1,strength_coefficient=1.0)])
    lid=rest("GET","leagues",params={"select":"id","slug":f"eq.{LSLUG}"}).json()[0]["id"]
    # clubs
    clubs={x["club"] for x in recs if x["club"]}
    cslug={c:f"{LSLUG}-{keyify(c)}" for c in clubs}
    if clubs:
        cbody={}  # dedupe by slug (two name variants can share a slug)
        for c in clubs: cbody[cslug[c]]=dict(slug=cslug[c],name=c,country=COUNTRY,league_id=lid)
        rest("POST","clubs",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",
             body=list(cbody.values()))
    cid={r["slug"]:r["id"] for r in rest("GET","clubs",params={"select":"id,slug","slug":f"in.({','.join(cslug.values())})"}).json()} if clubs else {}
    # players (current club from latest season)
    latest={}
    for x in recs:
        if x["pslug"] not in latest or x["season"]>latest[x["pslug"]]["season"]: latest[x["pslug"]]=x
    rest("POST","players",params={"on_conflict":"slug"},prefer="resolution=merge-duplicates,return=minimal",
         body=[dict(slug=x["pslug"],full_name=x["name"],current_club_id=cid.get(cslug.get(x["club"]))) for x in latest.values()])
    allslugs=list(latest.keys()); pid={}
    for i in range(0,len(allslugs),150):
        for r in rest("GET","players",params={"select":"id,slug","slug":f"in.({','.join(allslugs[i:i+150])})"}).json(): pid[r["slug"]]=r["id"]
    ps=[dict(player_id=pid[x["pslug"]],league_id=lid,club_id=cid.get(cslug.get(x["club"])),season=x["season"],competition="league",
             matches=x["matches"],sets_played=x["sets"],attempts=x["attempts"],kills=x["kills"],attack_errors=x["aerr"],
             blocks=x["blocks"],aces=x["aces"],serve_errors=x["serr"],receptions=x["recs"],reception_pos=(round(x["rpoz"]/100.0,4) if x["rpoz"] is not None else None),
             reception_exc=(round(x["rprf"]/100.0,4) if x["rprf"] is not None else None),hit_pct=x["hit"],points=x["points"]) for x in recs]
    rest("DELETE","player_seasons",params={"league_id":f"eq.{lid}"},prefer="return=minimal")
    for i in range(0,len(ps),300):
        rest("POST","player_seasons",params={"on_conflict":"player_id,league_id,season"},prefer="resolution=merge-duplicates,return=minimal",body=ps[i:i+300])
    rt=[dict(player_id=pid[x["pslug"]],season=x["season"],rating=x["rating"],rating_low=max(1,x["rating"]-5),rating_high=min(99,x["rating"]+5),method_version="dp-match-v1") for x in recs]
    for i in range(0,len(rt),300):
        rest("POST","ratings",params={"on_conflict":"player_id,season"},prefer="resolution=merge-duplicates,return=minimal",body=rt[i:i+300])
    print("loaded",LSLUG,"players",len(latest),"rows",len(ps),"clubs",len(clubs))

if __name__ == "__main__":
    recs = build(); summary(recs)
    if MODE == "load": load(recs)
