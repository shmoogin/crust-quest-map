# Crust Quest: standing rules from the user (always apply)

## Merging
- The same spot logged on several platforms becomes ONE pin (or one off-map spot).
- Different features at a different place stay separate (4 Block Spelman vs 10 Stair Rail; Formed Barrier DIY vs LIE Hill; the satellite dish next to Bell Works).
- **Never merge two entries from the same source**, even if they look like twins. One entry per source per spot. Each Instagram account counts as its own source. (Nov 27)
- **Never merge the user's own pins with each other.** Near-duplicates like Roosevelt Bump/Hump Ledge, Small Bank Grafton and Newport Dam stay separate. (Nov 27)
- Hand links (bigmap/manual_merge.json, manual_ounify.json, shred_manual.json) always win, but still only one per source.
- Enforced by tests/merge_cases.json and scripts/test_merges.py. Run the tests before every publish.

## What goes on the map
- No skateparks or skate shops from any source, except:
  - DIY skateparks (FDR, BQE, Under the K Bridge, Mayo).
  - Pins in the user's Google Maps DIY list.
  - Spots that later became official parks (Garden of Skateable Fruits, Trinity, Blue Banks Albany, UN Plaza).
  - Nordic/European school and plaza "skatespots".
  - Names in bigmap/keep_parks.json.
- Hide what's in bigmap/hide_parks.json.
- **If unsure, keep it.**
- All hidden Spotsesh spots are dropped.
- Focus: the NE megalopolis and the Maritimes, by extension the US.
- 0,0 pins are never placed by guess.

## Town layer
- Only the actual town lines; the Long Island map is the model. No hamlets, CDPs, villages-inside-towns or neighborhoods.
- Every Northeast state plus the Maritimes, colored by county. Cities are yellow; Glen Cove and Long Beach must be yellow.

## Instagram
- Read loaded pages and the DOM only. No IG API calls and no network interception: the safety classifier denied them. Don't work around that.
- Capture captions, location, street and town, every image and clip URL, tags, and comments with usernames.
- Skip skatepark, video-spotlight and photographer/filmer top-N posts.
- Never type the user's passwords or credentials anywhere.

## Working style
- Run things concurrently. Agents are fine. Stay usage-conscious and prefer CPU-only work.
- Loke links use the long sitemap format. Don't publish de-knob or property-alteration admissions.
