#!/usr/bin/env python3
# Incremental merge of the 4 new sources (smap=p, skateapp=a, shinner=h, barcelona=c) into the
# already-correctly-merged base (data_raw.json: mine + others for the 11 existing sources), using the
# REAL matcher_v3 criteria + park_rule from the recovered V2 history. CPU-only, main thread.
import json, os, re, math, collections, sys

RAW   = '/home/claude/recover/data_raw.json'
SMAP  = '/home/claude/newsrc/smap/spots.json'
SMAPL = '/home/claude/newsrc/smap/photo_links.json'
SKAPP = '/home/claude/newsrc/skateapp/spots.json'
SHIN  = '/home/claude/newsrc/shinner/spots.json'
BCN   = '/mnt/user-data/uploads/fef99924-barcelona-skate-spots.geojson'
OUT   = '/home/claude/recover/data_v2.json'

def km(a,b,c,d): return math.hypot((a-c)*111,(b-d)*85)

# ---------- tags / feature family (from build_mega TAGRX + matcher FAM) ----------
TAGRX=[('Ledge',r'ledge|hubba|manny|manual|block|bench|step|philly'),('Bank',r'bank|pyramid|wallride|wall ride|bump|hip|wedge|cellar|celly'),
 ('Rail',r'rail|flat ?bar|angle iron'),('Cellar door',r'cellar|celly'),('Curb',r'curb'),('Manny pad',r'manny|manual|pad'),
 ('DIY',r'\bdiy\b'),('Transition',r'ditch|pool|bowl|pipe|\bqp\b|quarter|tranny|dam\b'),('Gap/Stairs',r'gap|stair|\bset\b|drop'),('Skatepark',r'skate ?park')]
def tags_of(t): return [n for n,rx in TAGRX if re.search(rx,t or '',re.I)] or ['Other']
FAM={'Ledge':'L','Manny pad':'L','Curb':'L','Bank':'B','Cellar door':'B','Transition':'B','Rail':'R','Gap/Stairs':'G','Hill':'H'}

# ---------- vocabulary (verbatim from matcher_v3) ----------
STOPW=set('the a an and of at on in by to with for from near behind next across under over into onto off out up down via w spot spots misc area thing things stuff little nice good sick dope fun chill super really very lot lots some other another more most around front back side top bottom inside outside'.split())
GEOW=set('ny nj ma ct pa ri nh vt me md dc va de usa us united states state new york jersey city borough county township twp town village brooklyn queens bronx manhattan staten island long nyc bk philadelphia philly boston north south east west upper lower downtown uptown midtown'.split())
PLACETYPE=set('park plaza playground station school elementary middle high hs ms ps jhs ihs college university campus center hall library church temple synagogue mosque cathedral chapel court courthouse field beach pier bridge mall market building office hospital museum academy institute stadium arena garage lot parking store shop deli bodega house projects apartment tower square street st avenue ave road rd boulevard blvd drive dr lane ln way place pl parkway pkwy highway hwy expressway expy turnpike tpke route rte train subway lirr path terminal depot yard memorial monument cemetery garden post hotel motel restaurant gym theater theatre'.split())
ATTRW=set('red blue black white yellow green orange purple pink gray grey brown silver gold tan brick granite marble metal steel iron wood wooden concrete cement cemented formed stone rock slate tile long short tall low high mini small big huge tiny wide narrow skinny double triple single quad round curved kinked kink inclined incline slanted angled mellow steep perfect smooth rough crusty crust sketchy new old abandoned gone tight covered flat slick waxed wax hidden secret'.split())
FEATT=set('ledge hubba manny pad curb bank rail flatbar bar gap stair block bench wall wallride bump hip wedge pyramid ditch pool bowl pipe quarter tranny transition ramp kicker cellar door barrier hill drop pole jam hydrant planter fountain seat table wave hump rollin bollard sign dumpster spine rainbow box euro slappy downhill diy guardrail fence'.split())
NUMW=dict(one='1',two='2',three='3',four='4',five='5',six='6',seven='7',eight='8',nine='9',ten='10',eleven='11',twelve='12',thirteen='13',fourteen='14',fifteen='15',sixteen='16',seventeen='17',eighteen='18',twenty='20')
SYN={'set':'stair','step':'stair','stairset':'stair','staircase':'stair','manual':'manny','qp':'quarter','quarterpipe':'quarter','celly':'cellar','handrail':'rail','downrail':'rail','outrail':'rail','bleacher':'seat','centre':'center','univ':'university','flat bar':'flatbar','wall ride':'wallride'}
_KEEP_S=set('bus gas plus campus us its this was has is as yes lens atlas chaos canvas status texas paris jones'.split())
def _norm(w):
    w=NUMW.get(w,w)
    if len(w)>3 and w.endswith('s') and not w.endswith('ss') and w not in _KEEP_S and not w.isdigit(): w=w[:-1]
    return SYN.get(w,w)
