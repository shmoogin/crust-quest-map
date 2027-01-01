#!/usr/bin/env python3
"""Crust Quest Refresh - the PC half of the one Refresh button.

Runs the three exporters that need your computer, in one go, and leaves one dated folder for Claude:
  Sk8Spots    the open Sk8Spots database (no login)                       -> sk8spots/spots_raw.json
  Spotsesh    the Spotsesh Exporter's guest-API pull, new spots only       -> spotsesh/spots.json + photos.zip
              (spots their submitter marked hidden keep their coordinates withheld, as in the Exporter)
  ShredSpots  the ShredSpots Extractor's Firestore pull, with your saved   -> shredspots/shredspots_firestore.json
              ShredSpots sign-in (made once with a texted code)
Claude refreshes findskatespots, Loke, Joe's, Four Wheels Rolling and Skate Seeker itself and merges everything.

usage:  python crustquest_refresh.py [--out DIR] [--only sk8 sesh shred] [--full-sesh] [--no-photos]
Default --out is ~/Downloads/CrustQuestRefresh. Sign-in and progress live in ~/CrustQuestRefresh/.
Lines that start with "@@ " are progress events (JSON) for the Crust Quest Refresh app.
Python 3.8+, standard library only.
"""
import argparse, base64, concurrent.futures, datetime, io, json, os, re, shutil, sys, time, uuid, zipfile
import urllib.error, urllib.parse, urllib.request
from pathlib import Path

VERSION = '2026-12-16.1'
HOME = Path.home()
APPDIR = HOME / 'CrustQuestRefresh'
STATE_F = APPDIR / 'state.json'
LOGIN_F = APPDIR / 'shred_login.json'
LOGIN_DROP = HOME / 'Downloads' / 'crustquest_shred_login.json'   # where the one-time sign-in snippet saves it
UA = 'CrustQuestRefresh/' + VERSION

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


def ev(kind, **kw):
    kw['ev'] = kind
    print('@@ ' + json.dumps(kw, ensure_ascii=False), flush=True)


def say(*a):
    print(*a, flush=True)


def load_json(p, default=None):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def save_json(p, obj, indent=None):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + '.part')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)
    os.replace(tmp, p)


def http(url, data=None, headers=None, timeout=90, tries=4):
    h = {'User-Agent': UA}
    h.update(headers or {})
    last = None
    for t in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):
                raise
            last = e
        except Exception as e:
            last = e
        time.sleep(2 * (t + 1))
    raise last


def safe(s):
    return re.sub(r'[^A-Za-z0-9 _-]', '', (s or 'unnamed')).replace(' ', '-')[:60] or 'unnamed'


# ------------------------------------------------------------------------------------------------ Sk8Spots
SK8_DB = 'https://sk8spots-b8769.firebaseio.com/spots.json'


def run_sk8(out, st):
    ev('source', src='sk8', state='running', label='Sk8Spots')
    raw = json.loads(http(SK8_DB, timeout=180).decode('utf-8', 'replace')) or {}
    ids = [k for k, v in raw.items() if isinstance(v, dict)]
    seen = set(st.get('sk8', {}).get('ids') or [])
    new = [k for k in ids if k not in seen] if seen else []
    save_json(out / 'sk8spots' / 'spots_raw.json', raw)
    st['sk8'] = dict(ids=sorted(ids), at=now())
    ev('source', src='sk8', state='done', label='Sk8Spots', total=len(ids), new=len(new) if seen else None)
    return dict(total=len(ids), new=len(new) if seen else None, file='sk8spots/spots_raw.json')


# ------------------------------------------------------------------------------------------------ Spotsesh
# The Spotsesh Exporter's guest API (POST spotsesh.com/ios/index.php, request=loadSpots, userID=0 = guest),
# with the app's shared credential exactly as in your Spotsesh Exporter artifact.
SESH_URL = 'https://spotsesh.com/ios/index.php'
SESH_AUTH = 'Basic ' + base64.b64encode(b'spotsesh:d0s0afkbm205mb290asdjk9213effcsajj01k').decode()
SESH_PHOTO_HEADERS = {'Authorization': SESH_AUTH, 'User-Agent': 'Spotsesh/2.14.0', 'Referer': 'https://spotsesh.com/'}
SESH_FALLBACK_MAX = 55014          # highest spot id in your Nov 19 export


