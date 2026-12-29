"""Regression checks for the Crust Quest merge logic, validated against the LIVE data.json.

Usage: python3 machinery/test_merges.py [data.json] [merge_cases.json]

Each case is a pair of source-entry specs {k: source_code, n: name_regex, near?: [lat,lon]}.
  must_merge     -> both specs must resolve to the SAME map entry (merged together)
  must_not_merge -> the two specs must resolve to DIFFERENT entries (kept separate)

An entry "contains" a spec if the spec's source code + name regex match the entry's primary
(k,n) OR any of its `also` subspots. `near` (optional) disambiguates when a regex matches
several spots: the candidate closest to `near` (and within ~2 km) wins.
"""
import json, re, sys, math

BASE = sys.argv[1] if len(sys.argv) > 1 else "data.json"
CASES = sys.argv[2] if len(sys.argv) > 2 else "machinery/merge_cases.json"
D = json.load(open(BASE))
T = json.load(open(CASES))
ENTRIES = D["mine"] + D["others"]

def km(a, b, c, d):
    return math.hypot((a - c) * 111, (b - d) * 85)

def units(entry):
    """Yield (k, name, lat, lon) for the entry's primary spot and every `also` subspot."""
    yield entry.get("k"), entry.get("n") or "", entry.get("la"), entry.get("lo")
    for s in entry.get("also", []) or []:
        yield s.get("k"), s.get("n") or "", s.get("la"), s.get("lo")

def find_entry(spec):
    """Return the index of the entry best matching spec, or None."""
    k, pat = spec.get("k"), re.compile(spec["n"], re.I)
    near = spec.get("near")
    best, best_d = None, 1e9
    for i, e in enumerate(ENTRIES):
        for uk, un, ula, ulo in units(e):
            if uk != k or not pat.search(un):
                continue
            if near and ula is not None:
                d = km(near[0], near[1], ula, ulo)
                if d < best_d:
                    best, best_d = i, d
            elif best is None:
                best, best_d = i, 0
    # if `near` given, require the match be within 2 km (else it's a different spot)
    if near and best_d > 2.0:
        return None
    return best

def run(cases, want_same):
    passed = fails = 0
    out = []
    for a, b in cases:
        ia, ib = find_entry(a), find_entry(b)
        if ia is None or ib is None:
            out.append(("MISS", a["n"], b["n"], f"a={ia} b={ib}"))
            fails += 1
            continue
        same = ia == ib
        ok = same == want_same
        passed += ok
        fails += (not ok)
        out.append(("PASS" if ok else "FAIL", a["n"], b["n"],
                    "merged" if same else "separate"))
    return passed, fails, out

print(f"data: {BASE}  entries: {len(ENTRIES)}")
tot_p = tot_f = 0
for label, key, want in [("MUST MERGE", "must_merge", True),
                         ("MUST NOT MERGE", "must_not_merge", False)]:
    p, f, out = run(T.get(key, []), want)
    tot_p += p; tot_f += f
    print(f"\n== {label} ==  {p} pass / {f} fail")
    for status, na, nb, how in out:
        flag = "" if status == "PASS" else "  <<<"
        print(f"  [{status}] {na[:40]!r:42} <-> {nb[:34]!r:36} {how}{flag}")
print(f"\nTOTAL: {tot_p} pass / {tot_f} fail")
sys.exit(1 if tot_f else 0)
