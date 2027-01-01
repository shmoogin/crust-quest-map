#!/usr/bin/env python3
"""fss_newspots.py — add NEW findskatespots spots from the sitemap (12,156 now vs f=9,344 on map).
  --scrape : crawl the new spot URLs (in /tmp/fss_new_spoturls.txt), extract name/coords/photos -> fss_new.json (resumable).
  --pack   : curate (is_park/is_junk) + 50m dedup vs live, download photos -> sprites from START, add as new f-spots.
Reuses the proven 0301 page-parse. Never logs in."""
import argparse, json, os, re, html, io, math, urllib.request, concurrent.futures, collections
DATA='/home/claude/crust-quest-map/data.json'; ASSETS='/home/claude/crust-quest-map/assets.json'
MEDIA_SP='/home/claude/cq-media/sp'; NEW='/home/claude/smap_ingest/fss_new.json'
URLS='/tmp/fss_new_spoturls.txt'
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
MAXPH=4
def km(a,b,c,d): return math.hypot((a-c)*111,(b-d)*85)
_JUNK={'test','spot','skate spot','untitled','none','','new spot'}
def is_junk(n):
    n=re.sub(r'\s+',' ',str(n or '').strip().lower())
    return len(n)<=2 or n in _JUNK or bool(re.fullmatch(r'[^a-z0-9]+',n))
def is_park(n):
    s=str(n or '').lower()
    if 'diy' in s: return False
    return any(w in s for w in ('skatepark','skate park','skateboard park','pumptrack','pump track',' bmx','skate shop'))
def parse(u):
    try:
        h=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25).read().decode('utf-8','replace')
    except Exception: return u,None
    t=html.unescape(h).replace('\\"','"')
    slug=u.rstrip('/').split('/')[-1]; i=t.find('"slug":"%s"'%slug)
    seg=t[max(0,i-300):i+6000] if i>=0 else t
    nm=re.search(r'og:title" content="([^"|]+)',h)
    name=(nm.group(1).strip() if nm else slug.replace('-',' ')).strip()
    c=re.search(r'"latitude":(-?[0-9.]+),"longitude":(-?[0-9.]+)',seg) or re.search(r'"latitude":(-?[0-9.]+),"longitude":(-?[0-9.]+)',t)
    la,lo=(float(c.group(1)),float(c.group(2))) if c else (None,None)
    j=seg.find('"photos":['); ph=seg[j+9:seg.find(']',j)+1] if j>=0 else '[]'
    imgs=[]
    for g,k in re.findall(r'"isGif":(true|false),"storageKey":"([^"]+)"',ph): imgs.append([k,g=='true'])
    for k,g in re.findall(r'"storageKey":"([^"]+)","isGif":(true|false)',ph):
        if not any(k==x[0] for x in imgs): imgs.append([k,g=='true'])
    return u,{'n':name,'la':la,'lo':lo,'pu':imgs[:MAXPH]}
def do_scrape(limit):
    urls=[l.strip() for l in open(URLS) if l.strip()]
    res=json.load(open(NEW)) if os.path.exists(NEW) else {}
    todo=[u for u in urls if u not in res][:limit]
    print(f'new urls={len(urls)} scraped={len(res)} batch={len(todo)}',flush=True)
    done=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        for u,d in ex.map(parse,todo):
            res[u]=d or {}; done+=1
            if done%200==0: json.dump(res,open(NEW,'w')); print(f'  {done}/{len(todo)}',flush=True)
    json.dump(res,open(NEW,'w'))
    ok=sum(1 for v in res.values() if v.get('la') is not None)
    print(f'scraped={len(res)} with_coords={ok}',flush=True)
