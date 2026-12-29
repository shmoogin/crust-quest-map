"""Dec 7: "a new pins popup or small section that includes new stuff found with each build or refresh".
Compares the freshly built site_mega/data.json with the published copy (/home/claude/site_pub/data.json) and adds a dated entry
to site_mega/new.json, the page's "What's new" list:
  pin     - a pin of yours that wasn't on the map before
  moved   - a pin of yours now somewhere else (more than 150 m)
  placed  - an Instagram post that was only "somewhere in <town>" (or not on the map) and now sits on a spot / your pin
  post    - an Instagram post that's new to the map
  spot    - a spot from another source that's new to the map (on its own, or added to one of your pins)
Each item names the map item it opens (k, n, la, lo exactly as in data.json); every build re-resolves the older entries
against the new data, so they keep opening the right spot (or drop out if it is gone). The last 20 builds are kept.
Run after build_mega.py / connections.py / refresh_sources.py, before publish_plan2.py:  python3 scripts/whats_new.py"""
import json, math, re, os, sys, datetime
from collections import defaultdict
B = '/home/claude/cq/'
CUR, PREV = B + 'site_mega/data.json', '/home/claude/site_pub/data.json'
OUT, PREVNEW = B + 'site_mega/new.json', '/home/claude/site_pub/new.json'
KEEP = 20

def km(a, b, c, d): return math.hypot((a - c) * 111.2, (b - d) * 111.2 * math.cos(math.radians(a)))
def base(n): return re.sub(r'\s+·\s+.*$', '', n or '').strip().lower()
def fl(x): return float(x) if x not in (None, '') else None
def ident(o):
    u = (o.get('u') or '').rstrip('/')
    if u: return o['k'] + '|' + u
    return '%s|%s|%.4f|%.4f' % (o['k'], (o.get('n') or '').strip().lower(), fl(o['la']) or 0, fl(o['lo']) or 0)
def tgt(s): return dict(k=s['k'], n=s['n'], la=s['la'], lo=s['lo'])   # exactly as in data.json: the page finds the map item by these

def index(D):
    """ident -> (source item, host pin or None); your pins by base name"""
    src, pins = {}, defaultdict(list)
    for o in D['others']: src[ident(o)] = (o, None)
    for m in D['mine']:
        pins[base(m['n'])].append(m)
        for a in m.get('also') or []: src.setdefault(ident(a), (a, m))
    return src, pins

def where(o, host):
    return tgt(host) if host is not None else tgt(o)

def town_of(s): return s.get('tw') or s.get('a') or ''

