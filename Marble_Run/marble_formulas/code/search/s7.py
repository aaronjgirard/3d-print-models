## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
## two tubes tall, wider grid, count only clean crossings (35 deg or more)
import numpy as np, pickle
from multiprocessing import Pool
import s2
from roll import fine, roll
from s6 import xy, HI, LO, R
def clean(p):
    a=p[:-1]; b=p[1:]; d=b-a
    cr=lambda u,v:u[...,0]*v[...,1]-u[...,1]*v[...,0]
    hit=cr(d[:,None],a[None,:]-a[:,None])*cr(d[:,None],b[None,:]-a[:,None])<0
    hit=np.triu(hit&hit.T,3)
    i,j=np.nonzero(hit)
    if not len(i): return 0
    u=d/np.linalg.norm(d,axis=1)[:,None]
    ang=np.degrees(np.arcsin(np.clip(np.abs(cr(u[i],u[j])),0,1)))
    X=a[i][ang>=35]
    got=[]
    for x in X:
        if all(np.hypot(*(x-g))>20 for g in got): got.append(x)
    return len(got)
def pre(a):
    q,p1,p2,B,C=a
    if R-B-C<6: return None
    z=xy(q,p1,p2,B,C,300)
    if np.abs(z[:,1]).max()>100 or np.abs(z[:,0]).max()>108: return None
    n=clean(z)
    if n<3: return None
    s2.curve=lambda *x,**k: xy(q,p1,p2,B,C,3000)
    e=s2.evaluate(1,q,B,2,step=5.0)
    if not (e['ok_posts'] and e['sep']>=26 and e['turn']>=13 and e['slope']>=2.8): return None
    s2.curve=lambda *x,**k: xy(q,p1,p2,B,C)
    e=s2.evaluate(1,q,B,2,step=3.0)
    if not (e['ok_posts'] and e['sep']>=26 and e['turn']>=13 and e['slope']>=2.8): return None
    return (n,e['L'],q,p1,p2,B,C,e['slope'],e['turn'],e['sep'])
def test(g):
    ax=fine(xy(g[2],g[3],g[4],g[5],g[6]),HI,LO); worst=0
    for crr in (0.02,0.0,0.01,0.03):
        res,phi,v=roll(ax,crr,dt=2e-4)
        if not res.startswith('finishes'): return None
        worst=max(worst,phi)
        if worst>90: return None
    return g+(worst,)
jobs=[]
for q in (1,3,5):
    ps=[p for p in range(-17,18,2) if abs(p)!=q and np.gcd(abs(p),q)==1]
    for p1 in ps:
        for p2 in [p for p in range(-17,18,2) if abs(p)>q and p!=p1]:
            for B in range(8,82,4):
                for C in (-30,-24,-18,-13,-9,-5,5,9,13,18,24,30):
                    jobs.append((q,p1,p2,B,C))
if __name__=='__main__':
    print(len(jobs),flush=True)
    with Pool(2) as pool:
        cand=[g for g in pool.map(pre,jobs,chunksize=64) if g]
        print('geometry ok',len(cand),flush=True)
        cand.sort(key=lambda x:(-x[0],-x[7]))
        keep=[]; seen={}
        for g in cand:
            k=(g[2],g[3],g[4]); seen[k]=seen.get(k,0)+1
            if seen[k]<=3: keep.append(g)
        good=[g for g in pool.map(test,keep[:240],chunksize=2) if g]
    pickle.dump(good,open('good7.pkl','wb'))
    good.sort(key=lambda x:(-x[0],-x[7]))
    print(len(keep),len(good))
    for g in good[:15]: print('x %d L %.0f q %d p %d,%d B %d C %d slope %.1f turn %.1f sep %.1f wall %.0f'%g)
