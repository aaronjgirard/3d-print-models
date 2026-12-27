## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
import numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from s6 import xy
fig,a=plt.subplots(1,4,figsize=(16,4.5))
for ax,g in zip(a,((3,-5,-7,16,5),(5,-3,7,72,5),(3,-5,11,16,5),(5,-3,-11,72,5))):
    z=xy(*g); ax.plot(*z.T,lw=5); ax.plot([92.4,-92.4],[0,0],'ko',ms=12); ax.set_aspect('equal'); ax.axis('off'); ax.set_title(str(g))
plt.tight_layout(); plt.savefig('look8.png',dpi=80)
