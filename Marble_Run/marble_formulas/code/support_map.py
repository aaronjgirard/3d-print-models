#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Where a sliced formula piece gets slicer supports: reads the support moves in the
G-code, maps them back onto the track (mm along it from the inlet) and checks that
none is inside a post bore or inside the channel.

    PYTHONPATH=code python code/support_map.py --piece clover    --dir slice/marble_clover
    PYTHONPATH=code python code/support_map.py --piece butterfly --dir slice/marble_butterfly
'''
import argparse
import glob
import importlib
import json
import os

import numpy as np
from scipy.spatial import cKDTree

par = {
    'ri'      : 10.4,       # [mm] channel inside radius
    'ro'      : 12.4,       # [mm] channel outside radius
    'bore_r'  : 10.8,       # [mm] post bore radius
    'under'   : 16.0,       # [mm] plan reach from the channel axis counted as under the track
    'join'    : 15.0,       # [mm] gaps along the track shorter than this join two stretches
    'fil_d'   : 1.75,       # [mm] filament diameter
    'rho'     : 1.24,       # [g/cm3] PLA density
}
SUPPORT = ('Support', 'Support interface', 'Support transition')


def read_gcode(path):
    '''
    Extrusion moves of the G-code as segment midpoints.

    Returns:
        tuple: (n, 3) midpoints, (n,) extruded length [mm], (n,) feature type names, (n,) line length [mm]
    '''
    x = y = z = 0.0
    typ = ''
    pts, es, ts, ls = [], [], [], []
    for ln in open(path):
        if ln.startswith(';TYPE:'):
            typ = ln[6:].strip()
            continue
        if not ln.startswith(('G1 ', 'G0 ', 'G2 ', 'G3 ')):
            continue
        w = {k[0]: float(k[1:]) for k in ln.split(';')[0].split()[1:] if k[0] in 'XYZE'}
        nx, ny, nz = w.get('X', x), w.get('Y', y), w.get('Z', z)
        e = w.get('E', 0.0)
        if e > 0 and ('X' in w or 'Y' in w):
            pts.append(((x + nx) / 2, (y + ny) / 2, nz)); es.append(e); ts.append(typ); ls.append(np.hypot(nx - x, ny - y))
        x, y, z = nx, ny, nz
    return np.array(pts), np.array(es), np.array(ts), np.array(ls)


def contact(t, q, gap, h):
    '''
    Support moves with the piece straight over them: the piece's cross section one gap
    and half a layer above each support layer.

    Args:
        t   (Trimesh): placed piece
        q   (ndarray): (n, 3) support move midpoints
        gap (float):   [mm] support top z distance
        h   (float):   [mm] layer height

    Returns:
        ndarray: (n,) bool, True where the move is under the piece
    '''
    import shapely
    from shapely.ops import unary_union
    zs  = np.unique(np.round(q[:, 2], 3))
    sec = t.section_multiplane(plane_origin=[0, 0, 0], plane_normal=[0, 0, 1], heights=zs + gap + h / 2)
    hit = np.zeros(len(q), bool)
    for z, sc in zip(zs, sec):
        if sc is None:
            continue
        k = np.flatnonzero(np.abs(q[:, 2] - z) < 1e-3)
        hit[k] = shapely.contains_xy(unary_union(list(sc.polygons_full)), q[k, 0], q[k, 1])
    return hit


def stretches(s, gap):
    '''
    Runs of sorted arc lengths, split where two neighbours are more than gap apart.
    '''
    s = np.unique(np.round(s))
    if len(s) == 0:
        return []
    cut = np.where(np.diff(s) > gap)[0]
    lo = np.r_[s[0], s[cut + 1]]
    hi = np.r_[s[cut], s[-1]]
    return list(zip(lo, hi))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--piece', required=True)                         # clover or butterfly
    ap.add_argument('--dir'  , required=True)                         # slice folder from slice_prep.py
    ap.add_argument('--png'  , default=None)                          # top view, default <dir>/support_map.png
    a = ap.parse_args()

    b = importlib.import_module('formula_butterfly')
    if a.piece == 'clover':
        importlib.import_module('formula_clover')                     # sets b's numbers
    st  = b.stations()
    tf  = np.array(json.load(open(os.path.join(a.dir, 'place.json')))['tf'])
    sup = json.load(open(os.path.join(a.dir, 'supports.json')))

    ## track on the bed: floor line and channel axis
    fl  = (tf @ np.c_[st['p'], np.ones(len(st['p']))].T).T[:, :3]
    ax  = fl + (0, 0, par['ri'])
    s   = st['s']

    gc  = os.path.join(a.dir, 'out', 'plate_1.gcode')
    gc  = gc if os.path.exists(gc) else sorted(glob.glob(os.path.join(a.dir, '*.gcode')))[0]
    pts, es, ts, ls = read_gcode(gc)
    area = np.pi * (par['fil_d'] / 2) ** 2 / 1000 * par['rho']           # [g/mm] of filament
    is_s = np.isin(ts, SUPPORT)
    print('filament %.1f g, of it support %.1f g (%.0f%%): %s'
          % (es.sum() * area, es[is_s].sum() * area, 100 * es[is_s].sum() / es.sum(),
             ', '.join('%s %.1f g' % (k, es[ts == k].sum() * area) for k in SUPPORT if (ts == k).any())))
    q, qe = pts[is_s], es[is_s]

    ## where the trees touch the piece: line length and grams right under it
    cfg = {l.split(' = ')[0][2:]: l.split(' = ')[1].strip() for l in open(gc) if l.startswith('; ') and ' = ' in l}
    t   = __import__('trimesh').load(glob.glob(os.path.join(a.dir, 'stl', '*_0.stl'))[0])
    on  = contact(t, q, float(cfg['support_top_z_distance']), float(cfg['layer_height']))
    print('trees touching the piece: %.0f mm of line, %.2f g, in %d layers'
          % (ls[is_s][on].sum(), qe[on].sum() * area, len(np.unique(np.round(q[on, 2], 3)))))

    ## checks: no support in a post bore, none inside the channel
    for i, p in enumerate(sup['posts'], 1):
        r = np.hypot(q[:, 0] - p['xy'][0], q[:, 1] - p['xy'][1])
        ## at the post's own heights: under a post that starts in the air the tree is wanted
        up = q[:, 2] >= p['z'][0]
        print('post %d: support moves inside the bore %d, within %.1f mm of the axis %d'
              % (i, ((r < par['bore_r']) & up).sum(), sup['r'], ((r < sup['r']) & up).sum()))
    kd = cKDTree(ax)
    d, j = kd.query(q)
    inside = d < par['ri'] - 0.5
    print('support moves inside the channel: %d (%.2f g)' % (inside.sum(), qe[inside].sum() * area))

    ## each support move belongs to the lowest run of track over it
    k2 = cKDTree(fl[:, :2])
    run = np.full(len(q), -1)
    for n, (pq, near) in enumerate(zip(q, k2.query_ball_point(q[:, :2], par['under']))):
        near = [i for i in near if fl[i, 2] > pq[2] - 1.0]
        if near:
            run[n] = min(near, key=lambda i: fl[i, 2])
    held = run >= 0
    print('support moves under the track: %d of %d (%.1f g); elsewhere (posts, pillars, other): %.1f g'
          % (held.sum(), len(q), qe[held].sum() * area, qe[~held].sum() * area))
    print('track stretches held by trees (mm from the inlet end of the track, floor height, tallest tree):')
    for lo, hi in stretches(s[run[held]], par['join']):
        m = held & (s[np.clip(run, 0, None)] >= lo) & (s[np.clip(run, 0, None)] <= hi)
        zf = fl[run[m], 2]
        print('  %5.0f to %5.0f mm (%4.0f mm long): floor %5.1f to %5.1f mm, trees to %5.1f mm, %.1f g'
              % (lo, hi, hi - lo, zf.min(), zf.max(), q[m, 2].max(), qe[m].sum() * area))

    ## top view: piece outline from its walls, supports coloured by height
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axp = plt.subplots(figsize=(8, 8), dpi=150)
    w = np.isin(ts, ('Outer wall',)) & (pts[:, 2] > 0.3)
    axp.scatter(pts[w, 0], pts[w, 1], s=0.05, c='0.8', rasterized=True)
    axp.plot(fl[:, 0], fl[:, 1], c='0.4', lw=0.6)
    for v in range(0, int(s[-1]), 100):
        i = int(np.searchsorted(s, v))
        axp.annotate('%d' % v, fl[i, :2], fontsize=7, color='k')
    sc = axp.scatter(q[:, 0], q[:, 1], s=0.3, c=q[:, 2], cmap='viridis', rasterized=True)
    fig.colorbar(sc, ax=axp, shrink=0.7, label='support height [mm]')
    for p in sup['posts']:
        axp.add_patch(plt.Circle(p['xy'], par['bore_r'], fill=False, ec='r', lw=0.8))
    axp.set_aspect('equal'); axp.set_xlim(0, 220); axp.set_ylim(0, 220)
    axp.set_xlabel('bed x [mm]'); axp.set_ylabel('bed y [mm]')
    axp.set_title('%s: slicer supports (numbers: mm along the track from the inlet)' % a.piece)
    out = a.png or os.path.join(a.dir, 'support_map.png')
    fig.savefig(out, bbox_inches='tight')
    print(out)


if __name__ == '__main__':
    main()
