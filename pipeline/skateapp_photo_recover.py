#!/usr/bin/env python3
"""skateapp_photo_recover.py — recover photos for photoless SkateApp (a) spots by coord-matching them
to the skateapp dataset (which has live media.skateapp.net medias[].url the original build didn't fetch).
Coord-match 50m, take medias image urls, download+resize 240x180, pack sprites from START, attach t/ph."""
import json, io, math, collections, urllib.request, concurrent.futures
from PIL import Image
DATA='/home/claude/crust-quest-map/data.json'; ASSETS='/home/claude/crust-quest-map/assets.json'
MEDIA_SP='/home/claude/cq-media/sp'; DS='/home/claude/smap_ingest/skateapp/spots.json'
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
MAXPH=4; START=1817
def km(a,b,c,d): return math.hypot((a-c)*111,(b-d)*85)
def photos_skateapp(it):
    out=[]
    for m in (it.get('medias') or []):
        if not isinstance(m,dict): continue
        mt=str(m.get('mimetype') or '')
        if mt.startswith('video') and m.get('thumbnail'): out.append(m['thumbnail'])
        elif m.get('url'): out.append(m['url'])
    return [u for u in out if isinstance(u,str) and u.startswith('http')][:MAXPH]
def fetch_resize(url):
    try:
        b=urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=40).read()
        im=Image.open(io.BytesIO(b)).convert('RGB'); w,h=im.size
        if w<20 or h<20: return None
        tw,th=240,180; sc=max(tw/w,th/h); nw,nh=max(tw,int(w*sc+.5)),max(th,int(h*sc+.5))
        im=im.resize((nw,nh),Image.LANCZOS); l=(nw-tw)//2; t=(nh-th)//2
        return im.crop((l,t,l+tw,t+th))
    except Exception: return None
def main():
    D=json.load(open(DATA)); A=D['mine']+D['others']
    pa=[s for s in A if s.get('k')=='a' and not (s.get('t') is not None or s.get('ph')) and isinstance(s.get('la'),(int,float))]
    sa=json.load(open(DS)); sa=sa if isinstance(sa,list) else list(sa.values())
    grid=collections.defaultdict(list)
    for s in sa:
        la,lo=s.get('latitude'),s.get('longitude')
        if isinstance(la,(int,float)) and s.get('medias'): grid[(round(la,2),round(lo,2))].append(s)
    # match each photoless a-spot to nearest dataset spot (<30m) with medias
    tasks=[]; matched=0; spotlist=[]
    for s in pa:
        la,lo=s['la'],s['lo']; best=None;bd=1
        for dla in(-.01,0,.01):
            for dlo in(-.01,0,.01):
                for t in grid.get((round(la+dla,2),round(lo+dlo,2)),[]):
                    d=km(la,lo,t['latitude'],t['longitude'])
                    if d<0.03 and d<bd: bd=d;best=t
        if best:
            urls=photos_skateapp(best)
            if urls:
                matched+=1; sid=id(s); spotlist.append(s)
                for j,u in enumerate(urls): tasks.append((sid,j,u))
                s['_sid']=sid
    print(f'photoless a:{len(pa)} matched-with-photos:{matched} downloads:{len(tasks)}',flush=True)
    results={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        fut={ex.submit(fetch_resize,u):(sid,j) for sid,j,u in tasks}
        done=0
        for f in concurrent.futures.as_completed(fut):
            im=f.result(); done+=1
            if im is not None: results[fut[f]]=im
            if done%300==0: print(f'  {done}/{len(tasks)} ({len(results)} ok)',flush=True)
    sheets={}; counter=0
    def place(im):
        nonlocal counter
        idx=START*100+counter; sh=idx//100; pos=idx%100
        cv=sheets.get(sh)
        if cv is None: cv=Image.new('RGB',(2400,1800),(17,17,17)); sheets[sh]=cv
        cv.paste(im,((pos%10)*240,(pos//10)*180)); counter+=1; return idx
    packed=0
    for s in spotlist:
        sid=s['_sid']; imgs=[results[(sid,j)] for j in range(MAXPH) if (sid,j) in results]
        s.pop('_sid',None)
        if not imgs: continue
        s['t']=place(imgs[0]); packed+=1; extra=[]
        for im in imgs[1:]: extra.append({'t':place(im),'s':'Skate App','u':''}); packed+=1
        if extra: s['ph']=extra
    print(f'packed {packed} thumbs into {len(sheets)} sheets ({START}..{START+len(sheets)-1})',flush=True)
    import os; os.makedirs(MEDIA_SP,exist_ok=True)
    for sh,cv in sheets.items(): cv.save(f'{MEDIA_SP}/{sh}.jpg','JPEG',quality=72)
    D['nthumb']=int(D.get('nthumb',0))+packed
    json.dump(D,open(DATA,'w'),separators=(',',':'),ensure_ascii=False)
    Aa=json.load(open(ASSETS))
    for sh in sheets: Aa[f'sp/{sh}.jpg']=f'https://raw.githubusercontent.com/shmoogin/crust-quest-map/media/sp/{sh}.jpg'
    json.dump(Aa,open(ASSETS,'w'),separators=(',',':'),ensure_ascii=False)
    print(f'nthumb={D["nthumb"]}; +{len(sheets)} routes; spots_recovered={packed and sum(1 for s in spotlist if s.get(chr(116)) is not None)}',flush=True)
if __name__=='__main__': main()
