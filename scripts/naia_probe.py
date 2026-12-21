"""Recon the NAIA PrestoSports portal so we can build the full scraper in one go.
Dumps, for both wvball + mvball (2024-25): the national teams list (team slug pattern),
one team's stats page (full player stat table + columns), that team's roster page (bio
fields + player-id links), and the national individual-stats page (columns + pagination).
Run in a GitHub Action (PrestoSports is blocked from the sandbox). requests + bs4.
"""
import re, requests
from bs4 import BeautifulSoup

S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
BASE = "https://naiastats.prestosports.com"

def get(url):
    try:
        r = S.get(url, timeout=45)
        return r.status_code, r.text
    except Exception as e:
        return None, f"ERR {e}"

def tables_overview(html, label):
    soup = BeautifulSoup(html, "html.parser")
    print(f"\n  [{label}] len={len(html)} title={ (soup.title.string or '').strip()[:60] if soup.title else '-'}")
    for i, t in enumerate(soup.find_all("table")):
        cls = ".".join(t.get("class", []) or [])
        heads = [th.get_text(strip=True) for th in t.find_all("th")][:30]
        firstrow = t.find("tr")
        print(f"    table[{i}] class='{cls}' nTh={len(t.find_all('th'))} headers={heads}")
    # player-id link patterns
    links = re.findall(r'href="([^"]*(?:player|athlete|roster)[^"]*)"', html, re.I)
    uniq = list(dict.fromkeys(links))[:8]
    print(f"    player-ish links (sample): {uniq}")

def dump_html(html, label, n=2800):
    # show the first stat/roster table's raw HTML so we can see exact cell structure
    soup = BeautifulSoup(html, "html.parser")
    t = None
    for cand in soup.find_all("table"):
        cls = " ".join(cand.get("class", []) or [])
        if any(k in cls.lower() for k in ("roster", "stats", "sortable", "data")) or len(cand.find_all("th")) > 4:
            t = cand; break
    t = t or (soup.find_all("table") or [None])[0]
    print(f"\n  ===== RAW {label} (first rich table) =====")
    print((str(t)[:n] if t else "NO TABLE"))

for sport in ("wvball", "mvball"):
    print(f"\n########## {sport} 2024-25 ##########")

    # 1) teams list -> slug pattern
    st, html = get(f"{BASE}/sports/{sport}/2024-25/teams")
    print(f"\nTEAMS list status={st}")
    if st == 200:
        tslugs = re.findall(rf'href="(/sports/{sport}/2024-25/teams/[^"]+)"', html)
        tslugs = list(dict.fromkeys(tslugs))
        print(f"  teams found={len(tslugs)} sample={tslugs[:6]}")
        first = tslugs[0] if tslugs else None
    else:
        first = None
        print("  (teams list not at this URL — trying /teams via main site)")

    # 2) national individual stats page (columns + pagination)
    for pos in ("h", "df", "s"):
        st2, h2 = get(f"{BASE}/sports/{sport}/2024-25/players?pos={pos}&r=1")
        if st2 == 200:
            tables_overview(h2, f"national players pos={pos}")
            pages = re.findall(r'[?&]r=(\d+)', h2)
            print(f"    pagination r-values seen: {sorted(set(int(p) for p in pages))[:12]}")
            break
        else:
            print(f"\n  national players pos={pos} status={st2}")

    # 3) a team's stats + roster pages
    if first:
        st3, h3 = get(BASE + first)
        tables_overview(h3, f"TEAM page {first}")
        dump_html(h3, f"TEAM {first}")
        for rp in (first + "/roster", first.replace("/teams/", "/roster/"), f"{BASE}/sports/{sport}/2024-25/roster"):
            rurl = rp if rp.startswith("http") else BASE + rp
            st4, h4 = get(rurl)
            print(f"\n  ROSTER try {rurl} -> {st4}")
            if st4 == 200 and "<table" in h4:
                tables_overview(h4, "ROSTER")
                dump_html(h4, "ROSTER")
                break

    # 4) confirm 2020-21 season exists
    st5, _ = get(f"{BASE}/sports/{sport}/2020-21/teams")
    print(f"\n  2020-21 teams page status={st5}")
