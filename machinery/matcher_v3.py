# ======================================================================================
# MATCHER v3: one scored, global assignment shared by every source.
#  * Every source entry goes into ONE pool and is scored against nearby pins with the same
#    tiered evidence test: photo > distinctive name > contained name > your note cites the
#    source > uncommon feature > shared features > same point. Hard vetoes first: a different
#    feature family (ledge vs rail vs bank vs stairs vs hill), a different feature count
#    (4 block vs 10 stair) or a different street address never merge.
#  * Pins are filled best-evidence-first across ALL sources, so a weak proximity match can no
#    longer block a strong one (the old loop was first-come-first-served per source).
#  * One entry per platform per spot, and a new entry must not conflict with any entry already
#    on the spot. True duplicates inside one source (same name / same photo within 30 m) ride
#    along with their twin.
#  * Leftovers are clustered across sources with the same test.
# ======================================================================================
grid = collections.defaultdict(list)
for j, m in enumerate(mine): grid[(round(m['la'], 2), round(m['lo'], 2))].append(j)
pin_by_name = {m['n'].lower(): j for j, m in enumerate(mine)}
for e in MERGE:
    j = pin_by_name.get(e['pin'].lower())
    if j is not None: FORCE[(e['k'], e['name'].lower())] = j
def forced(k, name):
    n = (name or '').lower()
    return FORCE.get((k, n), FORCE.get((k, n.strip())))
def street(a):
    for part in (a or '').split(','):
        m = re.match(r'\s*([\d-]*)\s*([A-Za-z][A-Za-z .]+?)\s*$', part)
        if m and re.search(r'\b(St|Ave|Rd|Blvd|Plaza|Pl|Dr|Ln|Way|Pkwy|Hwy|Expy|Ct|Sq|Turnpike|Tpke)\b', m.group(2)): return m.group(1), m.group(2).lower().strip()
    return None
def addr_conflict(a, b):
    # two different street addresses => two different buildings
    x, y = street(a), street(b)
    if not (x and y): return False
    if x[1] != y[1]: return True
    return bool(x[0] and y[0] and x[0] != y[0])
NOSPLIT = json.load(open(B + 'bigmap/manual_split.json')) if os.path.exists(B + 'bigmap/manual_split.json') else []
def is_split(na, nb):
    na, nb = (na or '').lower(), (nb or '').lower()
    for a, b in NOSPLIT:
        a, b = a.lower(), b.lower()
        if (a in na and b in nb) or (a in nb and b in na): return True
    return False
MERGE_REASONS = []
NDROP = collections.Counter()

# ---- vocabulary ------------------------------------------------------------------------
SRC_MULT = {'j': 2.0}   # Joe's pins are hand-placed approximately: allow ~2x the distance
STOPW = set('the a an and of at on in by to with for from near behind next across under over into onto off out up down via w spot spots misc area thing things stuff little nice good sick dope fun chill super really very lot lots some other another more most around front back side top bottom inside outside'.split())
GEOW = set('ny nj ma ct pa ri nh vt me md dc va de usa us united states state new york jersey city borough county township twp town village brooklyn queens bronx manhattan staten island long nyc bk philadelphia philly boston north south east west upper lower downtown uptown midtown'.split())
PLACETYPE = set('park plaza playground station school elementary middle high hs ms ps jhs ihs college university campus center hall library church temple synagogue mosque cathedral chapel court courthouse field beach pier bridge mall market building office hospital museum academy institute stadium arena garage lot parking store shop deli bodega house projects apartment tower square street st avenue ave road rd boulevard blvd drive dr lane ln way place pl parkway pkwy highway hwy expressway expy turnpike tpke route rte train subway lirr path terminal depot yard memorial monument cemetery garden post hotel motel restaurant gym theater theatre'.split())
ATTRW = set('red blue black white yellow green orange purple pink gray grey brown silver gold tan brick granite marble metal steel iron wood wooden concrete cement cemented formed stone rock slate tile long short tall low high mini small big huge tiny wide narrow skinny double triple single quad round curved kinked kink inclined incline slanted angled mellow steep perfect smooth rough crusty crust sketchy new old abandoned gone tight covered flat slick waxed wax hidden secret'.split())
FEATT = set('ledge hubba manny pad curb bank rail flatbar bar gap stair block bench wall wallride bump hip wedge pyramid ditch pool bowl pipe quarter tranny transition ramp kicker cellar door barrier hill drop pole jam hydrant planter fountain seat table wave hump rollin bollard sign dumpster spine rainbow box euro slappy downhill diy guardrail fence'.split())
NUMW = dict(one='1', two='2', three='3', four='4', five='5', six='6', seven='7', eight='8', nine='9', ten='10', eleven='11', twelve='12', thirteen='13', fourteen='14', fifteen='15', sixteen='16', seventeen='17', eighteen='18', twenty='20')
SYN = {'set': 'stair', 'step': 'stair', 'stairset': 'stair', 'staircase': 'stair', 'manual': 'manny', 'qp': 'quarter', 'quarterpipe': 'quarter', 'celly': 'cellar',
       'handrail': 'rail', 'downrail': 'rail', 'outrail': 'rail', 'bleacher': 'seat', 'centre': 'center', 'univ': 'university', 'flat bar': 'flatbar', 'wall ride': 'wallride'}
_KEEP_S = set('bus gas plus campus us its this was has is as yes lens atlas chaos canvas status texas paris jones'.split())
FAM = {'Ledge': 'L', 'Manny pad': 'L', 'Curb': 'L', 'Bank': 'B', 'Cellar door': 'B', 'Transition': 'B', 'Rail': 'R', 'Gap/Stairs': 'G', 'Hill': 'H'}
CITERX = {k: re.compile(rx, re.I) for k, rx in dict(j=r"\bjoe'?s\b|joesskatespots|joe ?s ?skate", g=r'nj ?grind', k=r'sk8 ?spots?', l=r'\bloke\b', s=r'skate ?seeker',
          x=r'spot ?sesh', f=r'find ?skate ?spots', w=r'four ?wheels ?rolling|fourwheelsrolling', q=r'quarter ?snacks', r=r'shred ?spots').items()}
CITE_R = {'g': 0.4, 'k': 0.15, 'j': 0.3}

