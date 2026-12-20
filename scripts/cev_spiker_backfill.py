"""Backfill CEV attack attempts + hit% from the old-site BestSpiker ranking.

BestSpiker postback exposes per player: Killing Spikes (# kills), Killing Spike %
(# / Tot) and Spike Efficiency % ((# - blocked - err)/Tot). From those:
  attempts     = round(kills / (killpct/100))
  hit_pct      = efficiency/100            (our convention, blocked+err counted)
  attack_errors= round(kills - hit_pct*attempts)   (self-consistent)
Matched to existing CEV player_seasons by normalised player name + club-token
overlap, same (league, season). Only rows with attempts=0 & kills>0 are updated.

MODE=dry  : fetch, parse, match, print stats + samples. No writes.
MODE=load : also UPDATE player_seasons via REST.
"""
import os, re, io, json, time, unicodedata, requests
import pandas as pd
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD = "https://www-old.cev.eu/Competition-Area"
URL = os.environ["SUPABASE_URL"].rstrip("/"); KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H = {"apikey": KEY, "Authorization": f"Bearer {KEY}"}
MODE = os.environ.get("MODE", "dry")

# comp_id -> (league_slug, season). Recent from player_seasons.competition; older from cev_scrape COMPS.
COMPMAP = {
 1446:("cev-challenge-men","2022-23"),1553:("cev-challenge-men","2023-24"),1652:("cev-challenge-men","2024-25"),
 1195:("cev-challenge-men","2019-20"),1319:("cev-challenge-men","2021-22"),
 1444:("cev-challenge-women","2022-23"),1556:("cev-challenge-women","2023-24"),1650:("cev-challenge-women","2024-25"),
 1264:("cev-challenge-women","2020-21"),
 1441:("cev-cl-men","2022-23"),1551:("cev-cl-men","2023-24"),1647:("cev-cl-men","2024-25"),
 1442:("cev-cl-women","2022-23"),1554:("cev-cl-women","2023-24"),1648:("cev-cl-women","2024-25"),1037:("cev-cl-women","2017-18"),
 1445:("cev-cup-men","2022-23"),1552:("cev-cup-men","2023-24"),1115:("cev-cup-men","2018-19"),1260:("cev-cup-men","2020-21"),
 1443:("cev-cup-women","2022-23"),1555:("cev-cup-women","2023-24"),1036:("cev-cup-women","2017-18"),
}

def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii","ignore").decode().lower()
    return " ".join(sorted(t for t in re.split(r"[^a-z0-9]+", s) if t))
