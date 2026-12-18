"""Probe DataProject competition IDs -> title/season/gender/match-count. Runs in Actions.
Env: FED (subdomain), IDS (comma-separated competition IDs)."""
import os, re, requests
fed = os.environ["FED"].strip()
ids = [x.strip() for x in os.environ["IDS"].split(",") if x.strip()]
base = f"https://{fed}-web.dataproject.com"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
for cid in ids:
    try:
        home = s.get(f"{base}/CompetitionHome.aspx?ID={cid}", timeout=60).text
    except Exception as e:
        print(f"ID={cid} ERR {str(e)[:50]}"); continue
    # name keywords near volleyball competition names
    kw = re.findall(r"([^<>\n]{0,40}(?:Ligue|Masculin\w*|F[ée]minin\w*|Alterna|Saforelle|VOLSTAR|Marmara|SpikeLigue|Nationale)[^<>\n]{0,40})", home, re.I)
    kw = list(dict.fromkeys(re.sub(r"\s+"," ",k).strip() for k in kw))[:4]
    # season selector: any CompetitionHome links with an adjacent year label
    seasonsel = re.findall(r'CompetitionHome\.aspx\?ID=(\d+)[^>]*>\s*([^<]{2,30})', home)
    seasonsel = [(i,re.sub(r'\s+',' ',l).strip()) for i,l in dict.fromkeys(seasonsel).items()] if isinstance(seasonsel,dict) else list(dict.fromkeys(seasonsel))
    try:
        mids = set(re.findall(r"mID=(\d+)", s.get(f"{base}/CompetitionMatches.aspx?ID={cid}", timeout=60).text))
    except Exception:
        mids = set()
    print(f"ID={cid} matches={len(mids)} kw={kw}")
    if seasonsel: print(f"    seasonsel={seasonsel[:10]}")
