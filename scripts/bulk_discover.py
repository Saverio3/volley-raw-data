"""Sweep every DataProject federation and list its competitions (ID + label) into discovery.md,
so we can pick the real leagues/cups per country to load. Fast: HTTP only, no browser."""
import requests, re

FEDS = {
 "fshv": "Albania", "bvl": "Baltic League", "bevl": "Belgium", "osbih": "Bosnia & Herzegovina",
 "bvf": "Bulgaria", "vbl": "Germany", "hos": "Croatia", "cvf": "Czechia", "evf": "Estonia",
 "fbf": "Faroe Islands", "lml": "Finland", "eope": "Greece (fed/women)", "hvl": "Greece (men)",
 "hvf": "Hungary", "bli": "Iceland", "iva": "Israel", "fipav": "Italy (federation)",
 "vfrk": "Kazakhstan", "latvf": "Latvia", "lnv": "France", "lvf": "Lithuania", "mva": "Malta",
 "nvbf": "Norway", "fpv": "Portugal", "frv": "Romania", "ossrb": "Serbia", "svf": "Slovakia",
 "ozs": "Slovenia", "rfevb": "Spain", "svbf": "Sweden", "swi": "Switzerland", "tvf": "Turkey",
 "uvf": "Ukraine", "pvlu": "Ukraine (Pro)", "feva": "Argentina", "cbv": "Brazil",
 "fcv": "Cordoba (ARG)", "fpdv": "Peru",
}
YOUTH = re.compile(r"\bU-?\d{2}\b|junior|juniori|giovan|jeun|genç|genc|mladi|youth|kadet|cadet|мла|U1\d|U2\d", re.I)

out = ["# DataProject discovery — all federations", "", "Senior comps listed first; youth marked `[youth]`. Pick league/cup IDs per country to load.", ""]
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
for fed, country in FEDS.items():
    try:
        html = s.get(f"https://{fed}-web.dataproject.com/MainHome.aspx", timeout=45).text
    except Exception as e:
        out.append(f"## {country} — `{fed}` — ERROR ({str(e)[:40]})\n"); continue
    pairs = re.findall(r'(?:CompetitionHome|CompetitionMatches)\.aspx\?ID=(\d+)[^>]*>\s*([^<]{2,65}?)\s*<', html)
    seen = {}
    for cid, lbl in pairs:
        seen.setdefault(cid, lbl.strip())
    seen = {k: v for k, v in seen.items() if v}
    out.append(f"## {country} — `{fed}` ({len(seen)} competitions)\n")
    for cid, lbl in sorted(seen.items(), key=lambda x: int(x[0])):
        out.append(f"- {cid}: {lbl}" + ("  `[youth]`" if YOUTH.search(lbl) else ""))
    out.append("")
    print(f"{fed}: {len(seen)}")
open("discovery.md", "w", encoding="utf-8").write("\n".join(out))
print("DONE")