def _norm(w):
    w = NUMW.get(w, w)
    if len(w) > 3 and w.endswith('s') and not w.endswith('ss') and w not in _KEEP_S and not w.isdigit(): w = w[:-1]
    return SYN.get(w, w)
_STATUS = re.compile(r'\((?:possibly |now |maybe |probably |partly |partially )?(?:gone|rip|r\.i\.p\.?|demolished|destroyed|closed|skate ?stopped|knobbed|capped|removed|busted?|kicked out|fenced|\d{4}|[^)]*location)\)', re.I)
def clean_name(n):
    n = re.split(r'\s+·\s+', n or '')[0]          # "Name · Town, ST" disambiguators on your pins
    n = _STATUS.sub(' ', n)
    n = re.sub(r'\[[^\]]*\]', ' ', n)               # FWR "[Town]"
    n = n.replace('(', ' ').replace(')', ' ')
    n = re.sub(r'#\s*\d+\b', ' ', n)
    n = re.sub(r'(\d)\.(?=[a-z])', r'\1 ', n, flags=re.I)
    n = re.sub(r'\b(flat|wall|hand|down|out) (bar|ride|rail)\b', r'\1\2', n, flags=re.I)
    n = re.sub(r"[&+/,:;|_\-–—!?\"*]", ' ', n)
    return re.sub(r'\s+', ' ', n).strip()
def _toks(s):
    s = (s or '').lower().replace("'", '').replace('’', '').replace('.', ' ')
    s = re.sub(r'\b\d+x\b|\bx\d+\b', ' ', s)                       # "2x", "x3" multiplicity
    s = re.sub(r'(\d)(?!(?:st|nd|rd|th)\b)([a-z])', r'\1 \2', s)      # "4block" -> "4 block" (keep 47th)
    s = re.sub(r'([a-z])(\d)', r'\1 \2', s)                          # "ps199" -> "ps 199"
    return [t for t in re.findall(r'[a-z0-9]+', s) if len(t) >= 2 or t.isdigit()]
def _town_words(*strs):
    out = set()
    for s in strs:
        for part in (s or '').split(','):
            if street(part): continue
            for w in _toks(part):
                if not w.isdigit(): out.add(_norm(w))
    return out
def _lev1(a, b):
    if a == b: return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1: return False
    if la == lb: return sum(x != y for x, y in zip(a, b)) == 1
    if la > lb: a, b, la, lb = b, a, lb, la
    i = 0
    while i < la and a[i] == b[i]: i += 1
    return a[i:] == b[i + 1:]
def _has(x, S):
    if x in S: return True
    return len(x) >= 5 and not x.isdigit() and any(len(y) >= 5 and not y.isdigit() and _lev1(x, y) for y in S)
def _shared(a, b): return {x for x in a if _has(x, b)}
def _contained(a, b, need=2):
    if not a or not b: return False
    s, l = (a, b) if len(a) <= len(b) else (b, a)
    return len(s) >= need and all(_has(x, l) for x in s)

def prep1(I):
    cn = clean_name(I['n']); tw = set(I.get('tw') or ())
    raw = [w for w in (_norm(x) for x in _toks(cn)) if w and w not in STOPW]
    I['ft'] = set(w for w in raw if w not in GEOW)
    I['ct'] = I['ft'] - tw
    I['cnt'] = {w for w in I['ct'] if w.isdigit() and len(w) <= 2}
    rest = ' '.join(w for w in re.findall(r"[a-z0-9']+", cn.lower()) if _norm(w.replace("'", '')) not in tw)
    vx = I.get('vx') or ''
    vt = set(tags_of(rest + ' ' + vx)) - {'Other', 'Skatepark', 'DIY'}
    vf = {FAM[t] for t in vt if t in FAM}
    if re.search(r'\bhills?\s*$', rest) or re.search(r'down ?hill|hill ?bomb|bomb ?hill', vx, re.I): vf.add('H')
    I['vf'] = vf
def prep2(I):
    I['dt'] = {w for w in I['ct'] if (w.isdigit() and len(w) >= 3) or (not w.isdigit() and len(w) >= 3 and w not in PLACETYPE
               and w not in ATTRW and w not in FEATT and w not in COMMONW)}
    I['rf'] = I['ct'] & RAREF

def veto(A, B):
    if A['vf'] and B['vf'] and not (A['vf'] & B['vf']): return 'veto:features'
    if A['cnt'] and B['cnt'] and not (A['cnt'] & B['cnt']): return 'veto:count'
    if addr_conflict(A.get('a', ''), B.get('a', '')): return 'veto:address'
    return None
def photo_match(A, B):
    ha, hb = A.get('h') or (), B.get('h') or ()
    return any((x ^ y).bit_count() <= 10 for x in ha for y in hb)
def _mult(A, B): return max(SRC_MULT.get(A['k'], 1.0), SRC_MULT.get(B['k'], 1.0))
def mscore(A, B):
    """-> (score, reason, distance_km). score 0 = not the same spot."""
    d = km(A['la'], A['lo'], B['la'], B['lo'])
    if is_split(A['n'], B['n']): return 0, 'split', d
    mult = _mult(A, B)
    pin, it = (A, B) if A['k'] == 'm' else (B, A) if B['k'] == 'm' else (None, None)
    cite = bool(pin is not None and it['k'] in pin.get('cite', ()))
    cr = CITE_R.get(it['k'], 0.2) if cite else 0
    if d >= max(0.25 * mult, cr): return 0, 'far', d
    v = veto(A, B)
    if v: return 0, v, d
    if d < 0.15 * mult and photo_match(A, B): return 100, 'same photo', d
    sd = _shared(A['dt'], B['dt'])
    if sd and d < 0.12 * mult: return 85, 'name: ' + ' '.join(sorted(sd)), d
    if d < 0.06 * mult and (_contained(A['ct'], B['ct']) or (_contained(A['ft'], B['ft']) and (A['ft'] & B['ft']) - PLACETYPE - GEOW)):
        return 72, 'name contained', d
    if cite and d < cr: return 66, 'your note cites it', d
    rare = A['rf'] & B['rf']
    if rare and d < (0.12 * mult if mult > 1 else 0.06): return 62, 'uncommon feature: ' + ' '.join(sorted(rare)), d
    sh = _shared(A['ct'], B['ct'])
    if len(sh) >= 2 and sh & FEATT and len(sh) >= 0.5 * min(len(A['ct']), len(B['ct'])) and d < 0.035 * mult: return 55, 'shared features: ' + ' '.join(sorted(sh)), d
    if d < 0.022 * mult: return 38, 'same point', d
    return 0, 'none', d

