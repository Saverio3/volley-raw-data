"""Load HS->college links into player_links from data/links.jsonl.
Idempotent upsert on (hs_player_id, college_player_id). Keeps verified flag if already set.
MODE=load to write; anything else = dry."""
import os, json, requests
SRC=os.environ.get("LINKS_FILE","data/links.jsonl"); MODE=os.environ.get("MODE","dry")
def rest(method, path, params=None, body=None, prefer=None):
    URL=os.environ["SUPABASE_URL"].rstrip("/"); KEY=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    h={"apikey":KEY,"Authorization":f"Bearer {KEY}","Content-Type":"application/json"}
    if prefer: h["Prefer"]=prefer
    r=requests.request(method,f"{URL}/rest/v1/{path}",headers=h,params=params,
                       data=json.dumps(body) if body is not None else None,timeout=180)
    if r.status_code>=300: raise SystemExit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
    return r
rows=[json.loads(l) for l in open(SRC) if l.strip()]
from collections import Counter
print(f"links {len(rows)}  by confidence:", dict(Counter(r['conf'] for r in rows)))
if MODE!="load":
    print("DRY — no writes."); raise SystemExit
body=[dict(hs_player_id=r["hs"],college_player_id=r["col"],confidence=r["conf"],
           home_match=r.get("home"),grad_year=r.get("gy"),college_first_year=r.get("cfy"),
           method="school-aware-v1") for r in rows]
for i in range(0,len(body),500):
    rest("POST","player_links",params={"on_conflict":"hs_player_id,college_player_id"},
         body=body[i:i+500],prefer="resolution=merge-duplicates,return=minimal")
print(f"LOADED {len(body)} links")
