## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
## every candidate must also pass the rolling test at four friction levels
import numpy as np
from multiprocessing import Pool
import s2
from roll import fine, roll
from search import resample, radius
R=92.4
def xy(B,k,C,n=12000):
    t=np.linspace(0,3*np.pi,n)
    z=(R-B-C)*np.exp(1j*t)+B*np.exp(-7j*t/3)+C*np.exp(1j*k*t/3)
    return np.c_[z.real,z.imag]
def job(a):
    B,k,C,N=a
    if R-B-C<10: return None
    s2.curve=lambda p,q,B_,n=12000: xy(B,k,C)
    e=s2.evaluate(-7,3,B,N,step=3.0)
    if not (e['ok_posts'] and e['sep']>=22 and e['turn']>=15 and 4.6<=e['slope']<=10): return None
    ax=fine(xy(B,k,C),N*47.3-25,17.2)
    worst=0; vm=0
    for crr in (0.02,0.0,0.01,0.04):
        res,phi,v=roll(ax,crr,dt=2e-4)
        if not res.startswith('finishes'): return None
        worst=max(worst,phi); vm=max(vm,v)
        if worst>90: return None
    return (e['L'],B,k,C,N,e['slope'],e['turn'],e['sep'],worst,vm)
jobs=[(B,k,C,N) for B in range(34,66,2) for k in range(-35,36,2) if abs(k)>7 for C in (-14,-11,-8,-6,-4,4,6,8,11,14) for N in (4,5)]
jobs+=[(B,9,0,N) for B in range(30,64,1) for N in (3,4,5)]
with Pool(2) as pool: good=[g for g in pool.map(job,jobs,chunksize=8) if g]
print(len(jobs),len(good))
good.sort(key=lambda x:-x[0]); seen=set()
for L,B,k,C,N,sl,tu,sep,w,v in good:
    if (k,C>0) in seen: continue
    seen.add((k,C>0))
    print('k %d/3 B %d C %d N %d L %.0f slope %.1f turn %.1f sep %.1f wall %.0f v %.2f'%(k,B,C,N,L,sl,tu,sep,w,v/1000))
    if len(seen)>24: break
