#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Crossings of a formula piece: at every place the track passes over itself, the upper run's
floor must be whole under the marble, and the marble on the lower run needs room overhead.
Builds the piece, then reports per crossing the floors apart, the solid in a cup under a
resting marble on the upper run (against open track), open floor points, and the room from
the marble on the lower run to the first solid straight up and 45 deg up either side.

    PYTHONPATH=code python code/crossing_check.py --piece butterfly
    PYTHONPATH=code python code/crossing_check.py --piece clover
'''
import argparse
import importlib

import numpy as np
from manifold3d import Manifold
from scipy.spatial import cKDTree

par = {
    'rm'      : 7.25,       # [mm] marble radius
    'ri'      : 10.4,       # [mm] channel inside radius
    'near'    : 3.0,        # [mm] plan distance for two stations over each other
    'apart'   : 60.0,       # [mm] least length between them along the track
    'cup_in'  : 7.4,        # [mm] cup inner radius about a resting marble
    'cup_out' : 9.6,        # [mm] cup outer radius
    'probe'   : 15,         # [mm] probe the upper floor this far either side along
}


def crossings(st):
    '''
    (floors apart, upper station, lower station) at each place the track passes over itself.
    '''
    p, s = st['p'], st['s']
    out = []
    for i, j in cKDTree(p[:, :2]).query_pairs(par['near']):
        if abs(s[i] - s[j]) > par['apart']:
            up, lo = (i, j) if p[i, 2] > p[j, 2] else (j, i)
            out.append((abs(p[i, 2] - p[j, 2]), up, lo))
    out.sort()
    got = []
    for dz, up, lo in out:
        if all(abs(up - u) > 30 or abs(lo - l) > 30 for _, u, l in got):
            got.append((dz, up, lo))
    return sorted(got, key=lambda t: t[1])


def room(t, c, d):
    '''
    [mm] from point c along unit d to the first surface of mesh t, 99 when none.
    '''
    hit, _, _ = t.ray.intersects_location([c], [d])
    return float(np.min(np.linalg.norm(hit - c, axis=1))) if len(hit) else 99.0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--piece', required=True)                         # clover or butterfly
    a = ap.parse_args()

    b = importlib.import_module('formula_butterfly')
    if a.piece == 'clover':
        importlib.import_module('formula_clover')                     # sets b's numbers
    m, st, feet = b.build()
    p, n = st['p'], st['n']
    t = importlib.import_module('formula_trio').mesh(m)

    cup0 = ((Manifold.sphere(par['cup_out'], 48) - Manifold.sphere(par['cup_in'], 48))
            ^ Manifold.cube((30, 30, 15), True).translate((0, 0, -7.5)))
    cup = lambda i: (m ^ cup0.translate(tuple(p[i] + (0, 0, par['rm'])))).volume()
    ref = np.median([cup(i) for i in range(200, len(p) - 100, 97)])
    col = Manifold.cylinder(2.8, 0.3, 0.3, 12)
    print('%s: open track, solid in the cup under a resting marble %.0f mm3' % (a.piece, ref))
    print(' upper  lower  apart | upper floor: cup  open points | lower marble, room: up  45 left  45 right')
    for dz, up, lo in crossings(st):
        v = min(cup(i) for i in range(up - 6, up + 7, 3))
        holes = 0
        for k in range(-par['probe'], par['probe'] + 1):
            i = up + k
            for u in np.arange(-9, 9.5, 1.0):
                zf = p[i, 2] + par['ri'] - np.sqrt(par['ri'] ** 2 - u ** 2)
                xy = p[i, :2] + u * n[i, :2]
                holes += (m ^ col.translate((xy[0], xy[1], zf - 2.5))).is_empty()
        ## marble resting on the lower run, its centre rm over the floor
        c = p[lo] + (0, 0, par['rm'])
        up_ = room(t, c, np.array((0, 0, 1.0))) - par['rm']
        l45 = room(t, c, (n[lo] + (0, 0, 1)) / np.sqrt(2)) - par['rm']
        r45 = room(t, c, (-n[lo] + (0, 0, 1)) / np.sqrt(2)) - par['rm']
        print('%6d %6d %6.1f |              %4.0f%%  %4d       |                  %4.1f  %4.1f     %4.1f'
              % (up, lo, dz, 100 * v / ref, holes, up_, l45, r45))


if __name__ == '__main__':
    main()