def sesh_load(ids):
    b = '----sesh' + uuid.uuid4().hex
    fields = {'request': 'loadSpots', 'spotIDs': ','.join(map(str, ids)), 'userID': '0', 'iOSAppVersion': '2.14.0'}
    body = (''.join('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v) for k, v in fields.items())).encode() + ('--%s--\r\n' % b).encode()
    r = http(SESH_URL, data=body, headers={'Authorization': SESH_AUTH, 'Content-Type': 'multipart/form-data; boundary=' + b,
                                           'User-Agent': 'Spotsesh/2.14.0'}, timeout=60)
    return json.loads(r.decode('utf-8', 'replace')).get('spots', [])


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def sesh_hidden(d):
    return d.get('spotHidden') in (True, 'true', '1', 1) or str(d.get('spotPrivacy')) == '2' or d.get('visibility') == 2


def sesh_norm(d):
    hidden = sesh_hidden(d)
    rec = dict(id=d.get('spotID'), name=d.get('spotName'), description=d.get('spotDescription'), spot_location=d.get('spotLocation'),
               latitude=fnum(d.get('spotLat')), longitude=fnum(d.get('spotLng')), hidden=hidden, spot_type=d.get('spotType'),
               photo_urls=[u for u in (d.get('spotPhotos') or []) if isinstance(u, str)])
    if hidden:   # the submitter kept the precise spot non-public: keep the spot, withhold the coordinates
        rec['latitude'] = rec['longitude'] = None
        rec['location_status'] = 'protected (submitter marked this spot hidden; precise coords withheld)'
    return rec


def sesh_baseline():
    for p in (HOME / 'Downloads' / 'spotsesh_data' / 'spots.json', HOME / 'spotsesh_data' / 'spots.json'):
        recs = load_json(p)
        if isinstance(recs, list) and recs:
            ids = [int(r['id']) for r in recs if str(r.get('id', '')).isdigit()]
            if ids:
                return max(ids), str(p)
    return SESH_FALLBACK_MAX, 'the Nov 19 export'


def run_sesh(out, st, full=False, photos=True):
    ev('source', src='sesh', state='running', label='Spotsesh')
    s = st.setdefault('sesh', {})
    if 'max_id' not in s:
        s['max_id'], basis = sesh_baseline()
        say('Spotsesh: first run - new spots are the ones after id %d (%s)' % (s['max_id'], basis))
    old_max = int(s['max_id'])
    start = 1 if full else max(1, old_max - 300)
    batch, empty, i, got = 50, 0, start, {}
    while True:
        ids = list(range(i, i + batch)); i += batch
        try:
            spots = [x for x in sesh_load(ids) if isinstance(x, dict) and x.get('spotID')]
        except Exception as e:
            say('  ids %d-%d: %s' % (ids[0], ids[-1], str(e)[:80])); time.sleep(3); continue
        if not spots:
            empty += 1
            if empty >= 6:
                break
            continue
        empty = 0
        for d in spots:
            got[str(d['spotID'])] = sesh_norm(d)
        ev('progress', src='sesh', at=ids[-1], n=len(got))
        time.sleep(0.15)
    recs = list(got.values())
    new = [r for r in recs if str(r['id']).isdigit() and int(r['id']) > old_max]
    pdir = out / 'spotsesh' / 'photos'
    nph = 0
    if photos:
        jobs = []
        for r in new:
            if r['hidden']:
                continue
            r['photo_files'] = []
            for k, u in enumerate(r['photo_urls']):
                jobs.append((r, '%s__%s_%d.jpg' % (safe(r['name']), r['id'], k), u))

        def dl(job):
            r, fn, u = job
            try:
                data = http(u, headers=SESH_PHOTO_HEADERS, timeout=60, tries=3)
                pdir.mkdir(parents=True, exist_ok=True)
                (pdir / fn).write_bytes(data)
                return r, fn
            except Exception:
                return r, None
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            for r, fn in ex.map(dl, jobs):
                if fn:
                    r['photo_files'].append(fn); nph += 1
        if nph:
            with zipfile.ZipFile(out / 'spotsesh' / 'photos.zip', 'w', zipfile.ZIP_STORED) as z:
                for p in sorted(pdir.iterdir()):
                    z.write(p, 'photos/' + p.name)
            shutil.rmtree(pdir, ignore_errors=True)
    save_json(out / 'spotsesh' / 'spots.json', recs, indent=1)
    ids_now = [int(r['id']) for r in recs if str(r.get('id', '')).isdigit()]
    if ids_now:
        s['max_id'] = max([old_max] + ids_now)
    s['at'] = now()
    hid = sum(1 for r in recs if r['hidden'])
    ev('source', src='sesh', state='done', label='Spotsesh', total=len(recs), new=len(new), photos=nph, hidden=hid)
    return dict(scanned=len(recs), new=len(new), photos=nph, hidden_withheld=hid, from_id=start, max_id=s['max_id'],
                file='spotsesh/spots.json', photos_zip='spotsesh/photos.zip' if nph else None)


# ------------------------------------------------------------------------------------------------ ShredSpots
SHRED_PROJECT = 'shredspotsapp'
FS_BASE = 'https://firestore.googleapis.com/v1/projects/%s/databases/(default)/documents/' % SHRED_PROJECT


class NeedLogin(Exception):
    pass


def shred_login():
    """The sign-in your one-time snippet saved: {apiKey, refreshToken, uid}. Only ever sent to Google's token service."""
    if LOGIN_DROP.exists():
        APPDIR.mkdir(parents=True, exist_ok=True)
        shutil.move(str(LOGIN_DROP), str(LOGIN_F))
        say('ShredSpots: picked up your new sign-in')
    lg = load_json(LOGIN_F)
    if not lg or not lg.get('refreshToken') or not lg.get('apiKey'):
        raise NeedLogin('no saved ShredSpots sign-in yet')
    body = urllib.parse.urlencode(dict(grant_type='refresh_token', refresh_token=lg['refreshToken'])).encode()
    try:
        r = json.loads(http('https://securetoken.googleapis.com/v1/token?key=' + urllib.parse.quote(lg['apiKey']), data=body,
                            headers={'Content-Type': 'application/x-www-form-urlencoded'}, tries=2).decode())
    except urllib.error.HTTPError as e:
        raise NeedLogin('ShredSpots sign-in expired (%s)' % e.code)
    if r.get('refresh_token') and r['refresh_token'] != lg['refreshToken']:
        lg['refreshToken'] = r['refresh_token']; save_json(LOGIN_F, lg)
    return r['id_token']


def fs_val(v):
    if 'nullValue' in v: return None
    if 'booleanValue' in v: return v['booleanValue']
    if 'integerValue' in v: return int(v['integerValue'])
    if 'doubleValue' in v: return float(v['doubleValue'])
    if 'timestampValue' in v: return v['timestampValue']
    if 'stringValue' in v: return v['stringValue']
    if 'referenceValue' in v: return v['referenceValue']
    if 'bytesValue' in v: return v['bytesValue']
    if 'geoPointValue' in v:
        g = v['geoPointValue']; return dict(lat=g.get('latitude'), lng=g.get('longitude'))
    if 'arrayValue' in v: return [fs_val(x) for x in v['arrayValue'].get('values', [])]
    if 'mapValue' in v: return {k: fs_val(x) for k, x in v['mapValue'].get('fields', {}).items()}
    return None


def run_shred(out, st):
    ev('source', src='shred', state='running', label='ShredSpots')
    try:
        tok = shred_login()
    except NeedLogin as e:
        ev('need_login', src='shred', why=str(e))
        ev('source', src='shred', state='needs sign-in', label='ShredSpots')
        return dict(skipped=str(e))
    rows, page, n = [], None, 0
    t0 = time.time()
    while True:
        q = 'pageSize=300' + ('&pageToken=' + urllib.parse.quote(page) if page else '')
        try:
            r = json.loads(http(FS_BASE + 'Spot?' + q, headers={'Authorization': 'Bearer ' + tok}, timeout=120).decode('utf-8', 'replace'))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403) and time.time() - t0 > 1800:
                tok = shred_login(); continue
            raise
        for d in r.get('documents', []):
            row = {'__id': d['name'].rsplit('/', 1)[-1]}
            row.update({k: fs_val(v) for k, v in (d.get('fields') or {}).items()})
            rows.append(row)
        n += 1
        ev('progress', src='shred', pages=n, n=len(rows))
        page = r.get('nextPageToken')
        if not page:
            break
    save_json(out / 'shredspots' / 'shredspots_firestore.json', rows)
    seen = set(st.get('shred', {}).get('ids') or [])
    ids = [x['__id'] for x in rows]
    new = [k for k in ids if k not in seen] if seen else []
    st['shred'] = dict(ids=sorted(ids), at=now())
    ev('source', src='shred', state='done', label='ShredSpots', total=len(rows), new=len(new) if seen else None)
    return dict(total=len(rows), new=len(new) if seen else None, file='shredspots/shredspots_firestore.json')


# ------------------------------------------------------------------------------------------------ main
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def main():
    ap = argparse.ArgumentParser(description='Crust Quest Refresh (PC half)')
    ap.add_argument('--out', default=str(HOME / 'Downloads' / 'CrustQuestRefresh'))
    ap.add_argument('--only', nargs='+', choices=['sk8', 'sesh', 'shred'])
    ap.add_argument('--full-sesh', action='store_true', help='read every Spotsesh id, not just the new ones')
    ap.add_argument('--no-photos', action='store_true')
    a = ap.parse_args()
    root = Path(a.out).expanduser()
    stamp = datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S')
    out = root / stamp
    out.mkdir(parents=True, exist_ok=True)
    APPDIR.mkdir(parents=True, exist_ok=True)
    st = load_json(STATE_F, {}) or {}
    todo = a.only or ['sk8', 'sesh', 'shred']
    ev('start', version=VERSION, folder=str(out), sources=todo)
    res, errs = {}, {}
    for src, fn in (('sk8', lambda: run_sk8(out, st)), ('sesh', lambda: run_sesh(out, st, a.full_sesh, not a.no_photos)),
                    ('shred', lambda: run_shred(out, st))):
        if src not in todo:
            continue
        try:
            res[src] = fn()
        except Exception as e:
            errs[src] = '%s: %s' % (type(e).__name__, str(e)[:200])
            ev('source', src=src, state='failed', error=errs[src])
        save_json(STATE_F, st)
    man = dict(made=now(), version=VERSION, folder=stamp, sources=res, errors=errs,
               note='Made by Crust Quest Refresh on your PC. Claude ingests this folder with scripts/refresh_sources.py.')
    save_json(out / 'manifest.json', man, indent=1)
    save_json(root / 'latest.json', dict(folder=stamp, made=man['made'], sources=res, errors=errs), indent=1)
    ev('done', folder=str(out), sources=res, errors=errs)
    return 0 if not errs else 1


if __name__ == '__main__':
    sys.exit(main())
