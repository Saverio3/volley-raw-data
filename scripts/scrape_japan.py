"""SV.League (Japan) scraper — svleague.jp.
Teams hub: /en/team/  ->  team roster: /en/team/<slug>/player/  (player links + position)
Player stats: /en/player/detail/?id=N  (per-season records table).
Writes data/japan/rows.jsonl : one row per player-season (top-division SV.LEAGUE only).
--probe keeps the structure dump; --limit N caps teams for testing.
"""
import re, json, os, argparse, time
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--probe", action="store_true")
ap.add_argument("--discover-men", action="store_true")
ap.add_argument("--limit", type=int, default=0)
args = ap.parse_args()
BASE = "https://www.svleague.jp"

def discover_men():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page(extra_http_headers={"Accept-Language": "en"})
        pg.goto(BASE + "/en/team/", wait_until="networkidle", timeout=60000); pg.wait_for_timeout(3500)
        info = pg.evaluate("""() => {
          const teams=[...new Set([...document.querySelectorAll('a')].map(a=>a.getAttribute('href')||'').filter(h=>/^\\/en\\/team\\/[a-z0-9-]+\\/?$/i.test(h)))];
          const ctrls=[...document.querySelectorAll('button,[role=tab],a,li,span')].map(e=>(e.innerText||'').trim()).filter(t=>/\\bmen\\b|women|男子|女子|SV1|V1|division/i.test(t)).slice(0,20);
          return {teams, ctrls:[...new Set(ctrls)]};
        }""")
        print(f"WOMEN teams({len(info['teams'])}): {[t.split('/')[3] for t in info['teams']]}")
        print(f"switchers: {info['ctrls']}")
        for sel_txt in ["MEN", "Men", "男子"]:
            try:
                el = pg.get_by_text(sel_txt, exact=True).first
                el.click(timeout=4000); pg.wait_for_timeout(3000)
                t2 = pg.evaluate("""() => [...new Set([...document.querySelectorAll('a')].map(a=>a.getAttribute('href')||'').filter(h=>/^\\/en\\/team\\/[a-z0-9-]+\\/?$/i.test(h)))].map(h=>h.split('/')[3])""")
                print(f"after click '{sel_txt}': teams({len(t2)}) {t2}")
                break
            except Exception as e:
                print(f"click '{sel_txt}': {str(e)[:60]}")
        b.close(); print("MEN DISCOVERY DONE")

POSMAP = {"outside hitter": "OH", "opposite": "OPP", "middle blocker": "MB",
          "setter": "S", "libero": "L"}

def num(x):
    x = re.sub(r"[^0-9.\-]", "", str(x))
    try: return float(x)
    except Exception: return None

