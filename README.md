# volley-raw-data

Raw volleyball stats source files for **VolleyRatings**. The loader parses these
and upserts them into the database. **Nothing here is thrown away** — every stat
is stored, even ones we don't display yet.

## How to add data

Drop files into `raw/<country>/`. The **filename** carries all the metadata, so
name every file exactly like this:

```
<country>__<gender>__<competition>__<season>[__<team>].xls
```

- `country`  — `greece`, `italy`, `poland`, …
- `gender`   — `men` | `women`
- `competition` — `league` | `cup` | `supercup`
- `season`   — `2026-27`, `2025-26`, …
- `team` (optional) — only for per-team exports (needed for the **women's**
  DataProject sites, whose All-Players export has a blank Team column)

### Examples
```
raw/greece/greece__men__league__2026-27.xls
raw/greece/greece__women__league__2026-27__panionios.xls
raw/greece/greece__women__cup__2025-26__olympiacos.xls
```

## Sources & format

- **DataProject** (Greece, Italy, Poland, Turkey, France, Brazil, …): the green
  Excel icon on the **Statistics → All Players** (or **Team players**) tab.
  35-column format. No digs.
- **NCAA**, **FIVB**: different formats — handled by separate parsers.

See the VolleyRatings repo for the loader.