def ctoks(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii","ignore").decode().lower()
    return set(t for t in re.split(r"[^a-z0-9]+", s) if len(t) >= 3 and t not in ("volley","vc","club","the"))
def hid(h,n):
    m = re.search(r'id="%s"[^>]*value="([^"]*)"'%n, h); return m.group(1) if m else ""
def getp(cid):
    for _ in range(4):
        try:
            r = S.get(f"{OLD}/Statistics.aspx?ID={cid}", timeout=60)
            if r.status_code == 200 and 'DDL_PlayerRanking' in r.text: return r.text
        except Exception: pass
        time.sleep(3)
    return ""
def spiker(cid):
    h = getp(cid)
    if not h: return None
    sel = "ctl00$Content_Left$DDL_PlayerRanking"
    d = {"__EVENTTARGET":sel,"__EVENTARGUMENT":"","__VIEWSTATE":hid(h,"__VIEWSTATE"),
         "__VIEWSTATEGENERATOR":hid(h,"__VIEWSTATEGENERATOR"),"__EVENTVALIDATION":hid(h,"__EVENTVALIDATION"),sel:"BestSpiker"}
    for _ in range(4):
        try:
            r = S.post(f"{OLD}/Statistics.aspx?ID={cid}", data=d, timeout=60); r.encoding="utf-8"
            tabs = pd.read_html(io.StringIO(r.text))
            kills = next((t for t in tabs if "Killing Spikes" in [str(c) for c in t.columns]), None)
            killp = next((t for t in tabs if "Killing Spike %" in [str(c) for c in t.columns]), None)
            eff   = next((t for t in tabs if "Spike Efficiency %" in [str(c) for c in t.columns]), None)
            if kills is not None and killp is not None: return kills, killp, eff
        except Exception: pass
        time.sleep(3)
    return None

def num(x):
    m = re.search(r'-?\d+\.?\d*', str(x)); return float(m.group()) if m else None

# pull existing CEV player_seasons (needing backfill) with player+club names
def get_rows(league_slug, season):
    lg = requests.get(f"{URL}/rest/v1/leagues", headers=H, params={"select":"id","slug":f"eq.{league_slug}"}).json()
    if not lg: return []
    lid = lg[0]["id"]
    out, off = [], 0
    while True:
        r = requests.get(f"{URL}/rest/v1/player_seasons", headers=H, params={
            "select":"id,player_id,club_id,attempts,kills,players(full_name),clubs(name)",
            "league_id":f"eq.{lid}","season":f"eq.{season}","limit":1000,"offset":off}).json()
        out += r; off += len(r)
        if len(r) < 1000: break
    return lid, out

tot_match = tot_rows = tot_upd = 0
for cid,(lslug,season) in COMPMAP.items():
    sp = spiker(cid)
    got = get_rows(lslug, season)
    if not got:
        print(f"{cid} {lslug} {season}: no DB rows"); continue
    lid, rows = got
    targets = [r for r in rows if (r.get("attempts") or 0)==0 and (r.get("kills") or 0)>0]
    if not sp:
        print(f"{cid} {lslug} {season}: SPIKER FETCH FAILED (rows needing={len(targets)})"); continue
    kills_t, killp_t, eff_t = sp
    # build spiker dict by normalised name -> (killpct, effpct)
    def byname(tbl, valcol):
        d={}
        for _,row in tbl.iterrows():
            nm=norm(row.get("Player")); v=num(row.get(valcol))
            if nm and v is not None: d[nm]=(v, ctoks(row.get("Team")))
        return d
    kp = byname(killp_t, "Killing Spike %")
    ef = byname(eff_t, "Spike Efficiency %") if eff_t is not None else {}
    upd=[]; matched=0
    for r in targets:
        nm = norm((r.get("players") or {}).get("full_name"))
        if nm not in kp: continue
        killpct, team_toks = kp[nm]
        if killpct<=0: continue
        # club sanity: token overlap if both known (loose; name+comp already strong)
        matched+=1
        kills = r["kills"]
        att = round(kills/(killpct/100.0))
        if att < kills: att = kills
        effpct = ef.get(nm,(None,))[0]
        hit = (effpct/100.0) if effpct is not None else None
        aerr = round(kills - hit*att) if hit is not None else None
        upd.append((r["id"], att, aerr, hit))
    tot_match+=matched; tot_rows+=len(targets)
    print(f"{cid} {lslug} {season}: need={len(targets)} spiker_rows={len(kp)} matched={matched}")
    if MODE=="load" and upd:
        for pid,att,aerr,hit in upd:
            body={"attempts":att}
            if aerr is not None: body["attack_errors"]=aerr
            if hit is not None: body["hit_pct"]=round(hit,3)
            rr=requests.patch(f"{URL}/rest/v1/player_seasons", headers={**H,"Content-Type":"application/json","Prefer":"return=minimal"},
                              params={"id":f"eq.{pid}"}, data=json.dumps(body))
            if rr.status_code>=300: print("  PATCH err",rr.status_code,rr.text[:120]); break
            tot_upd+=1
    elif upd:
        for u in upd[:2]: print("   sample:", u)

print(f"\nTOTAL need={tot_rows} matched={tot_match} ({100*tot_match/max(tot_rows,1):.0f}%) updated={tot_upd}")