_STATUS=re.compile(r'\((?:possibly |now |maybe |probably |partly |partially )?(?:gone|rip|r\.i\.p\.?|demolished|destroyed|closed|skate ?stopped|knobbed|capped|removed|busted?|kicked out|fenced|\d{4}|[^)]*location)\)',re.I)
def clean_name(n):
    n=re.split(r'\s+·\s+',n or '')[0]; n=_STATUS.sub(' ',n); n=re.sub(r'\[[^\]]*\]',' ',n)
    n=n.replace('(',' ').replace(')',' '); n=re.sub(r'#\s*\d+\b',' ',n); n=re.sub(r'(\d)\.(?=[a-z])',r'\1 ',n,flags=re.I)
    n=re.sub(r'\b(flat|wall|hand|down|out) (bar|ride|rail)\b',r'\1\2',n,flags=re.I); n=re.sub(r"[&+/,:;|_\-–—!?\"*]",' ',n)
    return re.sub(r'\s+',' ',n).strip()
def _toks(s):
    s=(s or '').lower().replace("'",'').replace('’','').replace('.',' ')
    s=re.sub(r'\b\d+x\b|\bx\d+\b',' ',s); s=re.sub(r'(\d)(?!(?:st|nd|rd|th)\b)([a-z])',r'\1 \2',s); s=re.sub(r'([a-z])(\d)',r'\1 \2',s)
    return [t for t in re.findall(r'[a-z0-9]+',s) if len(t)>=2 or t.isdigit()]
def _lev1(a,b):
    if a==b: return True
    la,lb=len(a),len(b)
    if abs(la-lb)>1: return False
    if la==lb: return sum(x!=y for x,y in zip(a,b))==1
    if la>lb: a,b,la,lb=b,a,lb,la
    i=0
    while i<la and a[i]==b[i]: i+=1
    return a[i:]==b[i+1:]
def _has(x,S):
    if x in S: return True
    return len(x)>=5 and not x.isdigit() and any(len(y)>=5 and not y.isdigit() and _lev1(x,y) for y in S)
def _shared(a,b): return {x for x in a if _has(x,b)}
def _contained(a,b,need=2):
    if not a or not b: return False
    s,l=(a,b) if len(a)<=len(b) else (b,a)
    return len(s)>=need and all(_has(x,l) for x in s)
def street(a):
    for part in (a or '').split(','):
        m=re.match(r'\s*([\d-]*)\s*([A-Za-z][A-Za-z .]+?)\s*$',part)
        if m and re.search(r'\b(St|Ave|Rd|Blvd|Plaza|Pl|Dr|Ln|Way|Pkwy|Hwy|Expy|Ct|Sq|Turnpike|Tpke)\b',m.group(2)): return m.group(1),m.group(2).lower().strip()
    return None
def addr_conflict(a,b):
    x,y=street(a),street(b)
    if not (x and y): return False
    if x[1]!=y[1]: return True
    return bool(x[0] and y[0] and x[0]!=y[0])

