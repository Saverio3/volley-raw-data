"""KOVO (Korea V-League) recon — www.kovo.co.kr. --probe tests access + finds stats/record URLs."""
import re, argparse, urllib.request, gzip
ap = argparse.ArgumentParser(); ap.add_argument("--probe", action="store_true"); ap.add_argument("--api", action="store_true"); args = ap.parse_args()
BASE = "https://www.kovo.co.kr"
API = "https://user-api.kovo.co.kr"

def api_get(path):
    req = urllib.request.Request(API + path, headers={
        "User-Agent": UA, "Accept": "application/json", "Origin": "https://www.kovo.co.kr",
        "Referer": "https://www.kovo.co.kr/", "Accept-Language": "ko,en"})
    r = urllib.request.urlopen(req, timeout=30); raw = r.read()
    if r.headers.get("Content-Encoding") == "gzip": raw = gzip.decompress(raw)
    return r.status, raw.decode("utf-8", "ignore")

def api_probe():
    import json as _j
    for path in ["/menus", "/sites", "/sites?type=CLUB"]:
        try:
            st, body = api_get(path)
            try:
                d = _j.loads(body); s = _j.dumps(d, ensure_ascii=False)
                print(f"\n=== {path} [{st}] len={len(body)} ===")
                print(s[:1400])
            except Exception:
                print(f"{path} [{st}] non-json: {body[:200]}")
        except Exception as e:
            print(f"{path}: ERR {str(e)[:100]}")
    print("API PROBE DONE")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko,en", "Accept-Encoding": "gzip"})
    r = urllib.request.urlopen(req, timeout=40); raw = r.read()
    if r.headers.get("Content-Encoding") == "gzip": raw = gzip.decompress(raw)
    return r.status, raw.decode("utf-8", "ignore")

def probe():
    print("=== PLAIN HTTP ===")
    for p in ["/", "/stats/", "/player/"]:
        try:
            st, html = get(BASE + p)
            cf = bool(re.search(r"challenge-platform|Just a moment", html, re.I))
            print(f"{p}: {st} len={len(html)} cf={cf}")
        except Exception as e:
            print(f"{p}: ERR {str(e)[:80]}")
    print("=== PLAYWRIGHT network capture ===")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page(extra_http_headers={"Accept-Language": "ko,en"})
        hits = []
        def on_resp(r):
            try:
                ct = r.headers.get("content-type", ""); u = r.url
                if "json" in ct or re.search(r"/api/|\.asp|/stats|record|player|rank|data", u, re.I):
                    hits.append((r.status, ct.split(";")[0], u))
            except Exception: pass
        pg.on("response", on_resp)
        for route in ["/", "/record/", "/stats/record", "/player/record"]:
            hits.clear()
            try:
                pg.goto(BASE + route, wait_until="networkidle", timeout=45000); pg.wait_for_timeout(3000)
            except Exception as e:
                print(f"{route}: nav ERR {str(e)[:50]}")
            seen = set(); print(f"--- {route} ({len(hits)} data reqs) ---")
            for st, ct, u in hits:
                k = re.sub(r"\d+", "N", u)
                if k in seen: continue
                seen.add(k); print(f"    [{st}] {ct} {u[:120]}")
        b.close(); print("PROBE DONE")

if args.api: api_probe()
elif args.probe: probe()
