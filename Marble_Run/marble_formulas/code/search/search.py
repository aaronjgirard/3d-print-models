## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''Search epicycle tracks z = A e^{it} + B e^{imt} on a central post for ones a marble can run.'''
import numpy as np
PITCH=47.3; POST=14.8; TUBEW=12.4
def herm(p0,v0,p1,v1,n=600):
    u=np.linspace(0,1,n)[:,None]
    return (2*u**3-3*u**2+1)*p0+(u**3-2*u**2+u)*v0+(-2*u**3+3*u**2)*p1+(u**3-u**2)*v1
def path(m,A,B,k0=1.0,k1=1.0,ph=0.0):
    t=np.linspace(0,2*np.pi,8000)
    z=A*np.exp(1j*t)+B*np.exp(1j*m*t)
    xy=np.c_[z.real,z.imag]
    R=A+B
    P=np.array((R,0.0)); O=np.zeros(2); up=np.array((0.0,1.0))
    ## leave the post heading -y, a half turn out to the rim; and the mirror of it back in
    lin =herm(O,np.array((0.0,-1.0))*R*1.6*k0,P,up*R*1.6*k1)
    lout=herm(P,up*R*1.6*k1,O,np.array((0.0,-1.0))*R*1.6*k0)
    return np.vstack([lin,xy[1:],lout[1:]]), len(lin), len(xy)
def resample(xy,step):
    s=np.r_[0,np.cumsum(np.hypot(*np.diff(xy,axis=0).T))]
    q=np.arange(0,s[-1],step)
    return np.c_[np.interp(q,s,xy[:,0]),np.interp(q,s,xy[:,1])],q,s
def radius(p):
    d1=np.gradient(p,axis=0); d2=np.gradient(d1,axis=0)
    return (d1**2).sum(1)**1.5/np.maximum(np.abs(d1[:,0]*d2[:,1]-d1[:,1]*d2[:,0]),1e-9)
def evaluate(m,A,B,N,k0=1.0,k1=1.0,step=3.0,full=False):
    xy,_,_=path(m,A,B,k0,k1)
    p,q,_=resample(xy,step)
    L=q[-1]-2*POST*0.9
    drop=(N*PITCH-25.0)-17.2
    tan=drop/L
    r=np.hypot(*p.T)
    z=(N*PITCH-25.0)-tan*np.clip(q-POST*0.9,0,L)
    out=r>POST
    rad=radius(p)[2:-2][out[2:-2]].min()
    d=np.hypot(p[:,None,0]-p[None,:,0],p[:,None,1]-p[None,:,1])
    far=(np.abs(q[:,None]-q[None,:])>55)&out[:,None]&out[None,:]
    dz=np.abs(z[:,None]-z[None,:])
    near=far&(d<2*TUBEW-1.0)
    sep=dz[near].min() if near.any() else 999.0
    ## the loop part must stay clear of the column
    s2=np.r_[0,np.cumsum(np.hypot(*np.diff(xy,axis=0).T))]
    core=abs(A-B)
    cross=0
    if full:
        a=p[:-1]; b=p[1:]; e=b-a
        def cr(u,v): return u[...,0]*v[...,1]-u[...,1]*v[...,0]
        W=a[None,:,:]-a[:,None,:]
        den=cr(e[:,None,:],e[None,:,:])
        den[np.abs(den)<1e-12]=1e-12
        s_=cr(W,e[None,:,:])/den; t_=cr(W,e[:,None,:])/den
        hit=(s_>=0)&(s_<1)&(t_>=0)&(t_<1)
        cross=int(np.triu(hit,8).sum())
    return dict(L=L,slope=np.degrees(np.arctan(tan)),turn=rad,sep=sep,core=core,cross=cross,R=A+B)
if __name__=='__main__':
    good=[]
    for m in (-7,-6,-5,-4,-3,4,5,6,7,8,9,10):
        for A in range(34,76,3):
            for B in range(14,57,2):
                if A+B>92 or A+B<70 or abs(A-B)<27.5 or abs(m)*B<=A: continue
                for N in (3,4,5):
                    e=evaluate(m,A,B,N,step=4.0)
                    if e['sep']>=22 and e['turn']>=15 and 4.6<=e['slope']<=9.5:
                        good.append((m,A,B,N,e))
    print(len(good))
    for N in (3,4,5):
        g=[x for x in good if x[3]==N]
        g.sort(key=lambda x:-x[4]['L'])
        seen=set()
        for m,A,B,_,e in g:
            if m in seen: continue
            seen.add(m)
            f=evaluate(m,A,B,N,full=True,step=4.0)
            print('N',N,'m',m,'A',A,'B',B,'L %.0f slope %.1f turn %.1f sep %.1f cross %d'%(f['L'],f['slope'],f['turn'],f['sep'],f['cross']))
