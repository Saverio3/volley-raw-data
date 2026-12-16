"""Scrape OFFICIAL current squads from DataProject team pages — the authoritative
source of truth for 'who plays for which club this season' and each player's position.

For every competition-season in config.json (or --only keys):
  1. CompetitionHome.aspx?ID=<cid>  -> list of TeamID + team name
  2. CompetitionTeamDetails.aspx?TeamID=<t>&ID=<cid> -> that team's roster (player + role)
Writes data/rosters/<fed>__<cid>__<season>.csv with one row per (team, player).

This is deliberately separate from the stat export (which has NO team column for women).
load_clean.py uses these files to map club + position correctly.
"""
import json, os, re, csv, argparse, unicodedata
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--only", nargs="*", help="limit to these <country>-<gender> keys")
ap.add_argument("--latest", action="store_true", help="only most recent season per competition")
ap.add_argument("--diag", action="store_true", help="dump page-structure signals for the first comp/team of each key")
args = ap.parse_args()

HOME_DIAG = """() => ({
  teamDetails: document.querySelectorAll('a[href*="CompetitionTeamDetails"]').length,
  teamAnchorsAny: document.querySelectorAll('a[href*="Team"]').length,
  allAnchors: document.querySelectorAll('a').length,
  sampleTeamHrefs: [...document.querySelectorAll('a')].map(a=>a.getAttribute('href')).filter(h=>h&&/team/i.test(h)).slice(0,6),
})"""
TEAM_DIAG = """() => ({
  teamPlayerImgs: document.querySelectorAll('img[src*="TeamPlayer"]').length,
  allImgs: document.querySelectorAll('img').length,
  playerDetail: document.querySelectorAll('a[href*="PlayerDetails"]').length,
  sampleImgSrc: [...document.querySelectorAll('img')].map(i=>i.getAttribute('src')).filter(Boolean).slice(0,10),
  textSample: (document.body.innerText||'').replace(/\\s+/g,' ').slice(0,500),
})"""

cfg = {k: v for k, v in json.load(open("config.json")).items() if not k.startswith("_")}
BADNAME = re.compile(r"league|championship|volley\s|women|men\b|serie|liga|division|\d{4}", re.I)

def nkey(s):
    # accent-stripped, lowercased, sorted tokens -> order/case/accents don't matter when matching
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    toks = re.findall(r"[a-z]+", s.lower())
    return " ".join(sorted(toks))

# DataProject role strings (many languages) -> our codes. Also used to cut the name off the
# roster row (name sits before the position word). Keep multi-word keys for longest-match.
ROLE = {
    "libero": "L", "líbero": "L", "liberó": "L",
    "setter": "S", "palleggiatore": "S", "palleggiatrice": "S", "nahrávač": "S", "nahrávačka": "S",
    "colocador": "S", "colocadora": "S", "legger": "S", "zuspieler": "S", "feladó": "S", "rozehrávač": "S",
    "opposite": "OPP", "opposto": "OPP", "opposta": "OPP", "diagonale": "OPP", "diagonal": "OPP",
    "univerzální": "OPP", "univerzal": "OPP", "opuesto": "OPP", "opuesta": "OPP", "átló": "OPP",
    "wing-spiker": "OH", "wing spiker": "OH", "outside hitter": "OH", "outside": "OH",
    "schiacciatore": "OH", "schiacciatrice": "OH", "spiker": "OH", "smečař": "OH", "smečařka": "OH",
    "receptor": "OH", "receptora": "OH", "punta": "OH", "kant": "OH", "außen": "OH", "aussen": "OH",
    "ütő": "OH", "band": "OH",
    "middle-blocker": "MB", "middle blocker": "MB", "middle": "MB", "centrale": "MB", "central": "MB",
    "blokař": "MB", "blokařka": "MB", "midtblokker": "MB", "mitte": "MB", "blocker": "MB", "center": "MB",
    "opplegger": "S",
    # Portuguese (Brazil)
    "levantador": "S", "levantadora": "S", "oposto": "OPP", "oposta": "OPP", "ponteiro": "OH",
    "ponteira": "OH", "líbero": "L", "centralo": "MB",
    # Swedish / Finnish / Slovak / French (table-layout federations)
    "spelfördelare": "S", "passare": "S", "passari": "S", "yleispelaaja": "OPP", "keskitorjuja": "MB",
    "hakkuri": "OPP", "pistemies": "OH", "univerzál": "OPP", "smečiar": "OH", "smečiarka": "OH",
    "blokár": "MB", "blokárka": "MB", "passeur": "S", "passeuse": "S", "pointu": "OPP", "pointue": "OPP",
    "réceptionneur": "OH", "réceptionneuse": "OH", "libéro": "L", "diagonaal": "OPP",
}
# longest keys first so "middle blocker" matches before "middle", etc.
ROLE_KEYS = sorted(ROLE, key=len, reverse=True)
def map_role(txt):
    t = (txt or "").strip().lower()
    for k in ROLE_KEYS:
        if k in t: return ROLE[k]
    return None

