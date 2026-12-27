## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
import numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
import formula_clover as t, render as r, formula_trio as c
m, st, feet = t.b.build()
P = c.mesh(m)
balls = [(s, r.MARB) for s in r.marbles([st], every=105, start=55)]
iso = r.shot([(P, r.PIECE)] + balls, -68, 36, 1300, 900)
top = r.shot([(P, r.PIECE)] + balls, -90, 89.9, 800, 700)
front = r.shot([(P, r.PIECE)] + balls, -90, 8, 800, 500)
fig = plt.figure(figsize=(10.8, 11.4), dpi=150)
def put(img, box):
    a = fig.add_axes(box); a.imshow(img); a.axis('off')
fig.text(.5, .972, 'The Clover (two tubes tall)', ha='center', fontsize=26)
fig.text(.5, .940, r'$z(t)=76.4\,e^{it}+14\,e^{-5it/3}+2\,e^{11it/3},\quad 0\leq t\leq 3\pi$', ha='center', fontsize=18)
fig.text(.5, .912, '0.72 m of track, 4.2° slope, three crossings', ha='center', fontsize=12)
put(iso, [0.02, 0.39, 0.96, 0.51])
put(top, [0.01, 0.01, 0.52, 0.37])
put(front, [0.53, 0.04, 0.46, 0.30])
fig.savefig('marble_clover.png', facecolor='white')
