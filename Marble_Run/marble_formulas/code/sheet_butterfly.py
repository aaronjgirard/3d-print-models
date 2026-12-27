## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
import numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
import formula_butterfly as b, render as r, formula_trio as c
m, st, feet = b.build()
P = c.mesh(m)
balls = [(s, r.MARB) for s in r.marbles([st], every=105, start=55)]
iso = r.shot([(P, r.PIECE)] + balls, -68, 30, 1300, 1150)
top = r.shot([(P, r.PIECE)] + balls, -90, 89.9, 800, 800)
front = r.shot([(P, r.PIECE)] + balls, -90, 8, 800, 620)
fig = plt.figure(figsize=(10.8, 13.2), dpi=150)
def put(img, box):
    a = fig.add_axes(box); a.imshow(img); a.axis('off')
fig.text(.5, .975, 'The Butterfly', ha='center', fontsize=26)
fig.text(.5, .945, r'$z(t)=46.4\,e^{it}+60\,e^{-7it/3}-14\,e^{-11it/3},\quad 0\leq t\leq 3\pi$', ha='center', fontsize=18)
fig.text(.5, .918, '1.38 m of track, 4.2° slope, three tubes tall, five tunnels, one marble path from post to post', ha='center', fontsize=12)
put(iso, [0.02, 0.37, 0.96, 0.54])
put(top, [0.01, 0.01, 0.52, 0.35])
put(front, [0.53, 0.04, 0.46, 0.29])
fig.savefig('marble_butterfly.png', facecolor='white')
