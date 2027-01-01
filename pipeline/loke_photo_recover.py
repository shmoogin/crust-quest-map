#!/usr/bin/env python3
"""loke_photo_recover.py — recover photos for EXISTING photoless Loke (l) spots via each page's og:image
(s3 loke-assets; skip missing.png). The Dec-29 construct-S3 pass missed these; og:image is reliable (12/12 sampled).
  --scrape : fetch og:image per photoless l-spot -> loke_og.json {url:img or ""} (resumable).
  --pack   : download real og:images, resize 240x180, pack sprites from START, attach t to the l-spot by url."""
import argparse, json, os, io, re, html, urllib.request, concurrent.futures
DATA='/home/claude/crust-quest-map/data.json'; ASSETS='/home/claude/crust-quest-map/assets.json'
MEDIA_SP='/home/claude/cq-media/sp'; OG='/home/claude/smap_ingest/loke_og.json'
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
def photoless(D): return [s['u'] for s in D['mine']+D['others'] if s.get('k')=='l' and s.get('u') and not(s.get('t') is not None or s.get('ph'))]
def og_image(u):
    try:
        h=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25).read().decode('utf-8','replace')
    except Exception: return u,None
    m=re.search(r'og:image"\s+content="([^"]+)"',h)
    if not m: return u,''
    img=html.unescape(m.group(1))
    if 'missing' in img.lower() or 'default' in img.lower() or img.startswith('https://photos') or not img.startswith('http'): return u,''
    return u,img
def do_scrape(limit):
    D=json.load(open(DATA)); urls=photoless(D)
    res=json.load(open(OG)) if os.path.exists(OG) else {}
    todo=[u for u in urls if u not in res][:limit]
    print(f'photoless l={len(urls)} scraped={len(res)} batch={len(todo)}',flush=True)
    done=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        for u,img in ex.map(lambda x:og_image(x),todo):
            res[u]=img if img is not None else ''
            done+=1
            if done%300==0: json.dump(res,open(OG,'w')); print(f'  {done}/{len(todo)}',flush=True)
    json.dump(res,open(OG,'w'))
    real=sum(1 for v in res.values() if v)
    print(f'scraped={len(res)} with_real_og={real} missing={len(res)-real}',flush=True)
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
    """Memory-safe streaming pack: one chunk of images + one sheet canvas in RAM at a time."""
    from PIL import Image
    og=json.load(open(OG)); D=json.load(open(DATA))
    byurl={s['u']:s for s in D['mine']+D['others'] if s.get('k')=='l' and s.get('u')}
    jobs=[(u,img) for u,img in og.items() if img and u in byurl and not(byurl[u].get('t') is not None or byurl[u].get('ph'))]
    print(f'{len(jobs)} loke photos to download+pack (streaming)',flush=True)
    os.makedirs(MEDIA_SP,exist_ok=True)
    assign={}; sheets_written=[]; cur={'cv':None,'idx':start*100}
    def place(im,u):
        idx=cur['idx']; sh=idx//100; pos=idx%100
        if pos==0: cur['cv']=Image.new('RGB',(2400,1800),(17,17,17))
        cur['cv'].paste(im,((pos%10)*240,(pos//10)*180)); assign[u]=idx; cur['idx']+=1
        if pos==99:
            cur['cv'].save(f'{MEDIA_SP}/{sh}.jpg','JPEG',quality=72); sheets_written.append(sh); cur['cv']=None
    CH=1200
    for c0 in range(0,len(jobs),CH):
        chunk=jobs[c0:c0+CH]; res={}
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            fut={ex.submit(fetch_resize,img):u for u,img in chunk}
            for f in concurrent.futures.as_completed(fut):
                im=f.result()
                if im is not None: res[fut[f]]=im
        for u,img in chunk:                       # place in stable order
            if u in res: place(res[u],u)
        res.clear()
        print(f'  packed {min(c0+CH,len(jobs))}/{len(jobs)} (assigned {len(assign)})',flush=True)
    if cur['cv'] is not None:                      # flush last partial sheet
        sh=(cur['idx']-1)//100; cur['cv'].save(f'{MEDIA_SP}/{sh}.jpg','JPEG',quality=72); sheets_written.append(sh)
    for u,t in assign.items(): byurl[u]['t']=t
    D['nthumb']=int(D.get('nthumb',0))+len(assign)
    json.dump(D,open(DATA,'w'),separators=(',',':'),ensure_ascii=False)
    A=json.load(open(ASSETS))
    for sh in sheets_written: A[f'sp/{sh}.jpg']=f'https://raw.githubusercontent.com/shmoogin/crust-quest-map/media/sp/{sh}.jpg'
    json.dump(A,open(ASSETS,'w'),separators=(',',':'),ensure_ascii=False)
    print(f'packed {len(assign)} into sheets {sheets_written[0] if sheets_written else "-"}..{sheets_written[-1] if sheets_written else "-"}; nthumb={D["nthumb"]}',flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--scrape',action='store_true'); ap.add_argument('--limit',type=int,default=4000)
    ap.add_argument('--pack',action='store_true'); ap.add_argument('--start',type=int,default=1838)
    a=ap.parse_args()
    if a.scrape: do_scrape(a.limit)
    if a.pack: do_pack(a.start)
