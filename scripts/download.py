"""Download official DataProject 'All Players' Excel exports via a headless browser.
Saves to raw/<country>/<country>__<gender>__<competition>__<season>.xls (the format load.py ingests).

Usage:
  python scripts/download.py                 # everything in config.json
  python scripts/download.py --only greece-women
  python scripts/download.py --latest        # only the most recent season of each competition (weekly updates)
"""
import json, os, re, argparse
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--only", nargs="*", help="limit to these <country>-<gender> keys")
ap.add_argument("--latest", action="store_true", help="only the most recent season per competition")
args = ap.parse_args()

cfg = {k: v for k, v in json.load(open("config.json")).items() if not k.startswith("_")}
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
print("jobs:", len(jobs))

def export_one(pg, fed, cid, out):
    url = f"https://{fed}-web.dataproject.com/Statistics_AllPlayers.aspx?ID={cid}"
    pg.goto(url, wait_until="networkidle", timeout=90000)
    pg.wait_for_selector('input[title="Export to Excel"]', timeout=60000)
    pg.wait_for_timeout(3500)
    with pg.expect_download(timeout=90000) as di:
        pg.click('input[title="Export to Excel"]')
    di.value.save_as(out)

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page()
    ok = 0
    for country, gender, fed, comp, season, cid in jobs:
        os.makedirs(f"raw/{country}", exist_ok=True)
        out = f"raw/{country}/{country}__{gender}__{comp}__{season}.xls"
        try:
            export_one(pg, fed, cid, out)
            sz = os.path.getsize(out); ok += 1
            print(f"OK {out} ({sz} bytes)")
        except Exception as e:
            print(f"FAIL {country}-{gender} {comp} {season} ID={cid}: {str(e)[:100]}")
    b.close()
    print(f"DONE {ok}/{len(jobs)}")
