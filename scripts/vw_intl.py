"""Volleyball World international-competition scraper.
enumerate: list competitions + tournamentNo + whether digs are populated (international).
scrape: page all 7 categories for given tournamentNos, merge per player -> data/vw_intl.json
Env: MODE(enumerate|scrape), TNOS (comma list for scrape)
"""
import os, re, json, time, requests
UA={"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36","Accept-Language":"en"}
BASE="https://www.volleyballworld.com"
API=f"{BASE}/backend-api/api/trpc/competitionPlayerStatLeaderboard"
CATS=["best-scorers","best-attackers","best-blockers","best-servers","best-receivers","best-diggers","best-setters"]

def lead(tno,cat,cursor=None):
    inp={"discipline":"volleyball","tournamentNo":tno,"category":cat,"direction":"forward"}
    if cursor is not None: inp["cursor"]=cursor
    for _ in range(3):
        try:
            r=requests.get(API,params={"input":json.dumps(inp,separators=(",",":"))},headers=UA,timeout=60)
            return r.json()["result"]["data"]
        except Exception: time.sleep(2)
    return {"rows":[],"nextCursor":None}

def all_rows(tno,cat):
    rows=[]; cur=None; seen=set()
    while True:
        d=lead(tno,cat,cur); rows+=d.get("rows",[])
        nc=d.get("nextCursor")
        if nc is None or nc in seen: break
        seen.add(nc); cur=nc
        if len(seen)>60: break
    return rows

def enumerate_comps():
    # strategy 1: scan a tournamentNo range, flag comps with real digs (international)
    found=[]
    for tno in range(1700, 1800):
        d=lead(tno,"best-diggers")
        rows=d.get("rows",[])
        if not rows: continue
        nz=sum(1 for r in rows if r["metrics"].get("digs"))
        countries=set(r.get("countryName") or "" for r in rows[:10])
        is_natl = all(c for c in countries) and len(countries)>1
        teams=sorted(set(r["team"]["name"] for r in rows[:6]))
        tag="DIGS" if nz else "    "
        kind="NATL" if is_natl else "club"
        if nz: found.append({"tournamentNo":tno,"digs_nonzero":nz,"rows":len(rows),"kind":kind,"teams":teams[:4]})
        if rows: print(f"{tag} tno={tno} digs={nz:>2}/{len(rows):<3} {kind} teams={teams[:3]}")
    os.makedirs("data",exist_ok=True); json.dump(found,open("data/vw_comps.json","w"))
    print("\nINTERNATIONAL (digs) tnos:",[f['tournamentNo'] for f in found])
    return

def _old_enumerate_comps():
    slugs=set()
    for path in ["/volleyball/competitions","/volleyball","/en/volleyball/competitions"]:
        try:
            h=requests.get(BASE+path,headers=UA,timeout=60).text
            slugs|=set(re.findall(r'/volleyball/competitions/([a-z0-9\-]+)"',h))
        except Exception: pass
    slugs={s for s in slugs if s not in ("",)}
    print("slugs found:",len(slugs))
    out=[]
    for slug in sorted(slugs):
        try:
            h=requests.get(f"{BASE}/volleyball/competitions/{slug}/player-statistics",headers=UA,timeout=50).text
            nos=sorted(set(int(x) for x in re.findall(r'tournamentNo..?:(\d+)',h)),reverse=True)
            if not nos: continue
            tno=nos[0]
            d=lead(tno,"best-diggers")
            nz=sum(1 for r in d.get("rows",[]) if r["metrics"].get("digs"))
            t=re.search(r'<title>([^<]+)',h); title=(t.group(1)[:55] if t else "")
            out.append({"slug":slug,"tournamentNo":tno,"digs_nonzero":nz,"rows":len(d.get("rows",[])),"title":title})
            print(f"{'DIGS' if nz else '    '} {slug:42} tno={tno} digs={nz}/{len(d.get('rows',[]))}  {title}")
        except Exception as e: print("ERR",slug,str(e)[:40])
    os.makedirs("data",exist_ok=True); json.dump(out,open("data/vw_comps.json","w"))
    print("\nINTERNATIONAL (digs present):",[o['slug'] for o in out if o['digs_nonzero']])


def scrape():
    tnos=[int(x) for x in os.environ.get("TNOS","").split(",") if x.strip()]
    out=[]
    for tno in tnos:
        players={}
        for cat in CATS:
            for r in all_rows(tno,cat):
                no=r["player"]["no"]
                p=players.setdefault(no,{"tno":tno,"no":no,"firstName":r["player"].get("firstName"),
                    "lastName":r["player"].get("lastName"),"country":r.get("countryName"),
                    "team":r["team"].get("name"),"teamCode":r["team"].get("code"),"matches":r.get("matchesPlayed"),"cats":{}})
                p["cats"][cat]=r["metrics"]
        out+=list(players.values())
        print(f"tno {tno}: {len(players)} players")
    os.makedirs("data",exist_ok=True); json.dump(out,open("data/vw_intl.json","w"))
    print("TOTAL player-comp rows:",len(out))

if __name__=="__main__":
    mode=os.environ.get("MODE","enumerate")
    if mode=="enumerate": enumerate_comps()
    elif mode=="scrape": scrape()