def img_url(k,g): return 'https://images.findskatespots.com/images/'+(f'gif/{k}-card.webp' if g else f'small/{k}.jpg')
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
    res=json.load(open(NEW)); D=json.load(open(DATA)); A=D['mine']+D['others']
    g=collections.defaultdict(list)
    for s in A:
        if isinstance(s.get('la'),(int,float)): g[(round(s['la'],2),round(s['lo'],2))].append((s['la'],s['lo']))
    def near(la,lo):
        for d1 in(-.01,0,.01):
            for d2 in(-.01,0,.01):
                for a,b in g.get((round(la+d1,2),round(lo+d2,2)),[]):
                    if km(la,lo,a,b)<0.05: return True
        return False
    cands=[]; drop=dup=bad=0
    for u,d in res.items():
        if not d or d.get('la') is None: bad+=1; continue
        la,lo=d['la'],d['lo']
        if not(-90<=la<=90 and -180<=lo<=180) or (abs(la)<.01 and abs(lo)<.01): bad+=1; continue
        if is_junk(d.get('n')): bad+=1; continue
        if is_park(d.get('n')): drop+=1; continue
        if near(la,lo): dup+=1; continue
        cands.append((u,d)); g[(round(la,2),round(lo,2))].append((la,lo))
    print(f'candidates={len(cands)} dropped_park={drop} dup={dup} bad={bad}',flush=True)
    tasks=[]
    for u,d in cands:
        for j,(k,gf) in enumerate((d.get('pu') or [])[:MAXPH]): tasks.append((u,j,img_url(k,gf)))
    results={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        fut={ex.submit(fetch_resize,iu):(u,j) for u,j,iu in tasks}
        dn=0
        for f in concurrent.futures.as_completed(fut):
            im=f.result(); dn+=1
            if im is not None: results[fut[f]]=im
            if dn%300==0: print(f'  img {dn}/{len(tasks)}',flush=True)
    sheets={}; counter=0
    def place(im):
        nonlocal counter
        idx=start*100+counter; sh=idx//100; pos=idx%100
        cv=sheets.get(sh)
        if cv is None: cv=Image.new('RGB',(2400,1800),(17,17,17)); sheets[sh]=cv
        cv.paste(im,((pos%10)*240,(pos//10)*180)); counter+=1; return idx
    packed=0; added=0
    for u,d in cands:
        ent={'k':'f','n':d['n'],'la':round(d['la'],6),'lo':round(d['lo'],6),'a':'','d':'','tg':['Other'],'fl':['New'],'u':u}
        imgs=[results[(u,j)] for j in range(MAXPH) if (u,j) in results]
        if imgs:
            ent['t']=place(imgs[0]); packed+=1; extra=[]
            for im in imgs[1:]: extra.append({'t':place(im),'s':'findskatespots','u':''}); packed+=1
            if extra: ent['ph']=extra
        D['others'].append(ent); added+=1
    print(f'added {added} f-spots, packed {packed} thumbs into {len(sheets)} sheets ({start}..{start+len(sheets)-1})',flush=True)
    os.makedirs(MEDIA_SP,exist_ok=True)
    for sh,cv in sheets.items(): cv.save(f'{MEDIA_SP}/{sh}.jpg','JPEG',quality=72)
    D['nthumb']=int(D.get('nthumb',0))+packed
    json.dump(D,open(DATA,'w'),separators=(',',':'),ensure_ascii=False)
    Aa=json.load(open(ASSETS))
    for sh in sheets: Aa[f'sp/{sh}.jpg']=f'https://raw.githubusercontent.com/shmoogin/crust-quest-map/media/sp/{sh}.jpg'
    json.dump(Aa,open(ASSETS,'w'),separators=(',',':'),ensure_ascii=False)
    print(f'nthumb={D["nthumb"]}; others now {len(D["others"])}',flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--scrape',action='store_true'); ap.add_argument('--limit',type=int,default=1000)
    ap.add_argument('--pack',action='store_true'); ap.add_argument('--start',type=int,default=1828)
    a=ap.parse_args()
    if a.scrape: do_scrape(a.limit)
    if a.pack: do_pack(a.start)
