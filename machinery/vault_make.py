#!/usr/bin/env python3
"""Photo vault (Dec 8, the user: "preserve and present the images at full resolution when viewing a spot ... in some cases they
get deleted from the source"). Every photo on the user's pins, at its own resolution (long side capped at 2048 px), packed
into WebP sheets of at most 4096 x 4096 px and kept in a separate private artifact (the map itself has no room: 1.25 GB per
artifact, 1.09 GB already used by the thumbnails). The map's photo viewer links each photo to the vault ('#t<thumb index>').

  python3 scripts/vault_make.py plan                 # (re)plan: new photos on your pins get new sheets; existing sheets never move
  python3 scripts/vault_make.py encode --bytes 60e6 [--where asset|site]   # encode the next sheets (about that many bytes) to vault/stage/
  python3 scripts/vault_make.py record <result.json> # after upload: record the sheets' urls, delete the staged files
  python3 scripts/vault_make.py index                # write vault/site/index.json (what the vault page reads) + site_mega/vault.json
State: vault/plan.json (sheets: photos + rects), vault/state.json (sheet -> where, url, bytes). Thumb indices are append-only
(mega/thumbs_order_live.json), so '#t<index>' links stay valid for good."""
import json, os, sys, math, collections, re
from PIL import Image, ImageOps
B = '/home/claude/cq/'; V = B + 'vault/'; STAGE = V + 'stage/'
os.makedirs(STAGE, exist_ok=True); os.makedirs(V + 'site', exist_ok=True)
SW = SH = 4096; CAP = 2048; PAD = 2; Q = 78
PLAN_F, STATE_F = V + 'plan.json', V + 'state.json'
def jl(f, d): return json.load(open(f)) if os.path.exists(f) else d
def save(f, o): json.dump(o, open(f + '.part', 'w'), ensure_ascii=False, separators=(',', ':')); os.replace(f + '.part', f)

def out_size(path):
    with Image.open(path) as im:
        w, h = im.size
        try: o = (im.getexif() or {}).get(274)
        except Exception: o = None
    if o in (5, 6, 7, 8): w, h = h, w
    s = min(1.0, CAP / max(w, h))
    return max(1, round(w * s)), max(1, round(h * s))

def pin_photos():
    D = json.load(open(B + 'site_mega/data.json')); T = json.load(open(B + 'mega/thumbs_order.json'))
    pins = []
    for j, m in enumerate(D['mine']):
        ts, seen = [], set()
        for p in m.get('ph') or []:
            t = p.get('t')
            if t is not None and t not in seen: seen.add(t); ts.append((t, p.get('s') or '', p.get('u') or ''))
        for a in m.get('also') or []:
            t = a.get('t')
            if t is not None and t not in seen: seen.add(t); ts.append((t, a.get('k') or '', a.get('u') or a.get('ig') or ''))
        if ts: pins.append(dict(n=m['n'], tw=m.get('tw') or m.get('li') or '', la=m['la'], lo=m['lo'], ts=ts))
    return pins, T

def hilbert(la, lo, n=1 << 16):   # nearby pins share sheets
    x = int((lo + 180) / 360 * (n - 1)); y = int((la + 90) / 180 * (n - 1)); d = 0; s = n >> 1
    while s:
        rx = 1 if x & s else 0; ry = 1 if y & s else 0; d += s * s * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1: x, y = n - 1 - x, n - 1 - y
            x, y = y, x
        s >>= 1
    return d

def plan():
    P = jl(PLAN_F, dict(sheets=[], placed={}))
    placed = P['placed']   # str(t) -> [sheet index, x, y, w, h]
    pins, T = pin_photos()
    pins.sort(key=lambda p: hilbert(p['la'], p['lo']))
    todo = []
    for p in pins:
        g = []
        for t, s, u in p['ts']:
            if str(t) in placed or t >= len(T) or not T[t] or not os.path.exists(T[t]): continue
            try: w, h = out_size(T[t])
            except Exception: continue
            g.append((t, w, h))
        if g: todo.append(g)
    sheets = P['sheets']
    cur = None
    def new_sheet():
        sheets.append(dict(photos=[], shelves=[])); return len(sheets) - 1
    def fits(sh, w, h):   # shelf packing: put it on a shelf of enough height with room left, or open a shelf below
        for s in sh['shelves']:
            if h <= s[1] and s[2] + w <= SW: return ('old', s)
        y = sum(s[1] + PAD for s in sh['shelves'])
        if y + h <= SH and w <= SW: return ('new', y)
        return None
    n_new = 0
    for g in todo:
        area = sum(w * h for _, w, h in g)
        if cur is None: cur = new_sheet()
        used = sum(w * h for _, _, _, w, h in sheets[cur]['photos'])
        if used and used + area > SW * SH * 0.80: cur = new_sheet()   # keep one pin's photos on one sheet where they fit
        for t, w, h in sorted(g, key=lambda x: -x[2]):
            f = fits(sheets[cur], w, h)
            if f is None:
                cur = new_sheet(); f = fits(sheets[cur], w, h)
            if f[0] == 'old':
                s = f[1]; x, y = s[2], s[0]; s[2] += w + PAD
            else:
                y = f[1]; sheets[cur]['shelves'].append([y, h, w + PAD]); x = 0
            sheets[cur]['photos'].append([t, x, y, w, h]); placed[str(t)] = [cur, x, y, w, h]; n_new += 1
    P['sheets'] = sheets; save(PLAN_F, P)
    print('photos on your pins:', sum(len(p['ts']) for p in pins), '| placed now:', n_new, '| sheets:', len(sheets), '| total placed:', len(placed))

