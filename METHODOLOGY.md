# VolleyRatings — Methodology & Decisions (single source of truth)

_Last updated: 2026-12-24._ This file documents how every rating, weight, projection and manual change
was produced, what is **data-driven** vs **calibrated (judgment)** vs **manually fixed**, and the known
limitations. Keep it updated when the models change.

---

## 0. TL;DR — what to trust
| Component | Basis | Confidence |
|---|---|---|
| Within-level player ranking | Data (production percentile in league+position) | High |
| European league weights | Data (international anchor, validated +13.5% hit%) | High |
| Cross-level rating *ordering* (HS<college<pro, D1>D2>D3) | Data (advancement/intake) | High |
| Cross-level *spacing* (the gap sizes) | **Calibrated judgment** (FM/FIFA-style) | Medium — see §3 |
| US-pro / college / HS weights | Ordering data-backed, spacing calibrated | Medium |
| Men's college weights | Analogy to women (no men's bridge analysis yet) | Low |
| HS→college odds | Data (per-position AUC 0.72-0.82) | Medium-High |
| College→pro **level/odds** | Data (AUC 0.90 / 0.93) | High |
| College→pro **absolute projected rating** | Does NOT work (R²0.04) — not shipped | — |

**Central empirical finding (tested 3 ways):** *production does not transfer across leagues.* A player's
hit% barely changes when she moves leagues (within-player EU↔EU corr(Δstrength,Δhit%) = −0.016; joint
fixed-effects reproduce the known EU anchor at only R²=0.06; outcome-anchored rank→reached-level recovers
the *ordering* (corr +0.23) but collapses the *magnitudes*). Consequence: we can **order** levels and
**rank within** a level from data, but the **gap sizes between levels are set by calibrated judgment**,
anchored to the European scale (top) and a realistic HS floor — exactly how Football Manager / FIFA set
division deltas.

---

## 1. Data sources & coverage
- **Europe / international pro:** DataProject / federation feeds (per-country `*_a1_*` leagues) + CEV cups;
  Volleyball World international for the anchor. ~257k player-seasons, ~70 leagues, both genders.