# ---- the pool ----------------------------------------------------------------------------
POOL = []
def pool_add(I, fj, att, oth):
    POOL.append(dict(I=I, fj=fj, att=att, oth=oth, fol=None)); return len(POOL) - 1
PARK_REVIEW_EXT = []
def ext_nonspot(k, name, *more):
    if is_nonspot(name, *more):
        NDROP[k] += 1; return True
    return False

# ---- CQ carousel slides staged from your IG export -> the matching pins (before matching, so
# your own photos can also prove a same-spot match)
CQA = json.load(open(B + 'bigmap/cq_attach.json')) if os.path.exists(B + 'bigmap/cq_attach.json') else []
if isinstance(CQA, dict): CQA = list(CQA.values())
_pins_by_n = collections.defaultdict(list)
for j, m in enumerate(mine): _pins_by_n[m['n']].append(j)
ncqa = [0, 0, 0]
for e in CQA:
    js = _pins_by_n.get(e.get('pin_n'), [])
    if not js: continue
    j = min(js, key=lambda jj: km(mine[jj]['la'], mine[jj]['lo'], e.get('pin_la', mine[jj]['la']), e.get('pin_lo', mine[jj]['lo'])))
    m = mine[j]; front = []; have_cl = {os.path.basename(c['s']) for c in m['cl']}
    for s in e.get('slides', []):
        src = s['src'] if isinstance(s, dict) else s
        kind = (s.get('kind') if isinstance(s, dict) else None) or ('video' if src.lower().endswith('.mp4') else 'image')
        f = src if src.startswith('/') else B + src
        if not os.path.exists(f): continue
        if kind == 'video':
            if os.path.basename(f) not in have_cl:
                m['cl'].append(dict(s=clip_file(f), c='Crust Quest post' + (' · ' + e['date'] if e.get('date') else ''))); have_cl.add(os.path.basename(f)); ncqa[2] += 1
        else:
            t = add_thumb(f)
            if t is not None: front.append(dict(t=t, s='Crust Quest post', u=e.get('url', ''), sc=0))
    if front:
        m['ph'][0:0] = front; ncqa[0] += 1; ncqa[1] += len(front)
print('CQ carousel slides attached: pins', ncqa[0], 'photos', ncqa[1], 'clips', ncqa[2])

# ---- Joe
others = []
def add_joe(k, o):
    nm, addr = (o['name'].split('*', 1) + [''])[:2]
    if ext_nonspot('j', nm): return
    ig = re.search(r'https://www\.instagram\.com/[^\s<"]+', o['desc']); bust = re.search(r'BUST:\s*\n?\s*([\d.]+/10)', o['desc'])
    pic = B + f'mega/th/j{k}.jpg'
    def rec():
        r = dict(k='j', n=nm.strip().title(), a=addr.strip(), la=round(o['lat'], 6), lo=round(o['lon'], 6), tg=tags_of(nm), np=nopop(nm), tm=timing(o['desc']),
                 b=bust.group(1) if bust else '', ig=ig.group(0).split('?')[0] if ig else '', t=add_thumb(pic), d=re.sub(r'\s+', ' ', o['desc'])[:300] if o.get('desc') else '')
        if nm.strip().upper() in CQF: r['cqf'] = 1
        return r
    def att(j): mine[j]['also'].append(rec())
    pool_add(dict(k='j', n=nm, a=addr.strip(), la=o['lat'], lo=o['lon'], vx='', pics=[pic]), forced('j', nm), att, rec)
for k, o in enumerate(joe):
    if o['lat'] is not None: add_joe(k, o)

# ---- Loke
def add_loke(o):
    p = P.get(str(o['id']), {})
    typ = (re.search(r' - (.+?) in ', p.get('title', '')) or [None, ''])[1]
    if (re.search(r'\bPark\b|\bShop\b', typ) and not EXT_KEEP.search(o['name'] + ' ' + typ)) or ext_nonspot('l', o['name']):
        NDROP['l-park'] += 1; return
    desc = re.sub(r'\s*- Explore photos.*$', '', p.get('desc', ''))
    pic = B + f'mega/th/l{o["id"]}.jpg'; u = LONG.get(str(o['id']), o['url'])
    a = ', '.join(x for x in [o['city'], o['region']] if x)
    def rec():
        return dict(k='l', n=o['name'], a=a, la=round(o['lat'], 6), lo=round(o['lon'], 6), tg=tags_of(o['name'] + ' ' + desc + ' ' + typ),
                    np=nopop(o['name'] + ' ' + desc + ' ' + typ), tm=timing(desc), ty=typ, d=desc[:300], u=u, t=add_thumb(pic))
    def att(j):
        push_photo(mine[j], add_thumb(pic), 'Loke', u, pscore(o['name'], mine[j]))
        mine[j]['also'].append(dict(k='l', n=o['name'], a=a, la=round(o['lat'], 6), lo=round(o['lon'], 6), tg=[], u=u, t=None, d=desc[:300]))
    pool_add(dict(k='l', n=o['name'], a=a, la=o['lat'], lo=o['lon'], vx=typ, pics=[pic], tw0=[o.get('city') or '']), forced('l', o['name']), att, rec)
for o in ne: add_loke(o)

