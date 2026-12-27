## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
## two tubes tall: which epicycles still roll and cross with room to spare
import numpy as np, itertools
from multiprocessing import Pool
import s2
from roll import fine, roll
R=92.4; HI=2*47.3-25; LO=17.2
def xy(q,p1,p2,B,C,n=12000):
    t=np.linspace(0,q*np.pi,n)
    z=(R-B-C)*np.exp(1j*t)+B*np.exp(1j*p1/q*t)+C*np.exp(1j*p2/q*t)
    return np.c_[z.real,z.imag]
def crossings(p):
    a=p[:-1]; b=p[1:]; d=b-a
    def cr(u,v): return u[...,0]*v[...,1]-u[...,1]*v[...,0]
    s1=cr(d[:,None],a[None,:]-a[:,None]); s2_=cr(d[:,None],b[None,:]-a[:,None])
    hit=(s1*s2_<0); hit=hit&hit.T
    return int(np.triu(hit,3).sum())
def job(a):
    q,p1,p2,B,C=a
    if R-B-C<8: return None
    s2.curve=lambda *x,**k: xy(q,p1,p2,B,C)
    e=s2.evaluate(1,q,B,2,step=3.0)
    if not (e['ok_posts'] and e['sep']>=22 and e['turn']>=14 and e['slope']>=3.0): return None
    ax=fine(xy(q,p1,p2,B,C),HI,LO); worst=0
    for crr in (0.02,0.0,0.01,0.03):
        res,phi,v=roll(ax,crr,dt=2e-4)
        if not res.startswith('finishes'): return None
        worst=max(worst,phi)
        if worst>90: return None
    pl=xy(q,p1,p2,B,C,500)
    return (crossings(pl),e['L'],q,p1,p2,B,C,e['slope'],e['turn'],e['sep'],worst)
jobs=[]
for q in (1,3,5):
    ps=[p for p in range(-19,20,2) if abs(p)!=q]
    for p1 in ps:
        if np.gcd(abs(p1),q)!=1: continue
        for B in range(14,80,3):
            jobs.append((q,p1,p1,B,0))
            if q<5:
                for p2 in ps[::1]:
                    if p2!=p1 and abs(p2)>q:
                        for C in (-20,-12,-7,7,12,20):
                            if B%2==0: jobs.append((q,p1,p2,B,C))
if __name__=='__main__':
    print(len(jobs))
    with Pool(2) as pool: good=[g for g in pool.map(job,jobs,chunksize=16) if g]
    good.sort(key=lambda x:(-x[0],-x[1]))
    import pickle; pickle.dump(good,open('good6.pkl','wb'))
    print(len(good)); seen=set()
    for g in good:
        if (g[2],g[3],g[4]) in seen: continue
        seen.add((g[2],g[3],g[4]))
        print('x %d L %.0f q %d p %d,%d B %d C %d slope %.1f turn %.1f sep %.1f wall %.0f'%g)
        if len(seen)>=20: break
