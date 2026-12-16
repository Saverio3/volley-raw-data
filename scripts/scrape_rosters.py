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
args = ap.parse_args()

cfg = {k: v for k, v in json.load(open("config.json")).items() if not k.startswith("_")}

def nkey(s):
    # accent-stripped, lowercased, sorted tokens -> order/case/accents don't matter when matching
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    toks = re.findall(r"[a-z]+", s.lower())
    return " ".join(sorted(toks))

# DataProject role strings (multi-language) -> our codes
ROLE = {
    "libero": "L", "l": "L",
    "setter": "S", "palleggiatore": "S", "palleggiatrice": "S", "sett": "S",
    "opposite": "OPP", "opposto": "OPP", "opposta": "OPP", "diagonale": "OPP",
    "wing-spiker": "OH", "wing spiker": "OH", "outside": "OH", "outside hitter": "OH",
    "schiacciatore": "OH", "schiacciatrice": "OH", "spiker": "OH", "band": "OH",
    "middle-blocker": "MB", "middle blocker": "MB", "middle": "MB", "centrale": "MB",
}
def map_role(txt):
    t = (txt or "").strip().lower()
    if t in ROLE: return ROLE[t]
    for k, v in ROLE.items():
        if k in t: return v
    return None

# JS: from a CompetitionHome page, collect {teamId, name} for each team.
TEAMS_JS = """() => {
  const out = {};
  document.querySelectorAll('a[href*="CompetitionTeamDetails.aspx"]').forEach(a => {
    const m = a.href.match(/TeamID=(\\d+)/i); if (!m) return;
    const id = m[1];
    let name = (a.getAttribute('title') || a.innerText || '').trim();
    const img = a.querySelector('img'); if ((!name || name.length < 2) && img) name = (img.getAttribute('alt')||'').trim();
    if (name && (!out[id] || out[id].length < name.length)) out[id] = name;
    else if (!out[id]) out[id] = name || '';
  });
  return out;
}"""

# JS: from a CompetitionTeamDetails page, collect players: name + nearby role text.
ROSTER_JS = """() => {
  const rows = [];
  const seen = new Set();
  document.querySelectorAll('a[href*="PlayerDetails.aspx"]').forEach(a => {
    const m = a.href.match(/PlayerID=(\\d+)/i); if (!m) return;
    const pid = m[1];
    const name = (a.innerText || a.getAttribute('title') || '').replace(/\\s+/g,' ').trim();
    if (!name || name.length < 2) return;
    const key = pid + '|' + name;
    if (seen.has(key)) return; seen.add(key);
    // climb up to a card/row and read its text for a role keyword
    let el = a, role = '';
    for (let i=0; i<5 && el; i++) {
      el = el.parentElement; if (!el) break;
      const t = (el.innerText||'');
      if (/libero|setter|opposite|opposto|diagonale|wing|outside|spiker|schiacc|middle|centrale|palleggiat|band/i.test(t)) {
        const mm = t.match(/(libero|setter|opposite|opposto|diagonale|wing[- ]?spiker|outside(?: hitter)?|spiker|schiacciatore|schiacciatrice|middle[- ]?blocker|middle|centrale|palleggiatore|palleggiatrice|band)/i);
        if (mm) { role = mm[1]; break; }
      }
    }
    rows.push({pid, name, role});
  });
  return rows;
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
    for country, gender, fed, comp, season, cid in jobs:
        out = f"data/rosters/{fed}__{cid}__{season}.csv"
        try:
            pg.goto(f"https://{fed}-web.dataproject.com/CompetitionHome.aspx?ID={cid}",
                    wait_until="networkidle", timeout=90000)
            pg.wait_for_timeout(1500)
            teams = pg.evaluate(TEAMS_JS)  # {teamid: name}
            rows = []
            for tid, tname in teams.items():
                try:
                    pg.goto(f"https://{fed}-web.dataproject.com/CompetitionTeamDetails.aspx?TeamID={tid}&ID={cid}",
                            wait_until="networkidle", timeout=90000)
                    pg.wait_for_timeout(1200)
                    players = pg.evaluate(ROSTER_JS)
                    for pl in players:
                        rows.append(dict(cid=cid, season=season, teamid=tid, team=tname,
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
