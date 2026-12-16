"""Extract geometric indices from linear extrusion strokes, never execute G-code."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import re
import time
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from slice_cases import ROOT, SHAPES, design, key, sha

PITCH=0.2
AREA=math.pi*1.75**2/4
EXPORT=ROOT/'data/slice'
MOVE=re.compile(rb'^G[01] X([.\d-]+) Y([.\d-]+)(?: Z[.\d-]+)?(?: E([.\d-]+))?')
TOKENS=re.compile(rb'^(?:G[0123] [XY][^\n]*|; CHANGE_LAYER|; FEATURE: [^\n]+|M82\b)',re.M)

def strokes(raw):
    """Relative extrusion only. Ignore travels, pure E moves and machine routines."""
    segment=raw[raw.index(b'; CHANGE_LAYER'):].split(b'; FEATURE: Custom')[0]
    x=y=None
    layer=0
    role=b''
    data=[]
    lengths=Counter()
    sparse=set()
    for m in TOKENS.finditer(segment):
        s=m.group()
        if s==b'; CHANGE_LAYER':
            layer+=1
            continue
        if s.startswith(b'; FEATURE: '):
            role=s[11:].strip()
            continue
        if s==b'M82':
            raise ValueError('Absolute extrusion not supported')
        if s.startswith((b'G2 ',b'G3 ')):
            assert b' E' not in s,s
            continue
        pair=MOVE.match(s)
        if not pair:
            assert b' E' not in s,s
            continue
        a,b=float(pair[1]),float(pair[2])
        if b' E' in s:assert pair[3],s
        e=float(pair[3] or 0)
        if e>0:
            assert x is not None and role
            data.append((x-128,y-128,a-128,b-128,e,layer))
            lengths[role]+=e
            if role==b'Sparse infill':sparse.add(layer)
        x,y=a,b
    return np.array(data),lengths,layer,len(sparse)

def support(lines, pitch=.25, spacing=.15):
    """Distance from grid centers over central 120 x 20 mm to the supporting stratum."""
    pts=[]
    for x,y,a,b in lines[:,:4]:
        n=max(1,math.ceil(math.hypot(x-a,y-b)/spacing))
        u=np.arange(n+1)/n
        pts.append(np.column_stack((x+u*(a-x),y+u*(b-y))))
    tree=cKDTree(np.concatenate(pts))
    xx,yy=np.meshgrid(np.arange(-60+pitch/2,60,pitch),np.arange(-10+pitch/2,10,pitch))
    dist=tree.query(np.column_stack((xx.ravel(),yy.ravel())))[0]
    return np.quantile(dist,.99),dist.max()

def sections(lines,height,width,bins=12):
    """Volume-weighted axial area and elastic section modulus proxies for flat beams."""
    x,y,u,v,e,layer=lines.T
    dx,dy=u-x,v-y
    assert np.max(np.abs(np.r_[x,u]))<=80.01 and np.max(np.abs(np.r_[y,v]))<=width/2+.01
    z=(layer-.5)*PITCH-height/2
    norm=dx**2+dy**2
    c4=np.divide(dx**4,norm**2,out=np.zeros_like(dx),where=norm>0)
    lo,hi=np.minimum(x,u),np.maximum(x,u)
    span=120/bins
    rows=[]
    for start in np.linspace(-60,60,bins,endpoint=False):
        end=start+span
        overlap=np.maximum(0,np.minimum(end,hi)-np.maximum(start,lo))
        # Assign segments on a bin boundary consistently to its right side.
        fraction=np.divide(overlap,hi-lo,out=((lo>=start)&(lo<end)).astype(float),where=(hi>lo))
        part=e*(AREA/span)*fraction
        def moments(weight):
            return [np.sum(weight),np.sum(weight*z),np.sum(weight*(z**2+PITCH**2/12))]
        rows.append(moments(part)+moments(part*c4))
    return np.asarray(rows)

def indices(m,eta,height):
    q=m[:,:3]*eta+m[:,3:]*(1-eta)
    a,b,c=q.T
    assert np.all(a>0)
    z=b/a
    i=c-b*z
    assert np.all(i>0)
    return np.min(a),np.min(i/(height/2+abs(z)))

def extract(cache,case):
    stem=key(case)
    row=json.loads((cache/(stem+'.json')).read_text('utf8'))
    raw=gzip.open(cache/(stem+'.gz'),'rb').read()
    assert row['gcode_sha256']==sha(raw)
    _,w,h=SHAPES[row['shape']]
    reported=float(re.search(rb'total filament length .*? : ([\d.]+)',raw)[1])
    if row['shape']=='block':
        # Runtime and material transfer only, no mechanical scoring on this geometry.
        row['model_filament_mm']=round(reported,3)
        return row,None
    lines,by_role,n,k=strokes(raw)
    assert n==round(h/PITCH)
    length=sum(by_role.values())
    residual=reported-length
    row.update(model_filament_mm=round(reported,3),extra_mm=round(residual,4),
               paths_sha256=sha(lines.astype('<f8').tobytes()),sparse_layers=k,
               sparse_g=round(by_role[b'Sparse infill']*AREA*1.25e-3,5),
               wall_g=round((by_role[b'Outer wall']+by_role[b'Inner wall'])*AREA*1.25e-3,5))
    support_layer=lines[lines[:,5]==n-5]
    d99,dmax=support(support_layer)
    row.update(d99=round(d99,6),dmax=round(dmax,6))
    moments=sections(lines,h,w)
    for i,eta in enumerate([0,.5,1]):
        a,s=indices(moments,eta,h)
        row['A'+str(i)]=round(a,6)
        row['W'+str(i)]=round(s,6)
    return row,moments

def writecsv(path,rows):
    fields=dict.fromkeys(k for r in rows for k in r)
    with path.open('w',encoding='utf8',newline='') as stream:
        out=csv.DictWriter(stream,fieldnames=list(fields),lineterminator='\n')
        out.writeheader()
        out.writerows(rows)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--expanded',action='store_true')
    p.add_argument('--partial',action='store_true')
    p.add_argument('--refresh',action='store_true')
    args=p.parse_args()
    base=args.cache
    dest=base/'indices'
    dest.mkdir(exist_ok=True)
    rows=[]
    moments=[]
    start=time.monotonic()
    cases=list(design())
    if args.expanded:
        from extend import expanded
        cases.extend(expanded())
    for case in cases:
        name=key(case)
        if args.partial and not (base/(name+'.json')).is_file():continue
        f=dest/(name+'.json')
        if not f.exists() or args.refresh or json.loads(f.read_text('utf8'))[0].get('extractor')!=sha(Path(__file__).read_bytes()):
            try:
                row,m=extract(base,case)
            except Exception:
                print('Check',name,flush=True)
                raise
            row['extractor']=sha(Path(__file__).read_bytes())
            f.write_text(json.dumps([row,None if m is None else m.tolist()]),'utf8')
        row,m=json.loads(f.read_text('utf8'))
        assert row['gcode_sha256']==json.loads((base/(name+'.json')).read_text('utf8'))['gcode_sha256']
        rows.append(row)
        if m and case[4]==1:
            for ix,moment in enumerate(m):
                moments.append(dict(case=name,bin=ix,**{k:round(v,9) for k,v in zip(['V0','V1','V2','C0','C1','C2'],moment)}))
        if len(rows)%25==0:print(len(rows),round(time.monotonic()-start,1),flush=True)
    output=base if args.partial else EXPORT
    writecsv(output/'runs.csv',rows)
    writecsv(output/'moments.csv',moments)
    print('records',len(rows),'moments',len(moments))

if __name__=='__main__':
    main()
