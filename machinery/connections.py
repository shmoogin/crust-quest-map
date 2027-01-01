#!/usr/bin/env python3
"""Rebuild web.json (the "web of connections") from data.json — #137.

Reconstructed from the live index.html contract (the original connections.py was lost with the
ephemeral workspace). Format + spot-ID hash are EXACT (validated 100% against the old web.json):

web.json = {v, gen, ids:[spot _id...], V:[[title,ytid,[ref],[ts]]], L:[place], P:[[handle,roles,[ref]]],
            s:{_id:[v_refs, p_refs, n_refs, u_refs]}}  where a "ref" is an index into ids[].
  v_refs = [index into V];  p_refs = [[L_index, ref, ref...]];  n_refs = [ref];  u_refs = [index into P]
Spot _id = base36 of cyrb53 kept to 40 bits over UTF-16 units of  k|n|R5(la)|R5(lo) ; data order
(mine then others) settles collisions with -2, -3...  (identical to index.html webHash/R5).

Relations (per the spec at transcript ~line 48016):
  V same video part : spots sharing a YouTube id (pt[].id), ordered by timestamp.
  p same place      : within 200 m sharing an extracted place name (Park/Plaza/School/Bridge/...).
  n around here     : up to 6 nearest within 400 m that share an obstacle tag.
  u same people     : spots sharing an IG handle (acct/ac posted, at tagged, @mention credited).
Run after every data.json rebuild:  python3 machinery/connections.py
"""
import json, math, re, collections, time, sys

DATA = sys.argv[1] if len(sys.argv) > 1 else '/home/claude/crust-quest-map/data.json'
OUT  = sys.argv[2] if len(sys.argv) > 2 else '/home/claude/crust-quest-map/web.json'

def webHash(s):
    u = s.encode('utf-16-le'); h1 = 0xdeadbeef; h2 = 0x41c6ce57
    for i in range(0, len(u), 2):
        c = u[i] | (u[i+1] << 8)
        h1 = (((h1 ^ c) & 0xFFFFFFFF) * 2654435761) & 0xFFFFFFFF
        h2 = (((h2 ^ c) & 0xFFFFFFFF) * 1597334677) & 0xFFFFFFFF
    h1 = ((h1 ^ (h1 >> 16)) * 2246822507) & 0xFFFFFFFF
    h1 = (h1 ^ (((h2 ^ (h2 >> 13)) * 3266489909) & 0xFFFFFFFF)) & 0xFFFFFFFF
    h2 = ((h2 ^ (h2 >> 16)) * 2246822507) & 0xFFFFFFFF
    h2 = (h2 ^ (((h1 ^ (h1 >> 13)) * 3266489909) & 0xFFFFFFFF)) & 0xFFFFFFFF
    return (h2 & 255) * 4294967296 + h1
def b36(n):
    if n == 0: return '0'
    d = '0123456789abcdefghijklmnopqrstuvwxyz'; o = ''
    while n: n, r = divmod(n, 36); o = d[r] + o
    return o
def R5(x): return '' if x is None else str(math.floor(x * 1e5 + .5))
def km(a, b, c, d): return math.hypot((a - c) * 111000, (b - d) * 85000 * math.cos(math.radians((a + c) / 2)) / 85000 * 85000)
def dist_m(s, t):
    return math.hypot((t['lo'] - s['lo']) * math.cos(math.radians((s['la'] + t['la']) / 2)) * 111320, (t['la'] - s['la']) * 110540)

D = json.load(open(DATA))
ALL = []
for s in D['mine'] + D['others']:
    if s.get('la') is None or s.get('lo') is None: continue
    ALL.append(s)

# ---- stable _id in data order (mine then others), with -2/-3 collision suffixes (matches index.html) ----
seen = {}
for s in ALL:
    base = b36(webHash(f"{s.get('k')}|{s.get('n')}|{R5(s.get('la'))}|{R5(s.get('lo'))}"))
    if base in seen:
        j = 2
        while f"{base}-{j}" in seen: j += 1
        base = f"{base}-{j}"
    seen[base] = s; s['_id'] = base; s['la'] = float(s['la']); s['lo'] = float(s['lo'])

# ---- spatial grid (~0.01deg ~ 1.1km cells) ----
grid = collections.defaultdict(list)
for i, s in enumerate(ALL): grid[(round(s['la'], 2), round(s['lo'], 2))].append(i)
def nearby(s, rad_m):
    out = []
    dr = int(rad_m / 1000 / 1.0) + 1
    la0, lo0 = round(s['la'], 2), round(s['lo'], 2)
    for dl in range(-dr, dr + 1):
        for dn in range(-dr, dr + 1):
            for j in grid.get((round(la0 + dl * 0.01, 2), round(lo0 + dn * 0.01, 2)), []):
                t = ALL[j]
                if t is s: continue
                if dist_m(s, t) <= rad_m: out.append(t)
    return out

OBST = ['Ledge','Bank','Rail','Hubba','Manny','Curb','Gap','Stairs','Stair','Bump','Hip','Pole Jam','Wallride','Cellar','Ditch','Pool','Bowl','Pyramid','Block','Bench','Planter','Drop','Set']
def obstacles(s):
    return set(t for t in (s.get('tg') or []) if t and t != 'Other')

