import re, io, os, json, requests, collections, time
import pandas as pd
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
OLD="https://www-old.cev.eu/Competition-Area"
SU=os.environ["SUPABASE_URL"]; KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H={"apikey":KEY,"Authorization":f"Bearer {KEY}"}
# id->season from prior range scan (980-1320 club cups)
IDSEAS={980:"2016-17",984:"2016-17",985:"2016-17",986:"2016-17",987:"2016-17",1004:"2017-18",1005:"2017-18",1006:"2016-17",1007:"2016-17",1010:"2016-17",1014:"2016-17",1015:"2016-17",1025:"2017-18",1026:"2017-18",1033:"2017-18",1034:"2017-18",1035:"2017-18",1036:"2017-18",1037:"2017-18",1040:"2017-18",1041:"2017-18",1045:"2017-18",1046:"2017-18",1050:"2017-18",1051:"2017-18",1052:"2019-20",1060:"2018-19",1061:"2017-18",1062:"2017-18",1063:"2017-18",1064:"2017-18",1077:"2018-19",1078:"2018-19",1089:"2017-18",1090:"2017-18",1091:"2017-18",1092:"2017-18",1093:"2017-18",1094:"2017-18",1095:"2017-18",1096:"2017-18",1097:"2017-18",1104:"2017-18",1105:"2017-18",1107:"2017-18",1108:"2017-18",1114:"2018-19",1115:"2018-19",1116:"2018-19",1119:"2018-19",1120:"2018-19",1121:"2018-19",1130:"2020-21",1132:"2020-21",1133:"2018-19",1134:"2018-19",1135:"2018-19",1137:"2018-19",1138:"2018-19",1140:"2018-19",1141:"2018-19",1142:"2018-19",1146:"2019-20",1147:"2018-19",1151:"2018-19",1152:"2018-19",1153:"2018-19",1155:"2018-19",1158:"2018-19",1159:"2018-19",1160:"2018-19",1161:"2018-19",1162:"2018-19",1163:"2019-20",1164:"2019-20",1167:"2018-19",1168:"2018-19",1179:"2018-19",1180:"2018-19",1183:"2018-19",1184:"2018-19",1193:"2019-20",1194:"2019-20",1195:"2019-20",1196:"2019-20",1197:"2019-20",1198:"2019-20",1199:"2020-21",1200:"2020-21",1202:"2020-21",1204:"2019-20",1206:"2019-20",1207:"2019-20",1208:"2019-20",1212:"2019-20",1214:"2019-20",1217:"2019-20",1223:"2020-21",1224:"2020-21",1225:"2020-21",1226:"2020-21",1227:"2020-21",1228:"2020-21",1229:"2019-20",1230:"2019-20",1232:"2019-20",1236:"2019-20",1237:"2019-20",1245:"2020-21",1246:"2020-21",1247:"2021-22",1258:"2020-21",1259:"2020-21",1260:"2020-21",1261:"2020-21",1262:"2020-21",1263:"2020-21",1264:"2020-21",1265:"2020-21",1270:"2020-21",1271:"2020-21",1277:"2020-21",1278:"2020-21",1285:"2021-22",1287:"2020-21",1288:"2021-22",1290:"2020-21",1294:"2020-21",1295:"2020-21",1296:"2020-21",1297:"2020-21",1298:"2020-21",1299:"2020-21",1300:"2020-21",1301:"2020-21",1315:"2021-22",1316:"2021-22",1317:"2021-22",1318:"2021-22",1319:"2021-22",1320:"2021-22"}
def get(u):
    for _ in range(3):
        try:
            r=S.get(u,timeout=60); r.encoding="utf-8"; return r.text
        except Exception: time.sleep(2)
    return ""
def hid(h,n):
    m=re.search(r'id="%s"[^>]*value="([^"]*)"'%n,h); return m.group(1) if m else ""
def ranking(cid,rk="BestScorer"):
    h=get(f"{OLD}/Statistics.aspx?ID={cid}")
    if "DDL_PlayerRanking" not in h: return None
    sel="ctl00$Content_Left$DDL_PlayerRanking"
    d={"__EVENTTARGET":sel,"__EVENTARGUMENT":"","__VIEWSTATE":hid(h,"__VIEWSTATE"),
       "__VIEWSTATEGENERATOR":hid(h,"__VIEWSTATEGENERATOR"),"__EVENTVALIDATION":hid(h,"__EVENTVALIDATION"),sel:rk}
    try:
        r=S.post(f"{OLD}/Statistics.aspx?ID={cid}",data=d,timeout=60); r.encoding="utf-8"
        tabs=[t for t in pd.read_html(io.StringIO(r.text)) if t.shape[0]>=2 and "Player" in [str(c) for c in t.columns]]
        return tabs[0] if tabs else None
    except Exception: return None
def tok(s):
    return {w for w in re.findall(r'[A-Za-zÀ-ÿ]{4,}',str(s).lower()) if w not in
            {"itas","volley","club","women","womens","ladies","team","sport"}}
lg=requests.get(f"{SU}/rest/v1/leagues?select=id,gender",headers=H,timeout=60).json()
gmap={r["id"]:r["gender"] for r in lg}
cl=requests.get(f"{SU}/rest/v1/clubs?select=name,league_id",headers=H,timeout=60).json()
MEN=set();WOM=set()
for c in cl:
    g=gmap.get(c["league_id"])
    if g=="men": MEN|=tok(c["name"])
    elif g=="women": WOM|=tok(c["name"])
rows=[]
for cid,seas in sorted(IDSEAS.items()):
    df=None
    for rk in ("BestBlocker","BestServer","BestSpiker"):
        df=ranking(cid,rk)
        if df is not None and df.shape[0]>=3: break
    if df is None or df.shape[0]<3: 
        print(f"  {cid} {seas}: NO RANKING",flush=True); continue
    teams=[t for t in df["Team"].dropna().astype(str).tolist()]
    nteams=len(set(teams)); npl=df.shape[0]
    m=sum(1 for t in set(teams) if tok(t)&MEN); w=sum(1 for t in set(teams) if tok(t)&WOM)
    g="men" if m>w else ("women" if w>m else "?")
    top=teams[0] if teams else ""
    rows.append(dict(id=cid,season=seas,gender=g,nteams=nteams,npl=npl,m=m,w=w,top=top))
    print(f"  {cid} {seas} {g} teams{nteams} pl{npl} (m{m}/w{w}) top={top[:20]}",flush=True)
by=collections.defaultdict(list)
for r in rows:
    if r["gender"]in("men","women"): by[(r["season"],r["gender"])].append(r)
print("\n===== BY SEASON/GENDER (sorted by id) =====")
for (seas,g),lst in sorted(by.items()):
    lst.sort(key=lambda r:r["id"])
    print(f"\n{seas} {g}:")
    for r in lst: print(f"    {r['id']}: teams{r['nteams']} players{r['npl']} top={r['top'][:22]}")
json.dump(rows,open("cev_scan.json","w"))
print("\nunknown-gender:",[(r["id"],r["season"],r["m"],r["w"]) for r in rows if r["gender"]=="?"])
