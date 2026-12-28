#!/usr/bin/env python3
# Preserve new-source remote photos as LOCAL sprite sheets (durable), replacing expiring ru URLs with t indices.
# Usage: preserve_photos.py <in_data.json> <out_data.json> <sprite_dir> <comma,labels> [max_per_spot] [limit]
import json, os, sys, io, math, collections, time, random
from concurrent.futures import ThreadPoolExecutor
import urllib.request
from PIL import Image, ImageOps
WORKERS = int(os.environ.get('CQ_WORKERS', '20'))

IN, OUT, SPDIR, LABELS = sys.argv[1], sys.argv[2], sys.argv[3], set(sys.argv[4].split(','))
MAXPER = int(sys.argv[5]) if len(sys.argv) > 5 else 99
LIMIT  = int(sys.argv[6]) if len(sys.argv) > 6 else 10**9
CW, CH, PER = 240, 180, 100
UA = {'User-Agent': 'Mozilla/5.0 (compatible; CrustQuest/1.0)'}
os.makedirs(SPDIR, exist_ok=True)

d = json.load(open(IN))
spots = d['mine'] + d['others']
nthumb = d.get('nthumb', 0)
next_sheet = math.ceil(nthumb / PER)     # append on a fresh sheet boundary; never clobber an existing (possibly partial) sheet
base_t = next_sheet * PER
# collect targets: (ph_entry, url), capping photos per spot
targets = []
for s in spots:
    n = 0
    for p in (s.get('ph') or []):
        if p.get('ru') and p.get('s') in LABELS and 't' not in p:
            if n >= MAXPER: continue
            targets.append((p, p['ru'])); n += 1
            if len(targets) >= LIMIT: break
    if len(targets) >= LIMIT: break
print(f"nthumb={nthumb} base_t={base_t} first_sheet={next_sheet} targets={len(targets)} labels={LABELS}")

def fetch(u):
    # smap's signed URLs are ~45% permanently dead (403/404) in the export, so retrying is wasted time;
    # a single attempt keeps throughput high and failures simply keep their ru fallback.
    try:
        raw = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read()
        if len(raw) < 500: return None
        return ImageOps.fit(Image.open(io.BytesIO(raw)).convert('RGB'), (CW, CH))
    except Exception:
        return None

imgs = [None] * len(targets)
ok = 0
with ThreadPoolExecutor(max_workers=WORKERS) as ex:
    for i, im in enumerate(ex.map(fetch, [u for _, u in targets])):
        imgs[i] = im
        if im is not None: ok += 1
        if (i + 1) % 500 == 0: print(f"  fetched {i+1}/{len(targets)} (ok={ok})")
print(f"downloaded ok={ok} failed={len(targets)-ok}")

# assign t to successes, pack sheets starting at next_sheet
assigned = 0
sheet = None; sheet_idx = next_sheet; placed = 0
def flush():
    global sheet, placed
    if sheet is not None and placed:
        sheet.save(os.path.join(SPDIR, f"{sheet_idx}.jpg"), quality=72)
for (p, u), im in zip(targets, imgs):
    if im is None:
        continue                               # leave ru intact as fallback
    if sheet is None or placed == PER:
        if sheet is not None:
            sheet.save(os.path.join(SPDIR, f"{sheet_idx}.jpg"), quality=72); sheet_idx += 1
        sheet = Image.new('RGB', (CW * 10, CH * 10), (40, 40, 40)); placed = 0
    t = base_t + assigned
    sheet.paste(im, ((placed % 10) * CW, (placed // 10) * CH))
    p['t'] = t; p.pop('ru', None)              # now served from the local sprite; drop the expiring URL
    assigned += 1; placed += 1
if sheet is not None and placed:
    sheet.save(os.path.join(SPDIR, f"{sheet_idx}.jpg"), quality=72)
new_nthumb = max(nthumb, base_t + assigned)
d['nthumb'] = new_nthumb
json.dump(d, open(OUT, 'w'), ensure_ascii=False, separators=(',', ':'))
sheets_written = (sheet_idx - next_sheet) + (1 if placed else 0)
print(f"assigned t to {assigned} photos | sheets {next_sheet}..{sheet_idx} ({sheets_written} files) | new nthumb={new_nthumb}")
print(f"wrote {OUT}")