def diff(prev, cur):
    ps, pp = index(prev); cs, cp = index(cur)
    prev_pts = [(m['la'], m['lo']) for m in prev['mine']]
    grid = defaultdict(list)
    for la, lo in prev_pts: grid[(round(la, 2), round(lo, 2))].append((la, lo))
    def near_prev(la, lo, lim):
        for dla in (-0.01, 0, 0.01):
            for dlo in (-0.01, 0, 0.01):
                for p in grid.get((round(la + dla, 2), round(lo + dlo, 2)), ()):
                    if km(la, lo, p[0], p[1]) < lim: return True
        return False
    items = []
    for m in cur['mine']:
        same = pp.get(base(m['n']), [])
        if any(km(m['la'], m['lo'], p['la'], p['lo']) < 0.15 for p in same): continue
        if same:
            d = min(km(m['la'], m['lo'], p['la'], p['lo']) for p in same)
            items.append(dict(t='moved', to=tgt(m), ref=['m', base(m['n'])], txt=m['n'], sub=f'moved {d:.1f} km · {town_of(m)}'))
        elif not near_prev(m['la'], m['lo'], 0.03):   # (a pin renamed in place isn't new)
            items.append(dict(t='pin', to=tgt(m), ref=['m', base(m['n'])], txt=m['n'], sub=town_of(m)))
    for i, (o, host) in cs.items():
        old = ps.get(i)
        if o['k'] == 'i':
            cap = (o.get('n') or '')[:90]; acct = '@' + (o.get('acct') or '')
            if old is None:
                items.append(dict(t='post', to=where(o, host), ref=['s', i], txt=cap, sub=acct + (' · on your pin ' + host['n'] if host else ' · ' + (o.get('a') or ''))))
                continue
            oo, oh = old
            was_town = bool(oo.get('tl')) and oh is None
            now_spot = host is not None or not o.get('tl')
            if was_town and now_spot:
                items.append(dict(t='placed', to=where(o, host), ref=['s', i], txt=cap, sub=acct + (' · on your pin ' + host['n'] if host else ' · ' + (o.get('sn') or o.get('a') or ''))))
            elif oh is None and host is not None and not was_town:
                items.append(dict(t='placed', to=where(o, host), ref=['s', i], txt=cap, sub=acct + ' · now on your pin ' + host['n']))
            elif fl(oo.get('la')) is not None and km(fl(o['la']), fl(o['lo']), fl(oo['la']), fl(oo['lo'])) > 0.3 and now_spot:
                d = km(fl(o['la']), fl(o['lo']), fl(oo['la']), fl(oo['lo']))
                items.append(dict(t='placed', to=where(o, host), ref=['s', i], txt=cap, sub=acct + f' · moved {d:.1f} km' + (' · on your pin ' + host['n'] if host else '')))
            continue
        if old is None:
            items.append(dict(t='spot', to=where(o, host), ref=['s', i], txt=o.get('n') or '', src=o['k'],
                              sub=('added to your pin ' + host['n']) if host else (o.get('a') or '')))
    return items

def resolve(items, D):
    """point older entries at today's map items (a pin moved or renamed, a post that joined a pin); drop the ones that are gone"""
    src, pins = index(D)
    out = []
    for it in items:
        r = it.get('ref') or []
        if r and r[0] == 's' and r[1] in src:
            o, host = src[r[1]]; it['to'] = where(o, host)
        elif r and r[0] == 'm':
            c = pins.get(r[1]) or []
            if not c: continue
            to = it.get('to') or {}
            best = min(c, key=lambda m: km(m['la'], m['lo'], to.get('la', m['la']), to.get('lo', m['lo'])))
            it['to'] = tgt(best)
        else: continue
        out.append(it)
    return out

def main():
    cur = json.load(open(CUR))
    if not os.path.exists(PREV): print('no published data.json to compare with'); return
    prev = json.load(open(PREV))
    old = json.load(open(PREVNEW)) if os.path.exists(PREVNEW) else {'builds': []}
    if os.path.exists(OUT):   # a rebuild before publishing: replace this unpublished entry, keep the published history
        mine_ = json.load(open(OUT))
        if len(mine_.get('builds', [])) > len(old.get('builds', [])): pass
    items = diff(prev, cur)
    order = {'pin': 0, 'moved': 1, 'placed': 2, 'post': 3, 'spot': 4}
    items.sort(key=lambda x: (order[x['t']], x.get('src', ''), x['txt'].lower()))
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-5)))   # ET (EST; the build machine runs UTC)
    bid = now.strftime('%Y-%m-%dT%H:%M')
    builds = [b for b in old.get('builds', []) if b.get('id') != bid]
    for b in builds: b['items'] = resolve(b['items'], cur)
    cnt = defaultdict(int)
    for it in items: cnt[it['t']] += 1
    entry = dict(id=bid, label=now.strftime('%b %-d, %-I:%M %p'), n=dict(cnt), items=items[:600], more=max(0, len(items) - 600))
    if items: builds.insert(0, entry)
    builds = [b for b in builds if b['items']][:KEEP]
    json.dump(dict(builds=builds), open(OUT, 'w'), ensure_ascii=False, separators=(',', ':'))
    print('whats_new:', bid, dict(cnt), '·', len(builds), 'builds kept ·', os.path.getsize(OUT) // 1024, 'KB')

if __name__ == '__main__': main()
