## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
import io, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image
P=[('cardioid','1.  Cardioid: one post',r'$r(\theta)=a\,(1-\cos\theta),\quad a=60\ \mathrm{mm}$','Drops into any tube stack, two tubes tall.  Length $8a$.  Slope 6.5 deg.'),
   ('fermat','2.  Fermat spiral: two posts',r'$r(\theta)=\pm a\sqrt{\theta},\quad a=46\ \mathrm{mm}$','Posts 184.8 mm apart, same heights as the pretzel.  No crossings.'),
   ('galaxy','3.  Archimedes splitter: three posts',r'$r_{1,2}(\theta)=\pm R\,\theta/2\pi,\quad R=92.4\ \mathrm{mm}$','One inlet, two outlets 184.8 mm apart.  Shares a marble dump.')]
fig=plt.figure(figsize=(8,16.2),dpi=150); H=1/3
for i,(n,t,eq,sub) in enumerate(P):
    top=1-i*H
    fig.text(0.04,top-0.012,t,fontsize=19,weight='bold',va='top')
    fig.text(0.04,top-0.039,eq,fontsize=19,va='top')
    fig.text(0.04,top-0.068,sub,fontsize=10.8,va='top',color='#333333')
    a=fig.add_axes([0.0,top-H+0.006,0.70,0.23]); a.imshow(Image.open(n+'_iso.png'),interpolation='lanczos'); a.axis('off')
    b=fig.add_axes([0.70,top-H+0.045,0.29,0.145]); b.imshow(Image.open(n+'_top.png'),interpolation='lanczos'); b.axis('off'); b.set_title('from above',fontsize=10,color='#555555')
fig.savefig('marble_three_formulas.png',dpi=150)
