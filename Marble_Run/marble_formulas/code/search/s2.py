## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''Epicycles z = A e^{it} + B e^{imt} from one post to the other, A + B = 92.4, t from 0 to q pi.'''
import numpy as np
from fractions import Fraction
from search import resample, radius, PITCH, POST
R=92.4
def curve(p,q,B,n=12000):
    t=np.linspace(0,q*np.pi,n); A=R-B
    z=A*np.exp(1j*t)+B*np.exp(1j*p/q*t)
    return np.c_[z.real,z.imag]
def evaluate(p,q,B,N,step=4.0):
    xy=curve(p,q,B)
    P,s,_=resample(xy,step)
    L=s[-1]-2*POST*0.9
    hi=N*PITCH-25.0; tan=(hi-17.2)/L
    z=hi-tan*np.clip(s-POST*0.9,0,L)
    ins=np.hypot(P[:,0]-R,P[:,1]); outs=np.hypot(P[:,0]+R,P[:,1])
    out=(ins>POST)&(outs>POST)
    turn=radius(P)[3:-3][out[3:-3]].min()
    d=np.hypot(P[:,None,0]-P[None,:,0],P[:,None,1]-P[None,:,1])
    far=(np.abs(s[:,None]-s[None,:])>55)&out[:,None]&out[None,:]
    near=far&(d<23.0)
    dz=np.abs(z[:,None]-z[None,:])
    sep=dz[near].min() if near.any() else 999.0
    ## the inlet stack stands the full height, the outlet post only one tube
    hitin=((ins<26)&(s>60)).any()
    hitout=((outs<26)&(s<s[-1]-60)&(z<PITCH+14)).any()
    return dict(L=L,slope=np.degrees(np.arctan(tan)),turn=turn,sep=sep,ok_posts=not(hitin or hitout))
if __name__=='__main__':
    good=[]; done=set()
    for q in (1,3,5):
        for p in range(-23,24,2):
            f=Fraction(p,q)
            if f.denominator!=q or abs(f)<=1: continue
            T=(3,) if q==1 else (q,)
            for B in range(10,56,2):
                for N in (3,4,5):
                    e=evaluate(p*(3 if q==1 else 1),(3 if q==1 else q),B,N) if False else None
                    qq=q
                    if q==1:
                        continue
                    if abs(p/q)*B<=R-B: continue   # must actually loop
                    e=evaluate(p,q,B,N)
                    if e['ok_posts'] and e['sep']>=22 and e['turn']>=15 and 4.6<=e['slope']<=10:
                        good.append((e['L'],p,q,B,N,e))
    print(len(good))
    good.sort(key=lambda x:-x[0])
    seen=set()
    for L,p,q,B,N,e in good:
        if (p,q) in seen: continue
        seen.add((p,q))
        print('m %d/%d B %d N %d L %.0f slope %.1f turn %.1f sep %.1f'%(p,q,B,N,L,e['slope'],e['turn'],e['sep']))
