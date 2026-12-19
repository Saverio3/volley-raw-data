"""Back-fill sets_played for the two VolleyStation Turkish leagues (tr-efeler-men, tr-sultanlar-women)
from data_tr_sets.json (sets estimated from VolleyStation per-set ratios). Matches by normalized
(name, season). Only fills rows where sets_played is currently 0/null. Env: SUPABASE_URL, KEY, MODE."""
import os, re, json, unicodedata, requests
SU=os.environ["SUPABASE_URL"]; KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
H={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json"}
MODE=os.environ.get("MODE","dry")
def deacc(s): return "".join(c for c in unicodedata.normalize("NFKD",str(s)) if not unicodedata.combining(c))
def norm(s): return re.sub(r'\s+',' ',deacc(s).lower()).strip()
def rest(m,p,**k):
    hd={**H,**k.pop("headers",{})}; return requests.request(m,f"{SU}/rest/v1/{p}",headers=hd,timeout=60,**k)
rows=json.load(open("data_tr_sets.json",encoding="utf-8"))
want={(r["name"],r["season"]):r["sets"] for r in rows}
lids=[r["id"] for r in rest("GET","leagues",params={"slug":"in.(tr-efeler-men,tr-sultanlar-women)","select":"id"}).json()]
ps=[]; off=0
while True:
    b=rest("GET","player_seasons",params={"league_id":f"in.({','.join(map(str,lids))})","select":"id,season,sets_played,players(full_name)","limit":1000,"offset":off}).json()
    if not b: break
    ps+=b; off+=1000
    if len(b)<1000: break
upd=0; hit=0
for x in ps:
    nm=(x.get("players") or {}).get("full_name")
    if not nm: continue
    s=want.get((norm(nm),x["season"]))
    if s is None: continue
    hit+=1
    if x.get("sets_played"): continue   # don't overwrite existing
    if MODE=="load":
        r=rest("PATCH","player_seasons",params={"id":f"eq.{x['id']}"},headers={"Prefer":"return=minimal"},data=json.dumps({"sets_played":s}))
        if r.status_code<300: upd+=1
        else: print("ERR",x["id"],r.status_code,r.text[:100])
print(f"db player_seasons={len(ps)} matched={hit} updated={upd} (MODE={MODE})")
