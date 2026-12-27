#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Trefoil ("knot" in config/project.json): an overhand knot tied in the track between two posts
at the long span. One round channel (the "refit.track" section) runs along the shadow of a
trefoil, falling at one slope from the inlet post (one level up) to the outlet post (on the
ground), and passes over itself three times.

A marble track only goes downhill, so at every crossing the part met first is the upper one:
a descending diagram, which is always the unknot. Only the shadow is the trefoil.

The line, with t from 0 at the inlet post axis to 1 at the outlet post axis and S the span,

    x = S t + sum_k a_k sin(pi k t),     y = sum_k b_k sin(pi k t),

is fitted once to the polynomial long trefoil x = u^3 - 3u, y = u^4 - 4u^2 scaled to the span,
while turning no tighter than fit.radius, and kept in the config:

    python src/knot.py --fit

Inlet post axis at (0, 0), outlet post axis at (S, 0), z = 0 at the bottom of the outlet post.

Usage:
    python src/knot.py [--fit] [--name trefoil_l] [--out DIR] [--png]
'''
import argparse
import json
import os
import re
import sys

import numpy as np
import trimesh
from manifold3d import Manifold
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts import cyl, union, add_plug, POST_OD, POST_ID, PLUG_LEN, PLUG_SLOT_R, SOCKET, SHOULDER
from rounds import slot_cutter
from sweep import sections, sweep, loft, tunnels, collar
from drain import inlet, export
from project import load_cfg, piece_dir, prev_dir
import blunt
import entry

R_POST, R_BORE = POST_OD / 2, POST_ID / 2


def line(kn, span, t):
    '''
    Centreline in the frame of the two posts, and its first and second derivatives in t.
    '''
    a, b = np.asarray(kn['along'], float), np.asarray(kn['across'], float)
    k    = np.pi * np.arange(1, len(a) + 1)
    sn   = np.sin(np.outer(t, k))
    cs   = np.cos(np.outer(t, k))
    p    = np.c_[span * t + sn @ a, sn @ b]
    d1   = np.c_[span + (cs * k) @ a, (cs * k) @ b]
    d2   = np.c_[-(sn * k ** 2) @ a, -(sn * k ** 2) @ b]
    return p, d1, d2


def bend(d1, d2):
    return (d1 ** 2).sum(axis=1) ** 1.5 / np.maximum(np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]), 1e-9)


def stations(kn, span, step, fine=40001):
    '''
    Points of the centreline step mm apart: xy, unit vectors across (nrm), length s, turn radius rad.
    '''
    t  = np.linspace(0, 1, fine)
    p  = line(kn, span, t)[0]
    ln = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    s  = np.arange(0, ln[-1], step)
    p, d1, d2 = line(kn, span, np.interp(s, ln, t))
    tg = d1 / np.linalg.norm(d1, axis=1)[:, None]
    return dict(xy=p, nrm=np.c_[-tg[:, 1], tg[:, 0]], tg=tg, s=s, rad=bend(d1, d2))


def fit(kn, span):
    '''
    Sine coefficients of the line, from the polynomial long trefoil scaled to the span and depth.
    '''
    f   = kn['fit']
    K   = f['terms']
    u   = np.linspace(-f['T'], f['T'], 4001)
    c   = np.c_[u ** 3 - 3 * u, u ** 4 - 4 * u ** 2]
    c   = c - c[[0, -1]].mean(axis=0)
    c   = c * (span / np.ptp(c[[0, -1], 0]), f['depth']) + (span / 2, 0)
    ln  = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    t   = np.linspace(0, 1, 801)
    tx  = np.c_[np.interp(t, ln / ln[-1], c[:, 0]), np.interp(t, ln / ln[-1], c[:, 1])]
    cf  = lambda q: dict(along=q[:K], across=q[K:])

    def res(q, w):
        p, d1, d2 = line(cf(q), span, t)
        return np.r_[(p - tx).ravel(), w * np.maximum(f['radius'] - bend(d1, d2), 0)]
    q   = least_squares(res, np.zeros(2 * K), args=(0.0,)).x
    q   = least_squares(res, q, args=(f['weight'],)).x
    dev = np.linalg.norm(res(q, 0.0)[:2 * len(t)].reshape(-1, 2), axis=1).max()
    return [round(float(v), 3) + 0.0 for v in q[:K]], [round(float(v), 3) + 0.0 for v in q[K:]], dev


def heights(st, span, kn):
    '''
    Floor height at each station: one slope from z_in where the line leaves the inlet bore to
    z_out where it meets the outlet bore.
    '''
    da = np.linalg.norm(st['xy'], axis=1)
    db = np.linalg.norm(st['xy'] - (span, 0), axis=1)
    ia = int(np.argmax(da > R_BORE))
    ib = len(da) - 1 - int(np.argmax(db[::-1] > R_BORE))
    s  = st['s']
    z  = kn['z_in'] + (kn['z_out'] - kn['z_in']) * (s - s[ia]) / (s[ib] - s[ia])
    return z, ia, ib


def crossings(st, z, ro):
    '''
    Where the track passes over itself: for each pair of runs closer than a tube width in plan,
    the least height between their floors.
    '''
    tr = cKDTree(st['xy'])
    pr = np.array(sorted(tr.query_pairs(2 * ro)))
    pr = pr[np.abs(st['s'][pr[:, 0]] - st['s'][pr[:, 1]]) > 4 * ro]
    dz = np.abs(z[pr[:, 0]] - z[pr[:, 1]])
    ## group by the station of the lower run
    out = []
    for g in np.split(pr[np.argsort(pr[:, 1])], np.flatnonzero(np.diff(np.sort(pr[:, 1])) > 5) + 1):
        d = np.abs(z[g[:, 0]] - z[g[:, 1]])
        i = np.argmin(d)
        out.append((tuple(np.round(st['xy'][g[i, 1]], 1)), round(float(d[i]), 1)))
    return out, float(dz.min())


def build(cfg, span):
    '''
    The whole piece: inlet post one level up, the track with its keel, outlet post on the ground.

    Returns:
        tuple: (Manifold, dict of numbers worth reporting)
    '''
    kn    = cfg['knot']
    tr    = cfg['refit']['track']
    pitch = cfg['tube_pitch']
    ri, ro = tr['r_in'], tr['r_in'] + tr['wall']
    sec   = sections(tr)
    st    = stations(kn, span, tr['step'])
    z, ia, ib = heights(st, span, kn)
    n     = len(z)
    pts   = dict(p=np.c_[st['xy'], z], n=np.c_[st['nrm'], 0 * z], s=st['s'])
    i0    = int(np.argmax(np.linalg.norm(st['xy'], axis=1) > R_BORE - 3.0))
    i1    = n - 1 - int(np.argmax(np.linalg.norm(st['xy'] - (span, 0), axis=1)[::-1] > R_BORE + tr['lap']))
    tube  = sweep(sec['wall'], pts, i0, i1, tr['chunk'])
    keel  = sweep(sec['keel'], pts, ia, ib, tr['chunk'])
    bores = cyl(400, R_BORE, 0, 0, -50) + cyl(400, R_BORE, span, 0, -50)
    ## where it passes over a lower run, as on the pretzel: the keel is cut to a 45 deg arch over the lower channel
    ## and the space under the upper run is filled down to it, narrowing downward (sweep.tunnels)
    kc, fill, gaps = tunnels(pts, tr, n, [bores])
    ## inlet post: built with its window toward +x, turned to the heading of the line where it leaves the bore
    hd    = float(np.degrees(np.arctan2(*st['tg'][ia][::-1])))
    body, icut, floor, z_w = inlet(dict(bridge=kn['z_in'] - pitch - SOCKET, rise=kn['rise']), pitch, pitch, ri)
    body, icut, floor = (q.rotate((0, 0, hd)) for q in (body, icut, floor))
    ## outlet post: on the ground, open bore all the way down
    hb    = float(np.degrees(np.arctan2(*(-st['tg'][ib])[::-1])))
    obody = cyl(pitch, R_POST, span, 0, 0)
    ocut  = cyl(pitch + 2, R_BORE, span, 0, -1)
    ## the channel runs clean through each post wall, under a 45 deg point
    ring  = lambda x: cyl(400, R_POST + tr['skin'] + tr['lap'], x, 0, -50) - cyl(402, R_BORE - tr['lap'], x, 0, -51)
    near  = lambda c: np.flatnonzero(np.linalg.norm(st['xy'] - c, axis=1) < R_POST + 4)
    na, nb = near((0, 0)), near((span, 0))
    air   = (loft(sec['air'], pts, na[0], na[-1]) ^ ring(0)) + (loft(sec['air'], pts, nb[0], nb[-1]) ^ ring(span))
    ## over the inlet window nothing is above: one straight slot as wide as the channel through wall, shoulder and plug
    ## from under the plug's 45 deg shoulder, so no rim of it is left across the window over the marble
    a     = np.radians(tr['open'])
    z_sl  = min(z_w + ri * (1 + np.cos(a)), 2 * pitch - SHOULDER - tr['lap'])
    slot  = slot_cutter(0, R_POST + 1, 0, z_sl, 2 * pitch + PLUG_LEN, 2 * ri * np.sin(a), PLUG_SLOT_R).rotate((0, 0, hd))
    ## a round fillet where the track runs into each post wall (sweep.collar), the marble's way kept clear
    way   = sweep(sec['way'], pts, 0, n - 1, tr['chunk']) + bores
    run   = lambda c, d: int(np.argmax(np.linalg.norm(st['xy'][::d] - c, axis=1) > R_POST + tr['collar']['r'] + 30.0))
    m_a, m_b = run((0, 0), 1), n - 1 - run((span, 0), -1)
    fil   = union([collar(dict(xy=(0.0, 0.0), z0=pitch, z1=2 * pitch), pts, 0, m_a, sec, R_POST, tr),
                   collar(dict(xy=(span, 0.0), z0=0.0, z1=pitch), pts, m_b, n - 1, sec, R_POST, tr)]) - way
    ## over the outlet window the post goes on: its 45 deg point is kept
    m     = body + obody + tube + fil + (keel - union(kc + [bores])) + (fill if fill is not None else Manifold())
    m     = m - icut - ocut - air
    ## the socket under the inlet floor ends in a 45 deg cone, as on the pretzel, so its ceiling needs no support
    z_s   = pitch + SOCKET
    cone  = cyl(R_BORE, R_BORE, 0, 0, z_s, r2=0.0)
    m     = m + floor - cyl(SOCKET + 0.01, R_BORE, 0, 0, pitch - 0.01) - cone
    pc    = type('pc', (), {'late': []})()
    add_plug(pc, 0, 0, 2 * pitch)
    add_plug(pc, span, 0, pitch)
    ## the inlet plug's split gap turned into the slot, so the plug is one C; the outlet plug's gap faces its window
    m     = m + pc.late[0].rotate((0, 0, hd)) + pc.late[1].translate((-span, 0, 0)).rotate((0, 0, hb)).translate((span, 0, 0))
    ## the outlet bore is cleared again only up to the plug's 45 deg shoulder, which stays
    m     = m - slot - cyl(pitch - SHOULDER + 0.01, R_BORE, span, 0, -1)
    ## no sharp corners at the slot: the two ends of the inlet post's C rounded as seen from above (blunt.py)
    m, shp = blunt.slot_ends(m, (0.0, 0.0), z_sl, 2 * pitch)
    ## room for the marble: a ball rolled along the floor must touch nothing
    rm    = cfg['marble'] / 2
    ball  = sweep([np.c_[(rm + 0.4) * np.cos(np.linspace(0, 2 * np.pi, 25)[:-1]), rm + 0.6 + (rm + 0.4) * np.sin(np.linspace(0, 2 * np.pi, 25)[:-1])]],
                  pts, ia + 3, ib - 3, tr['chunk'])
    cr, dzmin = crossings(st, z, ro)
    info  = dict(length=round(float(st['s'][ib] - st['s'][ia]), 1), drop=round(float(z[ia] - z[ib]), 1),
                 slope=round(float(np.degrees(np.arctan((z[ia] - z[ib]) / (st['s'][ib] - st['s'][ia])))), 2),
                 radius=round(float(st['rad'][ia:ib].min()), 1), crossings=cr, dz_min=round(dzmin, 1),
                 ball_hits_mm3=round(float((m ^ ball).volume()), 2), sharp_mm3=shp, heading_in=round(hd, 1), heading_out=round(hb, 1))
    ## the way out of the inlet post, from its axis (entry.py): the track beside the inlet floor's line, and what a
    ## marble rolled down the middle of that floor and out through the wall touches
    chk   = entry.check(m, st['xy'], st['tg'], z_w, kn['rise'], float(np.arctan((z[ia] - z[ib]) / (st['s'][ib] - st['s'][ia]))), rm)
    info.update(entry_side=chk['entry_side'], entry_hits_mm3=chk['entry_hits_mm3'])
    return m, info


def render(png, t, info, cfg, span):
    '''
    Picture of the piece with a tube under the inlet post and marbles on the track: three views and
    the height of the floor along the track.
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from plinko2 import shots, crop
    from project import stl_path
    kn, H, rm = cfg['knot'], cfg['tube_pitch'], cfg['marble'] / 2
    tr   = cfg['refit']['track']
    tube = trimesh.load(stl_path('tube_1_v2', cfg))
    st   = stations(kn, span, tr['step'])
    z, ia, ib = heights(st, span, kn)
    mk   = []
    for i in np.linspace(ia + 30, ib - 30, 7).astype(int):
        mk.append(trimesh.creation.icosphere(subdivisions=3, radius=rm).apply_translation((*st['xy'][i], z[i] + rm + 0.3)))
    ms   = [(t, '#c0392b', True), (tube.copy(), '#c9ccd1', False), (trimesh.util.concatenate(mk), '#f2b134', False)]
    imgs = shots(ms, [((1, -1.6, 0.9), (0, 0, 1)), ((0, 0, 1), (0, 1, 0)), ((-0.4, -1, 0.35), (0, 0, 1))])
    fig  = plt.figure(figsize=(16, 11))
    ax   = [fig.add_subplot(2, 2, k) for k in (1, 2, 3, 4)]
    for a, im, tt in zip(ax, imgs, ['red: the piece, grey: the tube under the inlet post, yellow: marbles', 'from above', 'from the front']):
        a.imshow(crop(im))
        a.axis('off')
        a.set_title(tt, fontsize=10)
    a = ax[3]
    s = st['s'] - st['s'][ia]
    a.plot(s[ia:ib + 1], z[ia:ib + 1], 'k', lw=1.5, label='floor')
    for xy, dz in info['crossings']:
        j = np.argmin(np.linalg.norm(st['xy'] - xy, axis=1))
        a.annotate(f'{dz:.0f} mm over', (s[j], z[j]), (s[j] + 15, z[j] - 12), arrowprops=dict(arrowstyle='->'), fontsize=9)
    a.set_xlabel('along the track [mm]')
    a.set_ylabel('floor height [mm]')
    a.set_title(f"floor: {info['length']:.0f} mm at {info['slope']:.2f} deg, crossings marked at the lower run", fontsize=10)
    a.grid(alpha=0.3)
    fig.suptitle(f"trefoil_l: an overhand knot in the track, posts {span} apart, inlet one level up, "
                 f"tightest turn {info['radius']:.1f} mm", fontsize=12)
    fig.tight_layout()
    fig.savefig(png, dpi=110)