# Single lowercase tokens that mark where the NAME ends on a roster row: the position column
# and common transfer-note words (any language). Name = tokens before the first of these or a digit.
POS_TOKENS = set()
for _k in ROLE:
    POS_TOKENS.add(re.sub(r"[^0-9a-zÀ-ɏ]", "", _k.lower()))  # cleaned full key (e.g. middleblocker)
    for _t in re.split(r"[^0-9A-Za-zÀ-ɏ]+", _k):
        if len(_t) > 2: POS_TOKENS.add(_t.lower())
POS_TOKENS |= {"ends", "starts", "until", "from", "till", "konci", "končí", "slutter", "endet",
               "begint", "fino", "desde", "hasta", "fins", "cedido", "baja", "terminado", "terminou",
               "slutar", "lämnar", "paattyy", "päättyy", "fino al", "al"}
POSTOKENS_JS = ",".join("'" + t.replace("'", "") + "'" for t in sorted(POS_TOKENS))

# JS: from a CompetitionHome page, collect {teamId, name}. The name sits in the anchor's
# title, a child img alt/title, or the surrounding row — try all, longest wins.
TEAMS_JS = """() => {
  const out = {}, dbg = [];
  document.querySelectorAll('a[href*="CompetitionTeamDetails.aspx"]').forEach(a => {
    const m = a.href.match(/TeamID=(\\d+)/i); if (!m) return;
    const id = m[1];
    const img = a.querySelector('img');
    // prioritise the logo title (cleanest), then alt, then the anchor's own title/text;
    // reject URL-like strings (the standings puts the href itself as link text in a column)
    const bad = /\\.aspx|teamid=|https?:|^\\d+$/i;
    const cands = [
      img ? (img.getAttribute('title')||'').trim() : '',
      img ? (img.getAttribute('alt')||'').trim() : '',
      (a.getAttribute('title')||'').trim(),
      (a.innerText||'').trim(),
    ].filter(x => x && x.length>1 && x.length<60 && !bad.test(x));
    if (dbg.length<3) dbg.push({id, cands});
    const name = cands[0] || '';
    if (name && (!out[id] || out[id].length < name.length)) out[id] = name;
    else if (!(id in out)) out[id] = name;
  });
  return {out, dbg};
}"""

# Fallback for federations (e.g. Brazil) whose team list is logo images, not links:
# TeamLogo_<teamid>.jpg carries the id; the name is the logo's alt/title or nearby text.
TEAMLOGO_JS = """() => {
  const out = {};
  document.querySelectorAll('img[src*="TeamLogo_"]').forEach(img => {
    const m = (img.getAttribute('src')||'').match(/TeamLogo_(\\d+)/); if (!m) return;
    const id = m[1];
    let name = (img.getAttribute('alt')||img.getAttribute('title')||'').trim();
    if (!name) { const a = img.closest('a,td,div'); if (a) name = (a.innerText||'').replace(/\\s+/g,' ').trim(); }
    if (name.length > 1 && name.length < 60 && (!(id in out) || name.length > out[id].length)) out[id] = name;
    else if (!(id in out)) out[id] = name || '';
  });
  return out;
}"""