# ---- Skate Seeker
SSCAT = {1:'Skatepark',2:'Ledge',3:'Stairs',4:'Manual pad',5:'Rail',6:'Handrail',7:'Hubba',8:'Gap',9:'Bank',10:'Pole jam',11:'DIY',12:'Wallride',13:'Plaza',14:'Shop',15:'Curb',16:'Bump'}
SS = json.load(open(B + 'ss/ss_all.json'))
SSV = json.load(open(B + 'ss/pages.json')) if os.path.exists(B + 'ss/pages.json') else {}
SSVIDS = json.load(open(B + 'ss/ss_videos.json')) if os.path.exists(B + 'ss/ss_videos.json') else {}
def add_ss(o):
    cat = SSCAT.get(o['cat'], '')
    if o['cat'] == 14 or (o['cat'] == 1 and not EXT_KEEP.search(o['t'] + ' ' + (o.get('d') or ''))) or ext_nonspot('s', o['t']):
        NDROP['s-park'] += 1; return
    u = 'https://skateseeker.com/spots/' + o['sl']
    pics = [B + f"mega/ss/{o['id']}_{k}.jpg" for k in range(4) if os.path.exists(B + f"mega/ss/{o['id']}_{k}.jpg")]
    yv = SSV.get(o['sl'], [])
    def att(j):
        m = mine[j]; sc = pscore(o['t'], m)
        for p in pics: push_photo(m, add_thumb(p), 'Skate Seeker', u, sc)
        ssv = ss_pt(SSVIDS.get(str(o['id']), []), True)
        if not ssv and yv:
            ssv = [dict(id=yid, t=0, ti='"Skate Seeker clip" · ' + o['t'], th=yt_thumb(yid)) for yid in yv]
            for y in yv: YTIDS.add(y)
        merge_pt(m['pt'], ssv)
        m['also'].append(dict(k='s', n=o['t'], a=o['c'] or '', la=o['y'], lo=o['x'], tg=[], u=u, t=None, d=(o.get('d') or '')[:300]))
    def rec():
        ssv2 = ss_pt(SSVIDS.get(str(o['id']), []), False)
        if not ssv2 and yv:
            ssv2 = [dict(id=y, t=0, ti='"Skate Seeker clip" · ' + o['t'], th=None) for y in yv]
            for y in yv: YTIDS.add(y)
        return dict(k='s', n=o['t'], a=o['c'] or '', la=round(o['y'], 6), lo=round(o['x'], 6), tg=tags_of(o['t'] + ' ' + o['d'] + ' ' + cat) or ([cat] if cat else []),
                    np=nopop(o['t'] + ' ' + o['d']), tm=timing(o['d']), ty=cat, d=o['d'][:300], u=u, t=add_thumb(pics[0]) if pics else None,
                    ex=[x for x in (add_thumb(p) for p in pics[1:]) if x is not None], pt=ssv2)
    pool_add(dict(k='s', n=o['t'], a=o.get('c') or '', la=o['y'], lo=o['x'], vx=cat, pics=pics), forced('s', o['t']), att, rec)
for o in SS:
    if o['y'] is not None: add_ss(o)

# ---- Spotsesh (exact public pins; hidden spots are dropped: their published locations are all wrong,
# unless one of your notes links that exact spot, in which case it is your pin's location anyway)
SEG = json.load(open(B + 'sesh/global.json')) if os.path.exists(B + 'sesh/global.json') else []
NEBB = (36.3, 48.6, -81.0, -59.0)  # Virginia Beach up through Maine and the Canadian Maritimes
SESHD = '/mnt/user-data/uploads/global/photos/'
SESH_CITE = {}
for _i, _m in enumerate(mine):
    _nt = str(_m.get('no') or '') + ' ' + ' '.join(map(str, _m.get('nt') or [])) + ' ' + ' '.join(_m.get('ln') or [])
    for _sid in re.findall(r'spotsesh\.com/s/(\d+)', _nt): SESH_CITE[_sid] = _i
def add_sesh(o):
    cited = SESH_CITE.get(o['id'])
    if cited is None:
        if not (NEBB[0] < o['la'] < NEBB[1] and NEBB[2] < o['lo'] < NEBB[3]): return
        if o['hid']: NDROP['x-hidden'] += 1; return
        if ext_nonspot('x', o['n']): return
    u = f"https://spotsesh.com/s/{o['id']}"
    pics = [SESHD + f for f in o.get('pf', []) if os.path.exists(SESHD + f)]
    def att(j):
        m = mine[j]; sc = pscore(o['n'] + ' ' + o.get('d', ''), m)
        for p in pics: push_photo(m, add_thumb(p), 'Spotsesh', u, sc)
        m['also'].append(dict(k='x', n=o['n'].strip(), a=o.get('loc', ''), la=o['la'], lo=o['lo'], tg=[], u=u, t=None, hid=o['hid'], d=o.get('d', '')[:300]))
    def rec():
        txt = o['n'] + ' ' + o.get('d', '')
        return dict(k='x', n=o['n'].strip(), a=o.get('loc', ''), la=o['la'], lo=o['lo'], tg=tags_of(txt), np=nopop(o['n']), tm=[], ty='', d=o.get('d', '')[:300], u=u,
                    t=add_thumb(pics[0]) if pics else None, ex=[x for x in (add_thumb(p) for p in pics[1:]) if x is not None])
    pool_add(dict(k='x', n=o['n'], a=o.get('loc', ''), la=o['la'], lo=o['lo'], vx='', pics=pics), cited if cited is not None else forced('x', o['n']), att, rec)
for o in SEG: add_sesh(o)

# ---- NJ Grind
NJ = json.load(open(B + 'njg/njg_spots.json')) if os.path.exists(B + 'njg/njg_spots.json') else []
def add_njg(o):
    town, _, nm = o['name'].partition(' - ')
    if not nm: town, nm = '', o['name']
    nm = nm.strip()
    if ext_nonspot('g', nm, o.get('cat', '')): return
    pics = [B + 'mega/njg/' + f for f in o['files']]
    u = o['url'] or 'https://www.njgrind.com/'
    lab = 'NJ Grind' + (' (onlyhomies)' if o['secret'] else '')
    def att(j):
        m = mine[j]; sc = pscore(o['name'], m)
        for p in pics: push_photo(m, add_thumb(p), lab, u, sc)
        m['also'].append(dict(k='g', n=o['name'], a=o['addr'], la=o['lat'], lo=o['lon'], tg=[], u=u, t=None))
    def rec():
        return dict(k='g', n=nm, a=o['addr'], la=round(o['lat'], 6), lo=round(o['lon'], 6), tg=tags_of(nm + ' ' + o.get('cat', '')), np=nopop(nm), tm=[],
                    ty=('DIY' if o.get('cat') == 'DIY' else '') + (' · secret spot (onlyhomies)' if o['secret'] else ''), d='', u=u,
                    t=add_thumb(pics[0]) if pics else None, ex=[x for x in (add_thumb(p) for p in pics[1:]) if x is not None])
    pool_add(dict(k='g', n=nm, a=o['addr'], la=o['lat'], lo=o['lon'], vx=o.get('cat', ''), pics=pics, tw0=[town]), forced('g', nm), att, rec)