# ---------- park / shop rule (park_rule.py, Dec 6 final) ----------
EXT_PARK=re.compile(r'skate ?park|skateboard ?park|skate ?plaza|skateplaza|pump ?track|skate ?shop|skateshop|skateboard shop|skate store|board ?shop|house of vans',re.I)
EXT_KEEP=re.compile(r"\bd\.?\s?i\.?\s?y(?:\.|'?s\b|\b)|\bdo[- ]it[- ]yourself\b|\bfdr\b|\bbqe\b|under the k\b|\bk[- ]?bridge\b|kosciuszko|\bmayo\b|abandon|ruin|\b70s\b|not a skate ?park|trinity (?:skate|mews|square)|blue banks|cassidy|ramsay|storrow|palmyra|curtis bay|un plaza|un skate plaza|emc park|campion",re.I)
def is_nonspot(*texts):
    t=' '.join(x or '' for x in texts)
    return bool(EXT_PARK.search(t)) and not EXT_KEEP.search(t)

# ---------- prep an entry's match info ----------
def prep1(I):
    cn=clean_name(I['n']); tw=set(I.get('tw') or ())
    raw=[w for w in (_norm(x) for x in _toks(cn)) if w and w not in STOPW]
    I['ft']=set(w for w in raw if w not in GEOW)
    I['ct']=I['ft']-tw
    I['cnt']={w for w in I['ct'] if w.isdigit() and len(w)<=2}
    rest=' '.join(w for w in re.findall(r"[a-z0-9']+",cn.lower()) if _norm(w.replace("'",'')) not in tw)
    vx=I.get('vx') or ''
    vt=set(tags_of(rest+' '+vx))-{'Other','Skatepark','DIY'}
    vf={FAM[t] for t in vt if t in FAM}
    if re.search(r'\bhills?\s*$',rest) or re.search(r'down ?hill|hill ?bomb|bomb ?hill',vx,re.I): vf.add('H')
    I['vf']=vf
def prep2(I,COMMONW,RAREF):
    I['dt']={w for w in I['ct'] if (w.isdigit() and len(w)>=3) or (not w.isdigit() and len(w)>=3 and w not in PLACETYPE and w not in ATTRW and w not in FEATT and w not in COMMONW)}
    I['rf']=I['ct'] & RAREF

SRC_MULT={'j':2.0}
def _mult(A,B): return max(SRC_MULT.get(A['k'],1.0),SRC_MULT.get(B['k'],1.0))
NOSPLIT=[]
for sp in ['0441_manual_split.json','0455_manual_split.json','0457_manual_split.json','0459_manual_split.json','0461_manual_split.json','0465_manual_split.json']:
    p='/home/claude/v2_history/scripts/'+sp
    if os.path.exists(p):
        try:
            for a,b in json.load(open(p)): NOSPLIT.append((a.lower(),b.lower()))
        except Exception: pass
def is_split(na,nb):
    na,nb=(na or '').lower(),(nb or '').lower()
    for a,b in NOSPLIT:
        if (a in na and b in nb) or (a in nb and b in na): return True
    return False
def veto(A,B):
    if A['vf'] and B['vf'] and not (A['vf'] & B['vf']): return 'veto:features'
    if A['cnt'] and B['cnt'] and not (A['cnt'] & B['cnt']): return 'veto:count'
    if addr_conflict(A.get('a',''),B.get('a','')): return 'veto:address'
    return None
