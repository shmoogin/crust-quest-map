#!/usr/bin/env python3
"""cinc_refresh.py — add NEW Cincinnati Clips spots from the site's own /api/spots (one clean GET).
Builds d (write-up + neighborhood + clip summary) + pt (YouTube parts) matching the live cc schema.
Curate skatepark-only (unless DIY), 50m dedup vs all. No photos here (th=null; YT thumbnails via frontend)."""
import json, re, math, collections, urllib.request
DATA='/home/claude/crust-quest-map/data.json'
SITE='https://www.cincinnaticlips.com'
def km(a,b,c,d): return math.hypot((a-c)*111,(b-d)*85)
def yt_id(u):
    m=re.search(r'(?:youtube\.com/watch\?(?:.*&)?v=|youtu\.be/|youtube\.com/embed/)([\w-]{11})',u or '')
    return m.group(1) if m else None
def names(L): return ', '.join(dict.fromkeys(x.get('name') for x in (L or []) if isinstance(x,dict) and x.get('name')))
def main():
    live=json.load(urllib.request.urlopen(urllib.request.Request(f'{SITE}/api/spots',headers={'User-Agent':'Mozilla/5.0','Accept':'application/json'}),timeout=60))
    D=json.load(open(DATA)); A=D['mine']+D['others']
    g=collections.defaultdict(list)
    for x in A:
        if isinstance(x.get('la'),(int,float)): g[(round(x['la'],2),round(x['lo'],2))].append((x['la'],x['lo']))
    def near(la,lo):
        for d1 in(-.01,0,.01):
            for d2 in(-.01,0,.01):
                for a,b in g.get((round(la+d1,2),round(lo+d2,2)),[]):
                    if km(la,lo,a,b)<0.05: return True
        return False
    added=0
    for s in live:
        la,lo=s.get('latitude'),s.get('longitude')
        if not isinstance(la,(int,float)) or not isinstance(lo,(int,float)): continue
        if not(38.0<la<40.5 and -86<lo<-83): continue
        clips=s.get('clips') or []; sports={c.get('sport') for c in clips}; nm=(s.get('name') or '').strip()
        if clips and sports<= {'skatepark'} and not re.search(r'\bdiy\b',nm+' '+(s.get('description') or ''),re.I): continue
        if near(la,lo): continue
        # description
        nb=(s.get('neighborhoods') or {}).get('name') or ''
        lines=[]
        for c in sorted(clips,key=lambda c:(c.get('sport')!='skate',-((c.get('videos') or {}).get('release_year') or 0)))[:8]:
            v=c.get('videos') or {}
            who=names(c.get('riders')) or 'unknown rider'
            bits=[b for b in [v.get('title'),str(v.get('release_year') or '') or None,(v.get('sponsors') or {}).get('name')] if b]
            lines.append(f"{who}: {c.get('clip_title') or 'clip'}"+(f" ({', '.join(bits)})" if bits else ''))
        desc=' · '.join(x for x in [(s.get('description') or '').strip(),nb,
              (f"{len(clips)} clip{'s' if len(clips)!=1 else ''} filmed here: "+'; '.join(lines)) if lines else ''] if x)
        if s.get('article_url'): desc+=f" · {s.get('article_link_text') or 'Article'}: {s['article_url']}"
        # pt (YouTube parts)
        vids=collections.OrderedDict()
        for c in clips:
            v=c.get('videos') or {}; y=yt_id(v.get('video_url'))
            if not y: continue
            e=vids.setdefault(y,dict(id=y,t=0,title=v.get('title') or 'YouTube video',year=v.get('release_year'),sp=(v.get('sponsors') or {}).get('name'),who=[]))
            e['who'].append((names(c.get('riders')) or 'unknown')+': '+(c.get('clip_title') or 'clip'))
        pt=[{'id':e['id'],'t':0,'ti':'“'+e['title']+'”'+(f" ({e['year']})" if e['year'] else '')+(f" · {e['sp']}" if e['sp'] else '')+' · '+'; '.join(e['who'][:3])+' · Cincinnati Clips','th':None} for e in vids.values()]
        ent={'k':'cc','n':nm or 'Cincinnati Clips spot','a':'','la':round(la,6),'lo':round(lo,6),'tg':['Other'],
              'd':desc,'u':f"{SITE}/?spot={s.get('id')}",'fl':['New']}
        if pt: ent['pt']=pt
        D['others'].append(ent); g[(round(la,2),round(lo,2))].append((la,lo)); added+=1
    json.dump(D,open(DATA,'w'),separators=(',',':'),ensure_ascii=False)
    print(f'added {added} new Cincinnati Clips spots; others now {len(D["others"])}',flush=True)
if __name__=='__main__': main()
