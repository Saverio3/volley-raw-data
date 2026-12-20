import json,os,urllib.request
URL=os.environ["SUPABASE_URL"]; KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]; MODE=os.environ.get("MODE","dry")
def post(table,rows,upsert=False):
    if not rows: return
    H={"apikey":KEY,"Authorization":"Bearer "+KEY,"Content-Type":"application/json","Prefer":"return=minimal"}
    if upsert: H["Prefer"]="resolution=merge-duplicates,return=minimal"
    req=urllib.request.Request(f"{URL}/rest/v1/{table}",data=json.dumps(rows).encode(),headers=H,method="POST")
    urllib.request.urlopen(req,timeout=120).read()
D=json.load(open(os.environ.get("FILE","data/bio_load_men.json")))
print(f"MODE={MODE} bio={len(D['bio'])} awards={len(D['awards'])} career={len(D['career'])}")
if MODE!="live": print("dry"); raise SystemExit
for i in range(0,len(D["bio"]),500): post("player_bio_stage",D["bio"][i:i+500],upsert=True)
print("bio_stage loaded")
for i in range(0,len(D["awards"]),500): post("player_awards",D["awards"][i:i+500])
print("awards loaded")
for i in range(0,len(D["career"]),500): post("player_career",D["career"][i:i+500]); 
print("career loaded; DONE")
