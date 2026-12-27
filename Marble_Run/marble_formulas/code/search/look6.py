## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
import pickle, numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from s6 import xy
good=pickle.load(open('good6.pkl','rb'))
pick=[]; seen=[]
for g in good:
    z=xy(g[2],g[3],g[4],g[5],g[6],600)
    zz=np.c_[z[:,0],np.abs(z[:,1])]
    if all(np.abs(zz-s).max()>18 for s in seen):
        seen.append(zz); pick.append(g)
    if len(pick)>=10: break
fig,a=plt.subplots(2,5,figsize=(16,7))
for ax,g in zip(a.flat,pick):
    z=xy(g[2],g[3],g[4],g[5],g[6])
    ax.plot(*z.T,lw=5); ax.plot([92.4,-92.4],[0,0],'ko',ms=12); ax.set_aspect('equal'); ax.axis('off')
    ax.set_title('x%d L%.0f q%d %d,%d B%d C%d s%.1f'%g[:8],fontsize=9)
plt.tight_layout(); plt.savefig('look6.png',dpi=80)
