## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''Three formula pieces on the measured connector, channel and helpers from Marble_Run/src.'''
import sys, numpy as np, trimesh
import os
SRC=os.environ.get('MARBLE_SRC',os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','src'))   # the marble run's scripts
sys.path.insert(0,SRC)
from manifold3d import Manifold
import sweep
from parts import cyl, union, add_plug, Piece, POST_OD, POST_ID
from project import load_cfg
tr=dict(load_cfg()['refit']['track'])
sec=sweep.sections(tr)
PITCH=load_cfg()['tube_pitch']        # 47.3, his real tubes (parts.PITCH is the old 50)
HI, LO = 69.0, 17.2          # inlet and outlet sills, as on the pretzel
S = 184.8

def st_of(xy, lo=LO):
    '''Stations 1 mm apart, one slope from inside the first post to inside the last.'''
    s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy,axis=0),axis=1))]
    q=np.arange(0,s[-1],1.0)
    p=np.c_[np.interp(q,s,xy[:,0]),np.interp(q,s,xy[:,1])]
    d=np.gradient(p,axis=0); d/=np.linalg.norm(d,axis=1)[:,None]
    a,b=POST_ID/2, q[-1]-POST_ID/2
    z=HI+(lo-HI)*np.clip((q-a)/(b-a),0,1)
    d1=np.gradient(p,axis=0); d2=np.gradient(d1,axis=0)
    rad=sweep.bend(d1,d2)
    return dict(p=np.c_[p,z], n=np.c_[-d[:,1],d[:,0],0*z], s=q, rad=rad, slope=np.degrees(np.arctan((HI-lo)/(b-a))), L=b-a)

def cardioid(a=60.0):
    t=np.linspace(0,2*np.pi,6000)
    r=a*(1-np.cos(t))
    return [np.c_[r*np.cos(t),r*np.sin(t)]]

def fermat():
    '''r = +-a sqrt(theta), ends on the two post axes, rotated onto the x axis.'''
    R=S/2; a=46.0; T=(R/a)**2
    t=np.linspace(0,T,4000)
    r=a*np.sqrt(t)
    arm=np.c_[r*np.cos(t),r*np.sin(t)]
    xy=np.vstack([arm[::-1], -arm[1:]])
    c,s=np.cos(np.pi-T),np.sin(np.pi-T)
    return [xy@np.array([[c,s],[-s,c]])]

def galaxy():
    '''Two arms r = R theta / 2 pi, a half turn apart.'''
    R=S/2; u=np.linspace(0,1,6000)
    r=R*u; t=2*np.pi*u
    arm=np.c_[r*np.cos(t),r*np.sin(t)]
    return [arm,-arm]

def post(x,y,z0,levels,windows=(),floor=None,turn=0.0):
    '''A post levels tubes tall with its plug; turn (deg): the way the plug's gap faces (0: +x).'''
    pc=Piece()
    top=z0+levels*PITCH
    pc.solid.append(cyl(top-z0,POST_OD/2,0,0,z0))
    pc.cut.append(cyl(top-z0+0.02,POST_ID/2,0,0,z0-0.01))
    add_plug(pc,0,0,top)
    return pc.build().rotate((0,0,turn)).translate((x,y,0))

def slot_open(x,y,z,top,heading):
    '''
    The inlet post open all the way up over the channel, the way the marble leaves, so nothing closes round it at
    the exit from the tube: one straight slot as wide as the channel's opening, from the top of the channel's lips
    at the sill z up through wall, shoulder and plug, toward heading (deg). With the plug's gap turned the same way
    (post, turn) the plug is one C, as on the pretzel and the eight.
    '''
    from rounds import slot_cutter
    from parts import PLUG_LEN, PLUG_SLOT_R, SHOULDER
    ang=np.radians(tr['open']); ri=tr['r_in']
    zb=min(z+ri*(1+np.cos(ang)),top-SHOULDER-tr['lap'])
    return slot_cutter(0,POST_OD/2+1,0,zb,top+PLUG_LEN,2*ri*np.sin(ang),PLUG_SLOT_R).rotate((0,0,heading)).translate((x,y,0))

