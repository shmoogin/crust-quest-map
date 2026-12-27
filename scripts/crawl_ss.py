"""Render Skate Seeker spot pages (public pages, headless browser) and keep the ones on Long Island.
Starts from given URLs, and follows 'Nearby Spots' links from any spot that is on Long Island."""
import re, json, sys, time
from playwright.sync_api import sync_playwright

seeds = [l.strip() for l in open(sys.argv[1]) if l.strip()]
out_path = sys.argv[2]
LI = lambda lat, lon: 40.54 < lat < 41.2 and -73.77 < lon < -71.85
seen, queue, out = set(), list(dict.fromkeys(seeds)), []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    pg = b.new_page()
    while queue and len(seen) < 250:
        u = queue.pop(0).split('?')[0].rstrip('/')
        if u in seen: continue
        seen.add(u)
        try:
            pg.goto(u, wait_until='networkidle', timeout=40000); pg.wait_for_timeout(1200)
        except Exception as e:
            print('fail', u, e.__class__.__name__, flush=True); continue
        t = pg.content()
        c = re.search(r'(-?\d{1,2}\.\d{4,}),\s*(-?\d{1,3}\.\d{4,})', t)
        lat, lon = (float(c.group(1)), float(c.group(2))) if c else (None, None)
        imgs = list(dict.fromkeys(re.findall(r'https://d2r14unw8dk37p\.cloudfront\.net/spots/[^"\s]+?\.(?:jpe?g|png|webp)', t)))
        vids = list(dict.fromkeys(re.findall(r'(?:youtube\.com/embed/|youtu\.be/|ytimg\.com/vi/|youtube\.com/watch\?v=)([A-Za-z0-9_-]{11})', t)))
        title = pg.title().replace(' | Skate Seeker', '')
        on_li = lat is not None and LI(lat, lon)
        out.append(dict(url=u, title=title, lat=lat, lon=lon, imgs=imgs, vids=vids, li=on_li))
        if on_li:
            for h in re.findall(r'href="(/spots/[^"#?]+)"', t):
                queue.append('https://skateseeker.com' + h)
        print(len(seen), on_li, title, len(imgs), flush=True)
        time.sleep(0.5)
    b.close()
json.dump(out, open(out_path, 'w'), indent=0)
print('done', len(out), sum(o['li'] for o in out))