def mscore(A,B):
    d=km(A['la'],A['lo'],B['la'],B['lo'])
    if is_split(A['n'],B['n']): return 0,'split',d
    mult=_mult(A,B)
    if d>=0.25*mult: return 0,'far',d
    v=veto(A,B)
    if v: return 0,v,d
    sd=_shared(A['dt'],B['dt'])
    if sd and d<0.12*mult: return 85,'name:'+' '.join(sorted(sd)),d
    if d<0.06*mult and (_contained(A['ct'],B['ct']) or (_contained(A['ft'],B['ft']) and (A['ft'] & B['ft'])-PLACETYPE-GEOW)): return 72,'name contained',d
    rare=A['rf'] & B['rf']
    if rare and d<(0.12*mult if mult>1 else 0.06): return 62,'uncommon:'+' '.join(sorted(rare)),d
    sh=_shared(A['ct'],B['ct'])
    if len(sh)>=2 and sh & FEATT and len(sh)>=0.5*min(len(A['ct']),len(B['ct'])) and d<0.035*mult: return 55,'shared:'+' '.join(sorted(sh)),d
    if d<0.022*mult: return 38,'same point',d
    return 0,'none',d

# ======================================================================================
print('loading base...')
base=json.load(open(RAW))
MINE=[m for i,m in enumerate(base['mine']) if i!=0]          # drop index 0 = user private home pin
OTH =base['others']
SRC =dict(base['src'])
print('  mine', len(base['mine']),'->',len(MINE),'(dropped private home pin) | others',len(OTH))

# build match-index for every existing spot (mine + others)
TARGETS=[]   # list of (kind, ref_index, I)
def mk_target(sp, kind, idx):
    I=dict(k=sp.get('k','m'), n=sp.get('n',''), a=sp.get('a') or '', la=sp['la'], lo=sp['lo'],
           vx=' '.join(sp.get('tg') or []), tw=())
    prep1(I); TARGETS.append((kind,idx,I))
for i,m in enumerate(MINE):
    if m.get('la') is None: continue
    mk_target(m,'m',i)
for i,o in enumerate(OTH):
    if o.get('la') is None: continue
    mk_target(o,'o',i)
print('  targets', len(TARGETS))

# ---------- load + normalise the 4 new sources ----------
def smap_photos(e, links):
    out=[]
    for u in (links.get(e.get('_id')) or []):
        if isinstance(u,str): out.append(u)
    for key in ('photos','img','media'):
        v=e.get(key)
        if isinstance(v,list):
            for x in v:
                if isinstance(x,str): out.append(x)
                elif isinstance(x,dict):
                    u=x.get('url') or x.get('src') or x.get('original'); out.append(u) if u else None
        elif isinstance(v,str): out.append(v)
    seen=set(); o=[]
    for u in out:
        if u and u not in seen: seen.add(u); o.append(u)
    return o