for o in NJ: add_njg(o)

# ---- findskatespots
FSS = json.load(open(B + 'fss/spots.json')) if os.path.exists(B + 'fss/spots.json') else {}
def fss_pt(vids, thumbs_on, cap=20):
    out = []
    for v in sorted(vids, key=lambda v: (0 if v['times'] else 1))[:cap]:
        ts = v.get('times') or ([v['t']] if v['t'] else [])
        when = ', '.join(mmss(x) for x in ts[:4] if x)
        ti = '“' + (v['title'] or 'YouTube video') + '”' + (f' ({when})' if when else '') + (f" · {v['chan']}" if v.get('chan') else '') + ' · findskatespots'
        out.append(dict(id=v['id'], t=ts[0] if ts else 0, ti=ti, th=yt_thumb(v['id']) if thumbs_on else None))
        YTIDS.add(v['id'])
    return out
def add_fss(u, o):
    if ext_nonspot('f', o['name']): return
    pics = [B + f'mega/fss/{k}.jpg' for (k, g) in o['imgs'] if os.path.exists(B + f'mega/fss/{k}.jpg')]
    def att(j):
        m = mine[j]; sc = pscore(o['name'], m)
        for p in pics: push_photo(m, add_thumb(p), 'findskatespots', u, sc)
        have = {x['id'] for x in m['pt']}
        for pt in fss_pt(o['vids'], True):
            if pt['id'] not in have: m['pt'].append(pt); have.add(pt['id'])
        m['also'].append(dict(k='f', n=o['name'], a='', la=o['lat'], lo=o['lon'], tg=[], u=u, t=None))
    def rec():
        return dict(k='f', n=o['name'], a='', la=round(o['lat'], 6), lo=round(o['lon'], 6), tg=tags_of(o['name']), np=nopop(o['name']), tm=[], ty='', d='', u=u,
                    t=add_thumb(pics[0]) if pics else None, ex=[x for x in (add_thumb(p) for p in pics[1:]) if x is not None], pt=fss_pt(o['vids'], False))
    pool_add(dict(k='f', n=o['name'], a='', la=o['lat'], lo=o['lon'], vx='', pics=pics), forced('f', o['name']), att, rec)
for u, o in FSS.items():
    if o.get('lat') is not None: add_fss(u, o)

# ---- Sk8spots
SK8 = json.load(open(B + 'sk8/spots.json')) if os.path.exists(B + 'sk8/spots.json') else {}
def add_sk8(o):
    if ext_nonspot('k', o['name'], o.get('type', '')): return
    pics = [p for p in o['imgs'] if os.path.exists(p)]
    def att(j):
        m = mine[j]; sc = pscore(o['name'] + ' ' + o.get('type', ''), m)
        for p in pics: push_photo(m, add_thumb(p), 'Sk8spots', o['url'], sc)
        m['also'].append(dict(k='k', n=o['name'].strip(), a=o.get('loc', ''), la=o['lat'], lo=o['lon'], tg=[], u=o['url'], t=None, d=(o.get('desc') or '')[:300]))
    def rec():
        return dict(k='k', n=o['name'].strip(), a=o.get('loc', ''), la=round(o['lat'], 6), lo=round(o['lon'], 6), tg=tags_of(o['name'] + ' ' + o.get('type', '')), np=nopop(o['name']),
                    tm=[], ty=o.get('type', ''), d=o.get('desc', ''), u=o['url'], t=add_thumb(pics[0]) if pics else None, ex=[x for x in (add_thumb(p) for p in pics[1:]) if x is not None])
    pool_add(dict(k='k', n=o['name'], a=o.get('loc', ''), la=o['lat'], lo=o['lon'], vx=o.get('type', ''), pics=pics), forced('k', o['name']), att, rec)
for key, o in SK8.items(): add_sk8(o)

# ---- Four Wheels Rolling (every entry in the scrape has lat/lon swapped -> fixed here)
FWR = json.load(open(B + 'fwr/spots.json')) if os.path.exists(B + 'fwr/spots.json') else []
def add_fwr(o):
    la, lo = o['lat'], o['lon']
    if la < 0 < lo: la, lo = lo, la; NDROP['w-swapped-fixed'] += 1
    m_ = re.search(r'/spots/([^/]+)/([^/]+)/?$', o.get('url', ''))
    town = (re.search(r'\[([^\]]+)\]', o['title']) or [None, None])[1] or (m_.group(1).replace('-', ' ').title() if m_ else '')
    nm = o['title'].strip() or ((m_.group(2).replace('-', ' ').title() + f' [{town}]') if m_ else '')
    if not nm or ext_nonspot('w', nm): return
    pics = [B + p for p in o['imgs'] if os.path.exists(B + p)]
    def wv(th): return [dict(id=v, t=0, ti='Clip · Four Wheels Rolling', th=yt_thumb(v) if th else None) for v in o.get('vids', [])]
    for v in o.get('vids', []): YTIDS.add(v)
    def att(j):
        m = mine[j]; sc = pscore(nm, m)
        for p in pics: push_photo(m, add_thumb(p), 'Four Wheels Rolling', o['url'], sc)
        have = {x['id'] for x in m['pt']}
        for pt in wv(True):
            if pt['id'] not in have: m['pt'].append(pt); have.add(pt['id'])
        m['also'].append(dict(k='w', n=nm, a='', la=la, lo=lo, tg=[], u=o['url'], t=None, d=o.get('desc', '')[:300]))
    def rec():
        return dict(k='w', n=nm, a='', la=round(la, 6), lo=round(lo, 6), tg=tags_of(nm + ' ' + o.get('desc', '')), np=nopop(nm), tm=[], ty='', d=o.get('desc', ''), u=o['url'],
                    t=add_thumb(pics[0]) if pics else None, ex=[x for x in (add_thumb(p) for p in pics[1:]) if x is not None], pt=wv(False))
    pool_add(dict(k='w', n=nm, a='', la=la, lo=lo, vx='', pics=pics, tw0=[town]), forced('w', nm), att, rec)
