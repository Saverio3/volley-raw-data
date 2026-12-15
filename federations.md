# DataProject federation codes

The `fed` code is the subdomain before `-web.dataproject.com`.
Run the **discover** workflow with a code to list that federation's competitions + IDs
(all years, men/women, league/cup/supercup). Then add the IDs to `config.json`.

Note: some countries split men/women across two sites (e.g. Greece: `eope` women, `hvl` men);
most use a single federation site with separate competitions inside it. If a code shows the
wrong country when you run discover, try the alternatives or tell me the country.

## Europe
| Country | Code |
|---|---|
| Albania | fshv |
| Baltic League | bvl |
| Belgium | bevl |
| Bosnia & Herzegovina | osbih |
| Bulgaria | bvf |
| Germany (Bundesliga) | vbl |
| Croatia | hos |
| Czech Republic | cvf |
| Estonia | evf |
| Faroe Islands | fbf |
| Finland | lml |
| Greece (women / federation) | eope |
| Greece (men league) | hvl |
| Hungary | hvf |
| Iceland | bli |
| Israel | iva |
| **Italy** | **fipav** |
| Kazakhstan | vfrk |
| Latvia | latvf |
| **France** (Ligue Nationale de Volley) | **lnv** |
| Lithuania | lvf |
| Malta | mva |
| Norway | nvbf |
| Portugal | fpv |
| Romania | frv |
| **Serbia** | **ossrb** |
| Slovakia | svf |
| Slovenia | ozs |
| Spain | rfevb |
| Sweden | svbf |
| Switzerland | swi |
| Turkey | tvf |
| Ukraine | uvf |
| Ukraine (Pro League) | pvlu |

## South America
| Country | Code |
|---|---|
| Argentina | feva |
| Brazil | cbv |
| Cordoba (Argentina) | fcv |
| Peru | fpdv |

## Workflow
1. **discover** → enter a code → read competition IDs (note which are league/cup/supercup, men/women, and the season).
2. Edit **config.json** → add `"<country>-<gender>"` with `fed` + competition IDs per season.
3. **download** → pulls the official `.xls` files.
4. **load_clean** → loads them into the database.