PLACE = re.compile(r'\b((?:[A-Z][A-Za-z.\'0-9]+\s+){0,3}(?:Park|Parkway|Plaza|Playground|School|Schoolyard|Bridge|Hall|Square|Center|Centre|University|College|Library|Museum|Garden|Gardens|Mall|Station|Church|Cathedral|Academy|Institute|Temple|Courthouse|Memorial|Terminal|Pier|Campus|Banks|Ledges|Steps|Building))\b')
PS = re.compile(r'\bP\.?S\.?\s*\d+\b')
def place_of(s):
    n = s.get('n') or ''
    m = PS.search(n)
    if m: return re.sub(r'\s+', ' ', m.group(0).replace('.', '').upper())
    m = PLACE.search(n)
    if m: return re.sub(r'\s+', ' ', m.group(1).strip())
    return None

HANDLE = re.compile(r'@([A-Za-z0-9._]{2,30})')
def handles(s):
    # (handle, role): a posted (acct/ac), t tagged (at), c credited (@mention in desc)
    out = {}
    for f in ('acct', 'ac'):
        v = s.get(f)
        if isinstance(v, str) and v.strip(): out.setdefault(v.strip().lstrip('@').lower(), set()).add('a')
    for u in (s.get('at') or []):
        if isinstance(u, str) and u.strip(): out.setdefault(u.strip().lstrip('@').lower(), set()).add('t')
    for fld in ('d', 'no'):
        for m in HANDLE.findall(s.get(fld) or ''):
            out.setdefault(m.lower(), set()).add('c')
    return out

# ---- build relations ----
V, L, P = [], [], []
Lidx, Pidx = {}, {}
s_rel = collections.defaultdict(lambda: [[], [], [], []])  # _id -> [v, p, n, u]
ref_used = set()
def ref(s): ref_used.add(s['_id']); return s

# V: same YouTube id
vid = collections.defaultdict(list)
for s in ALL:
    for p in (s.get('pt') or []):
        if isinstance(p, dict) and p.get('id'):
            vid[p['id']].append((s, p.get('t', -1) if p.get('t') is not None else -1, p.get('ti') or ''))
for yt, lst in vid.items():
    bysp = {}
    for s, t, ti in lst:
        if s['_id'] not in bysp or (t is not None and t >= 0): bysp[s['_id']] = (s, t, ti)
    grp = sorted(bysp.values(), key=lambda x: (x[1] if x[1] is not None and x[1] >= 0 else 1e9))
    if len(grp) < 2: continue
    title = next((ti for _, _, ti in grp if ti), '')
    vi = len(V)
    V.append([title, yt, [ref(s)['_id'] for s, _, _ in grp], [int(t) if t is not None else -1 for _, t, _ in grp]])
    for s, _, _ in grp: s_rel[s['_id']][0].append(vi)

# p: same place within 200m
placed = {}
for s in ALL:
    pl = place_of(s)
    if pl: placed.setdefault(pl, []).append(s)
for s in ALL:
    pl = place_of(s)
    if not pl: continue
    others = [t for t in placed[pl] if t is not s and dist_m(s, t) <= 200]
    if not others: continue
    if pl not in Lidx: Lidx[pl] = len(L); L.append(pl)
    s_rel[s['_id']][1].append([Lidx[pl]] + [ref(t)['_id'] for t in others[:8]])

# n: up to 6 nearest within 400m sharing an obstacle
for s in ALL:
    ob = obstacles(s)
    if not ob: continue
    cand = [(dist_m(s, t), t) for t in nearby(s, 400) if obstacles(t) & ob]
    cand.sort(key=lambda x: x[0])
    refs = [ref(t)['_id'] for _, t in cand[:6]]
    if refs: s_rel[s['_id']][2] = refs

# u: same people
handmap = collections.defaultdict(list)  # handle -> [(s, role)]
for s in ALL:
    for h, roles in handles(s).items():
        for r in roles: handmap[h].append((s, r))
for h, lst in handmap.items():
    sps = {}
    for s, r in lst: sps.setdefault(s['_id'], [s, set()])[1].add(r)
    if len(sps) < 2: continue
    roles = ''.join(sorted(set(r for _, rs in sps.values() for r in rs)))
    pi = len(P)
    P.append(['@' + h, roles, [ref(s)['_id'] for s, _ in sps.values()]])
    for s, _ in sps.values(): s_rel[s['_id']][3].append(pi)

# ---- compact: ids[] = referenced spots; relations -> indices into ids ----
ids = [sid for sid in (s['_id'] for s in ALL) if sid in ref_used]
idx = {sid: i for i, sid in enumerate(ids)}
def toi(sid): return idx[sid]
Vc = [[ti, yt, [toi(x) for x in refs if x in idx], ts] for ti, yt, refs, ts in V]
Pc = [[h, ro, [toi(x) for x in refs if x in idx]] for h, ro, refs in P]
S = {}
for sid, (v, p, n, u) in s_rel.items():
    p2 = [[li] + [toi(x) for x in rest if x in idx] for (li, *rest) in p]
    n2 = [toi(x) for x in n if x in idx]
    row = [v, [a for a in p2 if len(a) > 1], n2, u]
    while row and not row[-1]: row.pop()   # trim trailing empties
    if row: S[sid] = row

web = {'v': 1, 'gen': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), 'ids': ids, 'V': Vc, 'L': L, 'P': Pc, 's': S}
json.dump(web, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
import os
print(f"web.json: spots_with_relations={len(S)} ids={len(ids)} V={len(Vc)} places={len(L)} people={len(Pc)} | {os.path.getsize(OUT)/1e6:.2f} MB")
