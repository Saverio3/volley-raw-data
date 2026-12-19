"""Load Turkish player bios (height/weight/reach/spike-reach/position) from data_tr_bios.json
into players, matched by normalized name within tr-efeler-men + tr-sultanlar-women.
Env: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, MODE=dry|load."""
import os, re, json, unicodedata, requests
SU=os.environ["SUPABASE_URL"]; KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json"}
MODE=os.environ.get("MODE","dry")
def deacc(s): return "".join(c for c in unicodedata.normalize("NFKD",str(s)) if not unicodedata.combining(c))
def norm(s): return re.sub(r'\s+',' ',deacc(s).lower()).strip()
def rest(m,p,**k):
    hd={**H,**k.pop("headers",{})}
    return requests.request(m,f"{SU}/rest/v1/{p}",headers=hd,timeout=60,**k)
bios=json.load(open("data_tr_bios.json",encoding="utf-8"))
lids=[r["id"] for r in rest("GET","leagues",params={"slug":"in.(tr-efeler-men,tr-sultanlar-women)","select":"id"}).json()]
pl={}
off=0
while True:
    r=rest("GET","player_seasons",params={"league_id":f"in.({','.join(map(str,lids))})","select":"player_id,players(id,full_name)","limit":1000,"offset":off}).json()
    if not r: break
    for x in r:
        p=x.get("players")
        if p: pl[p["id"]]=p["full_name"]
    off+=1000
    if len(r)<1000: break
by={norm(n):pid for pid,n in pl.items()}
upd=0; miss=0; patches=[]
for k,b in bios.items():
    pid=by.get(k)
    if not pid: miss+=1; continue
    body={}
    if b["h"]: body["height_cm"]=b["h"]
    if b["w"]: body["weight_kg"]=b["w"]
    if b["reach"]: body["reach_cm"]=b["reach"]
    if b["spike"]: body["spike_reach_cm"]=b["spike"]
    if b["pos"]: body["position"]=b["pos"]
    if body: patches.append((pid,body)); 
print(f"league players={len(pl)} bios={len(bios)} matched={len(patches)} missed={miss}")
if MODE!="load":
    print("DRY — sample:",patches[:3]); raise SystemExit
for pid,body in patches:
    r=rest("PATCH","players",params={"id":f"eq.{pid}"},headers={**H,"Prefer":"return=minimal"},data=json.dumps(body))
    if r.status_code<300: upd+=1
    else: print("ERR",pid,r.status_code,r.text[:120])
print(f"UPDATED {upd} players")
