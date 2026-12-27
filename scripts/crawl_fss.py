import re, json, sys, time, subprocess, html
urls = list(dict.fromkeys(l.strip().split('?')[0] for l in open(sys.argv[1]) if l.strip()))
out = []
for u in urls:
    t = subprocess.run(['curl', '-sL', '-m', '20', u], capture_output=True, text=True, errors='ignore').stdout
    t2 = html.unescape(t).replace('\\"', '"')
    c = re.search(r'"latitude":(-?[0-9.]+),"longitude":(-?[0-9.]+)', t2)
    title = re.search(r'og:title" content="([^"]+)', t2)
    slug = u.rstrip('/').split('/')[-1]
    i = t2.find('"slug":"%s"' % slug); seg = t2[i:i + 4000] if i >= 0 else ''
    j = seg.find('"photos":['); ph = seg[j:seg.find(']', j)] if j >= 0 else ''
    imgs = [f'https://images.findskatespots.com/images/gif/{k}.webp' if g == 'true' else f'https://images.findskatespots.com/images/small/{k}.jpg'
            for g, k in re.findall(r'"isGif":(true|false),"storageKey":"([^"]+)"', ph)]
    imgs += [f'https://images.findskatespots.com/images/small/{k}.jpg' for k in re.findall(r'"storageKey":"([^"]+)","isGif":false', ph)]
    imgs = list(dict.fromkeys(imgs))
    vids = list(dict.fromkeys(re.findall(r'img\.youtube\.com/vi/([A-Za-z0-9_-]{11})', t2)))
    out.append(dict(url=u, title=title.group(1) if title else '', lat=float(c.group(1)) if c else None,
                    lon=float(c.group(2)) if c else None, imgs=imgs, vids=vids))
    print(u, bool(c), len(imgs), len(vids), flush=True)
    time.sleep(0.4)
json.dump(out, open(sys.argv[2], 'w'), indent=0)
