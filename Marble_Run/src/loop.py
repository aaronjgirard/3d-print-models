#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Loop the loop with an escape lane ("loop" in config/project.json): a standing loop between two
posts at the long span. The marble drops down a steep slide from the inlet post (on its tubes),
goes once round the loop and leaves into the outlet post (on the ground).

A standing loop has a dip at its bottom, and a marble that does not make it round (it was bumped
by the next one) rolls back into the dip. Here the way in and the way out lie side by side at the
bottom of the loop with nothing between them, and the floor falls from the way in to the way out,
so a marble that stops there rolls across and leaves.

The track is the "refit.track" channel, always square to the line it follows (it turns over with
the loop). Frame of the lanes: u along them, v across, z up; the entry lane at v = 0 runs from the
inlet post, the exit lane at v = -lane into the outlet post, so the lanes are turned
asin(lane / span) from the line of the posts.

Inlet post axis at (0, 0), outlet post axis at (span, 0), z = 0 at the bottom of the outlet post.

Usage:
    python src/loop.py [--name loop_l] [--out DIR] [--png]
    python src/loop.py --block loop_l      # after src/plate.py: the support blocker for the top of the loop
    python src/loop.py --test              # also pieces/loop/test/loop_l_bottom.stl, the bottom of the loop for a test print