def floor_cone(x,y,z,heading=0.0,split=False):
    '''Floor in an inlet bore, falling to the sill at z toward heading (deg); split: a ridge shedding both ways.'''
    d=POST_ID
    if split:
        base=Manifold.cube((d,d,5.0),True).translate((0,0,z-2.5))
        roof=Manifold.hull(Manifold.cube((d,d,0.2),True).translate((0,0,z-0.1))
                           +Manifold.cube((0.6,d,0.2),True).translate((0,0,z+4.9)))
        w=base+roof
    else:
        w=Manifold.hull(Manifold.cube((0.2,d,8),False).translate((-d/2,-d/2,z-3))
                        +Manifold.cube((0.2,d,3),False).translate((d/2,-d/2,z-3)))
    return w.rotate((0,0,heading)).translate((x,y,0)) ^ cyl(20,d/2+0.3,x,y,z-6)

def heading(st):
    d=st['p'][4,:2]-st['p'][0,:2]
    return float(np.degrees(np.arctan2(d[1],d[0])))

def lead_in(xy, lead, join):
    '''
    The line with a straight start, as on every piece of the set with a tower that marbles drop into: from its
    first point, the inlet post's axis, straight for lead mm, through the wall, then one
    arc that touches the given line join mm along it, and the given line from there on. So the inlet floor, the
    window and the track are one line at the post.

    Returns:
        tuple: (points of the new line, radius of the arc, how far the arc turns in deg)
    '''
    s    = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    i    = int(np.searchsorted(s, join))
    o, q = xy[0], xy[i]
    t    = xy[i + 1] - xy[i - 1]; t = t / np.linalg.norm(t)
    left = lambda v: np.array((-v[1], v[0]))
    rot  = lambda a: np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])

    def arc(phi, sg):
        ## the lead points u; the arc turns sg * phi from u to t; its radius from the part of the gap along the chord
        u = rot(-sg * phi) @ t
        a = sg * (left(u) - left(t))
        b = q - o - lead * u
        return (a[0] * b[1] - a[1] * b[0]) / np.linalg.norm(a), (a @ b) / (a @ a), u

    best = None
    for sg in (1.0, -1.0):
        ph = np.linspace(0.02, 2.5, 500)
        f  = np.array([arc(x, sg)[0] for x in ph])
        for k in np.flatnonzero(np.sign(f[:-1]) != np.sign(f[1:])):
            lo, hi = ph[k], ph[k + 1]
            for _ in range(60):
                md = (lo + hi) / 2
                lo, hi = (md, hi) if np.sign(arc(md, sg)[0]) == np.sign(arc(lo, sg)[0]) else (lo, md)
            r, u = arc(lo, sg)[1:]
            if r > 0 and (best is None or lo < best[0]):
                best = (lo, sg, r, u)
    if best is None:
        raise ValueError(f'no arc joins a {lead} mm lead to the line {join} mm along it')
    phi, sg, r, u = best
    e    = o + lead * u
    ds   = float(np.median(np.diff(s)))
    ln   = o + np.outer(np.arange(0, lead, ds), u)
    a    = np.arange(0, phi, ds / r)
    ar   = e + r * (np.outer(np.sin(a), u) + sg * np.outer(1 - np.cos(a), left(u)))
    return np.vstack([ln, ar, xy[i:]]), float(r), float(np.degrees(phi))

def floor_trough(x, y, z, heading=0.0, rise=10.0, z0=None):
    '''
    Floor in an inlet bore as the Marble_Run pieces have it (drain.inlet): a trough of the channel's own round
    section, at z at the sill and rising rise mm toward the back, so it runs into the channel at the window with no
    step. heading (deg): the way it falls. z0 (mm): bottom of the post level the floor is in; the floor is then
    solid down to the top of that level's socket, for socket_cone() to hollow from below. Without z0 it is 3 mm
    thick at the sill and flat underneath.
    '''
    import drain
    z0=z-2.5-drain.SOCKET if z0 is None else z0
    fl=drain.inlet(dict(bridge=z-z0-drain.SOCKET,rise=rise),PITCH,z0,tr['r_in'])[2]
    return fl.rotate((0,0,heading)).translate((x,y,0))

