#!/usr/bin/env python3
"""sesh_photo_recover.py — recover photos for EXISTING photoless Spotsesh (x) spots. The spot page body
carries working photo URLs `spotsesh.com/data/spot_photos/<hash>-460-300.jpg` (200). Resumable.
  --scrape : fetch each page, extract those URLs -> sesh_ph.json {url:[imgurls]} (resumable).
  --pack   : download (up to MAXPH), resize 240x180, pack sprites from START, attach t(cover)+ph to the x-spot by url."""
import argparse, json, os, io, re, html, urllib.request, concurrent.futures
DATA='/home/claude/crust-quest-map/data.json'; ASSETS='/home/claude/crust-quest-map/assets.json'
MEDIA_SP='/home/claude/cq-media/sp'; PH='/home/claude/smap_ingest/sesh_ph.json'
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
MAXPH=4
def photoless(D): return [s['u'] for s in D['mine']+D['others'] if s.get('k')=='x' and s.get('u') and not(s.get('t') is not None or s.get('ph'))]
def scrape_one(u):
    try: h=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25).read().decode('utf-8','replace')
    except Exception: return u,[]
    t=html.unescape(h)
    urls=[]
    for m in re.findall(r'https://spotsesh\.com/data/spot_photos/[A-Za-z0-9_-]+\.jpg',t):
        if m not in urls: urls.append(m)
    return u,urls[:MAXPH]
def do_scrape(limit):
    D=json.load(open(DATA)); urls=photoless(D)
    res=json.load(open(PH)) if os.path.exists(PH) else {}
    todo=[u for u in urls if u not in res][:limit]
    print(f'photoless x={len(urls)} scraped={len(res)} batch={len(todo)}',flush=True)
    done=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        for u,imgs in ex.map(scrape_one,todo):
            res[u]=imgs; done+=1
            if done%300==0: json.dump(res,open(PH,'w')); print(f'  {done}/{len(todo)}',flush=True)
    json.dump(res,open(PH,'w'))
    withph=sum(1 for v in res.values() if v)
    print(f'scraped={len(res)} with_photos={withph}',flush=True)
def fetch_resize(url):
    try:
        from PIL import Image
        b=urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=40).read()
        im=Image.open(io.BytesIO(b)).convert('RGB'); w,h=im.size
        if w<20 or h<20: return None
        tw,th=240,180; sc=max(tw/w,th/h); nw,nh=max(tw,int(w*sc+.5)),max(th,int(h*sc+.5))
        im=im.resize((nw,nh),Image.LANCZOS); l=(nw-tw)//2; t=(nh-th)//2
        return im.crop((l,t,l+tw,t+th))
    except Exception: return None
def do_pack(start):
    from PIL import Image
    res=json.load(open(PH)); D=json.load(open(DATA))
    byurl={s['u']:s for s in D['mine']+D['others'] if s.get('k')=='x' and s.get('u')}
    tasks=[]
    for u,imgs in res.items():
        if u not in byurl or byurl[u].get('t') is not None or byurl[u].get('ph'): continue
        for j,iu in enumerate(imgs[:MAXPH]): tasks.append((u,j,iu))
    print(f'{len(tasks)} downloads for {len(set(t[0] for t in tasks))} spots',flush=True)
    results={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        fut={ex.submit(fetch_resize,iu):(u,j) for u,j,iu in tasks}
        dn=0
        for f in concurrent.futures.as_completed(fut):
            im=f.result(); dn+=1
            if im is not None: results[fut[f]]=im
            if dn%500==0: print(f'  {dn}/{len(tasks)} ({len(results)} ok)',flush=True)
    sheets={}; counter=0
    def place(im):
        nonlocal counter
        idx=start*100+counter; sh=idx//100; pos=idx%100
        cv=sheets.get(sh)
        if cv is None: cv=Image.new('RGB',(2400,1800),(17,17,17)); sheets[sh]=cv
        cv.paste(im,((pos%10)*240,(pos//10)*180)); counter+=1; return idx
    import collections
    order=collections.OrderedDict((t[0],1) for t in tasks)
    packed=0
    for u in order:
        imgs=[results[(u,j)] for j in range(MAXPH) if (u,j) in results]
        if not imgs: continue
        s=byurl[u]; s['t']=place(imgs[0]); packed+=1; extra=[]
        for im in imgs[1:]: extra.append({'t':place(im),'s':'Spotsesh','u':''}); packed+=1
        if extra: s['ph']=extra
    print(f'packed {packed} into {len(sheets)} sheets ({start}..{start+len(sheets)-1})',flush=True)
    os.makedirs(MEDIA_SP,exist_ok=True)
    for sh,cv in sheets.items(): cv.save(f'{MEDIA_SP}/{sh}.jpg','JPEG',quality=72)
    D['nthumb']=int(D.get('nthumb',0))+packed
    json.dump(D,open(DATA,'w'),separators=(',',':'),ensure_ascii=False)
    A=json.load(open(ASSETS))
    for sh in sheets: A[f'sp/{sh}.jpg']=f'https://raw.githubusercontent.com/shmoogin/crust-quest-map/media/sp/{sh}.jpg'
    json.dump(A,open(ASSETS,'w'),separators=(',',':'),ensure_ascii=False)
    print(f'nthumb={D["nthumb"]}; last sheet {start+len(sheets)-1}',flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--scrape',action='store_true'); ap.add_argument('--limit',type=int,default=21000)
    ap.add_argument('--pack',action='store_true'); ap.add_argument('--start',type=int,default=1900)
    a=ap.parse_args()
    if a.scrape: do_scrape(a.limit)
    if a.pack: do_pack(a.start)