- **US college:** NCAA D1/D2/D3 + NAIA (women), NCAA National Collegiate/D3 + NAIA (men). PrestoSports S3 feeds (NAIA) + NCAA sources.
- **US pro (women):** LOVB, MLV, Athletes Unlimited (pyvolleydata / VolleyStation).
- **High school (women/girls):** MaxPreps (print endpoints via VPN'd browser). 42,141 players / 68,618 player-seasons, seasons 2017-2021 (more being scraped). No men's HS.
- Config source of truth: `lib/config/*` in the app repo; league rows + `strength_coefficient` live in Supabase `leagues`.

---

## 2. League strength weights (`leagues.strength_coefficient`, 0-1, higher = stronger)
**Men and women are SEPARATE scales** (no shared players) — never compare a men value to a women value.

### 2a. European scale — DATA (high confidence)
Method (v3, live): **international anchor** — for each league compare its players' domestic hit% to the
*same players'* international (Volleyball World) hit%; `easiness = domestic − intl`, `strength = inverse`,
shrunk toward the gender mean by player count (K=15). Earlier v2 used two-way fixed effects with bridge
players (CEV as main bridge). **Validated** out-of-sample (leave-one-stint-out): adding league weights
improved hit% prediction **+13.5%**, points/set **+18.9%**. CEV cups use manual priors (scorer-only data).

### 2b. 2026-12-24 adjustments (CEV-informed + US/college/HS)
External review (ChatGPT, using CEV's 2027 country-allocation table = real European club results 2023-25)
improved the European *ordering*. Adopted the well-supported moves fully, halved the club-driven ones
(CEV rewards a country's top 1-2 clubs, not league depth):
- **Women:** Poland (Tauron) 0.66→**0.74**, Japan 0.66→**0.72**, Romania 0.58→**0.60**.
- **Men:** Germany 0.62→**0.70**, Japan 0.72→**0.78**, Greece 0.57→**0.62**, Belgium 0.52→**0.58** (half), Portugal 0.45→**0.52**.
- **US pro women (roster-based, not a production bridge — see §0 finding):** LOVB **0.66** > AU **0.63** > MLV **0.62** (LOVB signed ~10 of the USA Paris 2024 silver team).
- **College/HS women (structural; ordering from HS-intake quality: D1 .78 > D2 .70 > NAIA .61 > D3 .56):** D1 **0.50**, D2 **0.42**, NAIA **0.40**, D3 **0.38**, HS **0.25**. (Fixes an earlier inversion where D1 sat above mid-European pro leagues.)
- **College men (analogy, LOW confidence — no men's bridge analysis yet):** NCAA National Collegiate **0.48**, NAIA **0.40**, NCAA D3 **0.36**.

### 2c. Full current weights
**Women:** Italy 1.00 · Turkey 0.98 · CEV-CL 0.88 · Brazil 0.78 · Poland 0.74 · CEV-Cup 0.72 · Japan 0.72 ·
LOVB 0.66 · AU 0.63 · MLV 0.62 · Germany 0.62 · CEV-Challenge 0.60 · France 0.60 · Serbia 0.60 · Romania 0.60 ·
Greece 0.56 · Bulgaria/Czechia/Spain 0.55 · Croatia/Slovenia 0.54 · Slovakia/Switzerland 0.52 · **NCAA D1 0.50** ·
Belgium 0.50 · Israel/Sweden 0.48 · Bosnia 0.47 · Finland/Portugal 0.46 · Iceland/Lithuania/Norway 0.44 ·
**NCAA D2 0.42** · **NAIA 0.40** · **NCAA D3 0.38** · **HS 0.25**.
**Men:** Italy 1.00 · Poland 0.97 · CEV-CL 0.90 · Brazil 0.82 · Japan 0.78 · CEV-Cup 0.74 · France 0.74 ·
Turkey 0.70 · Germany 0.70 · Slovenia 0.64 · Serbia 0.63 · CEV-Challenge 0.62 · Greece 0.62 · Czechia 0.60 ·
Belgium 0.58 · Romania 0.56 · Bulgaria/Spain 0.55 · Croatia/Portugal 0.52 · Switzerland/Israel/Ukraine 0.50 ·
**NCAA NC 0.48** · Bosnia 0.47 · Sweden/Slovakia 0.46 · Norway 0.44 · Lithuania 0.43 · Iceland/Latvia 0.42 ·
**NAIA 0.40** · **NCAA D3 0.36**.

---

## 3. Player rating engine — CA scale (`player_ratings`, method `ca-v1`, LIVE)
One comparable 0-99 rating across every level. **76,503 players** (women 61,756 + men 14,752) as of 2026-12-24.

**Within-level rank (DATA):** per (league, position, gender) a production index → percentile.
Position indices: OH/OPP = 0.6·z(kills/set) + 0.4·z(hit%); MB = 0.4·z(kills/set)+0.3·z(hit%)+0.3·z(blocks/set);
S = 0.8·z(assists/set)+0.2·z(digs/set); L = 0.6·z(digs/set)+0.5·z(recept/set)−0.2·z(serve-err/set).
(Per-position stat importance confirmed earlier by elastic-net: OH←kills+reception, MB←block+hit%, S←assists, L←low-reception-errors+digs. Elastic-net beat gradient-boosting at every position, so the interpretable model is also the most accurate.)

**Cross-level CA (CALIBRATED spacing):**
`band = 20 + 68·strength_coefficient` ; `CA = clip(round(band + 28·(percentile − 0.5)), 20, 99)`.
Top-compressed by design (only ~0.3% women / 1.5% men reach 90+). Stored: `rating`=CA, `ca`, `within_level`
(1-99 for in-league leaderboards), `tier` (gold ≥75 / platinum ≥60 / bronze), `method`='ca-v1'.

**Validation (passed):** median CA per league tracks its band and is correctly ordered in both genders;
face checks hold — Women: HS median 37 (elite ~50) ‹‹ D1 54 ‹‹ LOVB 66 ‹‹ Brazil 74 ‹‹ Italy 88.
Men: NCAA 53 ‹‹ Serbia/Greece 62 ‹‹ Brazil 76 ‹‹ Italy 88.

Scripts: `pilot/compute_women.py`, `pilot/compute_men.py` (compute) → `data/player_ratings.json` →
`scripts/load_player_ratings.py` via `.github/workflows/loadratings.yml`.

---

## 4. Projections / odds
**Rule (data-driven):** project **odds and level**, never an absolute future rating.
- **HS → college** (per-position models on linked outcomes): reach-college odds. AUC OH 0.82 / Setter 0.78 / MB 0.77 / Libero 0.72 (pooled 0.78). HS players get **odds + likely division**, not a potential number.
- **College → pro** (`ncaa_prospect`, 337 college→pro links + match-level opponent adjustment): P(go pro) **AUC 0.90**, P(reach top league) **AUC 0.93**. College players get a **Pro Outlook / Top-league Outlook percentile + tier + similar past players**.
- **College → pro absolute projected rating: R²≈0.04 — DOES NOT WORK and is NOT shipped.** The absolute number is driven by *which league a player signs in* (agent/money/timing), not her college play.

---

## 5. Entity resolution (cross-level links)
- **HS ↔ college:** school-aware matcher (name + HS school/state + hometown + timing window = college-first-year ∈ {grad, grad+1}). 3,721 links in `player_links`, tiered: **hometown-confirmed 740** (safe), **unique-name 1,412**, **unique-name-risky 918** (common surname — may gain a duplicate as more HS data loads; re-run to resolve), **review 651** (manual). `verified` flag for moderation. Sanity: 2017 cohort correctly yields 0 matches (no false links).
- **College ↔ pro:** 337 links (name any-order + pro debut 0-3y after last college season + height ±5cm), placebo false-rate 6.8%.
- **EU ↔ US-pro and intra-EU transfers:** same player_id (148 college↔EU, 115 college↔US-pro, 57 US-pro↔EU, 764 intra-EU).

---

## 6. Manual fixes / data hygiene (2026-12-24)
- **Greek women clubs:** loader bug (women's stats files carried no per-player team → ~432 players collapsed onto one club). Remapped from `eope` roster files (96% matched); `data/gr_fix.json` + `scripts/fix_gr_clubs.py`. **Systemic:** same bug affects other women's EU leagues (ch/de/se/ro 80-88% in one club) — fixable from their roster files, NOT yet done.
- **Test data removed:** 9 fake "Test Athlete" players deleted.
- **Croatia rename:** `hr-a1-women` "SuperLiga Zene" → "Croatia — Women (SuperLiga Žene)" (verified distinct from Serbia; "Extraliga Muži" verified = Slovakia, distinct from Czechia).
- **HS position:** inferred from stat mix (OPP folded into OH — opposites are statistically invisible on a box score, ~1% recall); overridable; college-truth preferred when a player is linked.

---

## 7. Hard rules (do not break)
- Men and women ratings/weights are separate scales.
- Never publish an absolute college→pro projected number (R²0.04). Odds/level only.
- Spacing between levels is calibrated judgment — label it as an *estimate*, not a measured gap.
- Students (minors): no photos/video ever; data only. Opposite/outside split and any photo are player-provided, never inferred.

---

## 8. Known limitations / TODO
- ~2,838 low-sample players (<20 sets; old attacker-v2/libero methods) not yet swept into `ca-v1` — minor cleanup.
- Transfer-prediction validation (hold out a later transfer season, predict destination scoring) — expected to show weights add little, consistent with §0.
- Men's bridge analysis to replace analogy-based men's college weights.
- Strength-of-schedule *within* NCAA D1 (reuse opponent-adjusted features already built for CollegeToPro).
- Systemic women's-league club remap (beyond Greece).
- HS as a separate youth leaderboard; the 0.25 band is provisional until linked senior outcomes validate it.
