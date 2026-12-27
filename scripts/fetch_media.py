"""Download and shrink photos + YouTube thumbnails for the Long Island spots; write the page's data file."""
import json, hashlib, subprocess, io, os, sys, re
from PIL import Image

merged = json.load(open('/home/claude/build/li_merged.json'))
out_dir = '/home/claude/li/img'; os.makedirs(out_dir, exist_ok=True)

def grab(url, maxw=560):
    name = hashlib.sha1(url.encode()).hexdigest()[:16] + '.jpg'
    path = os.path.join(out_dir, name)
    if os.path.exists(path): return 'img/' + name
    r = subprocess.run(['curl', '-sL', '-m', '30', '-A', 'Mozilla/5.0', url], capture_output=True)
    if r.returncode or len(r.stdout) < 2000: return None
    try:
        im = Image.open(io.BytesIO(r.stdout)); im.seek(0); im = im.convert('RGB')
    except Exception:
        return None
    if im.width > maxw: im = im.resize((maxw, round(im.height * maxw / im.width)), Image.LANCZOS)
    im.save(path, 'JPEG', quality=72, optimize=True, progressive=True)
    return 'img/' + name

if __name__ != '__main__':
    pass
else:
  data = []
  fails = 0
  for s in merged['spots']:
      photos = []
      for x in s['media']:
          for u in x['imgs'][:4]:
              if len(photos) >= 8: break
              p = grab(u)
              if p: photos.append(dict(src=p, site=x['site'], url=x['url']))
              else: fails += 1
      sources = [dict(site=x['site'], url=x['url'], title=x['title']) for x in s['media']]
      vids = []
      for v in s['videos'][:8]:
          p = grab(f'https://img.youtube.com/vi/{v}/mqdefault.jpg', 320)
          vids.append(dict(id=v, thumb=p))
      data.append(dict(name=s['name'], lat=s['lat'], lon=s['lon'], town=s['town'], area=s['area'], addr=s['addr'],
                       tags=s['tags'], flags=s['flags'], lists=s['lists'], notes=s['notes'], photos=photos, sources=sources,
                       videos=vids, links=s['other_links']))
      print(len(photos), len(vids), s['name'], flush=True)
  json.dump(data, open('/home/claude/li/spots.json', 'w'), ensure_ascii=False, separators=(',', ':'))
  print('fails', fails)