def socket_cone(x, y, z0):
    '''
    What is cut from under an inlet floor, as on the eight, the whirl, the loop and trefoil_l: the socket of the
    post level whose bottom is z0, and over it a 45 deg cone up to a point. The floor's underside is then that cone:
    no flat ceiling across the bore, so no bridge and no support inside the post.
    '''
    import drain
    return cyl(drain.SOCKET+0.01,POST_ID/2,x,y,z0-0.01)+cyl(POST_ID/2,POST_ID/2,x,y,z0+drain.SOCKET,r2=0.0)

def ev(m):
    m.num_tri()
    return m

def build(name):
    paths={'cardioid':cardioid,'fermat':fermat,'galaxy':galaxy}[name]()
    sts=[st_of(p, 30.0 if name=="galaxy" else LO) for p in paths]
    if name=='cardioid':
        posts=[(0,0,0.0,2)]
    elif name=='fermat':
        posts=[(*paths[0][0],PITCH,1),(*paths[0][-1],0.0,1)]
    else:
        posts=[(0,0,PITCH,1),(*paths[0][-1],0.0,1),(*paths[1][-1],0.0,1)]
    body=union([post(*p) for p in posts])
    tube=union([sweep.sweep(sec['wall'],s,0,len(s['p'])-1,40)+sweep.sweep(sec['keel'],s,0,len(s['p'])-1,40) for s in sts])
    air=ev(union([sweep.sweep(sec['air'],s,0,len(s['p'])-1,40) for s in sts]))
    bores=union([cyl((p[3])*PITCH+9,POST_ID/2,p[0],p[1],p[2]-0.01) for p in posts])
    ## evaluate each step: left lazy, the booleans kept post wall across the channel
    a=ev(body-air); b=ev(ev(tube-air)-bores)
    out=ev(a+b)
    x,y=sts[0]['p'][0,:2]
    out=out+floor_cone(x,y,HI,heading(sts[0]),name=='galaxy')
    return out,sts,posts

def mesh(m):
    mm=m.to_mesh()
    return trimesh.Trimesh(np.array(mm.vert_properties)[:,:3],np.array(mm.tri_verts),process=False)

if __name__=='__main__':
    for n in ('cardioid','fermat','galaxy'):
        m,sts,posts=build(n)
        t=mesh(m); t.export(n+'.stl')
        ## bed fit over rotations
        v=t.vertices[:,:2]
        best=min((max(np.ptp(v@np.array([[np.cos(a),np.sin(a)],[-np.sin(a),np.cos(a)]]),axis=0)),a) for a in np.radians(np.arange(0,180,1)))
        a=best[1]; e=np.ptp(v@np.array([[np.cos(a),np.sin(a)],[-np.sin(a),np.cos(a)]]),axis=0)
        print(n,'track %.0f mm, slope %.2f deg'%(sts[0]['L'],sts[0]['slope']))
        ## turn radius outside posts, and closest approach of separate runs
        P=np.vstack([s['p'] for s in sts]); I=np.concatenate([np.full(len(s['p']),i) for i,s in enumerate(sts)])
        S_=np.concatenate([s['s'] for s in sts]); R=np.concatenate([s['rad'] for s in sts])
        out=np.all([np.linalg.norm(P[:,:2]-np.array(p[:2]),axis=1)>POST_OD/2 for p in posts],axis=0)
        print('  tightest turn outside posts %.1f mm'%R[out].min())
        d=np.linalg.norm(P[out,None,:2]-P[out][None,:,:2],axis=2)
        far=(np.abs(S_[out][:,None]-S_[out][None,:])>60)|(I[out][:,None]!=I[out][None,:])
        dz=np.abs(P[out,2][:,None]-P[out,2][None,:])
        bad=far&(d<24.8)&(dz<30)
        print('  runs closer than one channel width in plan and under 30 mm apart in height: %d pairs'%bad.sum(), ' min plan dist at same level', round(float(d[far&(dz<30)].min()),1))
        print('  bed: %.0f x %.0f mm at %d deg, height %.1f, bodies %d, watertight %s'%(e[0],e[1],np.degrees(a),t.extents[2],len(m.decompose()),t.is_watertight))