IMG_RX=re.compile(r'<img[^>]+src=["\']([^"\']+)["\']',re.I)
def new_entries():
    # smap (p)
    links=json.load(open(SMAPL)) if os.path.exists(SMAPL) else {}
    for e in json.load(open(SMAP)):
        loc=(e.get('location') or {}).get('coordinates') or []
        if len(loc)<2: continue
        lo,la=loc[0],loc[1]
        if la in (None,0) or lo in (None,0): continue
        yield dict(k='p',n=(e.get('name') or '').strip(),a=(e.get('adress') or '').strip(),la=la,lo=lo,
                   d=(e.get('description') or '')[:300],u='https://go.smap-app.com/spot/'+str(e.get('_id','')),
                   typ=str(e.get('spotType') or ''),ph=smap_photos(e,links))
    # skateapp (a)
    for e in json.load(open(SKAPP)):
        la,lo=e.get('latitude'),e.get('longitude')
        if la in (None,0) or lo in (None,0): continue
        phs=[]
        for m in (e.get('medias') or []):
            u=m.get('url') if isinstance(m,dict) else m
            if u: phs.append(u)
        if e.get('coverURL'): phs.insert(0,e['coverURL'])
        tg_extra=' '.join(o.get('obstacle','') for o in (e.get('obstacles') or []) if isinstance(o,dict))
        yield dict(k='a',n=(e.get('name') or '').strip(),a='',la=la,lo=lo,d=(e.get('description') or '')[:300],
                   u=e.get('website') or ('https://'+str(e.get('instagram')) if e.get('instagram') else ''),
                   typ=str(e.get('type') or ''),ph=phs,extra=tg_extra)
    # shinner (h)
    for e in json.load(open(SHIN)):
        c=e.get('coordinates') or {}
        la,lo=c.get('latitude'),c.get('longitude')
        if la in (None,0) or lo in (None,0): continue
        phs=[]
        for m in (e.get('media') or []):
            if isinstance(m,dict) and not m.get('video'):
                u=m.get('full') or m.get('original') or m.get('carousel')
                if u: phs.append(u)
        tags=[str(t) for t in (e.get('tags') or [])]
        yield dict(k='h',n=(e.get('title') or '').strip(),a=', '.join(x for x in [e.get('city'),e.get('region')] if x),
                   la=la,lo=lo,d=(e.get('description') or '')[:300],u=e.get('permalink') or '',
                   typ=' '.join(tags),tags=tags,ph=phs)
    # barcelona (c)
    if os.path.exists(BCN):
        g=json.load(open(BCN)); feats=g.get('features',[])
        for f in feats:
            p=f.get('properties',{})
            cx,cy=p.get('coord_x'),p.get('coord_y')
            try: cx,cy=float(cx),float(cy)
            except Exception: continue
            # Barcelona: lat ~41.x, lon ~2.x  -> pick whichever is in lat range as la
            if 35<cy<44: la,lo=cy,cx
            elif 35<cx<44: la,lo=cx,cy
            else: la,lo=cy,cx
            desc=p.get('description') or ''
            phs=IMG_RX.findall(desc)
            yield dict(k='bc',n=(p.get('title') or p.get('name') or '').strip(),a=(p.get('address') or '').strip(),
                       la=la,lo=lo,d=re.sub('<[^>]+>',' ',desc)[:300],u='https://laskateosphere.com/',typ='',ph=phs)

# ---------- park filter ----------
def keep(e):
    name,typ=e['n'],e.get('typ','')
    tags=e.get('tags') or []
    if EXT_KEEP.search(name): return True,'ext_keep'   # FDR/BQE/…DIY/abandoned/70s/Trinity/city-approved, by NAME
    if is_nonspot(name): return False,'name:nonspot'   # named skatepark/plaza/pumptrack/shop -> drop (a crowd 'diy' tag never rescues a named park)
    k=e['k']
    if k=='p':
        if typ in ('1','2'): return False,'smap:skatepark'
        if typ=='3': return False,'smap:pumptrack'
        if typ=='4': return False,'smap:bmx'
        if typ=='7': return False,'smap:shop'
    elif k=='a':
        if typ in ('Park','SkatePark'): return False,'skateapp:park'
        if typ=='Shop': return False,'skateapp:shop'
    elif k=='h':
        tl=[t.lower() for t in tags]
        if 'park' in tl or 'skatepark' in tl: return False,'shinner:park'   # park-tagged = skatepark
        if 'shop' in tl: return False,'shinner:shop'
    return True,'keep'                                   # includes genuine DIY/plaza street spots not named as a park

# ---------- grid over targets ----------
grid=collections.defaultdict(list)
for ti,(kind,idx,I) in enumerate(TARGETS): grid[(round(I['la'],2),round(I['lo'],2))].append(ti)

print('streaming new sources, park-filtering + prepping...')
KEPT=[]; dropcount=collections.Counter(); srccount=collections.Counter(); keptsrc=collections.Counter()
for e in new_entries():
    srccount[e['k']]+=1
    if not e['n'] and not e['ph']:
        dropcount['noname_nophoto']+=1; continue
    ok,why=keep(e)
    if not ok: dropcount[why]+=1; continue
    keptsrc[e['k']]+=1
    e['vx']=e.get('typ','')+' '+e.get('extra','')
    prep1(e)
    KEPT.append(e)
print('  per-source raw:',dict(srccount))
print('  dropped:',dict(dropcount))
print('  kept after park filter:',dict(keptsrc),'total',len(KEPT))

# DF for COMMONW / RAREF across everything
DF=collections.Counter()
for _,_,I in TARGETS:
    for w in I['ct']: DF[w]+=1
