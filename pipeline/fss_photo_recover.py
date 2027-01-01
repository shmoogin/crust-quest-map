#!/usr/bin/env python3
"""fss_photo_recover.py — recover photos for photo-less findskatespots (f) spots by page-scraping
(the proven 0301_crawl_fss method). Resumable.
  --scrape : fetch each photoless f-spot page, extract photos storageKey+isGif -> fss_keys.json (incremental).
  --pack   : download images (gif/<key>-card.webp or small/<key>.jpg), resize 240x180, pack sprites from
             START, attach t(cover)+ph(extras) to the matching f-spot by url, append sheets, update data.json+assets.json.
"""
import argparse, json, os, re, html, io, urllib.request, concurrent.futures, collections
DATA='/home/claude/crust-quest-map/data.json'
ASSETS='/home/claude/crust-quest-map/assets.json'
MEDIA_SP='/home/claude/cq-media/sp'
KEYS='/home/claude/smap_ingest/fss_keys.json'
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
MAXPH=4

def photoless_f(D):
    out=[]
    for s in D['mine']+D['others']:
        if s.get('k')=='f' and s.get('u') and not (s.get('t') is not None or s.get('ph')):
            out.append(s['u'])
    return out

def scrape_page(u):
    try:
        h=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25).read().decode('utf-8','replace')
    except Exception as e:
        return u, None if '404' in str(e) else []   # None=404(no page), []=transient/err
    t=html.unescape(h).replace('\\"','"')
    slug=u.rstrip('/').split('/')[-1]; i=t.find('"slug":"%s"'%slug)
    seg=t[max(0,i-200):i+6000] if i>=0 else t
    j=seg.find('"photos":[')
    ph=seg[j+9:seg.find(']',j)+1] if j>=0 else '[]'
    imgs=[]
    for g,k in re.findall(r'"isGif":(true|false),"storageKey":"([^"]+)"',ph): imgs.append([k,g=='true'])
    for k,g in re.findall(r'"storageKey":"([^"]+)","isGif":(true|false)',ph):
        if not any(k==x[0] for x in imgs): imgs.append([k,g=='true'])
    return u, imgs

def do_scrape(limit):
    D=json.load(open(DATA)); urls=photoless_f(D)
    res=json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    todo=[u for u in urls if u not in res][:limit]
    print(f'photoless f={len(urls)} already_scraped={len(res)} this_batch={len(todo)}',flush=True)
    done=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        for u,imgs in ex.map(scrape_page,todo):
            res[u]=imgs if imgs is not None else []   # store [] for 404/none
            done+=1
            if done%300==0:
                json.dump(res,open(KEYS,'w')); print(f'  {done}/{len(todo)} (total {len(res)})',flush=True)
    json.dump(res,open(KEYS,'w'))
    withimg=sum(1 for v in res.values() if v)
    print(f'scraped total={len(res)} with_photos={withimg} photoless_at_source={len(res)-withimg}',flush=True)

def img_url(key,gif): return f'https://images.findskatespots.com/images/'+(f'gif/{key}-card.webp' if gif else f'small/{key}.jpg')
def fetch_resize(url):
    try:
        b=urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=40).read()
        from PIL import Image
        im=Image.open(io.BytesIO(b)).convert('RGB'); w,h=im.size
        if w<20 or h<20: return None
        tw,th=240,180; sc=max(tw/w,th/h); nw,nh=max(tw,int(w*sc+.5)),max(th,int(h*sc+.5))
        im=im.resize((nw,nh),Image.LANCZOS); l=(nw-tw)//2; t=(nh-th)//2
        return im.crop((l,t,l+tw,t+th))
    except Exception: return None

def do_pack(start):
    from PIL import Image
    res=json.load(open(KEYS))
    D=json.load(open(DATA))
    byurl={s['u']:s for s in D['mine']+D['others'] if s.get('k')=='f' and s.get('u')}
    tasks=[]  # (url, j, imgurl)
    for u,imgs in res.items():
        if u not in byurl: continue
        s=byurl[u]
        if s.get('t') is not None or s.get('ph'): continue   # already has photo (idempotent)
        for j,(k,g) in enumerate((imgs or [])[:MAXPH]): tasks.append((u,j,img_url(k,g)))
    print(f'{len(tasks)} image downloads for {len(set(t[0] for t in tasks))} spots',flush=True)
    results={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        fut={ex.submit(fetch_resize,iu):(u,j) for u,j,iu in tasks}
        done=0
        for f in concurrent.futures.as_completed(fut):
            im=f.result(); done+=1
            if im is not None: results[fut[f]]=im
            if done%400==0: print(f'  {done}/{len(tasks)} ({len(results)} ok)',flush=True)
    sheets={}; counter=0
    def place(im):
        nonlocal counter
        idx=start*100+counter; sh=idx//100; pos=idx%100
        cv=sheets.get(sh)
        if cv is None: cv=Image.new('RGB',(2400,1800),(17,17,17)); sheets[sh]=cv
        cv.paste(im,((pos%10)*240,(pos//10)*180)); counter+=1; return idx
    byurl_order=collections.OrderedDict()
    for u,j,iu in tasks: byurl_order.setdefault(u,[])
    packed=0
    for u in byurl_order:
        imgs=[results[(u,j)] for j in range(MAXPH) if (u,j) in results]
        if not imgs: continue
        s=byurl[u]; s['t']=place(imgs[0]); packed+=1; extra=[]
        for im in imgs[1:]: extra.append({'t':place(im),'s':'findskatespots','u':''}); packed+=1
        if extra: s['ph']=extra
    print(f'packed {packed} thumbs into {len(sheets)} sheets ({start}..{start+len(sheets)-1})',flush=True)
    os.makedirs(MEDIA_SP,exist_ok=True)
    for sh,cv in sheets.items(): cv.save(f'{MEDIA_SP}/{sh}.jpg','JPEG',quality=72)
    D['nthumb']=int(D.get('nthumb',0))+packed
    json.dump(D,open(DATA,'w'),separators=(',',':'),ensure_ascii=False)
    A=json.load(open(ASSETS))
    for sh in sheets: A[f'sp/{sh}.jpg']=f'https://raw.githubusercontent.com/shmoogin/crust-quest-map/media/sp/{sh}.jpg'
    json.dump(A,open(ASSETS,'w'),separators=(',',':'),ensure_ascii=False)
    print(f'nthumb={D["nthumb"]}; +{len(sheets)} sheet routes; spots_with_new_photo={len(byurl_order)-sum(1 for u in byurl_order if not any((u,j) in results for j in range(MAXPH)))}',flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--scrape',action='store_true'); ap.add_argument('--limit',type=int,default=1500)
    ap.add_argument('--pack',action='store_true'); ap.add_argument('--start',type=int,default=1746)
    a=ap.parse_args()
    if a.scrape: do_scrape(a.limit)
    if a.pack: do_pack(a.start)
