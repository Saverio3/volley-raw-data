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
    names = re.findall(r"(Alterna VOLSTAR|Saforelle VOLSTAR|Saforelle Power\s*6|Ligue [AB] [MF][a-zéè]*|SuperCoupe [A-Za-zéè]+|Coupe de France[^<\"]{0,20})", home, re.I)
    name = (list(dict.fromkeys(n.strip() for n in names)) or ["?"])[0]
    try:
        mhtml = s.get(f"{base}/CompetitionMatches.aspx?ID={cid}", timeout=60).text
        mids = set(re.findall(r"mID=(\d+)", mhtml))
        dates = re.findall(r"(\d{2}/\d{2}/20\d{2})", mhtml)
        yrs = sorted(set(d[-4:] for d in dates))
        span = f"{min(dates,key=lambda d:d[-4:]+d[3:5])}..{max(dates,key=lambda d:d[-4:]+d[3:5])}" if dates else "nodates"
    except Exception:
        mids, yrs, span = set(), [], "err"
    teams, players = [], []
    for one in sorted(mids, key=int)[:8]:
        try:
            mh = s.get(f"{base}/MatchStatistics.aspx?mID={one}&ID={cid}", timeout=60).text
            tt = [t for t in dict.fromkeys(t.strip() for t in re.findall(r'(?:TeamName|Team_Name)[^>]*>\s*([^<]+?)\s*<', mh)) if t and t != "&nbsp;"][:4]
            try:
                tabs = [t for t in pd.read_html(io.StringIO(mh)) if t.shape[1] == 28]
                for tb in tabs[:2]:
                    for _, rr in tb.iterrows():
                        nm = str(rr.tolist()[1]).strip()
                        if nm and nm.lower() != "nan" and not nm.upper().startswith(("TOTAL","OPPONENT")):
                            players.append(nm)
            except Exception: pass
            if tt: teams = tt
            if tt or players: break
        except Exception:
            pass
    print(f"ID={cid} name={name!r} matches={len(mids)} span={span} teams={teams} players={players[:5]}")