for e in KEPT:
    for w in e['ct']: DF[w]+=1
NN=len(TARGETS)+len(KEPT)
COMMONW={w for w,c in DF.items() if c>max(150,0.006*NN) and not w.isdigit()}
RAREF={w for w in FEATT if DF[w]<0.012*NN}
for _,_,I in TARGETS: prep2(I,COMMONW,RAREF)
for e in KEPT: prep2(e,COMMONW,RAREF)
print('  names',NN,'| common',len(COMMONW),'| rare feats',len(RAREF))

# ---------- match each kept new entry to the best existing target ----------
attach=collections.Counter(); newpool=[]
MATCH_SAMPLES=[]
for e in KEPT:
    cs=[]
    for dl in (-0.01,0,0.01):
        for dn in (-0.01,0,0.01):
            for ti in grid.get((round(e['la']+dl,2),round(e['lo']+dn,2)),[]):
                kind,idx,I=TARGETS[ti]
                s,why,d=mscore(e,I)
                if s>0: cs.append((s,d,ti,why))
    if cs:
        cs.sort(key=lambda c:(-c[0],c[1]))
        s,d,ti,why=cs[0]
        e['_match']=(ti,why,d); attach[e['k']]+=1
        if len(MATCH_SAMPLES)<12:
            kind,idx,I=TARGETS[ti]
            MATCH_SAMPLES.append((e['k'],e['n'][:30],'->',I['n'][:30],why,round(d*1000)))
    else:
        newpool.append(e)
print('  attached to existing spots:',dict(attach),'total',sum(attach.values()))
print('  unmatched (become new entries):',len(newpool))

# ---------- apply attachments: pool photos (remote url) + add subspot + xs ----------
SRCLBL={'p':'Smap','a':'Skate App','h':'Shinner','bc':'laskateosphere'}
def add_photos(sp,e,cap=30):
    sp.setdefault('ph',[])
    have=len(sp['ph'])
    for u in e['ph'][:6]:
        if have>=cap: break
        sp['ph'].append(dict(ru=u,s=SRCLBL[e['k']],u=e['u'])); have+=1
seen_src=collections.defaultdict(set); nfold=collections.Counter()
for e in KEPT:
    if '_match' not in e: continue
    ti,why,d=e['_match']; kind,idx,_=TARGETS[ti]
    sp=(MINE if kind=='m' else OTH)[idx]
    add_photos(sp,e)                                  # photos always pool (duplicate rides along with its twin)
    if e['k'] in seen_src[ti]:                        # one entry per source per spot
        nfold[e['k']]+=1; continue
    seen_src[ti].add(e['k'])
    sp.setdefault('also',[]).append(dict(k=e['k'],n=e['n'],a=e.get('a',''),la=round(e['la'],6),lo=round(e['lo'],6),tg=[],u=e['u'],t=None,d=e.get('d','')))
    xs=sp.get('xs') or ([SRCLBL.get(sp.get('k'),'')] if sp.get('k') and sp.get('k')!='m' else [])
    if SRCLBL[e['k']] not in xs: xs=xs+[SRCLBL[e['k']]]
    sp['xs']=xs
print('  same-source duplicates folded into their twin:',dict(nfold))

# ---------- cluster the unmatched new entries among themselves, then emit as new others ----------
PRIO={'p':12,'a':13,'h':11,'bc':14}   # new sources lowest; shinner a touch higher quality
og=collections.defaultdict(list)
for i,e in enumerate(newpool): og[(math.floor(e['la']*200),math.floor(e['lo']*200))].append(i)
parent=list(range(len(newpool)))
def find(a):
    while parent[a]!=a: parent[a]=parent[parent[a]]; a=parent[a]
    return a
