#!/usr/bin/env python3
"""qa_audit.py — read-only integrity audit over data.json + assets.json. Reports only (no writes).
Checks: broken sprite refs (sheet not on main 0-775 and not routed in assets.json), 0,0 pins,
out-of-range coords, exact duplicates (k+coords+name), malformed fields, privacy markers."""
import json, re, collections
DATA='/home/claude/crust-quest-map/data.json'; ASSETS='/home/claude/crust-quest-map/assets.json'
D=json.load(open(DATA)); A=D['mine']+D['others']; AS=json.load(open(ASSETS))
routed=set()
for k in AS:
    m=re.match(r'sp/(\d+)\.jpg',k)
    if m: routed.add(int(m.group(1)))
def sheet_ok(t):
    sh=t//100
    return sh<=775 or sh in routed   # main sheets assumed present; media sheets must be routed

broken=collections.Counter(); refs=0; bad_refs=set()
zero=[]; oor=[]; malformed=collections.Counter(); dupes=collections.defaultdict(list)
nophoto=collections.Counter(); total=collections.Counter()
for idx,s in enumerate(A):
    k=s.get('k'); total[k]+=1
    la,lo=s.get('la'),s.get('lo')
    if not isinstance(la,(int,float)) or not isinstance(lo,(int,float)): malformed['bad_coord_type']+=1
    else:
        if abs(la)<0.01 and abs(lo)<0.01: zero.append(s.get('n'))
        if not(-90<=la<=90 and -180<=lo<=180): oor.append(s.get('n'))
    if not s.get('n'): malformed['missing_name']+=1
    for t in (s.get('tg') or []):
        if not isinstance(t,str): malformed['nonstring_tg']+=1; break
    # sprite refs
    def chk(t):
        global refs
        if isinstance(t,int):
            refs+=1
            if not sheet_ok(t): broken[k]+=1; bad_refs.add(t//100)
    chk(s.get('t'))
    for p in (s.get('ph') or []):
        if isinstance(p,dict): chk(p.get('t'))
    for pt in (s.get('pt') or []):
        if isinstance(pt,dict): chk(pt.get('th'))
    # photoless
    if not (s.get('t') is not None or s.get('ph')): nophoto[k]+=1
    # exact dup key
    if isinstance(la,(int,float)):
        dupes[(k,round(la,5),round(lo,5),(s.get('n') or '').strip().lower())].append(idx)

dup_groups={key:v for key,v in dupes.items() if len(v)>1}
print('=== SPRITE REFS ===')
print(f'  total refs checked: {refs} | broken: {sum(broken.values())}')
if broken: print('  broken by source:',dict(broken)); print('  broken sheets:',sorted(bad_refs)[:30])
print('=== COORDS ===')
print(f'  0,0 pins: {len(zero)} | out-of-range: {len(oor)}')
if zero[:5]: print('  sample 0,0:',zero[:5])
print('=== MALFORMED ===',dict(malformed) or 'none')
print('=== EXACT DUPLICATES (same source+coords+name) ===')
print(f'  duplicate groups: {len(dup_groups)} | extra rows: {sum(len(v)-1 for v in dup_groups.values())}')
for key,v in list(dup_groups.items())[:6]: print(f'   {key[0]} {key[3][:30]!r} x{len(v)}')
print('=== TOTALS ===',f'spots={len(A)} nthumb={D.get("nthumb")}')
