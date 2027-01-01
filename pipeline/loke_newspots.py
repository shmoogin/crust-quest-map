#!/usr/bin/env python3
"""loke_newspots.py — add NEW Loke street spots from the app.getloke.com sitemap (coords+id+name are IN
the URL; no page crawl needed for those). Photos via each page's og:image (s3 loke-assets; skip missing.png).
Input: /tmp/loke_final_new.json (already id-deduped, park-curated, coord-deduped). Pack sprites from START."""
import json, io, urllib.request, re, html, concurrent.futures
from PIL import Image
DATA='/home/claude/crust-quest-map/data.json'; ASSETS='/home/claude/crust-quest-map/assets.json'
MEDIA_SP='/home/claude/cq-media/sp'; NEW='/tmp/loke_final_new.json'; START=1832
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
def og_image(u):
    try:
        h=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25).read().decode('utf-8','replace')
    except Exception: return None
    m=re.search(r'og:image"\s+content="([^"]+)"',h) or re.search(r'property="og:image"\s+content="([^"]+)"',h)
    if not m: return None
    img=html.unescape(m.group(1))
    if 'missing' in img.lower() or 'default' in img.lower() or not img.startswith('http'): return None
    if img.startswith('https://photos'): return None
    return img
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
    keep=json.load(open(NEW))
    print(f'{len(keep)} new loke street spots; fetching og:image...',flush=True)
    # fetch og:image per spot (pool)
    ogs={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        fut={ex.submit(og_image,r['u']):i for i,r in enumerate(keep)}
        dn=0
        for f in concurrent.futures.as_completed(fut):
            im=f.result(); dn+=1
            if im: ogs[fut[f]]=im
            if dn%150==0: print(f'  og {dn}/{len(keep)} ({len(ogs)} have photos)',flush=True)
    print(f'{len(ogs)} spots have a real og:image; downloading...',flush=True)
    imgs={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        fut={ex.submit(fetch_resize,url):i for i,url in ogs.items()}
        dn=0
        for f in concurrent.futures.as_completed(fut):
            im=f.result(); dn+=1
            if im is not None: imgs[fut[f]]=im
    sheets={}; counter=0
    def place(im):
        nonlocal counter
        idx=START*100+counter; sh=idx//100; pos=idx%100
        cv=sheets.get(sh)
        if cv is None: cv=Image.new('RGB',(2400,1800),(17,17,17)); sheets[sh]=cv
        cv.paste(im,((pos%10)*240,(pos//10)*180)); counter+=1; return idx
    D=json.load(open(DATA)); packed=0; withph=0
    for i,r in enumerate(keep):
        ent={'k':'l','n':r['n'],'la':round(r['la'],6),'lo':round(r['lo'],6),
             'a':', '.join(r.get('path',[])[:-1][:3]),'d':'','tg':['Other'],'fl':['New'],'u':r['u']}
        if i in imgs:
            ent['t']=place(imgs[i]); packed+=1; withph+=1
        D['others'].append(ent)
    print(f'added {len(keep)} loke spots ({withph} with photos), packed {packed} into {len(sheets)} sheets ({START}..{START+len(sheets)-1})',flush=True)
    import os; os.makedirs(MEDIA_SP,exist_ok=True)
    for sh,cv in sheets.items(): cv.save(f'{MEDIA_SP}/{sh}.jpg','JPEG',quality=72)
    D['nthumb']=int(D.get('nthumb',0))+packed
    json.dump(D,open(DATA,'w'),separators=(',',':'),ensure_ascii=False)
    A=json.load(open(ASSETS))
    for sh in sheets: A[f'sp/{sh}.jpg']=f'https://raw.githubusercontent.com/shmoogin/crust-quest-map/media/sp/{sh}.jpg'
    json.dump(A,open(ASSETS,'w'),separators=(',',':'),ensure_ascii=False)
    print(f'nthumb={D["nthumb"]}; others now {len(D["others"])}',flush=True)
if __name__=='__main__': main()
