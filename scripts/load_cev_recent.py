import json,os,re,unicodedata,uuid,sys,urllib.request
URL=os.environ["SUPABASE_URL"]; KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
MODE=os.environ.get("MODE","dry")
H={"apikey":KEY,"Authorization":"Bearer "+KEY,"Content-Type":"application/json","Prefer":"return=minimal"}
def post(table,rows):
    if not rows: return
    data=json.dumps(rows).encode()
    req=urllib.request.Request(f"{URL}/rest/v1/{table}",data=data,headers=H,method="POST")
    urllib.request.urlopen(req,timeout=120).read()
def slugify(x):
    x=unicodedata.normalize("NFKD",x or "").encode("ascii","ignore").decode().lower()
    return (re.sub(r"[^a-z0-9]+","-",x).strip("-")[:40] or "x")+"-"+uuid.uuid4().hex[:8]
D=json.load(open("data/cev_load_data.json"))
clubs=[{"id":cid,"slug":slugify(nm),"name":nm} for cid,nm in D["new_clubs"].items()]
players=[{"id":pid,"slug":slugify(nm),"full_name":nm} for pid,nm in D["new_players"].items()]
cols=["player_id","league_id","club_id","season","matches","sets_played","points","kills","blocks","aces","competition"]
seasons=[dict(zip(cols,s)) for s in D["seasons"]]
print(f"MODE={MODE}  new_clubs={len(clubs)} new_players={len(players)} seasons={len(seasons)}")
if MODE!="live":
    print("dry run — not writing. sample season:",seasons[0]); sys.exit(0)
for i in range(0,len(clubs),500): post("clubs",clubs[i:i+500])
print("clubs done")
for i in range(0,len(players),500): post("players",players[i:i+500])
print("players done")
for i in range(0,len(seasons),500):
    post("player_seasons",seasons[i:i+500]); print(f"  seasons {i+ min(500,len(seasons)-i)}/{len(seasons)}",flush=True)
print("DONE")
