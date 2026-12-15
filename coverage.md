# Coverage tracker

Status of what's been pulled per country. ✓ = downloaded + in `config.json`.
Run `load_clean` to (re)load everything in config into the database.

## Greece  — DataProject (eope women, hvl men)
- Women league: 2022-23 → 2026-27 ✓
- Men league: 2016-17 → 2026-27 ✓
- MISSING: cups, super cups (both genders) — not yet added

## Turkey  — DataProject (tvf) + VolleyStation
- Men league (Efeler): 2016-17 → 2023-24 ✓ (DataProject)
- MISSING: Men 2024-25 → 2026-27, and ALL women (Sultanlar Ligi) — these moved to **VolleyStation**, which needs a separate scraper (not built yet)

## Serbia  — DataProject (ossrb)
- Men league (Superliga): 2020-21 → 2026-27 ✓ (clean, 7 seasons)
- MISSING: women (Superliga Seniorke — needs women mapping fix), cups

## Bulgaria  — DataProject (bvf)
- Men league (NVL Top League): 2021-22 → 2023-24 ✓
- MISSING: men 2024-25 → 2026-27 (not on the menu — likely migrated), women, cups

## France  — DataProject (lnv) — NEEDS INVESTIGATION
- 8 competitions found but all labels blank (JS-rendered) — can't tell league/cup/gender yet. TODO: probe each ID.

## Italy  — NOT on federation site (fipav = 0 competitions)
- SuperLega (men) + Serie A1 (women) are run by the Lega on a different code/platform. TODO: find the right source.

## Platform notes
- **DataProject** (~34 federations, see federations.md): holds the bulk, including historical seasons.
- **VolleyStation**: some leagues migrated here for recent seasons (Turkey women + recent men). Only ~2024-25 onward; older years stay on DataProject. No free export/API found → needs its own Playwright scraper. TODO.

## To do later
- Greek + other cups / super cups
- VolleyStation scraper (Turkey recent/women, and any other migrated leagues)
- Women self-contained team mapping (so new countries' women clubs populate without the match archive)