def save_fit(path, along, across):
    '''
    Write the coefficients into the "knot" block of the config, leaving the rest of the file as it is.
    '''
    txt = open(path).read()
    i   = txt.index('"knot"')
    for key, v in (('along', along), ('across', across)):
        txt = txt[:i] + re.sub(rf'"{key}"(\s*):\s*\[[^\]]*\]', lambda m: f'"{key}"{m.group(1)}: {json.dumps(v)}', txt[i:], count=1)
    open(path, 'w').write(txt)


def main():
    cfg  = load_cfg()
    span = cfg['spans']['long']['fit']
    ap   = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fit' , action='store_true')                            # refit the line, write it to the config
    ap.add_argument('--name', default='trefoil_l')
    ap.add_argument('--out' , default=None)                                   # default the piece's folder
    ap.add_argument('--png' , action='store_true')                            # picture in the preview folder
    a    = ap.parse_args()
    if a.fit:
        along, across, dev = fit(cfg['knot'], span)
        save_fit(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'config', 'project.json'), along, across)
        print(f'fit: within {dev:.1f} mm of the polynomial trefoil; along {along}; across {across}')
        cfg = load_cfg()
    m, info = build(cfg, span)
    out  = a.out or piece_dir(a.name, cfg)
    t    = export(m, os.path.join(out, a.name + '.stl'))
    print(f"{a.name}: watertight {t.is_watertight}, bodies {len(t.split(only_watertight=False))}, "
          f"extents {np.round(t.extents, 1).tolist()}, {t.volume / 1000:.1f} cm3")
    print(info)
    if a.png:
        png = os.path.join(prev_dir(a.name, cfg), a.name + '.png')
        render(png, t, info, cfg, span)
        print('wrote', png)


if __name__ == '__main__':
    main()
