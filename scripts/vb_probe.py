import re, requests
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
def get(u):
    try:
        r=S.get(u,timeout=40); return r.status_code,r.text,r.url
    except Exception as e: return "ERR",str(e)[:100],u
print("### 1) player page (English)")
for u in ["https://volleybox.net/en/wilfredo-leon-p319","https://volleybox.net/wilfredo-leon-p319"]:
    sc,h,fu=get(u)
    cf = "cloudflare" in h.lower() or "cf-browser-verification" in h.lower() or "challenge" in h.lower()
    # bio labels
    labels=re.findall(r'>(Height|Weight|Date of birth|Nationality|Attack|Block|Dominant hand|Position|Spike|Reach)<',h)
    # team links on page (club history) -> team URL pattern
    teams=sorted(set(re.findall(r'href="(/[a-z0-9-]*-t\d+[^"]*)"',h)))[:6]
    plinks=sorted(set(re.findall(r'-p(\d+)',h)))[:6]
    # any json/next data
    nd="__NEXT_DATA__" in h or "application/json" in h
    print(f"[{sc}] {u} -> len{len(h)} cloudflare={cf} labels={labels[:8]} team_links={teams} jsonish={nd}")
print("\n### 2) raw bio extract (find values near labels)")
sc,h,_=get("https://volleybox.net/wilfredo-leon-p319")
if isinstance(sc,int):
    for lab in ["Height","Weight","Date of birth","Nationality","Attack","Block","Dominant hand","Position"]:
        m=re.search(re.escape(lab)+r'\s*<[^>]*>\s*([^<]{1,40})',h) or re.search(r'>'+re.escape(lab)+r'<[^<]*<[^>]*>([^<]{1,40})',h)
        print(f"  {lab}: {m.group(1).strip() if m else '—'}")
print("\n### 3) search by name")
for u in ["https://volleybox.net/en/search?query=Wilfredo+Leon","https://volleybox.net/searchHandler?query=Leon","https://volleybox.net/en/players?search=Leon"]:
    sc,h,fu=get(u)
    pids=sorted(set(re.findall(r'([a-z-]+-p\d+)',h)))[:6]
    print(f"[{sc}] {u} -> player-slugs={pids}")
