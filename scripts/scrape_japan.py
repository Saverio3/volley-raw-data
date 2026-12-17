"""SV.League (Japan) scraper — svleague.jp. Player detail pages carry full season
stats (attack/block/serve/reception). --probe tests plain-HTTP access + structure."""
import re, argparse, urllib.request, gzip

ap = argparse.ArgumentParser()
ap.add_argument("--probe", action="store_true")
args = ap.parse_args()

BASE = "https://www.svleague.jp"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en", "Accept-Encoding": "gzip"})
    r = urllib.request.urlopen(req, timeout=40)
    raw = r.read()
    if r.headers.get("Content-Encoding") == "gzip": raw = gzip.decompress(raw)
    return r.status, raw.decode("utf-8", "ignore")

def probe():
    paths = ["/en/sv_women/team/", "/en/sv_women/", "/en/sv_women/player/", "/en/sv_women/player/detail/4076"]
    for p in paths:
        try:
            st, html = get(BASE + p)
            cf = bool(re.search(r"challenge-platform|Just a moment|cf-browser", html, re.I))
            teamlinks = len(set(re.findall(r'/team/detail/\d+', html)))
            playerlinks = len(set(re.findall(r'/player/detail/\d+', html)))
            stats = bool(re.search(r"Reception|Attack|Block|Serve|Total Points", html, re.I))
            print(f"{p}: status={st} len={len(html)} teamLinks={teamlinks} playerLinks={playerlinks} statWords={stats} cf={cf}")
            sample = re.findall(r'/(?:team|player)/detail/\d+', html)[:6]
            if sample: print(f"    sample={sample}")
        except Exception as e:
            print(f"{p}: ERROR {str(e)[:140]}")

if args.probe:
    print("=== SVLEAGUE PLAIN-HTTP PROBE ===")
    probe()
    print("PROBE DONE")