for o in FWR:
    if o.get('lat') is not None: add_fwr(o)

# ---- Quartersnacks (entries without a spot page are the shop / skatepark directory -> dropped)
QS = json.load(open(B + 'qs/qs_spots.json')) if os.path.exists(B + 'qs/qs_spots.json') else []
def add_qs(o):
    nm = o['n']
    if not o.get('u') or not nm.strip(): NDROP['q-directory'] += 1; return
    if ext_nonspot('q', nm): return
    pics = [B + p for p in o.get('imgs', []) if os.path.exists(B + p)]
    def qv(th): return [dict(id=v, t=0, ti='Clip · Quartersnacks', th=yt_thumb(v) if th else None) for v in o.get('vids', [])]
    for v in o.get('vids', []): YTIDS.add(v)
    def att(j):
        m = mine[j]; sc = pscore(nm, m)
        for p in pics: push_photo(m, add_thumb(p), 'Quartersnacks', o.get('u', ''), sc)
        have = {x['id'] for x in m['pt']}
        for pt in qv(True):
            if pt['id'] not in have: m['pt'].append(pt); have.add(pt['id'])
        m['also'].append(dict(k='q', n=nm, a='', la=o['la'], lo=o['lo'], tg=[], u=o.get('u', ''), t=None, d=o.get('d', '')[:300]))
    def rec():
        return dict(k='q', n=nm, a='', la=round(o['la'], 6), lo=round(o['lo'], 6), tg=tags_of(nm + ' ' + o.get('d', '')), np=nopop(nm), tm=[], ty='', d=o.get('d', ''), u=o.get('u', ''),
                    t=add_thumb(pics[0]) if pics else None, ex=[x for x in (add_thumb(p) for p in pics[1:]) if x is not None], pt=qv(False))
    pool_add(dict(k='q', n=nm, a='', la=o['la'], lo=o['lo'], vx='', pics=pics), forced('q', nm), att, rec)
for o in QS: add_qs(o)

# ---- ShredSpots (database export expected at shred/spots.json; flexible field names)
SHRED = json.load(open(B + 'shred/spots.json')) if os.path.exists(B + 'shred/spots.json') else []
if isinstance(SHRED, dict): SHRED = list(SHRED.values())
def _g(o, *ks):
    for k in ks:
        if o.get(k) not in (None, ''): return o[k]
    return None
def add_shred(o):
    nm = (_g(o, 'name', 'n', 'title') or '').strip()
    la, lo = _g(o, 'lat', 'la', 'latitude'), _g(o, 'lon', 'lo', 'lng', 'longitude')
    if not nm or la is None or lo is None: return
    la, lo = float(la), float(lo)
    typ = _g(o, 'type', 'category', 'cat') or ''
    typ = ', '.join(typ) if isinstance(typ, list) else str(typ)
    if ext_nonspot('r', nm, typ): return
    pics = [p if p.startswith('/') else B + p for p in (_g(o, 'imgs', 'photos', 'files') or []) if isinstance(p, str)]
    pics = [p for p in pics if os.path.exists(p)]
    u = _g(o, 'url', 'u', 'link') or ''; desc = str(_g(o, 'desc', 'd', 'description') or '')
    def att(j):
        m = mine[j]; sc = pscore(nm, m)
        for p in pics: push_photo(m, add_thumb(p), 'ShredSpots', u, sc)
        m['also'].append(dict(k='r', n=nm, a=_g(o, 'addr', 'address') or '', la=la, lo=lo, tg=[], u=u, t=None, d=desc[:300]))
    def rec():
        return dict(k='r', n=nm, a=_g(o, 'addr', 'address') or '', la=round(la, 6), lo=round(lo, 6), tg=tags_of(nm + ' ' + typ + ' ' + desc), np=nopop(nm), tm=timing(desc),
                    ty=typ, d=desc[:300], u=u, t=add_thumb(pics[0]) if pics else None, ex=[x for x in (add_thumb(p) for p in pics[1:]) if x is not None])
    pool_add(dict(k='r', n=nm, a=_g(o, 'addr', 'address') or '', la=la, lo=lo, vx=typ, pics=pics), forced('r', nm), att, rec)
for o in SHRED: add_shred(o)
print('pool', len(POOL), '| dropped:', dict(NDROP))

# ---- prepare match info -------------------------------------------------------------------
def _hints(paths):
    return [int(h, 16) for h in phash_list(paths)]
P_INFO = []
for j, m in enumerate(mine):
    nt = ' '.join([str(m.get('no') or '')] + [str(x) for x in (m.get('nt') or [])] + list(m.get('ln') or []))
    I = dict(k='m', n=m['n'], a=m.get('a') or '', la=m['la'], lo=m['lo'], vx='', h=[int(h, 16) for h in pin_hashes(m)],
             cite={k for k, rx in CITERX.items() if rx.search(nt)},
             tw=_town_words(m.get('tw'), m['n'].split(' · ', 1)[1] if ' · ' in m['n'] else '', m.get('li')))
    P_INFO.append(I)
def _nearest_pin(la, lo, r=3.5):
    best = None
    for dl in range(-3, 4):
        for dn in range(-3, 4):
            for j in grid.get((round(la + dl * 0.01, 2), round(lo + dn * 0.01, 2)), []):
                d = km(la, lo, mine[j]['la'], mine[j]['lo'])
                if d < r and (best is None or d < best[0]): best = (d, j)
    return best[1] if best else None
for p in POOL:
    I = p['I']
    I['h'] = _hints(I.get('pics'))
    npj = _nearest_pin(I['la'], I['lo'])
    I['tw'] = _town_words(I.get('a'), *(I.get('tw0') or [])) | (P_INFO[npj]['tw'] if npj is not None else set())
# generic photos (the same image on records far apart: logos, placeholders) never prove a match
_hb = {}
for I in P_INFO + [p['I'] for p in POOL]:
    for h in set(I['h']):
        b = _hb.get(h)
        _hb[h] = [I['la'], I['la'], I['lo'], I['lo']] if b is None else [min(b[0], I['la']), max(b[1], I['la']), min(b[2], I['lo']), max(b[3], I['lo'])]