'''
import argparse
import os
import sys

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh, CrossSection, FillRule, OpType
from scipy.optimize import brentq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts import cyl, add_plug, POST_OD, POST_ID, PLUG_LEN, PLUG_SLOT_R, SOCKET, SHOULDER
from rounds import slot_cutter
from rounding import soften_edges
from sweep import sections, arc
from drain import inlet, export
from project import load_cfg, piece_dir, prev_dir
import blunt
import entry

R_POST, R_BORE = POST_OD / 2, POST_ID / 2


def sm(t):
    '''
    Smooth step from 0 at t = 0 to 1 at t = 1, flat at both ends.
    '''
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def path(lp, step, z_in, span):
    '''
    Floor line of the track and the frame carried along it.

    Args:
        lp   (dict):  "loop" block of the config
        step (float): [mm] spacing of the stations
        z_in (float): [mm] floor height at the inlet window
        span (float): [mm] post spacing

    Returns:
        dict: P (n, 3) floor points, A across and B up unit vectors, s length, U and Z in the frame
              of the lanes, tag (the angle round the loop from its bottom, rad, carried on before and
              after it as length over the radius), slope of the slide (rad), eu, ev, and the stations
              win (inlet window), touch (slide meets the loop), low (bottom), top, back (three quarters
              round) and leave (exit lane leaves the loop)
    '''
    R, w   = lp['r'], lp['lane']
    beta   = np.arcsin(w / span)
    u2     = span * np.cos(beta)
    cen    = np.array((lp['uc'], lp['zb'] + R))
    rt     = lp['top']
    ## the slide: level in the post, a bend of radius top out of the window, then the straight line that touches the loop
    end    = lambda al: np.array((R_BORE + rt * np.sin(al), z_in - rt * (1 - np.cos(al))))
    al     = brentq(lambda a: (cen - end(a)) @ (np.sin(a), np.cos(a)) - R, 0.2, 1.45)
    lead   = np.linspace(-4.0, R_BORE, 60)[:-1]
    th     = np.linspace(0, al, 300)[:-1]
    f      = np.linspace(0, 1, 400)[:-1, None]
    p_lead = np.c_[lead, 0 * lead + z_in]
    p_bend = np.c_[R_BORE + rt * np.sin(th), z_in - rt * (1 - np.cos(th))]
    p_line = end(al) + f * (cen - R * np.array((np.sin(al), np.cos(al))) - end(al))
    ## the loop: once round, its radius growing by sink so the exit lane ends lower, moving across to the exit lane
    g      = np.radians(lp['leave'])
    psi    = np.linspace(-al, 2 * np.pi - g, 6000)
    r      = R + lp['sink'] * sm(psi / (2 * np.pi - g))
    p_loop = np.c_[cen[0] + r * np.sin(psi), cen[1] - r * np.cos(psi)]
    a0, a1 = np.radians(lp['shift'])
    ## the exit: straight on down the tangent into the outlet post
    d      = p_loop[-1] - p_loop[-2]
    d     /= np.linalg.norm(d)
    ex     = np.linspace(0, (u2 - R_BORE + 4.0 - p_loop[-1, 0]) / d[0], 300)[1:, None]
    p_exit = p_loop[-1] + ex * d
    uz     = np.vstack([p_lead, p_bend, p_line, p_loop, p_exit])
    n_pre  = len(p_lead) + len(p_bend) + len(p_line)
    v      = np.r_[np.zeros(n_pre), -w * sm((psi - a0) / (a1 - a0)), np.full(len(p_exit), -w)]
    xyz    = np.c_[uz[:, 0], v, uz[:, 1]]
    ln     = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xyz, axis=0), axis=1))]
    tag    = np.r_[-al - (ln[n_pre] - ln[:n_pre]) / R, psi, 2 * np.pi - g + (ln[n_pre + len(psi):] - ln[n_pre + len(psi) - 1]) / R]
    s      = np.arange(0, ln[-1], step)
    U, V, Z, tag = (np.interp(s, ln, q) for q in (xyz[:, 0], xyz[:, 1], xyz[:, 2], tag))
    eu     = np.array((np.cos(beta), np.sin(beta), 0.0))
    ev     = np.array((-np.sin(beta), np.cos(beta), 0.0))
    ez     = np.array((0.0, 0.0, 1.0))
    P      = np.outer(U, eu) + np.outer(V, ev) + np.outer(Z, ez)
    unit   = lambda q: q / np.linalg.norm(q, axis=1)[:, None]
    T      = unit(np.gradient(P, s, axis=0))
    tu, tz = np.gradient(U, s), np.gradient(Z, s)
    ## up is square to the line in the plane of the loop (toward the middle of the loop), across is square to both
    A      = unit(np.cross(np.outer(-tz, eu) + np.outer(tu, ez), T))
    B      = np.cross(T, A)
    at     = lambda a: int(np.argmin(np.abs(tag - a)))
    return dict(P=P, A=A, B=B, s=s, U=U, Z=Z, tag=tag, slope=float(al), eu=eu, ev=ev, n=len(s),
                win=int(np.argmin(np.abs(s - ln[len(p_lead)]))), touch=at(-al), low=at(0.0), top=at(np.pi),
                back=at(1.5 * np.pi), leave=at(2 * np.pi - g))


def loft3(poly, st, i0, i1, scale=None, about=(0.0, 0.0), deep=None, close=None):
    '''
    Solid swept by a cross section along stations i0 to i1, the section turning with the frame.

    Args:
        poly  (list):    contours (across, up from the floor), counterclockwise
        st    (dict):    stations: P, A, B
        scale (ndarray): per station, the section shrunk toward the point about by this factor
        deep  (tuple):   (factor per station, y0, r): points further than r from the point about are moved
                         away from the height y0 by the factor, so a keel reaches further down
        close (ndarray): (n, 2) per station, the factor on every point's angle round the point about from straight
                         down, left and right of it, so the wall of the channel stops lower and keeps its round rim

    Returns:
        Manifold: the swept solid, flat at both ends
    '''
    i0, i1 = max(i0, 0), min(i1, st['n'] - 1)
    mesh   = Manifold.extrude(CrossSection(poly, FillRule.Positive), float(i1 - i0), i1 - i0).to_mesh()
    q      = np.array(mesh.vert_properties)[:, :3]
    j      = i0 + np.rint(q[:, 2]).astype(int)
    x, y   = q[:, 0], q[:, 1]
    if close is not None:
        ang  = close[j, (x > about[0]).astype(int)] * np.arctan2(x - about[0], about[1] - y)
        rad  = np.hypot(x - about[0], y - about[1])
        x, y = about[0] + rad * np.sin(ang), about[1] - rad * np.cos(ang)
    if deep is not None:
        y = np.where(np.hypot(x - about[0], y - about[1]) > deep[2], deep[1] + deep[0][j] * (y - deep[1]), y)
    if scale is not None:
        x, y = about[0] + scale[j] * (x - about[0]), about[1] + scale[j] * (y - about[1])
    v      = st['P'][j] + x[:, None] * st['A'][j] + y[:, None] * st['B'][j]
    return Manifold(Mesh(vert_properties=np.array(v, np.float32), tri_verts=np.array(mesh.tri_verts, np.uint32)))


def sweep3(poly, st, i0, i1, chunk=20, **kw):
    '''
    The same over a long run, in lengths joined afterwards, so the track may pass beside itself.
    '''
    return Manifold.batch_boolean([loft3(poly, st, k, min(k + chunk + 1, i1), **kw) for k in range(i0, i1, chunk)], OpType.Add)


def fine(st, s0, s1, ds):
    '''
    Stations ds mm apart between lengths s0 and s1, from the stations of the track.

    Returns:
        dict: s, P, A, B, U
    '''
    s    = np.arange(max(s0, st['s'][0]), min(s1, st['s'][-1]) + ds / 2, ds)
    get  = lambda q: np.c_[[np.interp(s, st['s'], q[:, c]) for c in range(3)]].T
    unit = lambda q: q / np.linalg.norm(q, axis=1)[:, None]
    return dict(s=s, P=get(st['P']), A=unit(get(st['A'])), B=unit(get(st['B'])), U=np.interp(s, st['s'], st['U']))


def beside(st, u):
    '''
    The exit lane beside the entry lane where that is at u along the lanes: its floor point, across, up and
    length along the track there, from the falling quarter of the loop and the exit run.
    '''
    late = np.arange(st['back'] + 3, st['n'])
    get  = lambda q: np.c_[[np.interp(u, st['U'][late], q[late, c]) for c in range(3)]].T
    unit = lambda q: q / np.linalg.norm(q, axis=1)[:, None]
    return get(st['P']), unit(get(st['A'])), unit(get(st['B'])), np.interp(u, st['U'][late], st['s'][late])


def put(f, k, q):
    return f['P'][k] + q[:, :1] * f['A'][k] + q[:, 1:2] * f['B'][k]


def loft_rings(rings):
    '''
    Solid between a row of rings of the same number of points, each joined to the next, flat at both ends.

    Args:
        rings (ndarray): (n, m, 3) points, the rings all going round the same way

    Returns:
        Manifold: the solid
    '''
    n, m   = rings.shape[:2]
    idx    = np.arange(n * m).reshape(n, m)
    a, b   = idx[:-1], idx[1:]
    an, bn = np.roll(a, -1, axis=1), np.roll(b, -1, axis=1)
    fan    = lambda r: np.stack([np.full(m - 2, r[0]), r[1:-1], r[2:]], -1)
    tri    = np.concatenate([np.stack([a, an, bn], -1).reshape(-1, 3), np.stack([a, bn, b], -1).reshape(-1, 3), fan(idx[0])[:, ::-1], fan(idx[-1])])
    make   = lambda f: Manifold(Mesh(vert_properties=np.array(rings.reshape(-1, 3), np.float32), tri_verts=np.array(f, np.uint32)))
    out    = make(tri)
    return out if out.volume() > 0 else make(tri[:, ::-1])


def escape(st, lp, ri, ro):
    '''
    The bottom of the loop, where the lanes run side by side: a slab that joins them below their middles,
    and the space taken out between their centre lines, so the floor there is one flat face that falls
    from the entry lane to the exit lane. Toward each end the space starts higher (taper, before and after),
    so the wall between the lanes comes up out of the floor as a ramp and nothing ends in an edge.

    Returns:
        tuple: (slab, space) Manifolds, (first, last) length along the entry lane, the points of both lanes
               there, the fall across the floor at the bottom [mm]
    '''
    mg     = lp['merge']
    z0, z1 = st['s'][st['touch']] + mg['from'], st['s'][st['low']] + mg['to']
    t0, t1 = mg['taper']
    e      = fine(st, z0 - t0, z1 + t1, mg['step'])
    h      = mg['cap'] * (1 - sm((e['s'] - z0 + t0) / t0) + sm((e['s'] - z1) / t1))
    x      = dict(zip(('P', 'A', 'B', 's'), beside(st, e['U'])))
    ## the facing quarters of the two tubes, from underneath up to their middles
    side_e = arc(ro, 0, -90, ri)
    side_x = arc(ro, 0, 90, ri)
    slab   = [Manifold.hull_points(np.vstack([put(e, j, side_e) for j in (k, k + 1)] + [put(x, j, side_x) for j in (k, k + 1)])) for k in range(len(h) - 1)]
    ## the space: one solid from the floor (or h over it) up, between a line just outside the middle of the entry lane
    ## and the line where the falling floor runs into the exit lane, so its faces cross both channels cleanly
    a_e, a_x = np.radians(mg['toe'])
    ra     = ri + 0.05
    toe_e  = (-ra * np.sin(a_e), ri - ra * np.cos(a_e))
    toe_x  = (ra * np.sin(a_x), ri - ra * np.cos(a_x))
    top    = mg['cap'] + mg['head']
    at     = lambda f, lat, up: f['P'] + lat * f['A'] + np.reshape(up, (-1, 1)) * f['B']
    space  = loft_rings(np.stack([at(e, toe_e[0], toe_e[1] + h), at(e, toe_e[0], top + 0 * h), at(x, toe_x[0], top + 0 * h), at(x, toe_x[0], toe_x[1] + h)], axis=1))
    kb     = int(np.argmin(np.abs(e['s'] - st['s'][st['low']])))
    fall   = float((at(e, toe_e[0], toe_e[1] + h)[kb] - at(x, toe_x[0], toe_x[1] + h)[kb])[2])
    return Manifold.batch_boolean(slab, OpType.Add), space, (e['s'][0], e['s'][-1]), np.vstack([e['P'], x['P']]), fall


def lips(st, lp, ri, ro, span_e):
    '''
    What is cut from the facing sides of the two lanes about the escape lane: beside it each lane's wall stops
    at its middle, with no lip turned in, and over fair mm before and after the lip grows back round the wall,
    so it starts nowhere as a tip.

    Args:
        span_e (tuple): (first, last) length along the entry lane of the escape lane and its tapers

    Returns:
        Manifold: the cut
    '''
    mg     = lp['merge']
    L      = mg['fair']
    a0, a1 = mg['lip']
    out    = []
    late   = np.arange(st['back'] + 3, st['n'])
    ## the same stretch on the exit lane, by its place along the lanes
    u0, u1 = np.interp(span_e, st['s'], st['U'])
    span_x = np.interp((u0, u1), st['U'][late], st['s'][late])
    for (b0, b1), sign in ((span_e, -1.0), (span_x, 1.0)):
        f  = fine(st, b0 - L, b1 + L, mg['step'])
        th = a0 + (a1 - a0) * (sm((b0 - f['s']) / L) + sm((f['s'] - b1) / L))
        for k in range(len(th) - 1):
            if min(th[k], th[k + 1]) > a1 - 0.5:
                continue
            sec = lambda j: np.vstack([arc(ro + 0.8, sign * th[j], sign * (a1 + 6.0), ri), arc(ri - 0.8, sign * th[j], sign * (a1 + 6.0), ri)])
            out.append(Manifold.hull_points(np.vstack([put(f, j, sec(j)) for j in (k, k + 1)])))
    return Manifold.batch_boolean(out, OpType.Add)


def feet(st, lp, keel, fade, ri):
    '''
    How much deeper the keel is at each station, so that at the bottom of the loop and along the exit it
    stands on the bed: the loop prints from the bed and the piece stands on it. Each foot ends in a toe, a
    straight line from the keel's own tip up deg from the bottom of the loop down to the bed at toe deg,
    so no foot leaves the bed at a shallow angle (one that did got a support two layers tall from the slicer).

    Args:
        keel (ndarray): the keel's cross section (across, up from the floor)
        fade (ndarray): per station, what the keel is shrunk by toward the middle of the tube
        ri   (float):   [mm] inside radius of the channel

    Returns:
        ndarray: factor per station on the keel's depth below its top
    '''
    ft     = lp['feet']
    y0, yt = keel[:, 1].max(), keel[:, 1].min()
    a1     = np.radians(ft['up'])
    t      = np.tan(np.radians(ft['toe']))
    tag, U = st['tag'], st['U']
    Pz, Bz = st['P'][:, 2], st['B'][:, 2]
    Bu     = st['B'] @ st['eu']
    ## the keel's own tip, below the floor along the frame's up, as the fade leaves it
    q1     = ri + fade * (yt - ri)
    at     = lambda a: int(np.argmin(np.abs(tag - a)))
    out    = np.ones(len(tag))
    ## (stations of a foot, the station its toe starts from, rise of the toe per mm toward the outlet post)
    for idx, k, m in ((np.flatnonzero((tag >= -a1) & (tag <= 0)), at(-a1), -t),
                      (np.flatnonzero((tag > 0) & (tag <= a1)), at(a1), t),
                      (np.flatnonzero(tag >= 2 * np.pi - a1), at(2 * np.pi - a1), -t)):
        ua, za = U[k] + q1[k] * Bu[k], Pz[k] + q1[k] * Bz[k]
        ## the tip on the toe line, or sink mm under the bed, whichever is higher
        line   = (za + m * (U[idx] - ua) - Pz[idx]) / (Bz[idx] - m * Bu[idx])
        q      = np.maximum(line, (-ft['sink'] - Pz[idx]) / Bz[idx])
        y1     = ri + (q - ri) / fade[idx]
        out[idx] = np.clip((y0 - y1) / (y0 - yt), 1.0, ft['most'])
    return out


def bracket(st, tw, keel, ri, wall, over=8):
    '''
    The keel under the bend out of the inlet window when the inlet post is a tower from the bed: the keel's
    section, set upright across the lane at each station, its tip let down to a straight ridge that climbs out
    of the tower at angle deg from the bed and meets the keel's own tip where the slide is meet deg steep, so
    the bend prints off the tower. Past that it runs on over stations inside the keel it meets.

    Args:
        tw   (dict):    "tower" block: angle, meet
        keel (ndarray): the keel's cross section (across, up from the floor)
        ri   (float):   [mm] inside radius of the channel
        wall (float):   [mm] wall of the channel

    Returns:
        tuple: Manifold, z of the ridge at the tower wall
    '''
    y0, yt = keel[:, 1].max(), keel[:, 1].min()
    U, P   = st['U'], st['P']
    slope  = -np.degrees(np.arctan2(np.gradient(P[:, 2]), np.gradient(U)))
    win    = st['win']
    k      = win + int(np.argmax(slope[win:] >= tw['meet']))
    m      = np.tan(np.radians(tw['angle']))
    Bu     = st['B'] @ st['eu']
    ua, za = U[k] + yt * Bu[k], P[k, 2] + yt * st['B'][k, 2]
    idx    = np.arange(win, k + over + 1)
    y1     = za + m * (U[idx] - ua) - P[idx, 2]
    f      = np.maximum((y0 - y1) / (y0 - yt), 1.0)
    up     = np.tile((0.0, 0.0, 1.0), (len(idx), 1))
    fr     = dict(P=P[idx], A=st['A'][idx], B=up, n=len(idx))
    return loft3([keel], fr, 0, len(idx) - 1, about=(0.0, ri), deep=(f, y0, ri + wall / 2 + 0.5)), float(za + m * (R_POST - ua))


def tent(st, lp, wall, span_e):
    '''
    What fills the top of the hollow between the two feet under the escape lane, so that no underside there
    is flat and the slicer puts no support between the feet: the facing walls of the feet lean in at angle deg
    and meet in a ridge under mm below the floor slab's underside, as a tent; at both ends of the slab the tent is
    closed by a face that leans in at end deg from the slab's own end, so the fill has no end face.

    Args:
        wall   (float): [mm] wall of the channel
        span_e (tuple): (first, last) length along the entry lane of the escape lane and its tapers

    Returns:
        Manifold: the fill, between the middles of the two lanes; what reaches into feet and tubes is theirs
    '''
    tn     = lp['tent']
    eu, ev = st['eu'], st['ev']
    ta, te = np.tan(np.radians(tn['angle'])), np.tan(np.radians(tn['end']))
    i0, i1 = np.searchsorted(st['s'], span_e)
    late   = np.arange(st['back'] + 3, st['n'])
    ## the underside of each tube under its middle, along the lanes
    qe     = st['P'][i0:i1 + 1] - wall * st['B'][i0:i1 + 1]
    qx     = st['P'][late] - wall * st['B'][late]
    ue, ux = qe @ eu, qx @ eu
    ve, vx = float(np.mean(qe @ ev)), float(np.interp(ue.mean(), ux, qx @ ev))
    va     = 0.5 * (ve + vx)
    u      = np.arange(ue[0] + tn['trim'], ue[-1] - tn['trim'], tn['step'])
    ## inside the two tube walls, in mm over their undersides: the top of the fill
    top_e  = np.interp(u, ue, qe[:, 2]) + tn['in']
    top_x  = np.interp(u, ux, qx[:, 2]) + tn['in']
    ridge  = 0.5 * (top_e + top_x) - tn['in'] - tn['under']
    v      = np.linspace(vx, ve, 2 * tn['cols'] + 1)
    w      = (v - vx) / (ve - vx)
    half   = (np.arange(len(v)) <= tn['cols'], np.arange(len(v)) >= tn['cols'])
    rows   = []
    for k in range(len(u)):
        top = top_x[k] + w * (top_e[k] - top_x[k])
        ## the two closing faces, down from the top of the fill at each end
        hip = np.maximum(top_x[0] + w * (top_e[0] - top_x[0]) - te * (u[k] - u[0]), top_x[-1] + w * (top_e[-1] - top_x[-1]) - te * (u[-1] - u[k]))
        low = np.maximum(ridge[k] - ta * np.abs(v - va), hip)
        rows.append([np.vstack([np.outer(np.full(2 * g.sum(), u[k]), eu) + np.outer(np.r_[v[g], v[g]], ev) + np.outer(np.r_[low[g], top[g]], (0.0, 0.0, 1.0))])
                     if (g := h & (top - low > tn['thin'])).sum() > 2 else None for h in half])
    out    = [Manifold.hull_points(np.vstack([a[j], b[j]])) for a, b in zip(rows[:-1], rows[1:]) for j in (0, 1) if a[j] is not None and b[j] is not None]
    return Manifold.batch_boolean(out, OpType.Add)


def crown(st, lp, ri, wall):
    '''
    How far round the wall of the channel goes at each station on each side, so that the two rims rise to a
    point over the top of the loop. Round the loop's eye the rims are arches, level at their tops, and level
    for longer on one side because the track moves across to the exit lane as it goes over; the slicer stood
    trees under them there. Here each wall is turned back about the middle of the tube, keeping its round rim,
    just far enough that its rim climbs at angle deg or more toward the top from both sides: the eye is
    pointed and no part of a rim is flatter than angle.

    Args:
        ri   (float):   [mm] inside radius of the channel
        wall (ndarray): the wall's cross section (across, up from the floor)

    Returns:
        tuple: ((n, 2) factor per station on the angle the wall reaches round from straight down, on the side
               of the exit lane and on the other, the least of them)
    '''
    cr     = lp['crown']
    m      = np.tan(np.radians(cr['angle']))
    ang    = np.arctan2(wall[:, 0], ri - wall[:, 1])
    rad    = np.hypot(wall[:, 0], wall[:, 1] - ri)
    ang, rad = ang[ang > 0], rad[ang > 0]
    ## the rim, the wall's point furthest over the floor, for each factor: across and up
    ks     = np.linspace(1.0, cr['least'], cr['n'])
    top    = [int(np.argmax(ri - rad * np.cos(k * ang))) for k in ks]
    xr     = np.array([rad[i] * np.sin(k * ang[i]) for k, i in zip(ks, top)])
    yr     = np.array([ri - rad[i] * np.cos(k * ang[i]) for k, i in zip(ks, top)])
    a0, a1 = np.radians(cr['arc'])
    idx    = np.flatnonzero((st['tag'] >= a0) & (st['tag'] <= a1))
    out    = np.ones((st['n'], 2))
    for c, sg in enumerate((-1.0, 1.0)):
        rim  = st['P'][idx, None, :] + sg * xr[None, :, None] * st['A'][idx, None, :] + yr[None, :, None] * st['B'][idx, None, :]
        best = []
        ## toward the top from before it, then from after it: the most wall that still climbs at the angle
        for order in (range(len(idx)), range(len(idx) - 1, -1, -1)):
            got, last = np.zeros(len(idx), int), None
            for j in order:
                if last is not None:
                    d      = rim[j] - last
                    ok     = np.flatnonzero(d[:, 2] >= m * np.hypot(d[:, 0], d[:, 1]))
                    got[j] = ok[0] if len(ok) else len(ks) - 1
                last = rim[j, got[j]]
            best.append(got)
        out[idx, c] = ks[np.minimum(best[0], best[1])]
    return out, float(out.min())


def blocker(st, ri, bk):
    '''
    Support blocker for the top of the loop, where the channel faces down: all that is nearer the channel's axis
    than its own surface, from arc[0] to arc[1] deg round the loop, so the slicer puts no support on the surface
    the marble runs on (the round of the channel bridges, as in the tunnels). The rims are further from the
    axis and keep theirs.

    Args:
        st (dict):  stations with P, B, tag
        ri (float): [mm] inside radius of the channel
        bk (dict):  "block" block of the config: arc (from, to, deg), in (mm inside the channel's surface), stride

    Returns:
        Manifold
    '''
    k    = np.flatnonzero((st['tag'] >= np.radians(bk['arc'][0])) & (st['tag'] <= np.radians(bk['arc'][1])))[::bk['stride']]
    ax   = st['P'][k] + ri * st['B'][k]
    ball = (ri - bk['in']) * trimesh.creation.icosphere(subdivisions=2).vertices
    return Manifold.batch_boolean([Manifold.hull_points(np.vstack([a + ball, b + ball])) for a, b in zip(ax[:-1], ax[1:])], OpType.Add)


def build(cfg, span, draft=False):
    '''
    The whole piece: inlet post on its tubes, slide, loop with its escape lane, outlet post on the ground.

    Returns:
        tuple: (Manifold, the same with the top of the loop taken off, marbles (made it, rolled back), dict of numbers)
    '''
    lp, tr, H = cfg['loop'], cfg['refit']['track'], cfg['tube_pitch']
    ri, ro = tr['r_in'], tr['r_in'] + tr['wall']
    rm     = cfg['marble'] / 2
    sec    = sections(tr)
    z0     = lp['levels'] * H
    body, icut, floor, z_w = inlet(lp['inlet'], H, z0, ri)
    st     = path(lp, tr['step'], z_w, span)
    P, A, B, n, tag = st['P'], st['A'], st['B'], st['n'], st['tag']
    hd     = float(np.degrees(np.arctan2(st['eu'][1], st['eu'][0])))
    body, icut, floor = (q.rotate((0, 0, hd)) for q in (body, icut, floor))
    b      = 180.0 - tr['open']
    x, hl  = ri * np.sin(np.radians(b)), ri - ri * np.cos(np.radians(b))
    ## the way of the marble: the channel and what is straight over its opening, as far as the lips of whatever is across the loop
    way    = sweep3([np.vstack([arc(ri, -b, b, ri), (x, hl + lp['over']), (-x, hl + lp['over'])])], st, 0, n - 1)
    shut, least = crown(st, lp, ri, sec['wall'][0])
    tube   = sweep3(sec['wall'], st, 0, n - 1, about=(0.0, ri), close=shut)
    ## keel under the slide, the bottom of the loop and the exit, square to the track; it fades into the tube on the way up
    ## the loop and comes out of it again on the way down, so it has no end
    kl     = lp['keel']
    f0, f1 = np.radians(kl['up'])
    g0, g1 = np.radians(kl['down'])
    fade   = np.where(tag < np.pi, 1 - (1 - kl['hide']) * sm((tag - f0) / (f1 - f0)), kl['hide'] + (1 - kl['hide']) * sm((tag - g0) / (g1 - g0)))
    at     = lambda a: int(np.argmin(np.abs(tag - a)))
    tw     = lp['tower']
    deep   = (feet(st, lp, sec['keel'][0], fade, ri), float(sec['keel'][0][:, 1].max()), ri + tr['wall'] / 2 + 0.5)
    keel   = (sweep3(sec['keel'], st, st['win'], at(f1), scale=fade, about=(0.0, ri), deep=deep) +
              sweep3(sec['keel'], st, at(g0), n - 1, scale=fade, about=(0.0, ri), deep=deep))
    if tw['on']:
        brk, wall_at = bracket(st, tw, sec['keel'][0], ri, tr['wall'])
        keel   = keel + brk
    slab, space, span_e, pts, fall = escape(st, lp, ri, ro)
    ## past the bottom the entry lane climbs away from the exit lane, and the far end of the space, which is tied to both
    ## lanes, would cut a notch through the entry lane's wall beside the exit lane: from where the space starts above the
    ## middle of that wall, the wall is kept whole
    kp     = lp['merge']['keep']
    s1     = st['s'][st['low']] + lp['merge']['to']
    k0, k1 = np.searchsorted(st['s'], (s1 + kp['from'] * lp['merge']['taper'][1], s1 + lp['merge']['taper'][1] + kp['past']))
    space  = space - sweep3([np.vstack([arc(ri - kp['skin'], -kp['arc'][0], -kp['arc'][1], ri), arc(ro + kp['skin'], -kp['arc'][1], -kp['arc'][0], ri)])], st, int(k0), int(k1))
    lipcut = lips(st, lp, ri, ro, span_e)
    ## posts: the channel runs clean through each wall under a 45 deg point; over the inlet window one straight slot
    ## as wide as the channel through wall, shoulder and plug; the outlet plug's gap faces its window
    obody  = cyl(H, R_POST, span, 0, 0)
    bores  = cyl(400, R_BORE, 0, 0, -50) + cyl(400, R_BORE, span, 0, -50)
    ring   = lambda xx: cyl(400, R_POST + tr['skin'] + tr['lap'], xx, 0, -50) - cyl(402, R_BORE - tr['lap'], xx, 0, -51)
    da     = np.hypot(P[:, 0], P[:, 1])
    db     = np.hypot(P[:, 0] - span, P[:, 1])
    na, nb = np.flatnonzero(da < R_POST + 4), np.flatnonzero((db < R_POST + 4) & (np.arange(n) > st['leave']))
    air    = (loft3(sec['air'], st, na[0], na[-1]) ^ ring(0)) + (loft3(sec['air'], st, nb[0], nb[-1]) ^ ring(span))
    ang    = np.radians(tr['open'])
    z_sl   = min(z_w + ri * (1 + np.cos(ang)), z0 + H - SHOULDER - tr['lap'])
    slot   = slot_cutter(0, R_POST + 1, 0, z_sl, z0 + H + PLUG_LEN, 2 * ri * np.sin(ang), PLUG_SLOT_R).rotate((0, 0, hd))
    fill   = tent(st, lp, tr['wall'], span_e)
    m      = body + obody + tube + ((slab + keel + fill) - way - bores)
    m      = m - icut - cyl(H + 2, R_BORE, span, 0, -1) - air - space - lipcut
    ## the socket under the inlet floor ends in a 45 deg cone, so its ceiling needs no support; as a tower the
    ## post is solid from the bed to its floor and the socket with its cone is at the tower's foot instead
    zk     = 0.0 if tw['on'] else z0
    if tw['on']:
        m  = m + cyl(z0 + SOCKET, R_POST, 0, 0, 0)
    m      = m + floor - cyl(SOCKET + 0.01, R_BORE, 0, 0, zk - 0.01) - cyl(R_BORE, R_BORE, 0, 0, zk + SOCKET, r2=0.0)
    pc     = type('pc', (), {'late': []})()
    add_plug(pc, 0, 0, z0 + H)
    add_plug(pc, span, 0, H)
    m      = m + pc.late[0].rotate((0, 0, hd)) + pc.late[1].translate((-span, 0, 0)).rotate((0, 0, 180 + hd)).translate((span, 0, 0))
    m      = m - slot - cyl(H - SHOULDER + 0.01, R_BORE, span, 0, -1) - Manifold.cube((600, 600, 50)).translate((-200, -300, -50))
    ## no sharp edges where the lanes join: every convex edge and tip about the escape lane softened
    rd     = lp['soften']
    if rd['r'] > 0 and not draft:
        m, _ = soften_edges(m, pts.min(axis=0) - (rd['pad'], rd['pad'], rd['below']), pts.max(axis=0) + (rd['pad'], rd['pad'], rd['above']), r=rd['r'], vox=rd['vox'])
    part   = sorted(m.decompose(), key=lambda q: -q.volume())
    m      = part[0]
    ## no sharp corners at the slot: the two ends of the inlet post's C rounded as seen from above (blunt.py)
    m, shp = blunt.slot_ends(m, (0.0, 0.0), z_sl, z0 + H)
    ## room for the marble: a ball rolled along the floor must touch nothing
    t      = np.linspace(0, 2 * np.pi, 25)[:-1]
    roll   = sweep3([np.c_[(rm + 0.4) * np.cos(t), rm + 0.6 + (rm + 0.4) * np.sin(t)]], st, st['win'] + 3, nb[0] - 3)
    ## marbles for the picture: ones that go round, and ones that rolled back and leave across the floor
    on     = lambda k: trimesh.creation.icosphere(subdivisions=3, radius=rm).apply_translation(P[k] + (rm + 0.3) * B[k])
    R      = lp['r']
    good   = [on(k) for k in (st['win'] + 22, (st['win'] + st['touch']) // 2, st['touch'] - 12, st['low'] + int(0.9 * R),
                              st['top'] - 5, st['back'] - int(0.3 * R), n - 16)]
    Px, _, Bx, _ = beside(st, st['U'][[st['low']]])
    c_in   = P[st['low']] + (rm + 0.3) * B[st['low']]
    c_out  = Px[0] + (rm + 0.3) * Bx[0]
    fail   = [trimesh.creation.icosphere(subdivisions=3, radius=rm).apply_translation(c) for c in
              (c_in + (0.0, 0.0, 0.1), 0.5 * (c_in + c_out) + (0.0, 0.0, 0.25))] + [on(min(st['leave'] + 22, n - 1))]
    zc     = lp['zb'] + R
    cut    = m - Manifold.cube((2.6 * R, 120, 200)).translate((P[st['low'], 0] - 1.3 * R, P[st['low'], 1] - 70, zc - 2.0))
    fall_in = z_w - lp['zb']
    info   = dict(slide_deg=round(float(np.degrees(st['slope'])), 1), turned_deg=round(hd, 2), loop_across=round(2 * (R + tr['wall']), 1),
                  fall_to_loop=round(float(fall_in), 1), fall_needed=round(2.7 * (R - rm), 1), floor_fall=round(fall, 2),
                  z_out=round(float(P[nb[np.argmin(np.abs(db[nb] - R_BORE))], 2]), 1), eye=round(2 * (R - hl - tr['wall'] / 2), 1),
                  rim_top=round((180.0 - tr['open']) * least, 1), specks=len(part) - 1, specks_mm3=round(float(sum(q.volume() for q in part[1:])), 2), ball_hits_mm3=round(float((m ^ roll).volume()), 2), sharp_mm3=shp, zc=zc,
                  focus=[round(float(q), 1) for q in 0.5 * (P[st['low']] + Px[0])])
    if tw['on']:
        info['bracket_at_tower'] = round(wall_at, 1)
    ## the way out of the inlet post, from its axis (entry.py): the track beside the inlet floor's line, and what a
    ## marble rolled down the middle of that floor and out through the wall touches; outside the post the floor is
    ## the line's own, the bend down to the slide
    d_in   = np.gradient(P[:, :2], axis=0)
    k_in   = np.arange(st['touch'])
    rise   = lp['inlet']['rise']
    zf     = lambda d: np.where(d < R_BORE, entry.floor(d, z_w, rise, 0.0), np.interp(d, st['U'][k_in], st['Z'][k_in]))
    info.update(entry.check(m, P[:, :2], d_in / np.linalg.norm(d_in, axis=1)[:, None], z_w, rise, st['slope'], rm, zf=zf))
    return m, cut, (good, fail), info


def render(png, t, cut, balls, info, cfg, span):
    '''
    Picture of the piece on its tubes with marbles: from the side, the front, above, and the bottom of the
    loop with its top taken off.
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from plinko2 import shots, crop
    from project import stl_path
    lp, H = cfg['loop'], cfg['tube_pitch']
    tube  = trimesh.load(stl_path('tube_1_v2', cfg))
    tubes = [(tube.copy().apply_translation((0, 0, k * H)), '#c9ccd1', False) for k in range(0 if lp['tower']['on'] else lp['levels'])]
    good, fail = balls
    low   = [g for g in good if g.centroid[2] < info['zc'] - 10]
    cat   = trimesh.util.concatenate
    full  = [(t, '#f2c230', False)] + tubes + [(cat(good), '#2c6fbb', False), (cat(fail), '#d62828', False)]
    part  = [(cut, '#f2c230', False), (cat(low), '#2c6fbb', False), (cat(fail), '#d62828', False)]
    fo    = info['focus']
    up    = (0, 0, 1)
    view  = [(full, ((0.55, -1.5, 0.75), up), 'blue: marbles that go round; red: ones that rolled back and leave across the floor'),
             (full, ((0, -1, 0.0), up), 'from the front'),
             (full, ((0, 0, 1), (0, 1, 0)), 'from above'),
             (part, ((0.1, -0.55, 1.0), up, (fo[0], fo[1], fo[2] + 4), 40), 'top of the loop taken off: one floor under both lanes, falling to the exit lane')]
    fig   = plt.figure(figsize=(17, 11.5), facecolor='white')
    for k, (ms, cam, ttl) in enumerate(view):
        ax = fig.add_subplot(2, 2, k + 1)
        ax.imshow(crop(shots(ms, [cam])[0]))
        ax.axis('off')
        ax.set_title(ttl, fontsize=12)
    fig.suptitle(f"loop_l: loop {info['loop_across']:.0f} mm across with an escape lane, posts {span} apart, " + ("inlet post a tower from the bed" if lp['tower']['on'] else f"inlet on {lp['levels']} tubes"), fontsize=14, weight='bold')
    fig.text(0.5, 0.012, f"slide {info['slide_deg']:.0f} deg; fall to the bottom of the loop {info['fall_to_loop']:.0f} mm, {info['fall_needed']:.0f} needed to go round; "
             f"the floor under the loop falls {info['floor_fall']:.1f} mm from the entry lane to the exit lane", ha='center', fontsize=11)
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    fig.savefig(png, dpi=100)
    plt.close(fig)


def main():
    cfg  = load_cfg()
    span = cfg['spans']['long']['fit']
    ap   = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--name', default='loop_l')
    ap.add_argument('--out' , default=None)                                   # default the piece's folder
    ap.add_argument('--png' , action='store_true')                            # picture in the preview folder
    ap.add_argument('--draft', action='store_true')                           # leave out the softening of the edges (quick look)
    ap.add_argument('--block', default=None)                                  # plate: only write its support blocker for the top of the loop
    ap.add_argument('--test', action='store_true')                            # also the bottom of the loop alone, for a short test print
    ap.add_argument('--tower', action='store_true')                           # inlet post a tower from the bed (loop.tower)
    a    = ap.parse_args()
    cfg['loop']['tower']['on'] = cfg['loop']['tower']['on'] or a.tower
    if a.block:
        ## the blocker, placed as the plate places the piece, into the plate's stl folder
        from plate import place
        from project import stl_path, root
        lp, tr, H = cfg['loop'], cfg['refit']['track'], cfg['tube_pitch']
        st   = path(lp, tr['step'], inlet(lp['inlet'], H, lp['levels'] * H, tr['r_in'])[3], span)
        it   = cfg['plates'][a.block]['items'][0]
        _, tf = place(trimesh.load(stl_path(it['stl'], cfg)), it['rot'], it['at'])
        mesh = blocker(st, tr['r_in'], lp['block']).to_mesh()
        b    = trimesh.Trimesh(np.array(mesh.vert_properties)[:, :3], np.array(mesh.tri_verts), process=False).apply_transform(tf)
        dst  = os.path.join(root, cfg['plates'][a.block]['dir'], 'stl', 'block_loop.stl')
        b.export(dst)
        print(f'wrote {dst}: {b.volume / 1000:.1f} cm3, z {b.bounds[0][2]:.1f} to {b.bounds[1][2]:.1f}')
        return
    m, cut, balls, info = build(cfg, span, a.draft)
    out  = a.out or piece_dir(a.name, cfg)
    os.makedirs(out, exist_ok=True)
    t    = export(m, os.path.join(out, a.name + '.stl'))
    print(f"{a.name}: watertight {t.is_watertight}, bodies {len(t.split(only_watertight=False))}, "
          f"extents {np.round(t.extents, 1).tolist()}, {t.volume / 1000:.1f} cm3")
    print(info)
    from plinko2 import islands, flat_under
    isl  = islands(t)
    print(f'  flatter than 45 deg underneath: {flat_under(t):.0f} mm2; islands: {len(isl)}', [tuple(round(float(q), 1) for q in i) for i in isl[:8]])
    if a.test:
        ## the bottom of the loop with its escape lane, the foot of the slide and the foot of the outlet post
        ts   = cfg['loop']['test']
        (x0, x1), zt = ts['x'], ts['z']
        tdir = os.path.join(out, 'test')
        os.makedirs(tdir, exist_ok=True)
        tt   = export(m ^ Manifold.cube((x1 - x0, 400.0, zt + 1.0)).translate((x0, -200.0, -1.0)), os.path.join(tdir, a.name + '_bottom.stl'))
        print(f"{a.name}_bottom: watertight {tt.is_watertight}, bodies {len(tt.split(only_watertight=False))}, extents {np.round(tt.extents, 1).tolist()}, {tt.volume / 1000:.1f} cm3")
    if a.png:
        prev = prev_dir(a.name, cfg)
        os.makedirs(prev, exist_ok=True)
        png  = os.path.join(prev, a.name + '.png')
        mesh = cut.to_mesh()
        render(png, t, trimesh.Trimesh(np.array(mesh.vert_properties)[:, :3], np.array(mesh.tri_verts), process=False), balls, info, cfg, span)
        print('wrote', png)


if __name__ == '__main__':
    main()
