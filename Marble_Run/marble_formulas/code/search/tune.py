## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
## nudge B and C for the gentlest ride across friction values
import numpy as np, pickle
from multiprocessing import Pool
import s2
from roll import fine, roll
from s6 import xy, HI, LO
FR=(0.0,0.005,0.01,0.015,0.02,0.03,0.04)
def job(g):
    q,p1,p2,B,C=g
    s2.curve=lambda *x,**k: xy(*g)
    e=s2.evaluate(1,q,B,2,step=3.0)
    if not (e['ok_posts'] and e['sep']>=26 and e['turn']>=14 and e['slope']>=3.0): return None
    ax=fine(xy(*g),HI,LO); worst=0; t=0
    for c in FR:
        res,phi,v=roll(ax,c,dt=2e-4)
        if not res.startswith('finishes'): return None
        worst=max(worst,phi)
        if worst>100: return None
    return (worst,g,e)
jobs=[(q,p1,p2,B,C) for q,p1,p2,b0 in ((3,-5,-7,16),(5,-3,7,72),(3,-5,11,16)) for B in np.arange(b0-8,b0+9,2) for C in np.arange(2,10.5,1.0)]
if __name__=='__main__':
    with Pool(2) as pool: good=[g for g in pool.map(job,jobs,chunksize=2) if g]
    good.sort(key=lambda x:x[0]); pickle.dump(good,open('tune.pkl','wb'))
    print(len(jobs),len(good))
    for w,g,e in good[:14]: print(round(float(w)), tuple(float(v) for v in g), {k:round(float(v),1) for k,v in e.items()})
