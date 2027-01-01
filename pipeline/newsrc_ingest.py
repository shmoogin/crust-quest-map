#!/usr/bin/env python3
"""newsrc_ingest.py — full re-ingest of the three 'new' sources whose original build took only a
partial subset (like ShredSpots did). Curate by TYPE/TAG codes (CLAUDE.md §5), junk-filter, 50m
dedup vs live data.json + within-run, and emit candidate entries carrying their photo URLs (_pu)
for the sprite packer (newsrc_pack.py). Never downloads here — pure curation/dedup (cheap, bounded).

  smap      spotType 5=Street 6=DIY KEEP; 1/2 Skatepark 3 Pumptrack 4 BMX 7 Shop DROP; None/9 keep (if-unsure).
            photos = media[] (CloudFront, live ~to 2027); img[] is dead Firebase (402) -> ignored.
  skateapp  type Street/Diy/Private/OnProgress KEEP; Park/SkatePark/Shop/DeadSpot DROP. photos = medias[].url.
  shinner   drop tag 'park' (unless 'diy') or 'shop'; else KEEP. photos = media[].full.
"""
import argparse, json, math, re, collections
DATA='/home/claude/crust-quest-map/data.json'
BASE='/home/claude/smap_ingest'
SRC={'smap':f'{BASE}/raw/spots.json','skateapp':f'{BASE}/skateapp/spots.json','shinner':f'{BASE}/shinner/spots.json'}

def km(a,b,c,d): return math.hypot((a-c)*111,(b-d)*85)
_JUNK={'test','testt','tests','testing','tested','asdf','qwerty','aaa','abc','xxx','new spot','untitled',
       'none','null','na','n/a','spot','skate spot','idk','lol','hi','hello','o','u','spot skate'}
def is_junk(name):
    n=re.sub(r'\s+',' ',str(name or '').strip().lower())
    if len(n)<=2: return True
    if n in _JUNK: return True
    if re.fullmatch(r'test\s*\d*|test+|spot\s*\d+|[^a-z0-9]+|(.)\1{2,}', n): return True
    if not re.search(r'[a-z0-9]', n): return True
    return False
def good_coords(la,lo):
    try: la,lo=float(la),float(lo)
    except: return None
    if not(-90<=la<=90 and -180<=lo<=180): return None
    if abs(la)<0.01 and abs(lo)<0.01: return None
    return la,lo
def build_grid(allspots):
    g=collections.defaultdict(list)
    for s in allspots:
        if s.get('la') is None: continue
        g[(round(float(s['la']),2),round(float(s['lo']),2))].append((float(s['la']),float(s['lo'])))
    return g
def near_any(g,la,lo,r=0.05):
    for dla in (-0.01,0,0.01):
        for dlo in (-0.01,0,0.01):
            for mla,mlo in g.get((round(la+dla,2),round(lo+dlo,2)),[]):
                if km(la,lo,mla,mlo)<r: return True
    return False
def load_list(p):
    d=json.load(open(p))
    return d if isinstance(d,list) else next(v for v in d.values() if isinstance(v,list))

SMAP_DROP={'1','2','3','4','7'}   # skatepark/skatepark/pumptrack/bmx/shop
def photos_smap(it):
    out=[u for u in (it.get('media') or []) if isinstance(u,str) and u.startswith('http')]
    return out[:6]
def photos_skateapp(it):
    out=[]
    for m in (it.get('medias') or []):
        if not isinstance(m,dict): continue
        mt=str(m.get('mimetype') or '')
        if mt.startswith('video') and m.get('thumbnail'): out.append(m['thumbnail'])
        elif m.get('url'): out.append(m['url'])
    return [u for u in out if isinstance(u,str) and u.startswith('http')][:6]
def photos_shinner(it):
    out=[]
    for m in (it.get('media') or []):
        if isinstance(m,dict):
            u=m.get('full') or m.get('original') or m.get('processed') or m.get('carousel')
            if u: out.append(u)
    return [u for u in out if isinstance(u,str) and u.startswith('http')][:6]
def tags_shinner(it):
    meta={'park','shop','diy','indoor','custom'}
    t=[str(x) for x in (it.get('tags') or []) if str(x).lower() not in meta]
    return t or ['Other']

def curate(src, D, g, added_grid):
    items=load_list(SRC[src]); new=drop=dup=bad=0; cands=[]
    for it in items:
        if src=='smap':
            st=it.get('spotType'); st=str(st) if st is not None else None
            if st in SMAP_DROP: drop+=1; continue
            loc=it.get('location') or {}; c=loc.get('coordinates')
            if not c or len(c)<2: bad+=1; continue
            gc=good_coords(c[1],c[0])
            name=it.get('name'); adr=it.get('adress') or ''; desc=it.get('description') or ''
            u=f'https://go.smap-app.com/spot/{it.get("_id")}'; tg=['Other']; pu=photos_smap(it)
        elif src=='skateapp':
            ty=str(it.get('type') or '')
            if ty in ('Park','SkatePark','Shop','DeadSpot'): drop+=1; continue
            gc=good_coords(it.get('latitude'),it.get('longitude'))
            name=it.get('name'); adr=''; desc=it.get('description') or ''
            u=it.get('shareLink') or ''; tg=['Other']; pu=photos_skateapp(it)
        else: # shinner
            tl=[str(x).lower() for x in (it.get('tags') or [])]
            if ('park' in tl and 'diy' not in tl) or 'shop' in tl: drop+=1; continue
            co=it.get('coordinates') or {}
            gc=good_coords(co.get('latitude'),co.get('longitude'))
            name=it.get('title'); adr=', '.join(x for x in [it.get('city'),it.get('region'),it.get('country')] if x)
            desc=it.get('description') or ''
            u=it.get('permalink') or ''; tg=tags_shinner(it); pu=photos_shinner(it)
        if gc is None: bad+=1; continue
        if is_junk(name): bad+=1; continue
        la,lo=gc
        if near_any(g,la,lo) or near_any(added_grid,la,lo): dup+=1; continue
        ent={'k':{'smap':'p','skateapp':'a','shinner':'h'}[src],'n':name.strip(),'la':round(la,6),'lo':round(lo,6),
             'a':adr,'d':desc,'tg':tg,'fl':['New'],'u':u,'_pu':pu}
        cands.append(ent); added_grid[(round(la,2),round(lo,2))].append((la,lo)); new+=1
    withph=sum(1 for c in cands if c['_pu'])
    return {'source':src,'items':len(items),'new':new,'with_photos':withph,'dropped_type':drop,'dup':dup,'bad':bad}, cands

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--only',nargs='*',default=['smap','skateapp','shinner'])
    ap.add_argument('--emit',default='')   # write candidates JSON for the packer
    a=ap.parse_args()
    D=json.load(open(DATA)); g=build_grid(D['mine']+D['others'])
    added=collections.defaultdict(list)   # shared across sources -> cross-source dedup within the run
    allc=[]; reports=[]
    for s in a.only:
        r,c=curate(s,D,g,added); reports.append(r); allc+=c
    for r in reports: print(json.dumps(r))
    print('TOTAL new:',sum(r['new'] for r in reports),'| with photos:',sum(r['with_photos'] for r in reports))
    if a.emit:
        json.dump(allc,open(a.emit,'w'),ensure_ascii=False)
        print('candidates ->',a.emit,len(allc))
