import json, os, time
from shapely.geometry import shape, mapping
from shapely.strtree import STRtree
t0=time.time()
d=json.load(open('/home/claude/geo_src/ne10_admin1.geojson'))
feats=[f for f in d['features'] if f['properties'].get('admin')!='United States of America']
geoms=[]; keep=[]
for f in feats:
    try:
        g=shape(f['geometry'])
        if g.is_empty: continue
        g=g.simplify(0.02, preserve_topology=True)
        if g.is_empty or g.area<1e-6: continue
        geoms.append(g); keep.append(f)
    except Exception: continue
n=len(geoms); print(f"kept {n} provinces (simplify done {time.time()-t0:.0f}s)")
# adjacency via STRtree bbox query + distance test
tree=STRtree(geoms); adj=[set() for _ in range(n)]
for i in range(n):
    for j in tree.query(geoms[i]):
        j=int(j)
        if j<=i: continue
        try:
            if geoms[i].distance(geoms[j])<0.03: adj[i].add(j); adj[j].add(i)
        except Exception: pass
print(f"adjacency done {time.time()-t0:.0f}s  avg deg {sum(len(a) for a in adj)/n:.1f}")
# greedy neighbor-distinct coloring
order=sorted(range(n), key=lambda i:-len(adj[i])); color=[-1]*n
for i in order:
    used={color[j] for j in adj[i] if color[j]>=0}
    c=0
    while c in used: c+=1
    color[i]=c%6
# verify adjacency clashes
clash=sum(1 for i in range(n) for j in adj[i] if j>i and color[i]==color[j])
print(f"coloring done {time.time()-t0:.0f}s  adjacent same-color pairs: {clash}")
def rnd(o):
    if isinstance(o,list): return [rnd(x) for x in o]
    if isinstance(o,float): return round(o,3)
    return o
out={'type':'FeatureCollection','features':[]}
for f,c,g in zip(keep,color,geoms):
    gm=mapping(g); gm['coordinates']=rnd(gm['coordinates'])
    out['features'].append({'type':'Feature','properties':{'c':c},'geometry':gm})
p='/home/claude/crust-quest-map/provinces.json'
json.dump(out,open(p,'w'),separators=(',',':'))
print(f"wrote {p}  {os.path.getsize(p)/1048576:.1f} MB  {time.time()-t0:.0f}s total")
