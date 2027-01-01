#!/usr/bin/env python3
"""newsrc_pack.py — download the candidate photos (live CDNs: smap CloudFront, media.skateapp.net,
shinner Firebase), resize-on-download to 240x180 q72 (avoid OOM), pack into sprite sheets continuing
from START, attach t(cover)+ph(extras), append spots to data.json, route new sheets in assets.json.
Writes sheets to the media worktree. Pure-compute + bounded downloads; no logins/credentials."""
import json, io, collections, urllib.request, concurrent.futures
from PIL import Image
DATA='/home/claude/crust-quest-map/data.json'
ASSETS='/home/claude/crust-quest-map/assets.json'
MEDIA_SP='/home/claude/cq-media/sp'
CAND='/home/claude/smap_ingest/candidates.json'
START=1729
SRCLABEL={'p':'Smap','a':'Skate App','h':'Shinner'}
MAXPH=4                       # cover + up to 3 extras
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}

def fetch_resize(url):
    try:
        b=urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=40).read()
        im=Image.open(io.BytesIO(b)).convert('RGB'); w,h=im.size
        if w<20 or h<20: return None
        tw,th=240,180; sc=max(tw/w,th/h); nw,nh=max(tw,int(w*sc+.5)),max(th,int(h*sc+.5))
        im=im.resize((nw,nh),Image.LANCZOS); l=(nw-tw)//2; t=(nh-th)//2
        return im.crop((l,t,l+tw,t+th))
    except Exception:
        return None

def main():
    cands=json.load(open(CAND))
    tasks=[]   # (ci, j, url)
    for ci,c in enumerate(cands):
        for j,u in enumerate((c.get('_pu') or [])[:MAXPH]): tasks.append((ci,j,u))
    print(f'{len(cands)} candidates, {len(tasks)} photo downloads...')
    results={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        fut={ex.submit(fetch_resize,u):(ci,j) for ci,j,u in tasks}
        done=0
        for f in concurrent.futures.as_completed(fut):
            im=f.result(); done+=1
            if im is not None: results[fut[f]]=im
            if done%400==0: print(f'  {done}/{len(tasks)} ({len(results)} ok)')
    print(f'downloaded {len(results)}/{len(tasks)} images')

    # assign sprite indices in candidate order, pack sheets
    sheets={}; counter=0
    def place(im):
        nonlocal counter
        idx=START*100+counter; sh=idx//100; pos=idx%100
        cv=sheets.get(sh)
        if cv is None: cv=Image.new('RGB',(2400,1800),(17,17,17)); sheets[sh]=cv
        cv.paste(im,((pos%10)*240,(pos//10)*180)); counter+=1; return idx
    packed=0
    for ci,c in enumerate(cands):
        imgs=[results[(ci,j)] for j in range(MAXPH) if (ci,j) in results]
        c.pop('_pu',None)
        if not imgs: continue
        c['t']=place(imgs[0]); packed+=1
        extra=[]
        for im in imgs[1:]:
            extra.append({'t':place(im),'s':SRCLABEL[c['k']],'u':''}); packed+=1
        if extra: c['ph']=extra
    print(f'packed {packed} thumbs into {len(sheets)} sheets ({START}..{START+len(sheets)-1})')

    import os; os.makedirs(MEDIA_SP,exist_ok=True)
    for sh,cv in sheets.items(): cv.save(f'{MEDIA_SP}/{sh}.jpg','JPEG',quality=72)

    D=json.load(open(DATA))
    D['others'].extend(cands)
    D['nthumb']=int(D.get('nthumb',0))+packed
    json.dump(D,open(DATA,'w'),separators=(',',':'),ensure_ascii=False)

    A=json.load(open(ASSETS))
    for sh in sheets: A[f'sp/{sh}.jpg']=f'https://raw.githubusercontent.com/shmoogin/crust-quest-map/media/sp/{sh}.jpg'
    json.dump(A,open(ASSETS,'w'),separators=(',',':'),ensure_ascii=False)
    print(f'data.json +{len(cands)} spots, nthumb={D["nthumb"]}; assets.json +{len(sheets)} sheet routes')

if __name__=='__main__': main()
