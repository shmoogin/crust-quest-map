#!/usr/bin/env python3
"""refresh_sources.py — the server-side half of the one Refresh button (reconstructed from the
transcript spec at ~line 48026; original lost in the workspace recycle).

Pulls new spots from the sources Claude can refresh directly and ingests the user-run exporter files,
diffs them against the live data.json, curates (park_rule), and appends genuinely-new spots.
  --only sk8    Sk8Spots: live pull of the open Firebase RTDB (no login), curate, diff, add.
  --only sesh   Spotsesh: ingest a user-run export (spots.json) given with --sesh PATH.
  --only shred  ShredSpots: ingest the extractor's firestore export given with --shred PATH.
Prints new/curated/dup counts per source. Never logs in, never types credentials, never solves captchas.
"""
import argparse, json, math, os, sys, urllib.request
DATA='/home/claude/crust-quest-map/data.json'
def km(a,b,c,d): return math.hypot((a-c)*111,(b-d)*85)

def load_data():
    return json.load(open(DATA))

import re as _re
def is_park(name, stype):
    s=(str(stype or '')+' '+str(name or '')).lower()
    if 'diy' in s: return False
    return any(w in s for w in ('skatepark','skate park','skateboard park','skateboarding park',
        'pumptrack','pump track','bmx','skate shop',' shop','skate spot park'))

_JUNK={'test','testt','tests','testing','tested','asdf','asdf','qwerty','aaa','abc','xxx',
       'new spot','untitled','none','null','na','n/a','spot','skate spot','idk','lol','hi','hello','o','u'}
def is_junk(name):
    n=_re.sub(r'\s+',' ',str(name or '').strip().lower())
    if len(n)<=2: return True                      # single/double char or empty
    if n in _JUNK: return True
    if _re.fullmatch(r'test\s*\d*|test+|spot\s*\d+|[^a-z0-9]+|(.)\1{2,}', n): return True
    if not _re.search(r'[a-z0-9]', n): return True  # only punctuation/emoji
    return False

_CANON={'Gap/Stairs','Ledge','Other','Rail','Bank','Manny pad','Curb','Transition',
        'DIY','Hill','Ditch','Skatepark','Cellar door','Hubba','Drain','Fullpipe'}
_TGMAP={'stairs':'Gap/Stairs','stair':'Gap/Stairs','gap':'Gap/Stairs','stairset':'Gap/Stairs',
 'ledge':'Ledge','ledges':'Ledge','hubba':'Hubba','curb':'Curb','curbs':'Curb',
 'manual pad':'Manny pad','manny pad':'Manny pad','manual':'Manny pad','manny':'Manny pad',
 'hand rail':'Rail','handrail':'Rail','rail':'Rail','rails':'Rail','pole':'Rail',
 'flat rail':'Rail','flat bar':'Rail','flatbar':'Rail',
 'bank':'Bank','banks':'Bank','bump':'Bank','pyramid':'Bank','embankment':'Bank',
 'ramp':'Transition','quarter pipe':'Transition','quarterpipe':'Transition','mini ramp':'Transition',
 'spine':'Transition','bowl':'Transition','transition':'Transition','half pipe':'Transition',
 'halfpipe':'Transition','vert':'Transition','mini':'Transition',
 'hill':'Hill','ditch':'Ditch','drain':'Drain','diy':'DIY','skatepark':'Skatepark',
 'fullpipe':'Fullpipe','full pipe':'Fullpipe','cellar door':'Cellar door','cellar':'Cellar door',
 'wall':'Other','wallride':'Other','flat':'Other','flatground':'Other','fun box':'Other',
 'funbox':'Other','other':'Other','none':'Other'}
def _norm_token(x):
    if isinstance(x,(int,float)): return 'Gap/Stairs'        # stairSet count
    s=str(x).strip()
    if not s: return None
    if s in _CANON: return s
    low=s.lower()
    if low.isdigit(): return 'Gap/Stairs'
    if low in _TGMAP: return _TGMAP[low]
    if low.title() in _CANON: return low.title()
    return 'Other'
def normalize_tg(*vals):
    """Flatten (obstacle/feature/stairSet may be scalars OR lists) and map to the canonical
    tag vocabulary index.html expects. Never produces a nested list. Empty -> ['Other']."""
    out=[]
    for v in vals:
        if v in (None,''): continue
        items=v if isinstance(v,list) else [v]
        for it in items:
            c=_norm_token(it)
            if c and c not in out: out.append(c)
    non=[t for t in out if t!='Other']
    return non if non else ['Other']

def build_grid(allspots):
    import collections
    g=collections.defaultdict(list)
    for s in allspots:
        if s.get('la') is None: continue
        g[(round(float(s['la']),2),round(float(s['lo']),2))].append((float(s['la']),float(s['lo'])))
    return g
def near_any(g, la, lo, r=0.05):
    for dla in (-0.01,0,0.01):
        for dlo in (-0.01,0,0.01):
            for mla,mlo in g.get((round(la+dla,2),round(lo+dlo,2)),[]):
                if km(la,lo,mla,mlo)<r: return True
    return False