# Players carry an image named TeamPlayer_<teamid>_<playerid>.jpg inside their card or table row.
# The row text reads "<#> <NAME> <ROLE> <height> <year> ...". We climb to the row, strip the jersey
# number, and cut the name off at the first role word (any language) OR the first digit — so the name
# is language-independent and never includes the position or height.
ROSTER_JS = ("""() => {
  const posSet = new Set([__POSTOKENS__]);
  const rows = [], seen = new Set();
  let dbg = '';
  const clean = s => s.toLowerCase().replace(/[^0-9a-z\\u00C0-\\u024F]/g,'');
  document.querySelectorAll('img[src*="TeamPlayer_"]').forEach(img => {
    const m = (img.getAttribute('src')||'').match(/TeamPlayer_\\d+_(\\d+)/);
    if (!m) return;
    const pid = m[1];
    if (seen.has(pid)) return; seen.add(pid);
    // climb to the row/card: a <tr>, or the smallest ancestor with short self-contained text
    let el = img, cont = null;
    for (let i=0;i<8 && el;i++){ el = el.parentElement; if(!el) break;
      const t = (el.innerText||'').trim();
      if (!/[A-Za-z\\u00C0-\\u024F]{3,}/.test(t)) continue;
      if (el.tagName === 'TR') { cont = el; break; }
      if (t.length < 160) { cont = el; break; }
    }
    if (!cont) cont = img.parentElement;
    let txt = (cont.innerText||'').replace(/\\s+/g,' ').trim();
    if (!dbg) dbg = txt.slice(0,200);
    txt = txt.replace(/^[\\s#]*[-–]?\\s*\\d{0,3}\\s*/,'').replace(/^[\\s#\\-–]+/,''); // drop jersey #
    // name = leading tokens, stopping at the FIRST digit OR known position/transfer word
    // (so "ROSELY NOGUEIRA Terminado em 30/..." stops at "Terminado", not after it)
    const toks = []; let role = '', hitKnown = false;
    for (const tk of txt.split(' ')){
      if (/\\d/.test(tk)) break;
      const c = clean(tk);
      if (!c) continue;
      if (posSet.has(c)) { role = tk; hitKnown = true; break; }
      toks.push({raw: tk, c});
      if (toks.length >= 5) break;
    }
    // if we stopped on a digit (no known word) and 3+ tokens remain, the last is likely a
    // position word in a language we don't list — drop it
    if (!hitKnown && toks.length >= 3) role = toks.pop().raw;
    const name = toks.slice(0,4).map(t=>t.raw).join(' ')
      .replace(/[^A-Za-z\\u00C0-\\u024F'’\\-\\. ]/g,'').replace(/\\s+/g,' ').trim();
    if (name.length >= 2) rows.push({pid, name, role});
  });
  return {rows, dbg};
}""").replace("__POSTOKENS__", POSTOKENS_JS)

# Team name from the team page itself (CompetitionHome anchors carry no text).
TEAMNAME_JS = """() => {
  const bad = /details|statistics|competition|home|dataproject/i;
  const cands = [];
  document.querySelectorAll('[id*="TeamName" i],[class*="TeamName" i],h1,h2,.PageTitle,#Content_Main_LB_Team').forEach(e=>{
    const t=(e.innerText||'').replace(/\\s+/g,' ').trim();
    if(t && t.length>2 && t.length<60 && !bad.test(t)) cands.push(t);
  });
  // team crest alt as fallback
  document.querySelectorAll('img[src*="/Teams/" i],img[src*="TeamLogo" i]').forEach(im=>{
    const a=(im.getAttribute('alt')||'').trim(); if(a && a.length>2 && a.length<60) cands.push(a);
  });
  let title=(document.title||'').split(/[-|]/)[0].trim();
  return {pick: cands[0] || title || '', title, cands: cands.slice(0,4)};
}"""

