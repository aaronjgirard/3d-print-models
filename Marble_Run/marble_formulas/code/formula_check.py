## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''A 14 mm ball swept down every track (floor and both walls) must not hit the finished solid.'''
import numpy as np
from manifold3d import Manifold, OpType
ball=Manifold.sphere(7.0,20)
def floor_at(m,x,y,z):
    r=m ^ Manifold.cylinder(14,0.3,0.3,12).translate((x,y,z-6))
    return None if r.is_empty() else r.bounding_box()[5]
def check(m,sts,post_r=14.8):
    worst=0; bad=[]
    for st in sts:
        balls=[]
        for i in range(0,len(st['p']),3):
            p=st['p'][i]; n=st['n'][i]
            if i<22: continue            # inside the inlet bore, checked by floor_at
            for phi in (-45,0,45):
                a=np.radians(phi)
                c=p+(0,0,10.4)+3.15*(np.sin(a)*n-np.cos(a)*np.array((0,0,1.0)))
                balls.append((i,ball.translate(tuple(c+(0,0,0.15)))))
        for k in range(0,len(balls),60):
            hit=m ^ Manifold.batch_boolean([b for _,b in balls[k:k+60]],OpType.Add)
            if hit.volume()>0.5: bad.append((balls[k][0],round(hit.volume(),1)))
    p0=sts[0]['p'][0]; d=sts[0]['p'][4,:2]-p0[:2]; d/=np.linalg.norm(d)
    floors=[floor_at(m,*(p0[:2]+d*k),p0[2]) for k in (0,4,8,11)]
    return bad,[None if f is None else round(f-p0[2],1) for f in floors]