def scrape():
    out_path = "data/japan/rows.jsonl"
    os.makedirs("data/japan", exist_ok=True)
    rows = []
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page(extra_http_headers={"Accept-Language": "en"})
        TEAMS_JS = """() => [...new Set([...document.querySelectorAll('a')]
            .map(a=>a.getAttribute('href')||'').filter(h=>/^\\/en\\/team\\/[a-z0-9-]+\\/?$/i.test(h)))]"""
        pg.goto(BASE + "/en/team/", wait_until="networkidle", timeout=60000); pg.wait_for_timeout(3500)
        women = [t.rstrip("/").split("/")[-1] for t in pg.evaluate(TEAMS_JS)]
        men = []
        try:
            pg.get_by_text("MEN", exact=True).first.click(timeout=5000); pg.wait_for_timeout(3000)
            men = [t.rstrip("/").split("/")[-1] for t in pg.evaluate(TEAMS_JS)]
            men = [m for m in men if m not in women]
        except Exception as e:
            print(f"men toggle ERR {str(e)[:60]}")
        teams = list(dict.fromkeys(women + men))
        if args.limit: teams = teams[:args.limit]
        print(f"teams: women={len(women)} men={len(men)} total={len(teams)} -> {teams}")

        # roster: player id -> position, per team
        pid_pos = {}
        for slug in teams:
            try:
                pg.goto(f"{BASE}/en/team/{slug}/player/", wait_until="networkidle", timeout=60000); pg.wait_for_timeout(2500)
                entries = pg.evaluate("""() => {
                  const cards=[...document.querySelectorAll('a[href*="/player/detail/"]')];
                  return cards.map(a=>{
                    const href=a.getAttribute('href')||'';
                    const m=href.match(/id=(\\d+)/);
                    // climb to a container and read position words
                    let box=a; for(let i=0;i<4&&box.parentElement;i++) box=box.parentElement;
                    const txt=(box.innerText||'').replace(/\\s+/g,' ');
                    const pm=txt.match(/outside hitter|opposite|middle blocker|setter|libero/i);
                    return {id:m?m[1]:null, pos:pm?pm[0].toLowerCase():null};
                  }).filter(x=>x.id);
                }""")
                for e in entries:
                    if e["id"] not in pid_pos: pid_pos[e["id"]] = e["pos"]
                print(f"  {slug}: {len(entries)} players")
            except Exception as e:
                print(f"  {slug}: ERR {str(e)[:80]}")

        print(f"unique players: {len(pid_pos)}")
        # player detail -> season rows
        for i, (pid, pos) in enumerate(pid_pos.items()):
            try:
                pg.goto(f"{BASE}/en/player/detail/?id={pid}", wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(1500)
                data = pg.evaluate("""() => {
                  const cand=[];
                  if(document.title) cand.push(document.title);
                  [...document.querySelectorAll('h1,h2,h3,h4,[class*=name i],[class*=Name]')].forEach(e=>cand.push((e.innerText||'').trim()));
                  const name_candidates=[...new Set(cand)].filter(Boolean).slice(0,10);
                  const trs=[...document.querySelectorAll('table tr')];
                  const out=[];
                  for(const tr of trs){
                    const cells=[...tr.querySelectorAll('td,th')].map(c=>(c.innerText||'').trim());
                    if(cells.length<10) continue;
                    const season=cells[0]||'';
                    if(!/LEAGUE/i.test(season)) continue;       // only league season rows
                    if(/Grand Total/i.test(season)) continue;
                    out.push(cells);
                  }
                  const pm=(document.body.innerText||'').match(/\\b(outside hitter|opposite spiker|opposite|middle blocker|setter|libero)\\b/i);
                  return {name_candidates, rows:out, pos:pm?pm[1].toLowerCase():null};
                }""")
                detail_pos = data.get("pos")
                if detail_pos == "opposite spiker": detail_pos = "opposite"
                def pick_name(cands):
                    for c in cands:
                        c = re.split(r"[｜|]", c)[0].strip()
                        c = re.sub(r"\s*\(.*$", "", c).strip()
                        if c and not re.search(r"SV.?リーグ|SV.?LEAGUE|MENU|Player Records|Team|News|^#?\d+$", c, re.I) and len(c) <= 40:
                            return c
                    return cands[0] if cands else ""
                nm = re.sub(r"\s+", " ", pick_name(data["name_candidates"])).strip()
                for cells in data["rows"]:
                    season = cells[0]; team = cells[1]
                    gender = "women" if re.search(r"WOMEN", season, re.I) else "men" if re.search(r"\bMEN\b", season, re.I) else None
                    tier = "SV" if re.search(r"SV\.?LEAGUE", season, re.I) else "V"
                    if tier != "SV" or gender is None: continue   # top division only
                    yr = re.search(r"(20\d{2}-\d{2})", season)
                    vals = [num(c) for c in cells[2:]]
                    rows.append(dict(pid=pid, name=nm, pos=detail_pos or pos, gender=gender,
                        season=yr.group(1) if yr else season, team=team.strip(), v=vals))
                if (i+1) % 40 == 0: print(f"  ...{i+1} players scraped")
            except Exception as e:
                print(f"  player {pid}: ERR {str(e)[:70]}")
        b.close()
    with open(out_path, "w") as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"WROTE {len(rows)} player-season rows to {out_path}")

if args.discover_men:
    discover_men(); raise SystemExit
if args.probe:
    print("probe mode removed; use git history"); raise SystemExit
scrape()