GENH = {h for h, b in _hb.items() if km(b[0], b[2], b[1], b[3]) > 1.0}
for I in P_INFO + [p['I'] for p in POOL]:
    if GENH: I['h'] = [h for h in I['h'] if h not in GENH]
    prep1(I)
DF = collections.Counter()
for I in P_INFO + [p['I'] for p in POOL]:
    for w in I['ct']: DF[w] += 1
NNAMES = len(P_INFO) + len(POOL)
COMMONW = {w for w, c in DF.items() if c > max(150, 0.006 * NNAMES) and not w.isdigit()}
RAREF = {w for w in FEATT if DF[w] < 0.012 * NNAMES}
for I in P_INFO + [p['I'] for p in POOL]: prep2(I)
print('names', NNAMES, '| generic photo hashes', len(GENH), '| common words', len(COMMONW), '| uncommon features:', ' '.join(sorted(RAREF)))

# ---- true duplicates inside one source ride along with their twin
_fg = collections.defaultdict(list)
for i, p in enumerate(POOL): _fg[(p['I']['k'], math.floor(p['I']['la'] * 1000), math.floor(p['I']['lo'] * 1000))].append(i)
ndupe = collections.Counter()
for i, p in enumerate(POOL):
    I = p['I']
    if p['fj'] is not None: continue
    gk = (I['k'], math.floor(I['la'] * 1000), math.floor(I['lo'] * 1000))
    for dl in (-1, 0, 1):
        for dn in (-1, 0, 1):
            for i2 in _fg.get((gk[0], gk[1] + dl, gk[2] + dn), []):
                if i2 >= i or p['fol'] is not None: continue
                J = POOL[i2]['I']
                if km(I['la'], I['lo'], J['la'], J['lo']) >= 0.03 or veto(I, J) or is_split(I['n'], J['n']): continue
                if (I['ct'] and I['ct'] == J['ct']) or (I['ft'] and I['ft'] == J['ft']) or photo_match(I, J):
                    p['fol'] = POOL[i2]['fol'] if POOL[i2]['fol'] is not None else i2; ndupe[I['k']] += 1
print('same-source duplicates folded:', dict(ndupe))

# ---- fill your pins, best evidence first, across all sources
ASSIGN = {}; members = collections.defaultdict(list); plat = collections.defaultdict(set)
for i, p in enumerate(POOL):
    if p['fj'] is not None and p['fol'] is None:
        j = p['fj']; ASSIGN[i] = j; members[j].append(i); plat[j].add(p['I']['k'])
        MERGE_REASONS.append((999, 'you linked/confirmed it', round(km(p['I']['la'], p['I']['lo'], mine[j]['la'], mine[j]['lo']) * 1000), p['I']['k'], p['I']['n'], 'pin', mine[j]['n']))
cands = []
for i, p in enumerate(POOL):
    if i in ASSIGN or p['fol'] is not None: continue
    I = p['I']; cs = []
    for dl in (-0.01, 0, 0.01):
        for dn in (-0.01, 0, 0.01):
            for j in grid.get((round(I['la'] + dl, 2), round(I['lo'] + dn, 2)), []):
                s, why, d = mscore(I, P_INFO[j])
                if s > 0: cs.append((s, d, j, why))
    if cs:
        top = max(c[0] for c in cs)
        cands += [(-s, d, i, j, why) for s, d, j, why in cs if s >= top - 15]
cands.sort(key=lambda c: (c[0], c[1], c[2], c[3]))
def _fits(I, M):
    """may I join a spot that already holds M? (no conflict; and close, or positively the same)"""
    s, why, d = mscore(I, M)
    if s > 0: return True
    if why.startswith('veto') or why in ('split', 'far'): return False
    return d < 0.06 * _mult(I, M)
for ns, d, i, j, why in cands:
    if i in ASSIGN: continue
    I = POOL[i]['I']
    if I['k'] in plat[j]: continue
    if not all(_fits(I, POOL[x]['I']) for x in members[j]): continue
    ASSIGN[i] = j; members[j].append(i); plat[j].add(I['k'])
    MERGE_REASONS.append((-ns, why, round(d * 1000), I['k'], I['n'], 'pin', mine[j]['n']))
for i, p in enumerate(POOL):
    j = ASSIGN.get(i)
    if j is None and p['fol'] is not None: j = ASSIGN.get(p['fol'])
    if j is not None: p['att'](j)
print('attached to your pins:', len(ASSIGN), '| by source', dict(collections.Counter(POOL[i]['I']['k'] for i in ASSIGN)))

# ---- everything else becomes an off-map entry ...
_oidx = {}
for i, p in enumerate(POOL):
    if i in ASSIGN or p['fol'] is not None: continue
    rec = p['oth']()
    if rec is None: continue
    rec['_mi'] = p['I']; _oidx[i] = len(others); others.append(rec)
for i, p in enumerate(POOL):
    if p['fol'] is None or p['fol'] in ASSIGN: continue
    ri = _oidx.get(p['fol'])
    if ri is None: continue
    r2 = p['oth']()
    if r2 is None: continue
    rep = others[ri]
    rep.setdefault('dups', []).append(dict(k=r2['k'], n=r2['n'], u=r2.get('u', ''), t=r2.get('t')))
    rep.setdefault('ex', []).extend(r2.get('ex', []))
    have = {x['id'] for x in rep.get('pt', [])}
    for x in r2.get('pt', []):
        if x['id'] not in have: rep.setdefault('pt', []).append(x); have.add(x['id'])

