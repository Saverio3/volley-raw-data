"""VolleyballWorld enumeration probe — find how to list players for a competition."""
import re, argparse, urllib.request, gzip
ap = argparse.ArgumentParser(); ap.add_argument("--probe", action="store_true"); args = ap.parse_args()
BASE = "https://en.volleyballworld.com"
COMP = "superlega"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Encoding": "gzip", "Accept-Language": "en"}), timeout=45)
    raw = r.read()
    if r.headers.get("Content-Encoding") == "gzip": raw = gzip.decompress(raw)
    return r.status, raw.decode("utf-8", "ignore")

def probe():
    # 1) teams page
    st, h = get(f"{BASE}/volleyball/competitions/{COMP}/teams/")
    teams = sorted(set(re.findall(r'/competitions/'+COMP+r'/teams/([a-z0-9\-]{2,})', h)))
    print(f"teams page: {st} len={len(h)} teamSlugs={len(teams)} -> {teams[:14]}")
    # 2) one team roster page -> player ids
    if teams:
        ts, th = get(f"{BASE}/volleyball/competitions/{COMP}/teams/{teams[0]}/")
        pids = sorted(set(re.findall(r'/players/(\d+)', th)))
        print(f"team '{teams[0]}': {ts} len={len(th)} playerIdsInHtml={len(pids)} -> {pids[:8]}")
        # RSC-encoded ids near 'player'
        for pat in [r'players\\?/(\d+)', r'\\"id\\":(\d+)', r'"playerId":(\d+)', r'/(\d{5,7})\\?"']:
            m = re.findall(pat, th); print(f"   team pat {pat[:22]}: {len(set(m))} e.g {list(set(m))[:5]}")
    # 3) players list page RSC: dump a fragment around a digit-heavy player ref
    st2, pl = get(f"{BASE}/volleyball/competitions/{COMP}/players/")
    print(f"players list: {st2} len={len(pl)}")
    for pat in [r'/players/(\d+)', r'\\"id\\":(\d+)', r'\\"playerId\\":(\d+)', r'player[^0-9]{0,20}(\d{5,7})']:
        m = re.findall(pat, pl); print(f"   list pat {pat[:22]}: {len(set(m))} e.g {list(set(m))[:5]}")
    # show a chunk of RSC to eyeball encoding
    j = pl.find('player-identity')
    print(f"   RSC chunk: {pl[max(0,j-10):j+360] if j>=0 else 'n/a'}")
    print("PROBE DONE")

if args.probe: probe()