def sheet_img(i, sh, T):
    W = max(x + w for _, x, y, w, h in sh['photos']); H = max(y + h for _, x, y, w, h in sh['photos'])
    im = Image.new('RGB', (W, H), (24, 24, 24))
    for t, x, y, w, h in sh['photos']:
        try:
            p = Image.open(T[t])
            if p.format == 'JPEG': p.draft('RGB', (w, h))
            p = ImageOps.exif_transpose(p).convert('RGB')
            if p.size != (w, h): p = p.resize((w, h), Image.LANCZOS)
            im.paste(p, (x, y))
        except Exception as e:
            print('  photo failed', t, T[t], e, flush=True)
    return im

def _enc(args):
    i, sh, T = args
    f = STAGE + f's{i:04d}.webp'
    sheet_img(i, sh, T).save(f, 'WEBP', quality=Q, method=4)
    return i, os.path.getsize(f)

def encode(limit, where):
    P = jl(PLAN_F, None); S = jl(STATE_F, {}); T = json.load(open(B + 'mega/thumbs_order.json'))
    todo = [i for i in range(len(P['sheets'])) if str(i) not in S and not os.path.exists(STAGE + f's{i:04d}.webp')]
    staged = sorted(f for f in os.listdir(STAGE) if f.endswith('.webp'))
    tot = sum(os.path.getsize(STAGE + f) for f in staged)
    from multiprocessing import Pool
    batch = []
    with Pool(2) as pool:
        it = iter(todo)
        while tot < limit:
            chunk = [i for _, i in zip(range(2), it)]
            if not chunk: break
            for i, sz in pool.map(_enc, [(i, P['sheets'][i], T) for i in chunk]):
                tot += sz; batch.append((i, sz))
    staged = sorted(f for f in os.listdir(STAGE) if f.endswith('.webp'))
    print(json.dumps(dict(where=where, files=[dict(name=f, path=STAGE + f) for f in staged], bytes=sum(os.path.getsize(STAGE + f) for f in staged))))

def record(res_f, where):
    """res_f: JSON {name: url} (assets: the url upload_asset returned; site: the path it is served at)."""
    S = jl(STATE_F, {}); R = json.load(open(res_f)); n = 0
    for name, url in R.items():
        i = int(re.search(r's(\d+)\.webp', name).group(1)); f = STAGE + name
        S[str(i)] = dict(where=where, url=url, bytes=os.path.getsize(f) if os.path.exists(f) else S.get(str(i), {}).get('bytes'))
        if os.path.exists(f): os.remove(f)
        n += 1
    save(STATE_F, S); print('recorded', n, '| sheets stored', len(S), '| bytes', sum(v.get('bytes') or 0 for v in S.values()))

def index(vault_url):
    P = jl(PLAN_F, None); S = jl(STATE_F, {}); pins, T = pin_photos()
    ok = {i for i in range(len(P['sheets'])) if str(i) in S}
    sheets = [S[str(i)]['url'] if str(i) in S else None for i in range(len(P['sheets']))]
    ph = {}
    for t, v in P['placed'].items():
        if v[0] in ok: ph[t] = v
    out_pins = []
    for p in sorted(pins, key=lambda p: p['n'].lower()):
        ts = [[t, s, u] for t, s, u in p['ts'] if str(t) in ph]
        if ts: out_pins.append([p['n'], p['tw'], round(p['la'], 5), round(p['lo'], 5), ts])
    save(V + 'site/index.json', dict(v=1, sheets=sheets, ph=ph, pins=out_pins))
    have = sorted(int(t) for t in ph)
    save(B + 'site_mega/vault.json', dict(url=vault_url, t=have))
    print('vault index: pins', len(out_pins), '| photos', len(ph), '| sheets stored', len(ok), 'of', len(P['sheets']))

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'plan': plan()
    elif cmd == 'encode':
        lim = float(sys.argv[sys.argv.index('--bytes') + 1]) if '--bytes' in sys.argv else 60e6
        encode(lim, sys.argv[sys.argv.index('--where') + 1] if '--where' in sys.argv else 'asset')
    elif cmd == 'record': record(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 'asset')
    elif cmd == 'index': index(sys.argv[2] if len(sys.argv) > 2 else '')
