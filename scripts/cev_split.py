"""Label each CEV competition ID with its cup tier (CL/CEV Cup/Challenge) by matching
its team roster against Wikipedia participant lists. 2020-21 labels overridden from CEV nav (ground truth).
Dry: prints comp->cup with overlap scores. Env SUPABASE_URL/KEY unused here (pure labelling)."""
import re, io, requests, time, unicodedata, collections
import pandas as pd
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
WIKI="https://en.wikipedia.org/w/api.php"
# candidate club-cup comps per (season,gender) from discovery
CAND={("2017-18","men"):[1035],("2017-18","women"):[1036,1037],
      ("2018-19","men"):[1114,1115],("2018-19","women"):[1120],
      ("2019-20","men"):[1193,1195],("2019-20","women"):[1196,1197],
      ("2020-21","men"):[1259,1260,1261],("2020-21","women"):[1262,1263,1264],
      ("2021-22","men"):[1316,1318,1319],("2021-22","women"):[1317,1320]}
NAV_2021={1259:"champions-league",1260:"cev-cup",1261:"challenge-cup",
          1262:"champions-league",1263:"cev-cup",1264:"challenge-cup"}
def get(u,**k):
    for _ in range(3):
        try:
            r=S.get(u,timeout=60,**k); r.encoding="utf-8"; return r
        except Exception: time.sleep(2)
    return None
def deacc(s): return "".join(c for c in unicodedata.normalize("NFKD",str(s)) if not unicodedata.combining(c))
STOP={"itas","volley","club","women","womens","ladies","team","sport","pallavolo","voleybol",
      "spor","kulub","kulubu","mens","volei","siatkarski","odbojka","vcp","volleyball","volleybol"}
def toks(s):
    return {w for w in re.findall(r'[a-z]{4,}',deacc(s).lower()) if w not in STOP}
def comp_teams(cid):
    for _ in range(3):
        h=get(f"{OLD}/Statistics.aspx?ID={cid}")
        if not h: time.sleep(2); continue
        try:
            tabs=[t for t in pd.read_html(io.StringIO(h.text)) if "Team" in [str(c) for c in t.columns]]
            if tabs:
                names=[str(x).strip() for x in tabs[0]["Team"].dropna().unique()]
                tk=set()
                for n in names: tk|=toks(n)
                if names: return tk,names
        except Exception: pass
        time.sleep(2)
    return set(),[]
WS=requests.Session(); WS.headers["User-Agent"]="VolleyRatingsBot/1.0 (volleyball research; contact volleyratings@example.com)"
def wiki_parse(title):
    try:
        r=WS.get(WIKI,params={"action":"parse","page":title,"prop":"wikitext","format":"json","redirects":1},timeout=60)
        j=r.json()
        if "error" in j: return None
        return j["parse"]["wikitext"]["*"]
    except Exception: return None
def wiki_search(q):
    try:
        r=WS.get(WIKI,params={"action":"query","list":"search","srsearch":q,"format":"json","srlimit":1},timeout=60)
        hits=r.json()["query"]["search"]
        return hits[0]["title"] if hits else None
    except Exception: return None
def wiki_clubs(title):
    wt=wiki_parse(title)
    if wt is None:
        t2=wiki_search(title)
        if t2: wt=wiki_parse(t2); title=t2
    if wt is None: return set(),False,title
    links=re.findall(r'\[\[([^\]|#]+)',wt)
    tk=set()
    for l in links: tk|=toks(l)
    return tk,True,title
def wiki_for(season,gender,cup):
    s=season.replace("-","\u2013")  # en-dash, Wikipedia uses 2019–20
    y2=s[:2]+season.split("-")[1] if False else s
    variants={"champions-league":[f"{s} CEV Champions League",f"{s} CEV Women's Champions League"] if gender=="women" else [f"{s} CEV Champions League"],
              "cev-cup":[f"{s} Women's CEV Cup",f"{s} CEV Women's Cup"] if gender=="women" else [f"{s} CEV Cup"],
              "challenge-cup":[f"{s} Women's CEV Challenge Cup",f"{s} CEV Women's Challenge Cup",f"{s} CEV Challenge Cup"] if gender=="women" else [f"{s} CEV Challenge Cup"]}[cup]
    for v in variants:
        tk,ok,used=wiki_clubs(v)
        if ok and 5<=len(tk)<=130: return tk,used   # >130 = generic all-time page, reject
    return set(),variants[0]
def comp_teams_x(cid):
    tk,names=comp_teams(cid)
    if names: return tk,names
    # fallback: BestBlocker postback
    h=get(f"{OLD}/Statistics.aspx?ID={cid}")
    if not h: return set(),[]
    def hid(n):
        m=re.search(r'id="%s"[^>]*value="([^"]*)"'%n,h.text); return m.group(1) if m else ""
    sel="ctl00$Content_Left$DDL_PlayerRanking"
    d={"__EVENTTARGET":sel,"__EVENTARGUMENT":"","__VIEWSTATE":hid("__VIEWSTATE"),
       "__VIEWSTATEGENERATOR":hid("__VIEWSTATEGENERATOR"),"__EVENTVALIDATION":hid("__EVENTVALIDATION"),sel:"BestBlocker"}
    for _ in range(3):
        try:
            r=S.post(f"{OLD}/Statistics.aspx?ID={cid}",data=d,timeout=60); r.encoding="utf-8"
            tabs=[t for t in pd.read_html(io.StringIO(r.text)) if "Team" in [str(c) for c in t.columns]]
            if tabs:
                names=[str(x).strip() for x in tabs[0]["Team"].dropna().unique()]
                tkk=set()
                for n in names: tkk|=toks(n)
                if names: return tkk,names
        except Exception: pass
        time.sleep(2)
    return set(),[]
CUPS=["champions-league","cev-cup","challenge-cup"]
LABELS={}
for (season,gender),ids in CAND.items():
    wik={}
    for cup in CUPS:
        tk,title=wiki_for(season,gender,cup); wik[cup]=tk
        print(f"  wiki {season} {gender} {cup}: {len(tk)} tok ({title})",flush=True)
    # discriminative tokens: keep tokens appearing in exactly ONE cup
    allc=collections.Counter()
    for cup in CUPS: allc.update(wik[cup])
    disc={cup:{t for t in wik[cup] if allc[t]==1} for cup in CUPS}
    print(f"-- {season} {gender} -- disc sizes "+str({c:len(disc[c]) for c in CUPS}))
    for cid in ids:
        ct,names=comp_teams_x(cid)
        scores={cup:len(ct & disc[cup]) for cup in CUPS}
        prop={cup:round(scores[cup]/max(len(names),1),2) for cup in CUPS}
        best=max(scores,key=scores.get) if ct and max(scores.values())>0 else "?"
        nav=NAV_2021.get(cid)
        final=nav or best
        LABELS[cid]={"cup":final,"season":season,"gender":gender}
        print(f"   {cid}: teams={len(names)} disc_scores={scores} prop={prop} -> {final} {'(nav)' if nav else ''} sample={names[:3]}",flush=True)
import json
print("\nLABELMAP="+json.dumps(LABELS))
