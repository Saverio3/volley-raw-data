import os,json,requests
URL=os.environ["SUPABASE_URL"].rstrip("/"); KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json","Prefer":"resolution=merge-duplicates,return=minimal"}
HP={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json","Prefer":"return=minimal"}
def upsert(table,rows,conflict):
    for i in range(0,len(rows),500):
        r=requests.post(f"{URL}/rest/v1/{table}",headers=H,params={"on_conflict":conflict},data=json.dumps(rows[i:i+500]),timeout=120)
        if r.status_code>=300: raise SystemExit(f"{table} {r.status_code}: {r.text[:300]}")
    print(table,"upserted",len(rows))
# position backfill via PATCH (pure UPDATE; avoids NOT NULL insert arm), grouped by position, chunked ids
pos=json.load(open("data/players_position.json")); from collections import defaultdict
grp=defaultdict(list)
for r in pos: grp[r["position"]].append(r["id"])
tot=0
for p,ids in grp.items():
    for i in range(0,len(ids),120):
        chunk=ids[i:i+120]
        r=requests.patch(f"{URL}/rest/v1/players",headers=HP,params={"id":f"in.({','.join(chunk)})"},data=json.dumps({"position":p}),timeout=120)
        if r.status_code>=300: raise SystemExit(f"players patch {r.status_code}: {r.text[:300]}")
        tot+=len(chunk)
print("players position patched",tot)
upsert("player_ratings",json.load(open("data/libero_v3.json")),"player_id")
upsert("player_ratings",json.load(open("data/null_rated.json")),"player_id")
upsert("player_ratings",json.load(open("data/rating_components.json")),"player_id")
