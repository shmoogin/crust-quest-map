import re, html, json, sys, time, subprocess, collections

urls = re.findall(r'<loc>([^<]+/spots/[^<]+)</loc>', open(sys.argv[1]).read())
out = []
for i, u in enumerate(urls):
    try:
        t = subprocess.run(['curl', '-sL', '-m', '20', u], capture_output=True, text=True, errors='ignore').stdout
    except Exception as e:
        continue
    t = html.unescape(t)
    m = re.search(r'"map_start_location":"(-?[0-9.]+),(-?[0-9.]+)"', t) or re.search(r'"map_start_lat":"(-?[0-9.]+)","map_start_lng":"(-?[0-9.]+)"', t)
    title = re.search(r'og:title" content="([^"]+)', t)
    desc = re.search(r'og:description" content="([^"]*)', t)
    og = re.search(r'og:image" content="([^"]+)', t)
    imgs = []
    for src in re.findall(r'https://www\.fourwheelsrolling\.com/wp-content/uploads/[^"\' ,]+?\.(?:jpe?g|png|webp)', t):
        base = re.sub(r'-\d+x\d+(\.\w+)$', r'\1', src)
        if base not in imgs: imgs.append(base)
    out.append(dict(url=u, title=title.group(1) if title else '', desc=desc.group(1) if desc else '',
                    lat=float(m.group(1)) if m else None, lon=float(m.group(2)) if m else None,
                    og=og.group(1) if og else '', imgs=imgs))
    if i % 50 == 0: print(i, len(urls), flush=True)
    time.sleep(0.25)

# drop site-wide images (appear on many pages)
freq = collections.Counter(im for o in out for im in set(o['imgs']))
for o in out:
    o['imgs'] = [im for im in o['imgs'] if freq[im] <= 3 and 'logo' not in im.lower() and 'icon' not in im.lower()]
json.dump(out, open(sys.argv[2], 'w'), indent=0)
print('done', len(out), sum(1 for o in out if o['lat']), sum(1 for o in out if o['imgs']))
