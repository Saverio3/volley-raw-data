import os,json,requests
URL=os.environ["SUPABASE_URL"].rstrip("/"); KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json","Prefer":"resolution=merge-duplicates,return=minimal"}
# delete old setter-v1 rows first
requests.delete(f"{URL}/rest/v1/player_ratings",headers=H,params={"method":"eq.setter-v1"},timeout=60)
rows=json.load(open("data/setter_v2_ratings.json"))
for i in range(0,len(rows),500):
    r=requests.post(f"{URL}/rest/v1/player_ratings",headers=H,params={"on_conflict":"player_id"},data=json.dumps(rows[i:i+500]),timeout=120)
    if r.status_code>=300: raise SystemExit(f"{r.status_code}: {r.text[:300]}")
print("setter-v1 cleared, loaded setter-v2:",len(rows))
