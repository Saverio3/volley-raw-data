"""Crack Volleyball World (Genius Sports) data source. Runs in GitHub Actions.
--diag: fetch a competition stats page + a player page, extract __NEXT_DATA__,
        find buildId, API hosts, competition/season ids, and whether stats (incl
        reception) are embedded. Print compact findings.
"""
import sys, re, json
import requests

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "en"}

COMP = "legavolley-femminile-a1"   # Italy women on VW
BASE = "https://en.volleyballworld.com"
ROOT = f"{BASE}/volleyball/competitions/{COMP}"

def get(url):
    r = requests.get(url, headers=UA, timeout=60)
    print("GET", url, "->", r.status_code, "len", len(r.text))
    return r.text

def nextdata(html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m: return None
    try: return json.loads(m.group(1))
    except Exception as e:
        print("  NEXT_DATA parse fail:", str(e)[:100]); return None

def walk_keys(o, prefix="", depth=0, out=None):
    if out is None: out = []
    if depth > 4: return out
    if isinstance(o, dict):
        for k, v in o.items():
            out.append(f"{prefix}.{k}")
            walk_keys(v, prefix+"."+k, depth+1, out)
    return out

def links(html, pat):
    return sorted(set(re.findall(pat, html)))

def diag():
    root = get(ROOT)
    # internal section links
    secs = links(root, rf'(/volleyball/competitions/{COMP}/[a-z\-]+)"')
    print("sections:", secs[:20])
    teamlinks = links(root, rf'(/volleyball/competitions/{COMP}/teams/[^"]+)"')
    print("team links on root:", teamlinks[:20])
    # teams page: dump all internal link patterns
    tp = get(f"{ROOT}/teams")
    alllinks = links(tp, r'href="(/volleyball/competitions/[^"]+)"')
    import collections
    pats = collections.Counter(re.sub(r'/[^/]*\d[^/]*', '/<X>', l) for l in alllinks)
    print("link patterns on /teams:", dict(list(pats.items())[:20]))
    print("sample team-ish links:", [l for l in alllinks if 'team' in l][:10])
    print("sample player links:", [l for l in alllinks if 'player' in l][:10])
    # also check player-statistics page for how many players it lists
    ps = get(f"{ROOT}/player-statistics")
    psp = links(ps, r'/players/(\d+)')
    print("player ids on player-statistics:", len(set(psp)), sorted(set(psp))[:10])

def sniff():
    """Use a headless browser to capture the data API calls the page makes."""
    from playwright.sync_api import sync_playwright
    seen = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.on("response", lambda r: seen.append((r.status, r.headers.get("content-type",""), r.url)))
        for path in ["/player-statistics", "/teams"]:
            print(f"\n##### load {path}")
            try:
                pg.goto(ROOT + path, wait_until="domcontentloaded", timeout=60000)
            except Exception as e:
                print("  goto warn:", str(e)[:80])
            pg.wait_for_timeout(8000)
        b.close()
    # print data-ish responses (json / api / stats), skip assets+analytics
    print("\n=== captured data responses ===")
    for st, ct, url in seen:
        if re.search(r'png|jpg|svg|css|woff|gif|\.js($|\?)|googletag|cookielaw|facebook|gstatic|analytics', url, re.I):
            continue
        if "json" in ct.lower() or re.search(r'api|stat|player|competition|team|graphql|\.json', url, re.I):
            print(st, ct[:30], url[:200])

def crack():
    """Search the static HTML (RSC payload) for embedded stats + the data API endpoint."""
    html = get(f"{ROOT}/player-statistics")
    low = html.lower()
    for kw in ("dig","reception","excellent","perfect","libero","successful"):
        print(f"  count '{kw}': {low.count(kw)}")
    # all api/genius/widget/data URLs anywhere in the page
    urls = sorted(set(re.findall(r'https://[a-z0-9.\-]+\.[a-z]{2,}(?:/[^"\\\s]{0,90})?', html, re.I)))
    inter = [u for u in urls if re.search(r'api|genius|widget|wh\.|feed|stat|data|gsm|sdapi', u, re.I)][:25]
    print("  data-ish URLs:", inter)
    # samples around first dig / reception
    for kw in ("dig","reception"):
        i = low.find(kw)
        if i>=0: print(f"  ~{kw}~:", html[max(0,i-120):i+160].replace("\n"," "))
    # competition / season UUIDs
    print("  uuids:", sorted(set(re.findall(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', html)))[:6])
    print("  numeric compIds near 'competition':", re.findall(r'competition[^0-9]{0,20}(\d{4,9})', low)[:6])
    # how many player entries (ProfileModal triggers) + their names
    trig = html.count("profile-trigger")
    print(f"  profile-trigger buttons: {trig}")
    names = re.findall(r'profile-trigger"[^>]*>([^<]{2,40})<', html)
    print("  sample player names in page:", names[:12])
    # table structure: category headers + a sample full row
    cats = re.findall(r'top-stats__category">([^<]+)<', html)
    print("  stat categories shown:", cats[:30])
    # is there a big sortable table? look for <table> and header cells
    ths = re.findall(r'<th[^>]*>\s*([A-Za-z][A-Za-z /%.\-]{1,30})\s*</th>', html)
    print("  table headers:", list(dict.fromkeys(ths))[:40])
    # pagination / api config hints
    print("  'statistics' tab links:", sorted(set(re.findall(r'(/volleyball/competitions/[a-z0-9\-]+/[a-z\-]*stat[a-z\-]*)"', html)))[:8])
    print("  any ?type=/?stat= params:", sorted(set(re.findall(r'[?&](?:type|stat|category|skill)=[a-z0-9\-]+', html, re.I)))[:12])
    return
    build = nd.get("buildId"); print("buildId:", build)
    # api hints in html
    apis = sorted(set(re.findall(r'https://[a-z0-9.\-]*(?:api|genius|widget|stats)[a-z0-9.\-]*[^"\'\\ ]*', html, re.I)))[:15]
    print("api-ish hosts:", apis[:15])
    for kw in ("dig", "reception", "excellent", "apiKey", "apiUrl", "competitionId", "seasonId", "feedUrl"):
        hits = re.findall(r'.{0}["\']?[A-Za-z]*'+kw+r'[A-Za-z]*["\']?\s*[:=]\s*["\']?([^",}\\]{1,60})', html, re.I)[:3]
        if hits: print(f"  html[{kw}] e.g:", hits)
    # try _next/data json
    if build:
        u = f"{BASE}/_next/data/{build}/en/volleyball/competitions/{COMP}/player-statistics.json"
        try:
            j = requests.get(u, headers=UA, timeout=60); print("_next/data:", j.status_code, "len", len(j.text))
            txt = j.text
            print("  has 'dig':", "dig" in txt.lower(), "| has 'reception':", "reception" in txt.lower(), "| has 'excellent':", "excellent" in txt.lower())
            # find api urls inside props
            print("  api urls in props:", sorted(set(re.findall(r'https://[a-z0-9.\-]*(?:api|genius|widget)[^"\\ ]{3,80}', txt, re.I)))[:8])
            # dump a compact key tree
            try:
                pj = json.loads(txt);
                def keys(o,p="",d=0,acc=None):
                    acc=[] if acc is None else acc
                    if d>5: return acc
                    if isinstance(o,dict):
                        for k,v in o.items(): acc.append(p+"."+k); keys(v,p+"."+k,d+1,acc)
                    elif isinstance(o,list) and o: keys(o[0],p+"[0]",d+1,acc)
                    return acc
                ks=keys(pj)
                print("  prop keys w/ stat/dig/recept:", [k for k in ks if re.search(r'stat|dig|recept|player|skill',k,re.I)][:40])
            except Exception as e: print("  json parse:", str(e)[:80])
        except Exception as e: print("_next/data err:", str(e)[:100])

def crackjs():
    """Fetch JS bundles + RSC data chunks, grep for the stats API base/endpoint."""
    html = get(f"{ROOT}/player-statistics")
    scripts = sorted(set(re.findall(r'<script[^>]+src="([^"]+)"', html)))
    scripts = [s if s.startswith("http") else BASE+s for s in scripts]
    print(f"{len(scripts)} script bundles")
    apifound=set()
    for s in scripts[:40]:
        try:
            js = requests.get(s, headers=UA, timeout=60).text
        except Exception: continue
        for m in re.findall(r'https://[a-z0-9.\-]+\.[a-z]{2,}(?:/[A-Za-z0-9/_.\-]{0,60})?', js):
            if re.search(r'api|genius|gsm|feed|widget|stat|\bvb\b|sportradar|wh\.', m, re.I) and not re.search(r'sentry|google|cookie|facebook|gstatic|cloudflare|jsdelivr|vercel|\.css|\.js$|font', m, re.I):
                apifound.add(m)
        # base-url-ish assignments
        for m in re.findall(r'(?:baseURL|apiBase|API_BASE|apiUrl|endpoint|FEED|STATS_API)["\'`]?\s*[:=]\s*["\'`]([^"\'`]{6,90})', js):
            apifound.add("CFG:"+m)
    for a in sorted(apifound)[:40]: print("  ", a)
    # hunt tRPC procedure names in bundles
    procs=set()
    for s in scripts[:40]:
        try: js=requests.get(s,headers=UA,timeout=60).text
        except Exception: continue
        for m in re.findall(r'["\']([a-zA-Z]+\.[a-zA-Z]+(?:\.[a-zA-Z]+)?)["\']', js):
            if re.search(r'stat|player|ranking|rank|leader|competition|standing',m,re.I) and '.' in m and not re.search(r'\.(js|css|png|svg|com|io|net|org)$',m):
                procs.add(m)
    print("  candidate tRPC procedures:", sorted(procs)[:40])

def cat():
    """Fetch each category page for the Italy-women comp; count players + sample the metric values."""
    import json as J
    cats=["best-scorers","best-attackers","best-blockers","best-servers","best-receivers","best-diggers","best-setters"]
    for c in cats:
        u=f"{ROOT}/player-statistics?category={c}"
        try: h=requests.get(u,headers=UA,timeout=60).text
        except Exception as e: print(c,"ERR",str(e)[:60]); continue
        chunks=re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', h, re.S)
        blob="".join(chunks).encode().decode("unicode_escape","ignore")
        names=re.findall(r'"(?:lastName|familyName)":"([^"]{1,30})"', blob)
        # rows often like {"rank":n,...,"value"/"total"/"averagePerMatch":x,"lastName":..}
        vals=re.findall(r'"averagePerMatch":([0-9.]+)', blob)
        tot=re.findall(r'"total":([0-9]+)', blob)
        print(f"{c:16} bytes={len(h):>7} names={len(names):>3} avgPerMatch_vals={len(vals):>3} totals={len(tot):>3} | sample:", list(zip(names[:4], vals[:4])))
    # dump one full digger blob to inspect row schema
    h=requests.get(f"{ROOT}/player-statistics?category=best-diggers",headers=UA,timeout=60).text
    blob="".join(re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', h, re.S)).encode().decode("unicode_escape","ignore")
    i=blob.find('"best-diggers"'); j=blob.find('lastName',i)
    print("\nDIGGER ROW SCHEMA ~:", blob[max(0,j-260):j+120])


def test3():
    import json as J
    api="https://www.volleyballworld.com/backend-api/api/trpc/competitionPlayerStatLeaderboard"
    def lead(tno,cat):
        r=requests.get(api,params={"input":J.dumps({"discipline":"volleyball","tournamentNo":tno,"category":cat,"direction":"forward"},separators=(",",":"))},headers=UA,timeout=60)
        return r.status_code,r.text
    slugs=["volleyball-nations-league","men-world-cup","women-world-cup","club-world-championship-men","club-world-championship-women","paris-2024"]
    for slug in slugs:
        try:
            h=requests.get(f"https://www.volleyballworld.com/volleyball/competitions/{slug}/player-statistics",headers=UA,timeout=50).text
        except Exception as e: print(slug,"ERR",str(e)[:40]); continue
        nos=sorted(set(int(x) for x in re.findall(r'tournamentNo..?:(\d+)',h)),reverse=True)
        print(slug,"tournamentNo:",nos[:4])
        for tno in nos[:1]:
            for cat in ["best-diggers","best-receivers"]:
                st,txt=lead(tno,cat)
                try:
                    d=J.loads(txt)["result"]["data"]; mv=[r["metrics"] for r in d["rows"][:3]]
                    nz=sum(1 for r in d["rows"] if (r["metrics"].get("digs") or r["metrics"].get("total") or 0))
                    print(f"   {tno} {cat}: rows={len(d['rows'])} nonzero={nz} sample={mv[:2]}")
                except Exception as e: print("   ",tno,cat,"err",str(e)[:50])

def test2():
    import json as J
    api="https://www.volleyballworld.com/backend-api/api/trpc/competitionPlayerStatLeaderboard"
    def lead(tno,cat):
        r=requests.get(api,params={"input":J.dumps({"discipline":"volleyball","tournamentNo":tno,"category":cat,"direction":"forward"},separators=(",",":"))},headers=UA,timeout=60)
        return r.status_code,r.text
    for slug in ["volleyball-nations-league","world-championship-women","world-championship-men","women-world-championship","olympics-paris-2024","volleyball-nations-league-women"]:
        ids=set()
        for sub in ["teams","schedule","standings"]:
            try:
                h=requests.get(f"https://www.volleyballworld.com/volleyball/competitions/{slug}/{sub}",headers=UA,timeout=50).text
                ids|=set(int(x) for x in re.findall(r"competitions/indoor/(\d+)/",h))
            except Exception: pass
        print(slug,"ids:",sorted(ids,reverse=True)[:6])
        for tno in sorted(ids,reverse=True)[:2]:
            st,txt=lead(tno,"best-diggers")
            try:
                d=J.loads(txt)["result"]["data"]; dv=[r["metrics"].get("digs") for r in d["rows"][:6]]
                print(f"   {tno} diggers rows={len(d['rows'])} digs:",dv, "nonzero:",sum(1 for x in dv if x))
            except Exception as e: print("   ",tno,"err",str(e)[:50])

def test():
    import json as J
    api="https://www.volleyballworld.com/backend-api/api/trpc/competitionPlayerStatLeaderboard"
    def lead(tno,cat,cur=None):
        inp={"discipline":"volleyball","tournamentNo":tno,"category":cat,"direction":"forward"}
        if cur is not None: inp["cursor"]=cur
        r=requests.get(api,params={"input":J.dumps(inp,separators=(",",":"))},headers=UA,timeout=60)
        return r.status_code,r.text
    st,txt=lead(1634,"best-diggers")
    print("ACTIONS call 1634 diggers ->",st,"len",len(txt))
    try:
        d=J.loads(txt)["result"]["data"]
        print("  rows",len(d["rows"]),"nextCursor",d.get("nextCursor"),"sample digs",[r["metrics"].get("digs") for r in d["rows"][:5]])
    except Exception as e: print("  parse err",str(e)[:80],txt[:150])
    for slug in ["volleyball-nations-league","women-world-championship","men-world-championship","women-world-cup"]:
        try:
            h=requests.get(f"https://www.volleyballworld.com/volleyball/competitions/{slug}/player-statistics",headers=UA,timeout=60).text
        except Exception as e: print(slug,"fetch err",str(e)[:50]); continue
        ids=sorted(set(int(x) for x in re.findall(r"competitions/indoor/(\d+)/",h)),reverse=True)
        print(slug,"tournamentNos:",ids[:6])
        for tno in ids[:2]:
            st,txt=lead(tno,"best-diggers")
            try:
                d=J.loads(txt)["result"]["data"]
                print(f"   {tno} diggers rows={len(d['rows'])} digs sample:",[r["metrics"].get("digs") for r in d["rows"][:6]])
            except Exception as e: print("   ",tno,"err",str(e)[:60])


if __name__ == "__main__":
    if "--sniff" in sys.argv: sniff()
    elif "--diag" in sys.argv: diag()
    elif "--crack" in sys.argv: crack()
    elif "--crackjs" in sys.argv: crackjs()
    elif "--cat" in sys.argv: cat()
    elif "--test" in sys.argv: test()
    elif "--test2" in sys.argv: test2()
    elif "--test3" in sys.argv: test3()
    else: print("full not implemented")
