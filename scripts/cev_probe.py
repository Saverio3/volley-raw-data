import re, requests
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
def get(u):
    try:
        r=S.get(u,timeout=60); r.encoding="utf-8"; return r.text
    except Exception as e: return ""
def clean(s): return re.sub(r'\s+',' ',s).strip()

for cid in [1259,1262,1261,1295,1208,977]:
    h=get(f"{OLD}/CompetitionMatches.aspx?ID={cid}")
    # competition name candidates
    nm=re.findall(r'(CEV[^<>\n]{0,40}?(?:Champions\s*League|Cup|Challenge\s*Cup)[^<>\n]{0,25})',h,re.I)
    nm=[clean(x) for x in nm]; nm=[x for x in dict.fromkeys(nm) if len(x)<60]
    # gender
    gen=re.findall(r'\b(Men|Women|Male|Female)\b',h)
    # dates -> season
    dates=re.findall(r'\b(\d{1,2}[./-]\d{1,2}[./-](?:20)?\d\d)\b',h)
    yrs=sorted(set(re.findall(r'\b(20\d\d)\b',h)))
    # header element text (breadcrumb/title div)
    hdr=re.findall(r'id="[^"]*(?:Title|Breadcrumb|CompName|Header)[^"]*"[^>]*>\s*([^<]{4,70})',h,re.I)
    print(f"ID={cid}: name={nm[:2]} gender={list(dict.fromkeys(gen))[:3]} yrs={yrs[:6]} dates={dates[:3]} hdr={[clean(x) for x in hdr[:3]]}")
