"""VolleyStation league-portal scraper (e.g. sultanlar.volleystation.com).

Modes:
  --probe   capture XHR/JSON API endpoints + DOM structure for players list and one player page
  (default) scrape all players (id, name, club, position) + per-player season aggregates -> CSV
"""
import json, re, csv, os, argparse, sys
import urllib.request, gzip

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="https://sultanlar.volleystation.com")
ap.add_argument("--lang", default="en")
ap.add_argument("--probe", action="store_true")
ap.add_argument("--out", default="")
ap.add_argument("--limit", type=int, default=0, help="limit player pages (testing)")
args = ap.parse_args()

BASE = args.base.rstrip("/")
L = args.lang
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


def http_get(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9", "Accept-Encoding": "gzip, deflate"})
    r = urllib.request.urlopen(req, timeout=40)
    raw = r.read()
    if r.headers.get("Content-Encoding") == "gzip":
        raw = gzip.decompress(raw)
    return r.status, raw.decode("utf-8", "ignore")


def http_probe():
    for path in [f"/{L}/players/", f"/{L}/teams/"]:
        try:
            st, html = http_get(BASE + path)
            plinks = len(re.findall(r'/players/\d+', html))
            tlinks = len(re.findall(r'/teams/[\w-]+', html))
            cf = bool(re.search(r"challenge-platform|cf-browser-verification|Just a moment", html, re.I))
            print(f"HTTP {path}: status={st} len={len(html)} playerLinks={plinks} teamLinks={tlinks} cloudflare={cf}")
        except Exception as e:
            print(f"HTTP {path}: ERROR {str(e)[:140]}")


def run():
    if args.probe:
        print("=== PLAIN HTTP PROBE ===")
        http_probe()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page()
        api_hits = []

        def on_resp(r):
            try:
                ct = r.headers.get("content-type", "")
                u = r.url
                if "application/json" in ct or re.search(r"/api/|/graphql|\.json(\?|$)", u):
                    api_hits.append((u, ct, r.status))
            except Exception:
                pass
        pg.on("response", on_resp)

        # --- players list page ---
        pg.goto(f"{BASE}/{L}/players/", wait_until="networkidle", timeout=90000)
        pg.wait_for_timeout(4000)

        if args.probe:
            print("=== API HITS on /players/ ===")
            seen = set()
            for u, ct, st in api_hits:
                key = re.sub(r"\d+", "N", u)
                if key in seen:
                    continue
                seen.add(key)
                print(f"  [{st}] {ct.split(';')[0]}  {u[:160]}")
            # DOM structure of players list
            dom = pg.evaluate("""() => {
              const rows=[...document.querySelectorAll('a[href*="/players/"]')].filter(a=>/\\/players\\/\\d+/.test(a.getAttribute('href')||''));
              const sample=rows.slice(0,4).map(a=>({href:a.getAttribute('href'), text:(a.innerText||'').replace(/\\s+/g,' ').trim().slice(0,100)}));
              return {playerLinks:rows.length, sample};
            }""")
            print(f"=== PLAYERS-LIST DOM: links={dom['playerLinks']}")
            for s in dom["sample"]:
                print(f"    {s['href']} | '{s['text']}'")
            # grab one player id
            first = pg.evaluate("""() => { const a=[...document.querySelectorAll('a[href*="/players/"]')].find(a=>/\\/players\\/\\d+/.test(a.getAttribute('href')||'')); return a?a.getAttribute('href'):''; }""")
            m = re.search(r"/players/(\d+)", first or "")
            pid = m.group(1) if m else None
            api_hits.clear()
            if pid:
                pg.goto(f"{BASE}/{L}/players/{pid}/", wait_until="networkidle", timeout=90000)
                pg.wait_for_timeout(4000)
                print(f"\n=== API HITS on /players/{pid}/ ===")
                seen = set()
                for u, ct, st in api_hits:
                    key = re.sub(r"\d+", "N", u)
                    if key in seen:
                        continue
                    seen.add(key)
                    print(f"  [{st}] {ct.split(';')[0]}  {u[:160]}")
                pdom = pg.evaluate("""() => {
                  const txt=(document.body.innerText||'').replace(/\\s+/g,' ');
                  const heads=[...document.querySelectorAll('h1,h2,h3')].map(h=>(h.innerText||'').trim()).filter(Boolean).slice(0,12);
                  const tables=[...document.querySelectorAll('table')].map(t=>{
                    const r=[...t.querySelectorAll('tr')];
                    return {rows:r.length, head:(r[0]?[...r[0].querySelectorAll('th,td')].map(c=>c.innerText.trim()):[]).slice(0,22)};
                  }).slice(0,4);
                  return {heads, tables, metaSnippet: txt.slice(0,300)};
                }""")
                print(f"    heads={pdom['heads']}")
                print(f"    meta='{pdom['metaSnippet']}'")
                for i,t in enumerate(pdom["tables"]):
                    print(f"    table{i} rows={t['rows']} head={t['head']}")
            b.close()
            print("PROBE DONE")
            return
        b.close()


if __name__ == "__main__":
    run()
