# Crust Quest Mega Map

A worldwide street-skating spot map — the public project behind **@crust.quest**. Aggregates skate spots from many community sources plus the owner's own curated pins, with photos, clips, filters, and tags.

This repository is the **durable home** for the project's build system and data, so the work can never again be lost to an ephemeral workspace reset. The live, interactive map currently runs as a Claude artifact; the goal of this repo is to rebuild and host it here (GitHub Pages) with no storage cap, so new spots and photos can keep being added.

## Current state (Dec 2026)

- **Live map:** ~74,000 spots with photos, hosted as a Claude artifact (seq 201). Still intact and usable; capped at ~1 GB of embedded photo assets.
- **This repo:** being stood up as the uncapped rebuild target. Recovered tooling is committed here; raw data snapshots that contain the owner's private/home pins are kept **out** of this public repo and held privately.

## What was lost in a workspace reset (being rebuilt)

- `build_mega.py` — the megamap compiler (data assembly + sprite-sheet photo packing).
- The packed sprite sheets (the ~1 GB of embedded photos) — these live only in the live artifact.
- The locally cached source photos.

## What survived (recovered)

- **Data snapshots:** the owner's curated pins, the 60 Google "Saved" lists, IG post matches, Long Island map data, review data. (Held privately — not committed here.)
- **Source crawlers** (in `scripts/`): Find Skate Spots, Four Wheels Rolling, Skate Seeker, plus the media fetcher.
- **mega_staging/**: ShredSpots photo batch + manifests.

## Rebuild roadmap

1. **Foundation (this commit):** repo + recovered crawler tooling + roadmap.
2. **Recover current map data** from the live artifact (the 74k-spot dataset + map page + geo overlays), scrubbed of private pins.
3. **Recover photos** — salvage the existing sprite sheets out of the live artifact (reuses the existing photo work instead of re-crawling 70k images).
4. **Host on GitHub Pages** — wire the map page to load data + sprites as repo files; deploy; verify.
5. **Extend** — fold in the latest Google takeout and the ShredSpots backlog (data + photos), which the 1 GB artifact cap previously blocked.

## Data sources

Find Skate Spots · Four Wheels Rolling · Skate Seeker · Spotsesh · Shred Spots · Loke · Joe's Skate Spots map · Instagram (@crust.quest) · Google "Saved" / Labeled places.

## Conventions

- A **📍 line in an IG caption is the exact pin name** (a 📍 that's only a town doesn't count).
- Flags: waxed / crusty / potential / gone. Obstacle types: Ledge, Bank, Rail, Hubba, Curb, Manny pad, DIY, Transition, Gap-Stairs, Skatepark.
- Video notes carry a timestamp (e.g. "overthink 6:58") → built into `&t=<secs>s` links.