for i,e in enumerate(newpool):
    gi=(math.floor(e['la']*200),math.floor(e['lo']*200))
    for dl in (-1,0,1):
        for dn in (-1,0,1):
            for j in og.get((gi[0]+dl,gi[1]+dn),[]):
                if j<=i: continue
                f=newpool[j]
                if f['k']==e['k']: continue                      # one entry per source per spot
                s,why,dd=mscore(e,f)
                if s>0:
                    ra,rb=find(i),find(j)
                    if ra!=rb: parent[max(ra,rb)]=min(ra,rb)
comp=collections.defaultdict(list)
for i in range(len(newpool)): comp[find(i)].append(i)
NEW_OTHERS=[]; nclust=0
for root,grp in comp.items():
    mem=sorted((newpool[g] for g in grp),key=lambda m:PRIO.get(m['k'],15))
    if len(mem)>1: nclust+=1
    lead=mem[0]
    la=round(sum(m['la'] for m in mem)/len(mem),6); lo=round(sum(m['lo'] for m in mem)/len(mem),6)
    ph=[]
    for m in mem:
        for u in m['ph'][:6]:
            if len(ph)>=30: break
            ph.append(dict(ru=u,s=SRCLBL[m['k']],u=m['u']))
    tg=sorted({t for m in mem for t in tags_of(m['n']+' '+m.get('d',''))}-{'Other','Skatepark'}) or ['Other']
    rec=dict(k=lead['k'],n=lead['n'],a=lead.get('a',''),la=la,lo=lo,tg=tg,d=lead.get('d',''),u=lead['u'],ph=ph,
             xs=[SRCLBL[k] for k in sorted({m['k'] for m in mem},key=lambda k:PRIO.get(k,15))],
             also=[dict(k=m['k'],n=m['n'],a=m.get('a',''),la=round(m['la'],6),lo=round(m['lo'],6),tg=[],u=m['u'],t=None,d=m.get('d','')) for m in mem[1:]])
    NEW_OTHERS.append(rec)
print('  new-entry clusters merged across new sources:',nclust,'| new off-map spots:',len(NEW_OTHERS))

# ---------- assemble + write ----------
SRC['h']={'label':'Shinner','full':'Shinner','css':'shinner','credit':'Shinner','alias':'shinner','prio':11}
SRC['p']={'label':'Smap','full':'Smap','css':'smap','credit':'Smap','alias':'smap','prio':12,'off':1}   # off=default-off layer
SRC['a']={'label':'Skate App','full':'Skate App','css':'skateapp','credit':'Skate App','alias':'skateapp','prio':13}
SRC['bc']={'label':'laskateosphere','full':'laskateosphere (Barcelona)','css':'laskate','credit':'laskateosphere','alias':'barcelona laskateosphere','prio':14}
OTH_OUT=OTH+NEW_OTHERS
out=dict(mine=MINE,others=OTH_OUT,nthumb=base.get('nthumb',0),scope=base.get('scope',{}),src=SRC)
json.dump(out,open(OUT,'w'),ensure_ascii=False,separators=(',',':'))
print('\n=== WROTE',OUT,'===')
print('mine',len(MINE),'| others',len(OTH_OUT),'( base',len(OTH),'+ new',len(NEW_OTHERS),') | grand total spots',len(MINE)+len(OTH_OUT))
print('\n--- match samples (new -> existing) ---')
for s in MATCH_SAMPLES: print('  ',s)
print('\n--- sample NEW off-map spots ---')
for r in NEW_OTHERS[:8]: print('  ',r['k'],'|',r['n'][:40],'|',r.get('a','')[:30],'|',r['tg'],'| photos',len(r['ph']))
# ground-truth veto check
def mkI(n,la,lo,vx='',a=''):
    I=dict(k='z',n=n,la=la,lo=lo,vx=vx,a=a,tw=()); prep1(I); prep2(I,COMMONW,RAREF); return I
A=mkI('Formed Barrier DIY',40.74,-73.79,'bank barrier'); B=mkI('Long Island Expressway Hill',40.74,-73.79,'hill')
print('\n--- veto self-test: formed barrier vs LIE hill (should NOT merge) ->',mscore(A,B)[1])
