## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''One marble (14.5 mm) rolling in the round channel: a screening model, not a full physics check.'''
import numpy as np, json, os
from scipy.spatial import cKDTree
RI, RM = 10.4, 7.25
def fine(xy, hi, lo, end=13.3):
    s=np.r_[0,np.cumsum(np.hypot(*np.diff(xy,axis=0).T))]
    q=np.arange(0,s[-1],0.25)
    z=hi+(lo-hi)*np.clip((q-end)/(q[-1]-2*end),0,1)
    return np.c_[np.interp(q,s,xy[:,0]),np.interp(q,s,xy[:,1]),z+RI]
def roll(ax, crr, v0=50.0, dt=1e-4):
    T=np.gradient(ax,axis=0); T/=np.linalg.norm(T,axis=1)[:,None]
    rho=RI-RM; g=np.array((0,0,-9810.0)); un=np.array((0,0,-1.0))
    i=60; x=ax[i]+(0,0,-rho); v=T[i]*v0; mphi=0; vmax=0
    for n in range(int(20/dt)):
        sp=np.linalg.norm(v)
        gn=(g@un)*un; a=gn+(g-gn)*5/7 - (crr*9810)*v/max(sp,1e-9)
        v=v+a*dt; x=x+v*dt
        j0,j1=max(i-20,0),min(i+60,len(ax))
        i=j0+int(np.argmin(((ax[j0:j1]-x)**2).sum(1)))
        d=x-ax[i]; t=T[i]; along=d@t; u=d-along*t; r=np.linalg.norm(u)
        if r>rho:
            un=u/r; phi=np.degrees(np.arccos(np.clip(-un[2],-1,1)))
            if phi>115: return 'FLIES OUT at %.0f mm'%(i*0.25), mphi, max(vmax,sp)
            mphi=max(mphi,phi)
            x=ax[i]+along*t+un*rho
            vn=v@un
            if vn>0: v=v-vn*un
        vmax=max(vmax,sp)
        if i>len(ax)-60: return 'finishes in %.1f s'%(n*dt), mphi, vmax
        if sp<5 and n*dt>0.5 and v@T[i]<=0: return 'stalls at %.0f mm'%(i*0.25), mphi, vmax
    return 'timeout',mphi,vmax
def crazy_xy(B=60,C=-11,k=-21):
    t=np.linspace(0,3*np.pi,20000)
    z=(92.4-B-C)*np.exp(1j*t)+B*np.exp(-7j*t/3)+C*np.exp(1j*k*t/3)
    return np.c_[z.real,z.imag]
def pretzel_xy():
    c=json.load(open(os.path.join(os.environ.get('MARBLE_SRC',os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','src')),'..','config','project.json')))
    tk=c['refit']['pieces']['liss_pretzel']['track']; t=np.linspace(0,1,20000)
    k=2*np.pi*np.arange(1,6); sn=np.sin(np.outer(t,k))
    return sn@np.c_[tk['along'],tk['across']]+np.c_[184.8*t,0*t]
if __name__=='__main__':
    ## the pretzel is the yardstick for the two new pieces
    import formula_butterfly as b
    cases=[('pretzel',fine(pretzel_xy(),17.2+56.7,17.2)),('butterfly',fine(b.xy(),b.HI,b.LO))]
    import formula_clover                        # overrides b's numbers, so it comes second
    cases.append(('clover',fine(b.xy(),b.HI,b.LO)))
    for name,ax in cases:
        for crr in (0.0,0.01,0.02,0.04):
            res,phi,v=roll(ax,crr)
            print(name,'crr',crr,res,'| highest wall angle %.0f deg, top speed %.2f m/s'%(phi,v/1000),flush=True)
