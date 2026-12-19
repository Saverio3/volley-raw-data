import re, requests, time
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
def get(u):
    for _ in range(3):
        try:
            r=S.get(u,timeout=60); r.encoding="utf-8"; return r.text
        except Exception: time.sleep(2)
    return ""
# seeds across seasons (men + women) from discovery
seeds={1035:"2017-18 M?",1036:"2017-18 W?",1114:"2018-19 M?",1120:"2018-19 W?",
       1193:"2019-20 M?",1196:"2019-20 W?",1259:"2020-21 M-CL",1262:"2020-21 W-CL",
       1316:"2021-22 M?",1317:"2021-22 W?"}
for cid,lbl in seeds.items():
    h=get(f"{OLD}/competition.aspx?ID={cid}")
    rel=[]
    for x in re.findall(r'competition\.aspx\?ID=(\d+)',h):
        if x not in rel: rel.append(x)
    print(f"{cid} ({lbl}) -> related[:8]={rel[:8]}")
