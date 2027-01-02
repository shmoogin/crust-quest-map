#!/usr/bin/env python3
"""coordmatch_photo_recover.py — recover photos for photoless spots of a source by coord-matching them
to that source's staged dataset (which has live photo URLs the original build didn't fetch). Generic over
smap (p) and shinner (h). Streaming/memory-safe pack. Reuses the SkateApp coord-match approach.
  --k smap|shinner  --start <sheet>"""
import argparse, json, io, math, collections, urllib.request, concurrent.futures
from PIL import Image
DATA='/home/claude/crust-quest-map/data.json'; ASSETS='/home/claude/crust-quest-map/assets.json'
MEDIA_SP='/home/claude/cq-media/sp'
CFG={
 'smap':{'code':'p','ds':'/home/claude/smap_ingest/raw/spots.json','label':'Smap'},
 'shinner':{'code':'h','ds':'/home/claude/smap_ingest/shinner/spots.json','label':'Shinner'},
}
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
MAXPH=4
def km(a,b,c,d): return math.hypot((a-c)*111,(b-d)*85)
def load_list(p):
    d=json.load(open(p)); return d if isinstance(d,list) else next(v for v in d.values() if isinstance(v,list))
def ds_coords(src,s):
    if src=='smap':
        c=(s.get('location') or {}).get('coordinates')
        return (c[1],c[0]) if c and len(c)>=2 else (None,None)
    return ((s.get('coordinates') or {}).get('latitude'),(s.get('coordinates') or {}).get('longitude'))
def ds_photos(src,s):
    if src=='smap':
        return [u for u in (s.get('media') or []) if isinstance(u,str) and u.startswith('http')][:MAXPH]
    out=[]
    for m in (s.get('media') or []):
        if isinstance(m,dict):
            u=m.get('full') or m.get('original') or m.get('carousel')
            if u and u.startswith('http'): out.append(u)
    return out[:MAXPH]
def fetch_resize(url):
    try:
        b=urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=40).read()
        im=Image.open(io.BytesIO(b)).convert('RGB'); w,h=im.size
        if w<20 or h<20: return None
        tw,th=240,180; sc=max(tw/w,th/h); nw,nh=max(tw,int(w*sc+.5)),max(th,int(h*sc+.5))
        im=im.resize((nw,nh),Image.LANCZOS); l=(nw-tw)//2; t=(nh-th)//2
        return im.crop((l,t,l+tw,t+th))
    except Exception: return None
def main(src,start):
    cfg=CFG[src]; code=cfg['code']
    D=json.load(open(DATA)); A=D['mine']+D['others']
    pl=[s for s in A if s.get('k')==code and not(s.get('t') is not None or s.get('ph')) and isinstance(s.get('la'),(int,float))]
    ds=load_list(cfg['ds']); grid=collections.defaultdict(list)
    for s in ds:
        la,lo=ds_coords(src,s)
        if isinstance(la,(int,float)) and ds_photos(src,s): grid[(round(la,2),round(lo,2))].append((la,lo,s))
    spots=[]  # (spot, [urls])
    for s in pl:
        la,lo=s['la'],s['lo']; best=None;bd=1
        for d1 in(-.01,0,.01):
            for d2 in(-.01,0,.01):
                for mla,mlo,ms in grid.get((round(la+d1,2),round(lo+d2,2)),[]):
                    d=km(la,lo,mla,mlo)
                    if d<0.03 and d<bd: bd=d;best=ms
        if best:
            urls=ds_photos(src,best)
            if urls: spots.append((s,urls))
    print(f'{src}: photoless={len(pl)} matched-with-photos={len(spots)}',flush=True)
    if not spots: print('nothing to do'); return
    import os; os.makedirs(MEDIA_SP,exist_ok=True)
    sheets_written=[]; cur={'cv':None,'idx':start*100}; packed=0
    def place(im):
        idx=cur['idx']; sh=idx//100; pos=idx%100
        if pos==0: cur['cv']=Image.new('RGB',(2400,1800),(17,17,17))
        cur['cv'].paste(im,((pos%10)*240,(pos//10)*180)); cur['idx']+=1
        if pos==99: cur['cv'].save(f'{MEDIA_SP}/{sh}.jpg','JPEG',quality=72); sheets_written.append(sh); cur['cv']=None
        return idx
    CH=400
    for c0 in range(0,len(spots),CH):
        chunk=spots[c0:c0+CH]; tasks=[]
        for i,(s,urls) in enumerate(chunk):
            for j,u in enumerate(urls): tasks.append((c0+i,j,u))
        res={}
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            fut={ex.submit(fetch_resize,u):(i,j) for i,j,u in tasks}
            for f in concurrent.futures.as_completed(fut):
                im=f.result()
                if im is not None: res[fut[f]]=im
        for i,(s,urls) in enumerate(chunk):
            gi=c0+i; got=[res[(gi,j)] for j in range(len(urls)) if (gi,j) in res]
            if not got: continue
            s['t']=place(got[0]); packed+=1; extra=[]
            for im in got[1:]: extra.append({'t':place(im),'s':cfg['label'],'u':''}); packed+=1
            if extra: s['ph']=extra
        res.clear()
    if cur['cv'] is not None:
        sh=(cur['idx']-1)//100; cur['cv'].save(f'{MEDIA_SP}/{sh}.jpg','JPEG',quality=72); sheets_written.append(sh)
    D['nthumb']=int(D.get('nthumb',0))+packed
    json.dump(D,open(DATA,'w'),separators=(',',':'),ensure_ascii=False)
    Aa=json.load(open(ASSETS))
    for sh in sheets_written: Aa[f'sp/{sh}.jpg']=f'https://raw.githubusercontent.com/shmoogin/crust-quest-map/media/sp/{sh}.jpg'
    json.dump(Aa,open(ASSETS,'w'),separators=(',',':'),ensure_ascii=False)
    print(f'packed {packed} into sheets {sheets_written[0] if sheets_written else "-"}..{sheets_written[-1] if sheets_written else "-"}; nthumb={D["nthumb"]}',flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--k',required=True); ap.add_argument('--start',type=int,required=True)
    a=ap.parse_args(); main(a.k,a.start)
