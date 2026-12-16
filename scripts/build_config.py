"""Build config.json entries from discovery.md using a hints map (men's top league per country).
Run locally after a discovery sweep. Add countries to HINTS per batch."""
import json, re

# (country, fed): regex for the men's top-division league label
HINTS = {
    ("latvia", "latvf"): r"Latvijas Čempionāts \d\d/\d\d v[īi]riešiem",
    ("lithuania", "lvf"): r"Vyr\w* Tinklinio Čempionatas",
    ("iceland", "bli"): r"(Úrvalsdeild|Unbrokendeild) Karla",
    ("israel", "iva"): r"Men League",
    ("bosnia", "osbih"): r"Premijer Liga.*Mu[sš]karci",
    ("ukraine", "uvf"): r"чоловічих команд Суперліги",
}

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

def season(lbl):
    m = re.search(r"(20\d{2})\D{1,3}(20\d{2}|\d{2})", lbl)
    if m:
        return f"{m.group(1)}-{m.group(2)[-2:]}"
    m2 = re.search(r"\b(\d{2})[/-](\d{2})\b", lbl)
    return f"20{m2.group(1)}-{m2.group(2)}" if m2 else None

cfg = json.load(open("config.json", encoding="utf-8"))
for (country, fed), lrx in HINTS.items():
    seasons = {}
    for cid, lbl in feds.get(fed, []):
        if re.search(lrx, lbl, re.I):
            s = season(lbl)
            if s and s not in seasons:
                seasons[s] = int(cid)
    key = f"{country}-men"
    if seasons:
        cfg[key] = {"fed": fed, "competitions": {"league": dict(sorted(seasons.items(), reverse=True))}}
        print(f"{key}: {len(seasons)} seasons -> {sorted(seasons.keys(), reverse=True)}")
    else:
        print(f"{key}: NONE matched")
json.dump(cfg, open("config.json", "w", encoding="utf-8"), indent=2)
print("config.json updated")
