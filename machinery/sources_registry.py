"""The one list of spot sources (config/sources.json + generic/sources.json). Every script takes its source names,
colours and matching settings from here, so a source added in either file is used everywhere with no code change.

    from sources_registry import REG, label, CROWD, PRIO, ...
"""
import json, os, re

B = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')) + '/'

def load():
    reg = {k: dict(v) for k, v in json.load(open(B + 'config/sources.json')).items() if not k.startswith('_')}
    gen = json.load(open(B + 'generic/sources.json')) if os.path.exists(B + 'generic/sources.json') else {}
    items = gen.items() if isinstance(gen, dict) else ((m.get('key'), m) for m in gen)
    for k, meta in items:
        if not k or k in reg: continue
        meta = meta or {}
        lab = meta.get('label') or k
        reg[k] = dict(label=lab, full=meta.get('full') or lab, c=meta.get('c'), credit=meta.get('credit') or lab,
                      alias=meta.get('alias') or re.sub(r'[^a-z0-9 ]+', '', lab.lower()), cite=meta.get('cite') or '',
                      crowd=bool(meta.get('crowd')), prio=meta.get('prio', 9), generic=True, home=meta.get('home', ''))
    for k, v in reg.items():
        v.setdefault('full', v['label']); v.setdefault('credit', v['full']); v.setdefault('prio', 9); v.setdefault('crowd', False)
    return reg

REG = load()
SRCLBL = {k: v['label'] for k, v in REG.items()}
CROWD = {k for k, v in REG.items() if v.get('crowd')}
PRIO = {k: v['prio'] for k, v in REG.items()}
SRC_MULT = {k: float(v['mult']) for k, v in REG.items() if v.get('mult')}
CITE_R = {k: float(v['cite_r']) for k, v in REG.items() if v.get('cite_r')}
CITERX = {k: re.compile(v['cite'], re.I) for k, v in REG.items() if v.get('cite')}
APPROX_R = {k: float(v['approx_r']) for k, v in REG.items() if v.get('approx_r')}

def label(k, default=None):
    return SRCLBL.get(k, k if default is None else default)

def photo_label_rx():
    """A photo's caption on a pin starts with its source's label ("Loke: Reggaeton Ledges")."""
    labs = sorted({v['label'] for v in REG.values()} | {v['full'] for v in REG.values()}, key=len, reverse=True)
    return re.compile(r'^(?:' + '|'.join(re.escape(x) for x in labs) + r')[^:]{0,3}: ')

def tail_rx():
    """' · <source>' at the end of a spot name (connections.py)."""
    labs = sorted({v['label'] for v in REG.values()} | {v['full'] for v in REG.values()}, key=len, reverse=True)
    return re.compile(r'\s*·\s*(' + '|'.join(re.escape(x) for x in labs) + r')\s*$', re.I)

def for_page():
    """What the page needs (shipped in data.json as 'src')."""
    keep = ('label', 'full', 'css', 'c', 'credit', 'alias', 'cite', 'cite_r', 'page_mult', 'prio', 'crowd', 'generic')
    return {k: {f: v[f] for f in keep if v.get(f) not in (None, '', False)} for k, v in REG.items()}
