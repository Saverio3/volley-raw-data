import re, requests
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
def get(u):
    r=S.get(u,timeout=60); r.encoding="utf-8"; return r.text
for cid in [1259,1262,1261,977]:
    h=get(f"{OLD}/CompetitionMatches.aspx?ID={cid}")
    # comp logo/name image (cup type often in image filename or alt)
    imgs=re.findall(r'(?:Competition|Logo|Comp)[^"]*?\.(?:png|jpg|gif)',h,re.I)
    alts=re.findall(r'alt="([^"]{4,50})"',h)
    # breadcrumb-ish: text just inside anchors/spans near 'Champions'/'Challenge'/'CEV Cup'
    ctx=[]
    for m in re.finditer(r'(Champions\s*League|Challenge\s*Cup|CEV\s*Cup)',h,re.I):
        seg=re.sub(r'<[^>]+>',' ',h[m.start()-40:m.start()+60]); ctx.append(re.sub(r'\s+',' ',seg).strip())
    ctx=list(dict.fromkeys(ctx))[:4]
    # any 'Season' label
    seas=re.findall(r'Season[^<>0-9]{0,8}(20\d\d\s*[/-]\s*20?\d\d|20\d\d)',h,re.I)
    print(f"\n=== ID={cid} ===")
    print(" imgs:",list(dict.fromkeys(imgs))[:4])
    print(" alts:",[a for a in dict.fromkeys(alts) if re.search(r'champ|cup|challenge|men|women',a,re.I)][:4])
    print(" ctx:",ctx)
    print(" seasonlbl:",list(dict.fromkeys(seas))[:3])
