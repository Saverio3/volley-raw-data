"""Scan discovery.md for women's TOP-league competition IDs per federation.
Heuristic: keep women-labelled comps, drop youth/cup/second-tier, group by a normalised
base label, keep groups that recur across seasons. Output is for human curation into config."""
import re, json
from collections import defaultdict

text = open("discovery.md", encoding="utf-8").read()
feds, cur = {}, None
for line in text.splitlines():
    m = re.match(r"## .+ — `([a-z]+)`", line)
    if m:
        cur = m.group(1); feds[cur] = []
    elif cur and line.startswith("- "):
        mm = re.match(r"- (\d+): (.+?)(?:\s+`\[youth\]`)?$", line)
        if mm:
            feds[cur].append((mm.group(1), mm.group(2)))

WOMEN = re.compile(r"\b(women|woman|female|femin|donne|femminile|frauen|damen|ženy|zeny|ženske|zenske|"
    r"ženski|zenski|kobiet|kobieca|žene|zene|dames|naiset|kvinnor|kvinner|kvinder|γυναικ|женськ|женск|"
    r"nữ|wvl|feminin|feminino|femenin)\b", re.I)
MEN = re.compile(r"\b(men|man|male|mužsk|muski|muški|männer|manner|maschile|moški|moski|mężczy|meska|"
    r"ανδρ|heren|miehet|herrar|herrer|чолов|мужск|masculin|masculino|vir[ií]e|karla|vyr)\b", re.I)
YOUTH = re.compile(r"\b(youth|junior|u-?\d{1,2}|u1\d|u2\d|cadet|kadet|boys|girls|mlad|jeun|sub-?\d|"
    r"young|aspirant|allievi|giovan|infantil|minim|benjam|esperan|academy|school|college|university)\b", re.I)
CUP = re.compile(r"\b(cup|coppa|kypello|κ[υύ]πελλ|pokal|beker|cupa|puchar|куп|кубок|taça|taca|copa|"
    r"supercup|super cup|supercoppa|super coppa|supercopa|superkup|τελικ|final four|playoff|play-off)\b", re.I)
SECOND = re.compile(r"\b(2\.|second|a2|serie b|division 2|2nd|b liga|1\.?\s*liga b|ii liga|2 liga|"
    r"second division|segunda|zweite|deuxi)\b", re.I)

def season(lbl):
    m = re.search(r"(20\d{2})\D{1,3}(20\d{2}|\d{2})", lbl)
    if m: return f"{m.group(1)}-{m.group(2)[-2:]}"
    m2 = re.search(r"\b(\d{2})[/-](\d{2})\b", lbl)
    return f"20{m2.group(1)}-{m2.group(2)}" if m2 else None

def base(lbl):  # strip season + sponsor-ish leading words for grouping
    b = re.sub(r"\b20\d{2}\D{1,3}(20\d{2}|\d{2})\b", "", lbl)
    b = re.sub(r"\b\d{2}[/-]\d{2}\b", "", b)
    return re.sub(r"\s+", " ", b).strip().lower()

for fed, comps in feds.items():
    groups = defaultdict(dict)  # base -> {season/idx: cid}
    seasonless = defaultdict(list)
    for cid, lbl in comps:
        if not WOMEN.search(lbl): continue
        if MEN.search(lbl): continue
        if YOUTH.search(lbl) or CUP.search(lbl) or SECOND.search(lbl): continue
        s = season(lbl)
        if s: groups[base(lbl)][s] = int(cid)
        else: seasonless[base(lbl)].append((int(cid), lbl))
    # keep groups that look like a recurring top league (>=2 seasons) or notable season-less
    out = {b: sea for b, sea in groups.items() if len(sea) >= 2}
    if out or seasonless:
        print(f"\n### {fed}")
        for b, sea in sorted(out.items(), key=lambda kv: -len(kv[1])):
            ss = dict(sorted(sea.items(), reverse=True))
            print(f"  [{len(ss)}s] {b[:55]:55s} {list(ss.items())[:3]}")
        for b, lst in seasonless.items():
            if len(lst) >= 2:
                print(f"  [SEASONLESS {len(lst)}] {b[:50]:50s} ids={sorted(c for c,_ in lst)[-6:]}")
