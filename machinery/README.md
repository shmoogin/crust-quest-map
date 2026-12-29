# Crust Quest — merge & curation machinery

The logic that decides how source spots merge and which get filtered out. Restored into the repo
so it is durable and findable (it was previously lost to container recycles — see the project history).

| File | What it is |
|---|---|
| `matcher_v3.py` | The full scored global matcher — one pool, tiered evidence (photo > distinctive name > contained name > note-cites-source > uncommon feature > shared features > same point), hard vetoes (feature family / count / street address), one-entry-per-source. The reference implementation of the merge logic. |
| `park_rule.py` | `is_nonspot()` — the skatepark/shop filter with the EXT_KEEP exceptions (DIY, FDR/BQE, abandoned, 70s, Trinity, Blue Banks, Cassidy, Ramsay, Storrow, Palmyra, UN Plaza, EMC Park…). Extracted verbatim from the live `pipeline/merge_v2.py`. |
| `test_merges.py` | Regression harness — validates the LIVE `data.json` against `merge_cases.json`. `python3 machinery/test_merges.py data.json machinery/merge_cases.json`. |
| `merge_cases.json` | User-confirmed ground-truth: `must_merge` / `must_not_merge` pairs. Grows as new cases are flagged. |
| `RULES.md` | The canonical curation + merge + town-layer rules (the project's constitution). |
| `whats_new.py` | Builds the "What's new N" badge/section from newly added spots. |
| `vault_make.py` | Vault/bundle logic. |
| `sources.json`, `sources_registry.py` | Source registry: code → {label, priority}. Priority decides whose name leads a merged pin. |

**The live build currently runs `pipeline/merge_v2.py`** (a port of this logic, with the new-source type-code
handling). `matcher_v3.py` is the fuller reference; reconcile the two before any full re-merge.

Current regression status (Dec 29, live data.json): **8/8 resolvable cases pass.** One known under-merge remains
(the user's "Formed Barrier DIY · Queens, NY" has not merged with Joe's "Cemented Jersey Barrier") — tracked as a
merge-audit item, not fixed by re-running the matcher yet (a full re-merge is a separate, deliberate step).
