# Crust Quest Mega Map — repo anchor (read first)

Worldwide street-skating spot map. Live: `shmoogin.github.io/crust-quest-map`. Owner: GitHub **shmoogin** / IG **@crust.quest**.

> **This is a PUBLIC repo. The full project memory, the complete chat transcript, every recovered script, and the
> PRIVATE privacy markers live in the private vault `github.com/shmoogin/crust-quest-vault` (see its `CLAUDE.md`).
> Load that first when picking this project up.** Nothing sensitive goes here.

## PRIVACY — mandatory before every push (markers are in the private vault, not written here)
The user's home and old-home addresses + coordinates must NEVER reach this public repo or the live site. The exact
strings to grep for are listed in the private vault's `CLAUDE.md` §0. **Before every push, grep the payload against
those markers — all must be 0 — and never commit the raw transcript or the user's private home pin** (`mine[0]`).

## Layout
- `index.html` — the whole app (Leaflet; data-driven). `data.json` — spots `{mine[], others[], nthumb, src, scope}`.
- `sp/` sprites 0–775 here; **776+ on the `media` orphan branch**, served via `raw.githubusercontent.com/shmoogin/crust-quest-map/media/…`
  and routed by the `AS()` redirect map in `assets.json`. `ic/` source icons, `cl/` clips, geo files (`provinces.json`,
  `counties.json`, `urban_areas.json`, `world_cities.json`, `towns/`).
- `pipeline/` — `merge_v2.py` (the live merge+curation build), `preserve_photos.py` (photo→sprite packer), `provinces_build.py`.
- `machinery/` — reference merge logic + regression tests (`matcher_v3.py`, `park_rule.py`, `test_merges.py`, `merge_cases.json`, `RULES.md`). See `machinery/README.md`.

## Hard constraints
- Pages 1 GB cap; `main` ≈ 853 MB. Keep large media on the `media` branch. **Never `git add -A`** (untracked staging
  files bloat main) — add explicit paths. GraphQL + GitHub Releases are BLOCKED for this session; REST + git push work.
- Push path: the session attaches the repo with push creds; clone, commit specific paths, push. Pages cache ~10 min.

## Merge & curation (full detail in `machinery/RULES.md` + the vault)
- Merge: one scored global assignment, one entry per source per spot, hard vetoes (feature family / count / street address),
  never merge two of the user's own pins. Validate with `python3 machinery/test_merges.py data.json machinery/merge_cases.json`.
- Curation: **no skateparks/shops from any source** EXCEPT DIY (FDR/BQE/Kosciuszko/Mayo), street-spots-became-official
  (Trinity, Blue Banks, UN Plaza), city-approved plazas (Palmyra, Cassidy, Ramsay, Storrow, Montreal, EMC Park, Nordic
  school/plaza spots). **If unsure, KEEP it.** Drop hidden-Spotsesh spots. Never place 0,0 pins.
- Town layer (Long Island model): only real town/municipality lines — **no hamlets/CDPs/villages/neighborhoods**; cities yellow.

## Status (Dec 29 2026)
106,744 spots live. 4 new sources (smap/skateapp/shinner/laskate) merged + 56,716 photos preserved as sprites on media.
Global province coloring + yellow cities + county fusion + 174-country town lines, all layers on by default.
**Open:** finish photo recovery for the lost-sprite tail (Instagram + ShredSpots/Sk8spots/mine from the user's PC datasets +
Skate Seeker); town-level filter to strip CDPs from some countries' ADM2; merge-audit under-merges. Full backlog in the vault's `CLAUDE.md` §11.
