## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
import os, subprocess, ctypes as C, numpy as np, trimesh
from PIL import Image, ImageDraw
import formula_trio as c
from project import stl_path
here=os.path.dirname(os.path.abspath(__file__))
if not os.path.exists(here+'/ras.so'):
    subprocess.check_call(['gcc','-O3','-shared','-fPIC',here+'/ras.c','-o',here+'/ras.so','-lm'])
lib=C.CDLL(here+'/ras.so')
TUBE=trimesh.load(stl_path('tube_1_v2'))
print('tube bounds',TUBE.bounds.tolist())
def tube_at(x,y,z0):
    t=TUBE.copy(); b=t.bounds
    ## axis of the post: centre of the bounds in plan (the plug is concentric)
    t.apply_translation((x-(b[0,0]+b[1,0])/2, y-(b[0,1]+b[1,1])/2, z0-b[0,2])); return t
def marbles(sts,every=75,start=45):
    out=[]
    for st in sts:
        for i in range(start,len(st['p'])-25,every):
            s=trimesh.creation.icosphere(3,7.25); s.apply_translation(st['p'][i]+(0,0,7.25)); out.append(s)
    return out
PIECE=(0.36,0.40,0.72); GREY=(0.80,0.80,0.82); MARB=(0.55,0.90,0.95)
def shot(items,az,el,W,H,ss=2):
    a,e=np.radians(az),np.radians(el)
    fwd=np.array((np.cos(e)*np.cos(a),np.cos(e)*np.sin(a),np.sin(e)))  # toward the eye
    rt=np.array((-np.sin(a),np.cos(a),0.0)); up=np.cross(fwd,rt)
    B=np.stack([rt,up,fwd])
    allv=np.vstack([m.vertices for m,_ in items])@B.T
    lo,hi=allv.min(0),allv.max(0)
    w,h=W*ss,H*ss
    k=min(w*0.95/(hi[0]-lo[0]),h*0.95/(hi[1]-lo[1])); mid=(lo+hi)/2
    V=[];Cc=[]
    L=np.array((0.35,0.45,0.82)); L=L/np.linalg.norm(L)   # light in camera frame
    for m,col in items:
        p=m.triangles.reshape(-1,3)@B.T
        sx=(p[:,0]-mid[0])*k+w/2; sy=h/2-(p[:,1]-mid[1])*k
        V.append(np.c_[sx,sy,p[:,2]].reshape(-1,9))
        n=m.face_normals@B.T
        sh=0.34+0.66*np.clip(n@L,0,1)
        hh=L+np.array((0,0,1)); hh/=np.linalg.norm(hh)
        sp=0.18*np.clip(n@hh,0,1)**30
        Cc.append(np.clip(np.outer(sh,col)+sp[:,None],0,1))
    V=np.ascontiguousarray(np.vstack(V)); Cc=np.ascontiguousarray(np.vstack(Cc),dtype=np.float32)
    img=np.full((h,w,3),255,np.uint8); zb=np.full((h,w),-1e18,np.float32)
    lib.ras(V.ctypes.data_as(C.c_void_p),Cc.ctypes.data_as(C.c_void_p),len(V),w,h,img.ctypes.data_as(C.c_void_p),zb.ctypes.data_as(C.c_void_p))
    return Image.fromarray(img).resize((W,H),Image.LANCZOS)
def scene(name):
    m,sts,posts=c.build(name)
    items=[(c.mesh(m),PIECE)]
    for x,y,z0,lv in posts:
        if z0>0: items.append((tube_at(x,y,0.0),GREY))
    if name=='cardioid':
        items+= [(tube_at(0,0,-c.PITCH),GREY),(tube_at(0,0,2*c.PITCH),GREY)]
    items+=[(s,MARB) for s in marbles(sts)]
    return m,sts,posts,items
if __name__=='__main__':
    for n,az in (('cardioid',-60),('fermat',-70),('galaxy',-70)):
        m,sts,posts,items=scene(n)
        shot(items,az,36,1200,820).save(n+'_iso.png')
        shot([i for i in items if i[1]!=GREY],-90,89.9,520,520).save(n+'_top.png')
        print(n,[(round(s['L']),round(float(s['slope']),1)) for s in sts])