# ---- ... and the same spot logged on several platforms becomes ONE off-map pin
SRCLBL = {'j': "Joe's", 'l': 'Loke', 's': 'Skate Seeker', 'x': 'Spotsesh', 'g': 'NJ Grind', 'f': 'findskatespots', 'k': 'Sk8spots', 'w': 'Four Wheels Rolling', 'q': 'Quartersnacks', 'r': 'ShredSpots'}
PRIO = {'q': 0, 'f': 1, 's': 2, 'w': 3, 'r': 4, 'g': 5, 'l': 6, 'j': 7, 'x': 8, 'k': 9}  # whose name leads a merged pin
def photos_of(o):
    out = []
    if o.get('t') is not None: out.append((o['t'], SRCLBL.get(o['k'], ''), o.get('u', '')))
    for e in o.get('ex', []): out.append((e, SRCLBL.get(o['k'], ''), o.get('u', '')))
    for dp in o.get('dups', []):
        if dp.get('t') is not None: out.append((dp['t'], SRCLBL.get(dp.get('k') or o['k'], ''), dp.get('u', '')))
    return out
UFORCE = json.load(open(B + 'bigmap/manual_ounify.json')) if os.path.exists(B + 'bigmap/manual_ounify.json') else []
def uforced(na, nb):
    na, nb = na.lower(), nb.lower()
    for a, b in UFORCE:
        a, b = a.lower(), b.lower()
        if (a in na and b in nb) or (a in nb and b in na): return True
    return False
_og = collections.defaultdict(list)
for idx, o in enumerate(others): _og[(math.floor(o['la'] * 200), math.floor(o['lo'] * 200))].append(idx)
_ps = {}
def _pair(a, b):
    if a > b: a, b = b, a
    if (a, b) not in _ps:
        A, Bi = others[a]['_mi'], others[b]['_mi']
        d = km(A['la'], A['lo'], Bi['la'], Bi['lo'])
        if d < 0.2 and uforced(others[a]['n'], others[b]['n']): _ps[(a, b)] = (500, 'you confirmed', d)
        elif d >= 0.25 * _mult(A, Bi): _ps[(a, b)] = (0, 'far', d)
        else: _ps[(a, b)] = mscore(A, Bi)
    return _ps[(a, b)]
edges = []
for a, o in enumerate(others):
    ga = (math.floor(o['la'] * 200), math.floor(o['lo'] * 200))
    for dl in (-1, 0, 1):
        for dn in (-1, 0, 1):
            for b in _og.get((ga[0] + dl, ga[1] + dn), []):
                if b <= a or others[b]['k'] == o['k']: continue
                s, why, d = _pair(a, b)
                if s > 0: edges.append((-s, d, a, b, why))
edges.sort(key=lambda e: (e[0], e[1], e[2], e[3]))
parent = list(range(len(others))); memb = {i: [i] for i in range(len(others))}
def _find(a):
    while parent[a] != a: parent[a] = parent[parent[a]]; a = parent[a]
    return a
def _ofits(x, y):
    s, why, d = _pair(x, y)
    if s > 0: return True
    if why.startswith('veto') or why in ('split', 'far'): return False
    return d < 0.06 * _mult(others[x]['_mi'], others[y]['_mi'])
for ns, d, a, b, why in edges:
    ra, rb = _find(a), _find(b)
    if ra == rb: continue
    ga, gb = memb[ra], memb[rb]
    ks = [others[x]['k'] for x in ga + gb]
    if len(ks) != len(set(ks)): continue                            # one entry per platform
    if not all(_ofits(x, y) for x in ga for y in gb): continue       # nobody on the spot conflicts
    r, lo_ = (ra, rb) if ra < rb else (rb, ra)
    parent[lo_] = r; memb[r] = ga + gb; memb.pop(lo_, None)
    MERGE_REASONS.append((-ns, why, round(d * 1000), others[a]['k'], others[a]['n'], 'other', others[b]['n']))
comps = collections.defaultdict(list)
for i in range(len(others)): comps[_find(i)].append(i)
unified = []; nmerge = 0
for root in sorted(comps):
    grp = comps[root]
    if len(grp) == 1:
        unified.append(others[grp[0]]); continue
    nmerge += 1
    mem = sorted((others[g] for g in grp), key=lambda m: PRIO.get(m['k'], 9))
    exact = [m for m in mem if m['k'] != 'j'] or mem                 # Joe's pins are approximate
    rep = dict(mem[0])
    rep['la'] = round(sum(m['la'] for m in exact) / len(exact), 6); rep['lo'] = round(sum(m['lo'] for m in exact) / len(exact), 6)
    ph = [dict(t=t, s=lab, u=url) for m in mem for (t, lab, url) in photos_of(m)]
    seen = set(); rep['ph'] = [p for p in ph if not (p['t'] in seen or seen.add(p['t']))][:30]
    rep.pop('t', None); rep.pop('ex', None); rep.pop('dups', None)
    pt = []; pids = set()
    for m in mem:
        for p in m.get('pt', []):
            if p['id'] not in pids: pt.append(p); pids.add(p['id'])
    rep['pt'] = pt
    rep['tg'] = sorted({t for m in mem for t in m.get('tg', [])} - {'Other'}) or ['Other']
    rep['tm'] = sorted({t for m in mem for t in m.get('tm', [])})
    if not rep.get('d'): rep['d'] = next((m['d'] for m in mem if m.get('d')), '')
    rep['also'] = [dict(k=m['k'], n=m['n'], a=m.get('a', ''), la=m['la'], lo=m['lo'], tg=[], u=m.get('u', ''), ig=m.get('ig', ''), t=None, d=(m.get('d') or '')[:300]) for m in mem[1:]]
    for m in mem:
        for dp in m.get('dups', []): rep['also'].append(dict(k=dp.get('k') or m['k'], n=dp['n'], a='', la=m['la'], lo=m['lo'], tg=[], u=dp.get('u', ''), t=None))
    rep['xs'] = [SRCLBL[k] for k in sorted({m['k'] for m in mem}, key=lambda k: PRIO.get(k, 9))]
    unified.append(rep)
others = unified
for o in others:
    o.pop('_mi', None)
    o['li'] = li_town(o['la'], o['lo'])
    if not o.get('hid'): o.pop('hid', None)
print('unified multi-source off-map spots:', nmerge, '-> others now', len(others), '| with town key', sum(1 for o in others if o.get('li')))
json.dump(sorted(MERGE_REASONS, key=lambda r: (-r[0], r[2])), open(B + 'bigmap/merge_reasons.json', 'w'), ensure_ascii=False, indent=0)
print('merge evidence tiers:', dict(collections.Counter(r[1].split(':')[0] for r in MERGE_REASONS)))