def refresh_sk8(D, src='https://sk8spots-b8769.firebaseio.com/spots.json'):
    if src.startswith('http'):
        live=json.load(urllib.request.urlopen(src,timeout=60))
    else:
        live=json.load(open(src))
    allspots=D['mine']+D['others']; g=build_grid(allspots)
    new=parks=dup=bad=0; added=[]
    for k,v in live.items():
        if not isinstance(v,dict): continue
        la,lo=v.get('latitude'),v.get('longitude')
        if la is None or lo is None or (abs(la)<0.01 and abs(lo)<0.01): bad+=1; continue
        la,lo=float(la),float(lo)
        if is_park(v.get('spotName'),v.get('spotType')): parks+=1; continue
        if is_junk(v.get('spotName')): bad+=1; continue
        if near_any(g,la,lo): dup+=1; continue
        ent={'k':'k','n':v.get('spotName') or 'Sk8spots spot','la':round(la,6),'lo':round(lo,6),
             'a':v.get('spotLocation') or '','d':v.get('spotDescription') or '','tg':['Other'],
             'u':f'https://sk8spots.com/spot/{k}','fl':['New'],
             'ph':[{'ru':u} for u in (v.get('imageUrls') or []) if isinstance(u,str) and u.startswith('http')][:6]}
        D['others'].append(ent); g[(round(la,2),round(lo,2))].append((la,lo)); new+=1; added.append(ent['n'])
    return {'source':'sk8spots','live':len(live),'new':new,'curated_parks':parks,'dup':dup,'bad_coords':bad,'added':added[:20]}

def refresh_shred(D, path):
    """ShredSpots: ingest the user's exporter dataset (shredspots_dataset/spots.json), curate
    (spotType!=skatepark), region-wide 50m diff, append new street spots as r-spots with remote photos."""
    S=json.load(open(path)); items=S if isinstance(S,list) else list(S.values())
    allspots=D['mine']+D['others']; g=build_grid(allspots)
    new=parks=dup=bad=0; added=[]
    for it in items:
        if str(it.get('spotType'))=='skatepark' or is_park(it.get('name'),it.get('spotType')): parks+=1; continue
        if is_junk(it.get('name')): bad+=1; continue
        la,lo=it.get('lat'),it.get('lng')
        if la is None or lo is None or (abs(la)<0.01 and abs(lo)<0.01): bad+=1; continue
        la,lo=float(la),float(lo)
        if near_any(g,la,lo): dup+=1; continue
        tg=normalize_tg(it.get('obstacle'),it.get('feature'),it.get('stairSet'))
        addr=it.get('location') or ', '.join(x for x in [it.get('city'),it.get('state'),it.get('country')] if x)
        ent={'k':'r','n':it.get('name') or 'ShredSpots spot','la':round(la,6),'lo':round(lo,6),
             'a':addr,'d':it.get('description') or '','tg':tg,'fl':['New'],
             'u':f'https://shredspots.com/spot/{it.get("id")}' if it.get('id') else '',
             'ph':[{'ru':u} for u in (it.get('photos') or []) if isinstance(u,str) and u.startswith('http')][:6]}
        D['others'].append(ent); g[(round(la,2),round(lo,2))].append((la,lo)); new+=1; added.append(ent['n'])
    return {'source':'shredspots','items':len(items),'new':new,'curated_parks':parks,'dup':dup,'bad_coords':bad,'added':added[:20]}

def refresh_sesh(D, path):
    """Spotsesh: ingest the user's global export (spots.json). Drop HIDDEN (curation rule) + skateparks +
    bad coords; region-wide 50m diff; append new street spots as x-spots with remote photos."""
    S=json.load(open(path)); items=S if isinstance(S,list) else list(S.values())
    allspots=D['mine']+D['others']; g=build_grid(allspots)
    new=parks=dup=bad=hid=0; added=[]
    for it in items:
        if it.get('hidden'): hid+=1; continue
        if is_park(it.get('name'),it.get('spot_type')): parks+=1; continue
        if is_junk(it.get('name')): bad+=1; continue
        la,lo=it.get('latitude'),it.get('longitude')
        if la is None or lo is None or (abs(la)<0.01 and abs(lo)<0.01): bad+=1; continue
        la,lo=float(la),float(lo)
        if near_any(g,la,lo): dup+=1; continue
        ent={'k':'x','n':it.get('name') or 'Spotsesh spot','la':round(la,6),'lo':round(lo,6),
             'a':it.get('spot_location') or '','d':it.get('description') or '','tg':normalize_tg(it.get('spot_type')),
             'fl':['New'],'u':f'https://spotsesh.com/spot/{it.get("id")}' if it.get('id') else '',
             'ph':[{'ru':u} for u in (it.get('photo_urls') or []) if isinstance(u,str) and u.startswith('http')][:6]}
        D['others'].append(ent); g[(round(la,2),round(lo,2))].append((la,lo)); new+=1; added.append(ent['n'])
    return {'source':'spotsesh','items':len(items),'new':new,'curated_parks':parks,'hidden_dropped':hid,'dup':dup,'bad_coords':bad,'added':added[:20]}

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--only',nargs='*',default=['sk8'])
    ap.add_argument('--sk8',default='https://sk8spots-b8769.firebaseio.com/spots.json')
    ap.add_argument('--shred',default='/mnt/user-data/uploads/shred/shredspots_dataset/spots.json')
    ap.add_argument('--sesh',default='/mnt/user-data/uploads/global/spots.json')
    ap.add_argument('--apply',action='store_true',help='write data.json (default: dry-run report)')
    a=ap.parse_args()
    D=load_data()
    reports=[]
    if 'sk8' in a.only: reports.append(refresh_sk8(D,a.sk8))
    if 'shred' in a.only: reports.append(refresh_shred(D,a.shred))
    if 'sesh' in a.only: reports.append(refresh_sesh(D,a.sesh))
    for r in reports:
        print(json.dumps({k:v for k,v in r.items() if k!='added'}))
        print('  sample new:',r.get('added'))
    if a.apply and any(r['new'] for r in reports):
        json.dump(D,open(DATA,'w'),separators=(',',':'),ensure_ascii=False)
        print('data.json updated; total others now',len(D['others']))
    else:
        print('(dry run — pass --apply to write)')
