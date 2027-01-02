#!/usr/bin/env python3
"""qs_kml_add.py — add NEW Quartersnacks NYC spots from their Google My Map KML (the /spots/ page embed).
Each placemark: name, coords, QS spot-page url, gx_media_links photo. Curate + 50m dedup vs all, add as q-spots.
KML at /tmp/qs_un.kml. Photos = lh3.googleusercontent (downloadable). Sprites from START."""
import re, html, json, io, math, collections, urllib.request, concurrent.futures
from PIL import Image
DATA='/home/claude/crust-quest-map/data.json'; ASSETS='/home/claude/crust-quest-map/assets.json'
MEDIA_SP='/home/claude/cq-media/sp'; KML='/tmp/qs_un.kml'; START=2125
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
def km(a,b,c,d): return math.hypot((a-c)*111,(b-d)*85)
_JUNK={'skate spots','quartersnacks.com/spots','','spot'}
def is_junk(n): return not n or len(n)<=2 or n.lower() in _JUNK
def is_park(n):
    s=str(n or '').lower()
    return 'skatepark' in s or 'skate park' in s
def parse():
    t=open(KML,encoding='utf-8',errors='replace').read()
    out=[]
    for pm in re.findall(r'<Placemark>.*?</Placemark>',t,re.S):
        nm=re.search(r'<name>([^<]+)</name>',pm); co=re.search(r'<coordinates>\s*(-?[0-9.]+),(-?[0-9.]+)',pm)
        if not nm or not co: continue
        name=html.unescape(nm.group(1)).strip()
        if is_junk(name) or is_park(name): continue
        lo,la=float(co.group(1)),float(co.group(2))
        ph=re.search(r'gx_media_links.*?<value>([^<]+)</value>',pm,re.S)
        u=re.search(r'(https?://quartersnacks\.com/spots/[^\s"<\]]+)',pm)
        out.append({'n':name,'la':la,'lo':lo,'u':(u.group(1).replace('http://','https://') if u else 'https://quartersnacks.com/spots/'),
                    'pu':html.unescape(ph.group(1)) if ph else None})
    return out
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
    cand=parse(); D=json.load(open(DATA)); A=D['mine']+D['others']
    g=collections.defaultdict(list)
    for s in A:
        if isinstance(s.get('la'),(int,float)): g[(round(s['la'],2),round(s['lo'],2))].append((s['la'],s['lo']))
    def near(la,lo):
        for d1 in(-.01,0,.01):
            for d2 in(-.01,0,.01):
                for a,b in g.get((round(la+d1,2),round(lo+d2,2)),[]):
                    if km(la,lo,a,b)<0.05: return True
        return False
    new=[]
    for c in cand:
        if not(-90<=c['la']<=90 and -180<=c['lo']<=180): continue
        if near(c['la'],c['lo']): continue
        new.append(c); g[(round(c['la'],2),round(c['lo'],2))].append((c['la'],c['lo']))
    print(f'QS parsed={len(cand)} new(after 50m dedup)={len(new)}',flush=True)
    # download photos
    imgs={}
    jobs=[(i,c['pu']) for i,c in enumerate(new) if c['pu']]
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        fut={ex.submit(fetch_resize,u):i for i,u in jobs}
        for f in concurrent.futures.as_completed(fut):
            im=f.result()
            if im is not None: imgs[fut[f]]=im
    sheets={}; counter=0
    def place(im):
        nonlocal counter
        idx=START*100+counter; sh=idx//100; pos=idx%100
        cv=sheets.get(sh)
        if cv is None: cv=Image.new('RGB',(2400,1800),(17,17,17)); sheets[sh]=cv
        cv.paste(im,((pos%10)*240,(pos//10)*180)); counter+=1; return idx
    packed=0
    for i,c in enumerate(new):
        ent={'k':'q','n':c['n'],'la':round(c['la'],6),'lo':round(c['lo'],6),'a':'','d':'','tg':['Other'],'fl':['New'],'u':c['u']}
        if i in imgs: ent['t']=place(imgs[i]); packed+=1
        D['others'].append(ent)
    print(f'added {len(new)} QS spots ({packed} w/ photos) into {len(sheets)} sheets',flush=True)
    import os; os.makedirs(MEDIA_SP,exist_ok=True)
    for sh,cv in sheets.items(): cv.save(f'{MEDIA_SP}/{sh}.jpg','JPEG',quality=72)
    D['nthumb']=int(D.get('nthumb',0))+packed
    json.dump(D,open(DATA,'w'),separators=(',',':'),ensure_ascii=False)
    Aa=json.load(open(ASSETS))
    for sh in sheets: Aa[f'sp/{sh}.jpg']=f'https://raw.githubusercontent.com/shmoogin/crust-quest-map/media/sp/{sh}.jpg'
    json.dump(Aa,open(ASSETS,'w'),separators=(',',':'),ensure_ascii=False)
    print(f'nthumb={D["nthumb"]}; sheets {sorted(sheets)}',flush=True)
if __name__=='__main__': main()
