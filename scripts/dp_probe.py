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
    title = re.search(r"<title>\s*(.*?)\s*</title>", home, re.S|re.I)
    title = re.sub(r"\s+", " ", title.group(1)) if title else ""
    # header/competition name shown on page
    hdr = re.findall(r'(?:CompName|CompetitionName|lbl[A-Za-z]*Name)[^>]*>\s*([^<]{3,60})', home)
    seasons = sorted(set(re.findall(r"(20\d{2}\s*/\s*20\d{2})", home)))
    # match count
    try:
        mids = set(re.findall(r"mID=(\d+)", s.get(f"{base}/CompetitionMatches.aspx?ID={cid}", timeout=60).text))
    except Exception:
        mids = set()
    low = home.lower()
    g = "F" if ("fémin" in low or "femin" in low or "women" in low or "dames" in low) else ("M" if ("mascul" in low or "men" in low or "messieurs" in low) else "?")
    print(f"ID={cid} gender={g} matches={len(mids)} title={title[:70]!r} hdr={hdr[:2]} seasons={seasons[:4]}")
