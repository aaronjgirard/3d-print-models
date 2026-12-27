## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
A stair-stepped keel: its underside a row of flat landings joined by short 45 deg
ramps, so each landing prints as a bridge anchored on the ramp at its low end and
held by one tree tip at its high end, instead of trees along the whole ridge.

Landings are at most lmax long, shorter on curves: a strand spanning a landing may
stray at most sag mm from the curve (length sqrt(8 R sag) at bend radius R). Each
landing's high end lies depth mm under the floor; its low end is shallower by the
fall of the track along it.
'''
import numpy as np
from manifold3d import Manifold
from scipy.spatial import cKDTree

par = {
    'lmax'  : 20.0,       # [mm] longest landing
    'lmin'  :  6.0,       # [mm] shortest landing
    'sag'   :  0.5,       # [mm] most a straight strand may stray from the curve
    'depth' :  5.2,       # [mm] landing under the floor at its high end
    'tip'   :  5.68,      # [mm] depth of the keel's own tip under the floor
    'reach' : 16.0,       # [mm] plan distance under which a lower run counts as below the keel
    'apart' : 40.0,       # [mm] least length along the track between a run and the one below it
}


def free(st, pr=par):
    '''
    Stations with the bed straight below the keel: no lower run within reach in plan.
    Over a lower run the keel stays smooth and gets no forced tip, so no tree is
    brought down past the lower channel.

    Returns:
        ndarray: (n,) bool
    '''
    p, s = st['p'], st['s']
    ok = np.ones(len(p), bool)
    for i, near in enumerate(cKDTree(p[:, :2]).query_ball_point(p[:, :2], pr['reach'])):
        near = np.array(near)
        ok[i] = not np.any((np.abs(s[near] - s[i]) > pr['apart']) & (p[near, 2] < p[i, 2] - 3.0))
    return ok


def landings(st, i0, i1, ok=None, pr=par):
    '''
    Landings from station i0 (high end of the track) to i1, only where ok (bed below).

    Args:
        st (dict):    stations with p (n, 3) floor points, s (n,) length, rad (n,) bend radius
        i0 (int):     first station
        i1 (int):     last station
        ok (ndarray): (n,) bool, stations a landing may cover, default all
        pr (dict):    lmax, lmin, sag, depth

    Returns:
        list: dicts with a (high end station), b (low end station), c (end of its ramp), z (underside)
    '''
    p, rad = st['p'], st['rad']
    ok = np.ones(len(p), bool) if ok is None else ok
    out, i = [], i0
    while i < i1 - pr['lmin']:
        if not ok[i]:
            i += 1
            continue
        r = rad[i:min(i + int(pr['lmax']) + 1, i1)].min()
        L = int(np.clip(np.sqrt(8 * r * pr['sag']), pr['lmin'], pr['lmax']))
        b = min(i + L, i1)
        stop = np.flatnonzero(~ok[i:b + 1])
        if len(stop):
            b = i + int(stop[0]) - 1
            if b - i < pr['lmin']:
                i = b + 2
                continue
        t = max((p[i, 2] - p[b, 2]) / max(b - i, 1), 1e-6)       # fall per mm
        c = min(b + max(1, int(np.floor(L * t / (1 - t)))), i1)
        out.append(dict(a=i, b=b, c=c, z=float(p[i, 2] - pr['depth'])))
        i = c
    return out


def keel(sweep, poly, st, steps, i0, i1, chunk):
    '''
    The keel swept along the stations with its underside cut to the landings and ramps.

    Args:
        sweep (module):  sweep.py, for sweep()
        poly  (list):    keel section contours
        st    (dict):    stations with p
        steps (list):    landings from landings()
        i0, i1 (int):    stations swept outside the landings (the ends, in the posts)
        chunk (int):     sweep chunk

    Returns:
        Manifold: the stepped keel
    '''
    p = st['p']
    parts = []
    last = i0
    for k, g in enumerate(steps):
        a, b, c, z = g['a'], g['b'], g['c'], g['z']
        ## smooth keel where there is no landing (in the posts, over lower runs)
        if a > last:
            parts.append(sweep.sweep(poly, st, last, a, chunk))
        seg = sweep.sweep(poly, st, a, c, chunk)
        flat = seg.trim_by_plane((0.0, 0.0, 1.0), z)
        ## the ramp from the landing's low end down to the next landing's underside, or to the smooth keel's tip
        nxt = k + 1 < len(steps) and steps[k + 1]['a'] == c
        z2 = steps[k + 1]['z'] if nxt else p[c, 2] - par['tip']
        d = p[c, :2] - p[b, :2]
        run = max(np.linalg.norm(d), 1e-6); d = d / run
        m = (z - z2) / run
        nv = np.array((m * d[0], m * d[1], 1.0)); nv /= np.linalg.norm(nv)
        ramp = seg.trim_by_plane(tuple(nv), float(nv @ np.r_[p[b, :2], z]))
        parts.append(flat + ramp)
        last = c
    if last < i1:
        parts.append(sweep.sweep(poly, st, last, i1, chunk))
    return Manifold.batch_boolean(parts, __import__('manifold3d').OpType.Add)


def tips(st, steps, n_len=3.0):
    '''
    Where each landing needs its one tree tip, and the line of its underside.

    Returns:
        list: dicts with z (underside), tip (x, y at the high end), line ((m, 2) x, y from the high end to the low end)
    '''
    p = st['p']
    return [dict(z=g['z'], tip=p[g['a'], :2].tolist(), line=p[g['a']:g['b'] + 1, :2].tolist()) for g in steps]