jobs = []
for key, entry in cfg.items():
    if args.only and key not in args.only:
        continue
    country, gender = key.rsplit("-", 1)
    for comp, seasons in entry["competitions"].items():
        items = sorted(seasons.items(), reverse=True)
        if args.latest:
            items = items[:1]
        for season, cid in items:
            jobs.append((country, gender, entry["fed"], comp, season, cid))
print("roster jobs:", len(jobs))

os.makedirs("data/rosters", exist_ok=True)

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page()
    done = 0
    if args.diag:
        seen_fed = set()
        for country, gender, fed, comp, season, cid in jobs:
            if fed in seen_fed: continue
            seen_fed.add(fed)
            try:
                pg.goto(f"https://{fed}-web.dataproject.com/CompetitionHome.aspx?ID={cid}", wait_until="networkidle", timeout=90000)
                pg.wait_for_timeout(3000)
                hd = pg.evaluate(HOME_DIAG)
                print(f"\n=== {fed} (cid {cid}) HOME: {hd}")
                tj = pg.evaluate(TEAMS_JS); teams = tj.get("out", {})
                if teams:
                    tid = list(teams.keys())[0]
                    pg.goto(f"https://{fed}-web.dataproject.com/CompetitionTeamDetails.aspx?TeamID={tid}&ID={cid}", wait_until="networkidle", timeout=90000)
                    pg.wait_for_timeout(2500)
                    pg.wait_for_timeout(5000)
                    td = pg.evaluate(TEAM_DIAG)
                    print(f"=== {fed} TEAM {tid}: imgs_TeamPlayer={td['teamPlayerImgs']} allImgs={td['allImgs']} playerDetail={td['playerDetail']}")
                    trt = pg.evaluate("""() => {
                      const rr=[...document.querySelectorAll('tr.rgRow, tr.rgAltRow, [class*=rgRow]')];
                      return {n:rr.length, texts:rr.slice(0,5).map(r=>(r.innerText||'').replace(/\\s+/g,' ').trim().slice(0,120))};
                    }""")
                    print(f"    TEAM rgRow n={trt['n']}")
                    for t in trt['texts']: print(f"    trow='{t}'")
                else:
                    print(f"=== {fed} TEAM: no teams found on home page")
                # probe all-players page (source when team pages have no roster)
                try:
                    pg.goto(f"https://{fed}-web.dataproject.com/Statistics_AllPlayers.aspx?ID={cid}", wait_until="networkidle", timeout=90000)
                    pg.wait_for_timeout(6000)
                    try: pg.wait_for_function("document.querySelectorAll('tr').length>5 || document.querySelectorAll('[class*=rgRow],[class*=Row]').length>5", timeout=15000)
                    except Exception: pass
                    ap = pg.evaluate("""() => {
                      const sels={tr:'tr', rgRow:'tr.rgRow, tr.rgAltRow', roleRow:'[role=row]', divRow:'div[class*=Row]'};
                      const counts={}; for(const k in sels) counts[k]=document.querySelectorAll(sels[k]).length;
                      const rows=[...document.querySelectorAll('tr')];
                      const dat=rows.map(r=>[...r.querySelectorAll('td,th')].map(c=>(c.innerText||'').trim())).filter(a=>a.filter(Boolean).length>=3);
                      const links=[...document.querySelectorAll('a[href*="PlayerDetails"]')].length;
                      return {counts, dataRows:dat.length, playerLinks:links, head:(dat[0]||[]).slice(0,14), sample:dat.slice(1,6).map(r=>r.slice(0,8))};
                    }""")
                    print(f"=== {fed} ALLPLAYERS: counts={ap['counts']} dataRows={ap['dataRows']} playerLinks={ap['playerLinks']}")
                    print(f"    head={ap['head']}")
                    # try to trigger the grid load (search/filter button)
                    btns = pg.evaluate("""() => [...document.querySelectorAll('input[type=image],input[type=submit],a,span[onclick]')].map((e,i)=>({i,id:e.id||'',cls:(e.className||'').slice(0,30),t:(e.alt||e.value||e.innerText||'').slice(0,25)})).filter(x=>/search|cerca|filtr|view|load|go\\b/i.test(x.id+x.cls+x.t)).slice(0,8)""")
                    print(f"    btns={btns}")
                    for sel in ["input[id*=Search]","input[id*=search]","a[id*=Search]","input[type=image]"]:
                        try:
                            el=pg.query_selector(sel)
                            if el: el.click(); pg.wait_for_timeout(5000); break
                        except Exception: pass
                    aprr = pg.evaluate("""() => {
                      const rr=[...document.querySelectorAll('tr.rgRow, tr.rgAltRow, [class*=rgRow]')];
                      return {n:rr.length, texts:rr.slice(0,5).map(r=>(r.innerText||'').replace(/\\s+/g,' ').trim().slice(0,140))};
                    }""")
                    print(f"    after-click rgRow n={aprr['n']}")
                    for t in aprr['texts']: print(f"    aprow='{t}'")
                except Exception as e:
                    print(f"=== {fed} ALLPLAYERS fail: {str(e)[:120]}")
            except Exception as e:
                print(f"=== {fed} DIAG fail: {str(e)[:120]}")
        b.close(); print("DIAG DONE"); raise SystemExit
    for country, gender, fed, comp, season, cid in jobs:
        out = f"data/rosters/{fed}__{cid}__{season}.csv"
        try:
            pg.goto(f"https://{fed}-web.dataproject.com/CompetitionHome.aspx?ID={cid}",
                    wait_until="networkidle", timeout=90000)
            pg.wait_for_timeout(3000)
            tj = pg.evaluate(TEAMS_JS)
            teams = tj.get("out", {})
            if not teams:  # fallback: teams are logo images on the team-search page (e.g. Brazil)
                pg.goto(f"https://{fed}-web.dataproject.com/CompetitionTeamSearch.aspx?ID={cid}",
                        wait_until="networkidle", timeout=90000)
                pg.wait_for_timeout(2500)
                teams = pg.evaluate(TEAMLOGO_JS)
                print(f"  TEAMLOGO fallback {fed}/{cid}: {len(teams)} teams")
            print(f"  TEAMDBG {fed}/{cid}: {tj.get('dbg')}")
            rows = []; first = True
            for tid, tname in teams.items():
                try:
                    pg.goto(f"https://{fed}-web.dataproject.com/CompetitionTeamDetails.aspx?TeamID={tid}&ID={cid}",
                            wait_until="networkidle", timeout=90000)
                    pg.wait_for_timeout(1800)
                    res = pg.evaluate(ROSTER_JS)
                    players = res.get("rows", [])
                    tn = (tname or "").strip()
                    if not tn or BADNAME.search(tn):   # home-page name missing/looks like league -> ask the team page
                        tn = (pg.evaluate(TEAMNAME_JS).get("pick") or "").strip()
                    if not tn or BADNAME.search(tn): tn = f"Team {tid}"
                    if first:
                        print(f"  DEBUG team='{tn}' n={len(players)} card='{res.get('dbg','')[:110]}'"); first = False
                    for pl in players:
                        if not pl["name"]: continue
                        rows.append(dict(cid=cid, season=season, teamid=tid, team=tn,
                                         player=pl["name"], nkey=nkey(pl["name"]),
                                         pos=map_role(pl["role"]) or "", role_raw=pl["role"]))
                except Exception as e:
                    print(f"  team {tid} fail: {str(e)[:60]}")
            with open(out, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["cid","season","teamid","team","player","nkey","pos","role_raw"])
                w.writeheader(); w.writerows(rows)
            done += 1
            print(f"OK {out} teams={len(teams)} players={len(rows)}")
        except Exception as e:
            print(f"FAIL {country}-{gender} {comp} {season} ID={cid}: {str(e)[:100]}")
    b.close()
    print(f"DONE {done}/{len(jobs)}")
