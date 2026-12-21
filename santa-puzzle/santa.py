#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Santa maze box: every part, built from config.json.

The organic shapes (coat and arms, head and beard, hat, pom-pom, nose, boots,
mittens) are signed distance functions meshed on a grid (sdf.py), with their
undersides filled in at 44 degrees so they print without supports. The
mechanisms are exact solids cut and added with manifold3d: the bore and guide
pin, the maze tube and its cap thread, the buckle lock and its key, the hat's
bayonet and gravity pin.

Frames: the assembly frame has z up, the body's bottom at z = 0 and Santa
facing -y. The head frame is the assembly frame moved up to the body's top,
the hat frame moved up again to the head's seat, the tube frame down to the
tube's open end (all with the same x and y while Santa is closed).

Usage:
    python santa.py            # build every part, print sizes, write out/stl
'''
import argparse
import hashlib
import inspect
import json
import os
import sys

import numpy as np
import manifold3d as m3
import trimesh
from manifold3d import Manifold as M, CrossSection as CS, OpType
from scipy.interpolate import PchipInterpolator

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import sdf
import maze as mzm

m3.set_circular_segments(128)


## conversions and primitives
def to_m(tm):
    '''trimesh to manifold (must be closed)'''
    m = M(m3.Mesh(vert_properties=np.asarray(tm.vertices, np.float32), tri_verts=np.asarray(tm.faces, np.uint32)))
    if m.status() != m3.Error.NoError:
        raise ValueError('mesh is not a closed manifold: %s' % m.status())
    return m


def to_tm(m):
    '''manifold to trimesh'''
    mesh = m.to_mesh()
    return trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts), process=False)


def box(x0, x1, y0, y1, z0, z1):
    return M.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def cyl(r, z0, z1, x=0.0, y=0.0):
    return M.cylinder(z1 - z0, r, r).translate((x, y, z0))


def revolve(rz):
    '''solid of revolution of an (r, z) polygon about z'''
    return CS([np.asarray(rz, float)]).revolve()


def along_y(cs, y0, y1):
    '''extrude a section drawn in (x, z) along y from y0 to y1'''
    return cs.extrude(y1 - y0).rotate((90, 0, 0)).translate((0, y1, 0))


def teardrop(r, cut):
    '''circle with a 45 degree point on top, cut flat at cut above the centre (horizontal holes printed upright)'''
    tip = CS([[(-r / np.sqrt(2), r / np.sqrt(2)), (0.0, r * np.sqrt(2)), (r / np.sqrt(2), r / np.sqrt(2))]])
    return (CS.circle(r) + tip) ^ CS.square((4 * r, cut + 2 * r)).translate((-2 * r, -2 * r))


def sector(r0, r1, a0, a1, z0, z1, n=48):
    '''annular sector between angles a0 and a1 [deg], extruded from z0 to z1'''
    a  = np.radians(np.linspace(a0, a1, n))
    pts = np.r_[np.c_[r1 * np.cos(a), r1 * np.sin(a)], np.c_[r0 * np.cos(a[::-1]), r0 * np.sin(a[::-1])]]
    return CS([pts]).extrude(z1 - z0).translate((0, 0, z0))


def square_z(half, z0, z1, x=0.0, y=0.0):
    return box(x - half, x + half, y - half, y + half, z0, z1)


def frame(u, up=(0.0, 0.0, 1.0)):
    '''rotation matrix whose third column is u and first column is horizontal'''
    ez = np.asarray(u, float) / np.linalg.norm(u)
    ex = np.cross(up, ez)
    ex = ex / np.linalg.norm(ex)
    ey = np.cross(ez, ex)
    return np.c_[ex, ey, ez]


def place(m, rot, t):
    '''apply a 3x3 rotation then a translation'''
    return m.transform(np.c_[rot, np.asarray(t, float)])


def screw(r_min, r_max, pitch, z0, z1, seg=96):
    '''
    Right-hand threaded rod with 45 degree flanks, its core included.

    Args:
        r_min (float): [mm] root radius
        r_max (float): [mm] crest radius
        pitch (float): [mm] pitch
        z0    (float): [mm] bottom
        z1    (float): [mm] top
        seg   (int)  : points per turn

    Returns:
        Manifold: the rod
    '''
    h  = r_max - r_min
    f  = pitch / 2 - h
    s  = np.arange(seg) * pitch / seg
    r  = np.interp(s, [0, f, f + h, 2 * f + h, pitch], [r_min, r_min, r_max, r_max, r_min])
    th = 2 * np.pi * s / pitch
    cs = CS([np.c_[r * np.cos(th), r * np.sin(th)]])
    ## start on a whole number of pitches below z = 0, so every screw made here is in phase with every other
    zs  = np.floor((z0 - pitch) / pitch) * pitch
    ln  = z1 + pitch - zs
    rod = cs.extrude(ln, n_divisions=int(round(ln / pitch * seg)), twist_degrees=360.0 * ln / pitch)
    return rod.translate((0, 0, zs)) ^ cyl(r_max + 1, z0, z1)


## cache of the meshed shapes, keyed by the config and the code that builds them
def cached(name, cfg, build):
    key  = json.dumps(cfg, sort_keys=True) + inspect.getsource(sys.modules[__name__]) + inspect.getsource(sdf)
    tag  = hashlib.sha1(key.encode()).hexdigest()[:12]
    path = os.path.join(here, 'cache', '%s_%s.npz' % (name, tag))
    if os.path.exists(path):
        d = np.load(path)
        return trimesh.Trimesh(d['v'], d['f'], process=False)
    tm = build()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for old in os.listdir(os.path.dirname(path)):
        if old.startswith(name + '_') and old.endswith('.npz'):
            os.remove(os.path.join(os.path.dirname(path), old))
    np.savez_compressed(path, v=np.asarray(tm.vertices, np.float32), f=np.asarray(tm.faces, np.int32))
    return tm


def organic(fn, lo, hi, step, fill=None, floor=None):
    '''
    Mesh a distance function, optionally filling its underside at an angle.

    Args:
        fn    (callable): points to distance
        lo    (tuple)   : [mm] lower corner
        hi    (tuple)   : [mm] upper corner
        step  (float)   : [mm] grid spacing
        fill  (float)   : [deg] overhang to fill to, or None
        floor (float)   : [mm] the fill stops at this height (the bed)

    Returns:
        trimesh.Trimesh: closed mesh
    '''
    if fill is not None:
        filled = sdf.underfill(fn, lo, hi, step, fill, cells=2)
        z0     = lo[2] + 0.6 if floor is None else floor
        fn     = lambda p: np.maximum(filled(p), z0 - p[:, 2])
    return sdf.simplify(sdf.mesh_sdf(fn, lo, hi, step), 0.01)


## derived positions
def belt_z(cfg):
    '''[mm] height of the belt (and buckle) centre: the buckle's pocket row when closed'''
    return cfg['tube']['z0'] + mzm.cell_z(cfg, cfg['maze']['pocket_row'])


def body_profile(cfg):
    b = cfg['body']
    return PchipInterpolator(b['profile_z'], b['profile_r'])


def button_y(cfg, z):
    '''[mm] y of a button's flat seat: sunk seat_depth into the coat at the button's middle'''
    return -float(body_profile(cfg)(z)) + cfg['buttons']['seat_depth']


def coat_normal(cfg, q):
    '''point on the coat's surface at the angle and height of q, and the outward normal there'''
    prof = body_profile(cfg)
    ph   = np.arctan2(q[1], q[0])
    R    = float(prof(q[2]))
    n    = np.array([np.cos(ph), np.sin(ph), -float(prof.derivative()(q[2]))])
    return np.array([R * np.cos(ph), R * np.sin(ph), q[2]]), n / np.linalg.norm(n)


def hand_frame(cfg, side):
    '''
    The mitten lies on a flat seat sunk into the coat just past the sleeve's end.

    Args:
        cfg  (dict): config
        side (int) : +1 for the arm on +x, -1 for the other

    Returns:
        tuple: wrist point, rotation (columns: hand direction, across, out of the coat), origin of the
               mitten (on the seat, at the sleeve's end plane)
    '''
    a, mt = cfg['arms'], cfg['mittens']
    w  = np.array(a['wrist']) * (side, 1, 1)
    d  = np.array(mt['dir']) * (side, 1, 1)
    e1 = d / np.linalg.norm(d)
    for _ in range(3):
        p0, n = coat_normal(cfg, w + (mt['cuff_len'] + mt['r'][0]) * e1)
        e1 = d - (d @ n) * n
        e1 = e1 / np.linalg.norm(e1)
    p0 = p0 - mt['sink'] * n
    o  = w - ((w - p0) @ n) * n
    return w, np.c_[e1, np.cross(n, e1), n], o


def arm_points(cfg, side):
    '''shoulder, elbow, wrist of one arm (side +1 or -1) and the normal of the sleeve's end (the hand's direction)'''
    a = cfg['arms']
    s, e = (np.array(a[k]) * (side, 1, 1) for k in ('shoulder', 'elbow'))
    w, rot, o = hand_frame(cfg, side)
    return s, e, w, rot[:, 0]


## body
def body_sdf(cfg):
    b, a  = cfg['body'], cfg['arms']
    prof  = body_profile(cfg)
    dprof = prof.derivative()

    def coat(p):
        r  = np.hypot(p[:, 0], p[:, 1])
        zc = np.clip(p[:, 2], 0.0, b['height'])
        d  = (r - prof(zc)) / np.sqrt(1.0 + dprof(zc) ** 2)
        return np.maximum(d, np.maximum(-p[:, 2], p[:, 2] - b['height']))

    def arm(p, side):
        s, e, w, u = arm_points(cfg, side)
        f   = (w - e) / np.linalg.norm(w - e)
        d   = np.minimum(sdf.round_cone(p, s, e, a['r'][0], a['r'][1]), sdf.round_cone(p, e, w + 2 * f, a['r'][1], a['r'][2]))
        return np.maximum(d, (p - w) @ u)
    return coat, arm


def body_mesh(cfg):
    b, a = cfg['body'], cfg['arms']
    coat, arm = body_sdf(cfg)
    st   = cfg['grid']['body']
    ## the arms alone get the underside fill, so the coat keeps its sharp belt groove
    fills = []
    for side in (1, -1):
        s, e, w, u = arm_points(cfg, side)
        pts = np.array([s, e, w])
        lo  = tuple(pts.min(0) - 8.0)
        hi  = tuple(pts.max(0) + 8.0)
        f   = sdf.underfill(lambda p, side=side: arm(p, side), lo, hi, st, cfg['grid']['angle'], cells=2)
        box_lo, box_hi = np.array(lo), np.array(hi)

        ## the fill stops at the wrist face, where the mitten goes
        def fa(p, f=f, box_lo=box_lo, box_hi=box_hi, w=w, u=u):
            out = np.full(len(p), 50.0)
            inb = np.all((p > box_lo + st) & (p < box_hi - st), axis=1)
            out[inb] = np.maximum(f(p[inb]), (p[inb] - w) @ u)
            return out
        fills.append(fa)

    def fn(p):
        d = coat(p)
        for fa in fills:
            d = sdf.smin(d, fa(p), a['blend'])
        return np.maximum(d, np.maximum(-p[:, 2], p[:, 2] - b['height']))
    r = max(b['profile_r']) + 1.5
    return organic(fn, (-r, -r, -0.6), (r, r, b['height'] + 0.6), st)


def guide_pin(cfg):
    b  = cfg['body']
    hw = b['pin_w'] / 2
    cs = CS([[(hw, b['pin_z']), (0.0, b['pin_z'] + hw), (-hw, b['pin_z']), (0.0, b['pin_z'] - hw)]])
    return along_y(cs, b['pin_tip_r'], b['bore_d'] / 2 + 1.0).rotate((0, 0, b['pin_ang'] - 90.0))


def name_cut(cfg):
    '''the name engraved into the body's bottom, mirrored to read from below'''
    b = cfg['body']
    if not b['name']:
        return None
    from matplotlib.textpath import TextPath
    from matplotlib.font_manager import FontProperties
    tp    = TextPath((0, 0), b['name'], size=1.0, prop=FontProperties(fname=b['name_font']))
    polys = [np.asarray(p) for p in tp.to_polygons() if len(p) > 2]
    cs    = CS(polys, m3.FillRule.EvenOdd)
    (x0, y0), (x1, y1) = cs.bounds()[:2], cs.bounds()[2:]
    cap   = TextPath((0, 0), 'H', size=1.0, prop=FontProperties(fname=b['name_font'])).get_extents().height
    cs    = cs.translate((-(x0 + x1) / 2, -(y0 + y1) / 2)).scale((b['name_cap'] / cap, b['name_cap'] / cap)).mirror((1, 0))
    return cs.extrude(b['name_depth'] + 0.5).translate((0, 0, -0.5))


def body(cfg):
    b, a, bt, bk, bu = cfg['body'], cfg['arms'], cfg['boots'], cfg['buckle'], cfg['buttons']
    m    = to_m(cached('body', cfg, lambda: body_mesh(cfg)))
    prof = body_profile(cfg)
    zb   = belt_z(cfg)
    rb   = b['bore_d'] / 2
    cut  = [cyl(rb, b['floor'], b['height'] + 1),
            revolve([(0, b['height'] - b['bore_chamfer']), (rb, b['height'] - b['bore_chamfer']),
                     (rb + b['bore_chamfer'] + 1, b['height'] + 1), (0, b['height'] + 1)])]
    ## buckle seat and the lock pin's hole
    hw, hh = bk['face_w'] / 2 + bk['seat_clear'], bk['face_h'] / 2 + bk['seat_clear']
    cut.append(box(-hw, hw, -60, bk['seat_y'], zb - hh, zb + hh))
    ## the seat's ceiling rises at 45 degrees toward the front, so it prints without a cantilever
    bevel = CS([[(bk['seat_y'], zb + hh - 0.01), (bk['seat_y'] - 8, zb + hh + 8), (bk['seat_y'] - 8, zb + hh - 0.01)]])
    cut.append(bevel.extrude(2 * hw).rotate((90, 0, 90)).translate((-hw, 0, 0)))
    rh = bk['hole_d'] / 2
    cut.append(along_y(teardrop(rh, hh - 0.6).translate((0, zb)), bk['seat_y'] - 1, -rb + 1))
    ## buttons
    for z in bu['z']:
        y = button_y(cfg, z)
        cut.append(along_y(CS.circle(bu['d'] / 2 + bu['seat_clear']).translate((0, z)), y - 10, y))
        cut.append(along_y(teardrop(bu['hole_d'] / 2, bu['hole_d'] / 2 + 0.3).translate((0, z)), y - 1, y + bu['hole_depth']))
    ## boot recesses and peg holes
    for side in (1, -1):
        rec = box(-bt['w'] / 2 - bt['clear'], bt['w'] / 2 + bt['clear'], -60, bt['back_y'] + bt['clear'], -1, bt['recess_h'])
        peg = cyl(bt['hole_d'] / 2, bt['recess_h'] - 0.5, bt['recess_h'] + bt['peg_len'] + 0.6, 0, bt['back_y'] - 3.0)
        cut.append((rec + peg).rotate((0, 0, side * bt['splay'])).translate((side * bt['x'], 0, 0)))
    ## mitten seats, flat, and their pin holes
    mt = cfg['mittens']
    for side in (1, -1):
        w, rot, o = hand_frame(cfg, side)
        x1   = mt['cuff_len'] + 2 * mt['r'][0] + 0.4
        seat = box(-0.2, x1, -mt['cuff_w'] / 2 - 0.4, mt['cuff_w'] / 2 + 0.4, 0, 15)
        hole = cyl(a['pin_hole_d'] / 2, -a['pin_depth'], 1.0, mt['cuff_len'] + mt['r'][0], 0)
        cut.append(place(seat + hole, rot, o))
    nm = name_cut(cfg)
    if nm is not None:
        cut.append(nm)
    m = m - M.batch_boolean(cut, OpType.Add)
    return m + guide_pin(cfg)


## belt and buckle
def belt(cfg):
    bl, zb = cfg['belt'], belt_z(cfg)
    ro, ri, e = bl['r_in'] + bl['t'], bl['r_in'], bl['edge']
    ring = revolve([(ri, 0), (ro - e, 0), (ro, e), (ro, bl['h'] - e), (ro - e, bl['h']), (ri, bl['h'])])
    ring = ring - box(-bl['gap_half'], bl['gap_half'], -60, 0, -1, bl['h'] + 1)
    return ring.translate((0, 0, zb - bl['h'] / 2))


def rounded_rect(w, h, r):
    return CS.square((w - 2 * r, h - 2 * r), True).offset(r, m3.JoinType.Round)


def buckle(cfg):
    '''the lock pin, in the assembly frame: face, chamber behind the slot, shaft, tip into the tube'''
    bk, zb = cfg['buckle'], belt_z(cfg)
    y_out  = bk['seat_y'] - bk['face_t']
    face   = along_y(rounded_rect(bk['face_w'], bk['face_h'], bk['face_r']), y_out, bk['seat_y'])
    shaft  = along_y(CS.circle(bk['shaft_d'] / 2), bk['seat_y'] - 0.01, bk['shaft_end_y'])
    tip    = along_y(CS.circle(bk['tip_d'] / 2), bk['shaft_end_y'] - 0.01, bk['tip_end_y'])
    m      = (face + shaft + tip).translate((0, 0, zb))
    slot   = along_y(CS.square((bk['slot_l'], bk['slot_w']), True), y_out - 1, bk['seat_y'] + 0.01)
    room   = along_y(CS.circle(bk['chamber_d'] / 2), bk['seat_y'], bk['seat_y'] + bk['chamber_h'])
    fi, fw = bk['frame_in'], bk['frame_w']
    frame_ = rounded_rect(bk['face_w'] - 2 * fi, bk['face_h'] - 2 * fi, max(bk['face_r'] - fi, 0.3)) - \
             rounded_rect(bk['face_w'] - 2 * fi - 2 * fw, bk['face_h'] - 2 * fi - 2 * fw, max(bk['face_r'] - fi - fw, 0.2))
    groove = along_y(frame_, y_out - 1, y_out + bk['frame_d'])
    ## the tip's end is chamfered so it finds the pocket
    m = m - (slot + room + groove).translate((0, 0, zb))
    return m


## key
def star(R, r, n=5, rot=90.0):
    a   = np.radians(rot + np.arange(2 * n) * 180.0 / n)
    rad = np.where(np.arange(2 * n) % 2 == 0, R, r)
    return CS([np.c_[rad * np.cos(a), rad * np.sin(a)]])


def key(cfg):
    '''flat key in its print pose: star bow at the top (+y), T bar at the bottom'''
    k  = cfg['key']
    rr = k['star_round']
    bow   = star(k['star_R'] + rr * 0.6, k['star_r'] + rr * 0.6).offset(-rr, m3.JoinType.Round).offset(rr, m3.JoinType.Round)
    y_bot = -k['star_r'] * 0.5
    shaft = CS.square((k['shaft_w'], k['shaft_len'] + 1.0)).translate((-k['shaft_w'] / 2, y_bot - k['shaft_len']))
    y_bar = y_bot - k['shaft_len']
    bar   = CS.square((k['bar_l'], k['bar_h'])).translate((-k['bar_l'] / 2, y_bar - k['bar_h'])).offset(-0.4, m3.JoinType.Round).offset(0.4, m3.JoinType.Round)
    m     = (bow + shaft + bar).extrude(k['t'])
    ## chamfer the shaft's long edges so it turns in a slot only a little wider than it
    c     = k['t'] / (2 + np.sqrt(2))
    for sx in (1, -1):
        for z in (0.0, k['t']):
            edge = M.cube((2 * c, k['shaft_len'] + 0.02, 2 * c), True).rotate((0, 45, 0))
            m    = m - edge.translate((sx * k['shaft_w'] / 2, y_bot - k['shaft_len'] / 2, z))
    return m


def key_len(cfg):
    k = cfg['key']
    return k['star_R'] + k['star_r'] * 0.5 + k['shaft_len'] + k['bar_h']


## maze tube and cap
def maze_cut(cfg, maze):
    t   = cfg['tube']
    R   = t['od'] / 2
    hw  = t['groove_w'] / 2
    ro  = R + 1.0
    rf  = t['floor_r']
    stp = 360.0 / t['cols']
    dl  = np.degrees(hw / R)

    def vslab(ang, z0, z1):
        return CS.square((ro - rf, 2 * hw)).translate((rf, -hw)).extrude(z1 - z0).translate((0, 0, z0)).rotate((0, 0, ang))
    pieces = []
    for e in maze.edges:
        a, b = sorted(e)
        za, zb = mzm.cell_z(cfg, a[0]), mzm.cell_z(cfg, b[0])
        if a[1] == b[1]:
            pieces.append(vslab(mzm.cell_ang(cfg, a[1]), min(za, zb) - hw, max(za, zb) + hw))
        else:
            c0 = a[1] if (b[1] - a[1]) % t['cols'] == 1 else b[1]
            a0 = mzm.cell_ang(cfg, c0)
            pieces.append(sector(rf, ro, a0 - dl, a0 + stp + dl, za - hw, za + hw))
    pieces.append(vslab(mzm.cell_ang(cfg, maze.exit), -1.0, mzm.cell_z(cfg, t['rows'] - 1) + hw))
    return M.batch_boolean(pieces, OpType.Add)


def pocket(cfg):
    '''the buckle tip's pocket in the tube (tube frame)'''
    bk, m = cfg['buckle'], cfg['maze']
    z     = mzm.cell_z(cfg, m['pocket_row'])
    ang   = mzm.cell_ang(cfg, m['pocket_col'])
    hole  = along_y(CS.circle(bk['pocket_d'] / 2).translate((0, z)), bk['pocket_r'], cfg['tube']['od'] / 2 + 1)
    return hole.rotate((0, 0, ang - 90.0))


def d_shape(r, flat):
    return CS.circle(r) ^ CS.square((4 * r, 2 * r + flat)).translate((-2 * r, -2 * r))


def tube(cfg, maze):
    t, th = cfg['tube'], cfg['thread']
    R, ch = t['od'] / 2, t['chamfer']
    m  = revolve([(0, 0), (R - ch, 0), (R, ch), (R, t['len']), (0, t['len'])])
    m  = m - maze_cut(cfg, maze) - pocket(cfg)
    cav = revolve([(0, th['len'] - 0.1), (t['cavity_r'], th['len'] - 0.1), (t['cavity_r'], t['cavity_top']),
                   (t['roof_r'], t['cavity_top'] + t['cavity_r'] - t['roof_r']), (0, t['cavity_top'] + t['cavity_r'] - t['roof_r'])])
    thr = screw(th['crest_r'], th['root_r'], th['pitch'], -1.0, th['len'])
    lead = revolve([(0, -1), (th['root_r'] + 0.3, -1), (th['root_r'] + 0.3, 0.0), (th['crest_r'] - 0.2, 1.5), (0, 1.5)])
    m  = m - cav - thr - lead
    bz = t['len']
    boss = d_shape(t['boss_r'], t['boss_flat']).extrude(t['boss_h']).translate((0, 0, bz - 0.01))
    boss = boss ^ revolve([(0, bz - 1), (t['boss_r'] + 1, bz - 1), (t['boss_r'] + 1, bz + t['boss_h'] - 1.6),
                           (t['boss_r'] - 0.6, bz + t['boss_h']), (0, bz + t['boss_h'])])
    return m + boss


def cap(cfg):
    '''flush threaded cap with the key slot (tube frame; its face is the tube's open end)'''
    th, c = cfg['thread'], cfg['cap']
    m  = screw(th['crest_r'] - th['clear'], th['root_r'] - th['clear'], th['pitch'], 0.0, th['len'])
    rmax = th['root_r'] - th['clear']
    m  = m ^ revolve([(0, 0), (rmax - 0.4, 0), (rmax + 0.1, 0.5), (rmax + 0.1, th['len'] - 1.0),
                      (rmax - 0.9, th['len']), (0, th['len'])])
    slot = CS.square((c['slot_l'], c['slot_w']), True).extrude(c['slot_d'] + 1).translate((0, 0, -1))
    return m - slot


## head
def head_sdf(cfg):
    h = cfg['head']

    def fn(p):
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        ## collar: a rounded ring, (r, z) rounded box
        r   = np.hypot(x, y)
        q   = np.c_[np.abs(r - h['collar_r'] / 2) - (h['collar_r'] / 2 - h['collar_round']),
                    np.abs(z - h['collar_h'] / 2) - (h['collar_h'] / 2 - h['collar_round'])]
        col = np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - h['collar_round']
        d   = sdf.sphere(p, h['ball_c'], h['ball_r'])
        d   = sdf.smin(d, sdf.ellipsoid(p, h['beard_c'], np.array(h['beard_r'])), h['beard_k'])
        ## sideburns join the beard to the hair under the hat
        for sx in (1, -1):
            d = sdf.smin(d, sdf.ellipsoid(p, (sx * 14.5, -9.0, 22.0), np.array([6.5, 8.5, 9.5])), 3.0)
        d   = sdf.smin(d, col, 3.0)
        ## beard: soft vertical waves on its front
        wave = 0.35 * np.sin(x * 2 * np.pi / 3.4 + 0.15 * z) * np.clip((-y - 12.0) / 6.0, 0, 1) * np.clip((24.0 - z) / 4.0, 0, 1)
        d   = d - wave
        ## mustache: two lobes, outer ends raised
        for sx in (1, -1):
            c  = np.array(h['mus_c']) * (sx, 1, 1)
            a  = np.radians(sx * h['mus_tilt'])
            rot = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
            pl = (p - c) @ rot
            d  = sdf.smin(d, sdf.ellipsoid(pl, (0, 0, 0), np.array(h['mus_r'])), 1.2)
        d   = np.maximum(d, z - h['seat_z'])
        return np.maximum(d, -z)
    return fn


def face_oval(cfg, grow, y0, y1):
    h = cfg['head']
    a, b = h['face_size'][0] / 2 + grow, h['face_size'][1] / 2 + grow
    cs = CS.circle(1.0).scale((a, b)).translate((h['face_c'][0], h['face_c'][1]))
    return along_y(cs, y0, y1)


def boss(cfg):
    '''the bayonet boss on the head (head frame)'''
    h, b = cfg['head'], cfg['boss']
    z0   = h['seat_z']
    z1   = z0 + b['cyl_h']
    z2   = z1 + b['r'] - b['top_r']
    m    = revolve([(0, z0 - 1), (b['r'], z0 - 1), (b['r'], z1), (b['top_r'], z2), (0, z2)])
    for ang, w in zip((b['lug_ang'], b['lug_ang'] + 180.0), b['lug_w']):
        m = m + sector(b['r'] - 0.5, b['lug_r'], ang - w / 2, ang + w / 2, z0 + b['lug_z'][0], z0 + b['lug_z'][1])
    return m, z2


def gravity_xy(cfg):
    g = cfg['gravity']
    return g['r'] * np.cos(np.radians(g['ang'])), g['r'] * np.sin(np.radians(g['ang']))


def glyph(kind, hn):
    '''
    One symbol of the hint, drawn in (u, v) with v up the cone and u to the right, as seen from outside.

    Args:
        kind (str) : pull, push, cw, acw (seen from outside or above) or dot
        hn   (dict): the hint block of the config

    Returns:
        CrossSection: the symbol, centred on the origin
    '''
    w, h, s = hn['width'], hn['height'], hn['stroke']
    if kind == 'dot':
        return CS.circle(hn['dot_d'] / 2, 32)
    if kind in ('pull', 'push'):
        hl = 0.42 * h                                # [mm] arrowhead length
        cs = CS.square((s, h - hl + 0.3)).translate((-s / 2, -h / 2))
        cs = cs + CS([[(-0.4 * w, h / 2 - hl), (0.4 * w, h / 2 - hl), (0.0, h / 2)]])
        return cs if kind == 'pull' else cs.mirror((0, 1))
    ## curved arrow: an arc swept clockwise with a head at its end
    rc  = 0.5 * (min(w, h) - s) - 0.3
    th  = np.radians(np.linspace(100.0, -150.0, 60))
    arc = np.r_[np.c_[(rc + s / 2) * np.cos(th), (rc + s / 2) * np.sin(th)],
                np.c_[(rc - s / 2) * np.cos(th[::-1]), (rc - s / 2) * np.sin(th[::-1])]][::-1]   # anticlockwise outline
    p1  = rc * np.array([np.cos(th[-1]), np.sin(th[-1])])
    er  = p1 / rc
    tg  = np.array([np.sin(th[-1]), -np.cos(th[-1])])
    cs  = CS([arc]) + CS([[tuple(p1 + 0.75 * w * 0.5 * er), tuple(p1 - 0.75 * w * 0.5 * er), tuple(p1 + 0.36 * h * tg)]])
    return cs if kind == 'cw' else cs.mirror((1, 0))


def hint_cut(cfg, maze):
    '''
    The maze's moves as a ring of symbols engraved in the boss's 45 degree cone, under the hat (head frame).

    Args:
        cfg  (dict): config
        maze (Maze): the maze, for its moves

    Returns:
        Manifold: the engraving to cut, or None when the hint is off
    '''
    hn, b = cfg['hint'], cfg['boss']
    if not hn['on']:
        return None
    kinds = ['dot'] + [{'out': 'pull'}.get(k, k) for k, _, _, _ in maze.moves()]
    ztop  = cfg['head']['seat_z'] + b['cyl_h'] + b['r'] - b['top_r']
    r, d  = hn['r'], hn['depth']
    zc    = ztop - (r - b['top_r'])                 # [mm] cone surface at the ring's radius
    pitch = (360.0 - hn['gap']) / (len(kinds) - 1)
    ez    = np.array([0.0, 0.0, 1.0])
    cuts  = []
    for k, kind in enumerate(kinds):
        phi = np.radians(cfg['gravity']['ang'] + hn['gap'] / 2 + k * pitch)
        er  = np.array([np.cos(phi), np.sin(phi), 0.0])
        eu  = np.array([-np.sin(phi), np.cos(phi), 0.0])
        rot = np.c_[eu, (ez - er) / np.sqrt(2), (ez + er) / np.sqrt(2)]
        cuts.append(place(glyph(kind, hn).extrude(2 * d + 2).translate((0, 0, -d - 1)), rot, r * er + zc * ez))
    ## an even depth: nothing deeper than the cone moved in by depth
    ro    = b['r'] + 2
    inner = revolve([(0, zc - 20), (ro, zc - 20), (ro, ztop - (ro - b['top_r']) - d * np.sqrt(2)), (0, ztop + b['top_r'] - d * np.sqrt(2))])
    return M.batch_boolean(cuts, OpType.Add) - inner


def head(cfg, maze=None):
    h, b, g, t = cfg['head'], cfg['boss'], cfg['gravity'], cfg['tube']
    st = cfg['grid']['head']
    lo = (-28, -30, -0.6)
    hi = (28, 26, h['seat_z'] + 0.6)
    m  = to_m(cached('head', cfg, lambda: organic(head_sdf(cfg), lo, hi, st, cfg['grid']['angle'], 0.0)))
    bm, ztop = boss(cfg)
    m  = m + bm
    cut = [face_oval(cfg, h['face_clear'], -40, h['face_floor_y'])]
    ## nose hole through the face into the head, eye holes are in the face plate
    cut.append(along_y(CS.circle(h['nose_hole_d'] / 2).translate((0, h['nose_z'])), -40, h['face_floor_y'] + h['nose_hole_depth'] - 3.0))
    ## D socket for the tube's boss, with a chamfered mouth
    sock = d_shape(t['boss_r'] + t['boss_clear'], t['boss_flat'] + t['boss_clear']).extrude(h['socket_depth'] + 1).translate((0, 0, -1))
    cut.append(sock + revolve([(0, -1), (t['boss_r'] + t['boss_clear'] + 1.5, -1), (t['boss_r'] + t['boss_clear'], 0.5), (0, 0.5)]))
    ## gravity pin hole: square, under the pin when the hat is locked
    gx, gy = gravity_xy(cfg)
    hc     = g['tip'] / 2 + g['clear']
    zs     = ztop - (g['r'] - b['top_r'])           # cone surface at the pin's radius
    cut.append(square_z(hc, zs - g['hole_depth'], ztop + 1, gx, gy))
    ## key slot down the middle of the boss
    kx, ky = b['key_slot'][0] / 2, b['key_slot'][1] / 2
    cut.append(box(-kx, kx, -ky, ky, ztop - b['key_depth'], ztop + 1))
    hc = hint_cut(cfg, maze) if maze is not None else None
    if hc is not None:
        cut.append(hc)
    return m - M.batch_boolean(cut, OpType.Add)


def face_plate(cfg):
    '''skin-coloured face, pressed into the head's recess (head frame)'''
    h  = cfg['head']
    y0 = h['face_floor_y']
    m  = face_oval(cfg, 0.0, -40, y0)
    dome = M.sphere(h['ball_r'] + h['face_proud']).translate(tuple(h['ball_c']))
    m  = m ^ dome
    ## cheeks: the dome is widened a touch at the sides of the nose
    for sx in (1, -1):
        m = m + (M.sphere(2.8).scale((1.1, 0.55, 0.8)).translate((sx * 6.6, face_front_y(cfg, 6.6, h['nose_z']) + 0.6, h['nose_z'] + 0.4))
                 ^ face_oval(cfg, -0.6, -40, y0))
    yf   = face_front_y(cfg, h['eye_x'], h['eye_z'])
    eyes = [along_y(CS.circle(h['eye_hole_d'] / 2).translate((sx * h['eye_x'], h['eye_z'])), -40, yf + h['eye_hole_depth'])
            for sx in (1, -1)]
    nose = along_y(CS.circle(h['nose_hole_d'] / 2).translate((0, h['nose_z'])), -40, y0 + 1)
    return m - M.batch_boolean(eyes + [nose], OpType.Add)


NOSE_BACK = 4.6     # [mm] print height of the nose ball's flat back (the peg is below it)


def nose(cfg):
    '''red nose in its print pose: peg on the bed, ball above with its back cut flat'''
    h  = cfg['head']
    st = cfg['grid']['small']
    r  = h['nose_r']
    zc = NOSE_BACK + r - 0.6

    def fn(p):
        return sdf.sphere(p, (0, 0, zc), r)
    tm = cached('nose', cfg, lambda: organic(fn, (-r - 1, -r - 1, NOSE_BACK - 0.6), (r + 1, r + 1, zc + r + 1), st,
                                             cfg['grid']['angle'], NOSE_BACK))
    return to_m(tm) + cyl(h['nose_peg_d'] / 2, 0, NOSE_BACK + 0.5)


def face_front_y(cfg, x, z):
    '''[mm] y of the face plate's front at (x, z) (head frame)'''
    h = cfg['head']
    c = h['ball_c']
    return c[1] - np.sqrt((h['ball_r'] + h['face_proud']) ** 2 - (x - c[0]) ** 2 - (z - c[2]) ** 2)


def nose_place(cfg):
    '''print pose to head frame: print z points -y (out of the face), the flat back on the face'''
    h = cfg['head']
    return np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float), (0.0, face_front_y(cfg, 0.0, h['nose_z']) - h['nose_gap'] + NOSE_BACK, h['nose_z'])


## hat
def bezier(p0, p1, p2, t):
    t = np.asarray(t)[:, None]
    return (1 - t) ** 2 * p0 + 2 * t * (1 - t) * p1 + t ** 2 * p2


def hat_axis(cfg, n=24):
    ht = cfg['hat']
    gx, gy = gravity_xy(cfg)
    p0 = np.array([0.0, 0.0, ht['cone_z0']])
    p1 = np.array(ht['bend'], float)
    p2 = np.array([gx, gy, ht['apex_z']])
    t  = np.linspace(0, 1, n)
    return bezier(p0, p1, p2, t), ht['cone_r0'] + (ht['apex_r'] - ht['cone_r0']) * t


def hat_sdf(cfg):
    ht = cfg['hat']
    sw = cfg['layers']['swap_z']
    cpts, crad = hat_axis(cfg)

    def fn(p):
        r   = np.hypot(p[:, 0], p[:, 1])
        ## band: (r, z) box from z = -5 to the swap height with rounded corners, cut flat at z = 0
        rb  = ht['band_round']
        q   = np.c_[np.abs(r - ht['band_r'] / 2) - (ht['band_r'] / 2 - rb), np.abs(p[:, 2] - (sw - 5) / 2) - ((sw + 5) / 2 - rb)]
        band = np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - rb
        cone = np.full(len(p), 1e3)
        for i in range(len(cpts) - 1):
            cone = np.minimum(cone, sdf.round_cone(p, cpts[i], cpts[i + 1], crad[i], crad[i + 1]))
        cone = np.maximum(cone, p[:, 2] - ht['apex_z'])
        d    = sdf.smin(band, cone, 1.5)
        return np.maximum(d, -p[:, 2])
    return fn


def hat(cfg):
    ht, b, g = cfg['hat'], cfg['boss'], cfg['gravity']
    st = cfg['grid']['hat']
    R  = ht['band_r'] + 1
    m  = to_m(cached('hat', cfg, lambda: organic(hat_sdf(cfg), (-R, -R, -0.6), (R, R, ht['apex_z'] + 0.6), st, cfg['grid']['angle'], 0.0)))
    c  = b['clear']
    ## cavity: the boss grown by the clearance (hat frame: z = 0 on the seat)
    k  = b['r'] + b['cyl_h'] + c * np.sqrt(2)          # r + z on the cavity's cone
    zr = b['cyl_h'] + b['r'] - b['top_r'] + c           # roof
    cav = revolve([(0, -1), (b['r'] + c, -1), (b['r'] + c, k - b['r'] - c), (k - zr, zr), (0, zr)])
    cut = [cav]
    ## bayonet: an entry slot where each lug comes in, and a run to where it locks
    lz0, lz1 = b['lug_z'][0] - c, b['lug_z'][1] + c
    rr = b['lug_r'] + c
    da = np.degrees(c / b['r'])
    for ang, w in zip((b['lug_ang'], b['lug_ang'] + 180.0), b['lug_w']):
        a_in = ang - b['lock_turn']
        cut.append(sector(b['r'] - 0.5, rr, a_in - w / 2 - da, a_in + w / 2 + da, -1, lz1))
        cut.append(sector(b['r'] - 0.5, rr, a_in - w / 2 - da, ang + w / 2 + da, lz0, lz1))
    ## gravity bore: narrow at the bottom (keeps the pin), wide above, open at the apex for the pin and pom-pom
    gx, gy = gravity_xy(cfg)
    cut.append(square_z(g['tip'] / 2 + g['clear'], 0.0, g['step_z'] + 0.01, gx, gy))
    cut.append(square_z(g['body'] / 2 + g['clear'], g['step_z'], ht['apex_z'] + 1, gx, gy))
    return m - M.batch_boolean(cut, OpType.Add)


def pompom(cfg):
    '''pom-pom in the hat frame: ball over the apex, square peg into the bore'''
    pp, ht = cfg['pompom'], cfg['hat']
    gx, gy = gravity_xy(cfg)
    st = cfg['grid']['small']
    r  = pp['r']
    zc = ht['apex_z'] + pp['lift']

    def fn(p):
        d = sdf.sphere(p, (gx, gy, zc), r)
        return np.maximum(d, ht['apex_z'] - p[:, 2])
    lo = (gx - r - 1, gy - r - 1, ht['apex_z'] - 0.6)
    hi = (gx + r + 1, gy + r + 1, zc + r + 1)
    m  = to_m(cached('pompom', cfg, lambda: organic(fn, lo, hi, st, cfg['grid']['angle'], ht['apex_z'])))
    return m + square_z(pp['peg'] / 2, ht['apex_z'] - pp['peg_len'], ht['apex_z'] + 0.5, gx, gy)


def gravity_pin(cfg):
    '''square pin, in the hat frame where it rests when the hat is locked and Santa stands up'''
    g, h = cfg['gravity'], cfg['hat']
    gx, gy = gravity_xy(cfg)
    s  = g['step_z']
    tip  = square_z(g['tip'] / 2, s - g['tip_len'], s + 0.01, gx, gy)
    body = square_z(g['body'] / 2, s, s + g['body_len'], gx, gy)
    ## chamfer the tip's end so it drops into its hole
    ch = revolve([(0, s - g['tip_len'] - 0.01), (g['tip'] / 2 * np.sqrt(2) - 0.5, s - g['tip_len'] - 0.01),
                  (g['tip'] / 2 * np.sqrt(2) + 0.1, s - g['tip_len'] + 0.6), (g['tip'] / 2 * np.sqrt(2) + 0.1, s + g['body_len'] + 1),
                  (0, s + g['body_len'] + 1)]).translate((gx, gy, 0))
    return (tip ^ ch) + body


## small black parts
def button(cfg):
    '''flat button with a peg, built face down (print pose): face at z = 0, peg up'''
    bu = cfg['buttons']
    r  = bu['d'] / 2
    m  = revolve([(0, 0), (r - 0.5, 0), (r, 0.5), (r, bu['t']), (0, bu['t'])])
    peg = revolve([(0, bu['t'] - 0.1), (bu['peg_d'] / 2, bu['t'] - 0.1), (bu['peg_d'] / 2, bu['t'] + bu['peg_len'] - 0.4),
                   (bu['peg_d'] / 2 - 0.4, bu['t'] + bu['peg_len']), (0, bu['t'] + bu['peg_len'])])
    return m + peg


def eye(cfg):
    e = cfg['eyes']
    m = revolve([(0, 0), (e['d'] / 2 - 0.3, 0), (e['d'] / 2, 0.3), (e['d'] / 2, e['t']), (0, e['t'])])
    return m + cyl(e['peg_d'] / 2, e['t'] - 0.1, e['t'] + e['peg_len'])


def boot(cfg, side):
    '''boot toe with its back block and peg, in the assembly frame'''
    bt = cfg['boots']
    st = cfg['grid']['small']
    w  = bt['w'] / 2

    def fn(p):
        q = p.copy()
        toe  = sdf.ellipsoid(q, (0, bt['front_y'] + bt['toe_len'], 0.0), np.array([w, bt['toe_len'], bt['toe_h']]))
        y0, y1 = bt['front_y'] + bt['toe_len'], bt['back_y']
        hb   = (bt['recess_h'] - 0.2) / 2
        shin = sdf.rbox(q, (0, (y0 + y1) / 2, hb - 1), (w, abs(y1 - y0) / 2, hb + 1), 1.0)
        d = sdf.smin(toe, shin, 1.0)
        return np.maximum(np.maximum(d, -q[:, 2]), q[:, 1] - bt['back_y'])
    lo = (-w - 1, bt['front_y'] - 1, -0.6)
    hi = (w + 1, bt['back_y'] + 1, bt['toe_h'] + 1)
    m  = to_m(cached('boot', cfg, lambda: organic(fn, lo, hi, st)))
    m  = m + cyl(bt['peg_d'] / 2, bt['recess_h'] - 0.3, bt['recess_h'] - 0.2 + bt['peg_len'], 0, bt['back_y'] - 3.0)
    return m.rotate((0, 0, side * bt['splay'])).translate((side * bt['x'], 0, 0))


def mitten(cfg, thumb):
    '''
    Mitten in its print pose: flat back on the bed, cuff at x = 0, the hand along +x.

    Args:
        cfg   (dict) : config
        thumb (float): +1 or -1, the side (y) of the thumb
    '''
    mt, a = cfg['mittens'], cfg['arms']
    st = cfg['grid']['small']
    r0, r1 = mt['r']
    cl = mt['cuff_len']

    def fn(p):
        d = sdf.ellipsoid(p, (cl + r0 - 0.6, 0, 0), np.array([r0, r1, mt['h']]))
        d = sdf.smin(d, sdf.ellipsoid(p, (cl + r0 * 0.7, thumb * (r1 - 0.2), 0.4), np.array([2.6, mt['thumb_r'], 2.2])), 0.8)
        cuff = sdf.rbox(p, (cl / 2, 0, mt['cuff_h'] / 2 - 1), (cl / 2, mt['cuff_w'] / 2, mt['cuff_h'] / 2 + 1), 1.0)
        d = sdf.smin(d, cuff, 0.6)
        return np.maximum(np.maximum(d, -p[:, 2]), -p[:, 0])
    lo = (-0.6, -r1 - 3, -0.6)
    hi = (cl + 2 * r0 + 1, r1 + 3, mt['cuff_h'] + 1)
    m  = to_m(cached('mitten%+d' % thumb, cfg, lambda: organic(fn, lo, hi, st, cfg['grid']['angle'], 0.0)))
    return m - cyl(a['pin_hole_d'] / 2, -1, mt['pin_depth'], cl + r0, 0)


def mitten_place(cfg, side):
    '''print pose to assembly frame, and the side of the thumb (the upper side of the hand)'''
    w, rot, o = hand_frame(cfg, side)
    return rot, o, 1.0 if rot[2, 1] > 0 else -1.0


## the whole set
def parts(cfg):
    '''
    Every part in the assembly frame (Santa closed), with its print pose.

    Args:
        cfg (dict): config

    Returns:
        dict: name -> {'m': Manifold in the assembly frame, 'print': Manifold in its print pose,
              'colour': display colour, 'plate': plate name, 'count': copies}
    '''
    maze = mzm.build(cfg)
    hz   = cfg['body']['height']
    sz   = hz + cfg['head']['seat_z']
    tz   = cfg['tube']['z0']
    zb   = belt_z(cfg)
    out  = {}

    def add(name, m, prn, colour, plate):
        out[name] = {'m': m, 'print': prn, 'colour': colour, 'plate': plate}

    b = body(cfg)
    add('body', b, b, '#c8102e', 'red')
    ht = hat(cfg)
    add('hat', ht.translate((0, 0, sz)), ht, '#c8102e', 'red')
    hd = head(cfg, maze)
    add('head', hd.translate((0, 0, hz)), hd, '#efe6d2', 'white')
    pp = pompom(cfg)
    add('pompom', pp.translate((0, 0, sz)), pp.translate((0, 0, -cfg['hat']['apex_z'] + cfg['pompom']['peg_len'])), '#efe6d2', 'white')
    tb = tube(cfg, maze)
    add('tube', tb.translate((0, 0, tz)), tb, '#efe6d2', 'white')
    cp = cap(cfg)
    add('cap', cp.translate((0, 0, tz)), cp, '#d8b45a', 'gold')
    bk = buckle(cfg)
    add('buckle', bk, bk.rotate((90, 0, 0)).translate((0, 0, -(cfg['buckle']['seat_y'] - cfg['buckle']['face_t']))), '#d8b45a', 'gold')
    fp = face_plate(cfg)
    add('face', fp.translate((0, 0, hz)), fp.rotate((-90, 0, 0)).translate((0, 0, cfg['head']['face_floor_y'])), '#e8c9a0', 'gold')
    ky = key(cfg)
    ## stored standing in the head's slot, star up, its bar on the slot's floor
    kz = hz + boss(cfg)[1] - cfg['boss']['key_depth']
    kb = cfg['key']['star_R'] + 0.0
    k_asm = ky.rotate((90, 0, 0)).translate((0, cfg['key']['t'] / 2, 0))
    kmin = k_asm.bounding_box()[2]
    add('key', k_asm.translate((0, 0, kz - kmin + 0.2)), ky, '#d8b45a', 'gold')
    bl = belt(cfg)
    add('belt', bl, bl.translate((0, 0, -(zb - cfg['belt']['h'] / 2))), '#1a1a1a', 'black')
    gp = gravity_pin(cfg)
    gmin = gp.bounding_box()[2]
    add('gravity_pin', gp.translate((0, 0, sz)), gp.rotate((180, 0, 0)).translate((0, 0, gp.bounding_box()[5])), '#1a1a1a', 'black')
    prof = body_profile(cfg)
    bu = button(cfg)
    for i, z in enumerate(cfg['buttons']['z'], 1):
        y = button_y(cfg, z) - cfg['buttons']['t']
        ## print pose: face at z = 0, peg up; assembly: face toward -y, peg along +y
        add('button%d' % i, bu.rotate((-90, 0, 0)).translate((0, y, z)), bu, '#1a1a1a', 'black')
    ey = eye(cfg)
    h  = cfg['head']
    for sx, nm in ((1, 'eye_l'), (-1, 'eye_r')):
        ## seated in the face plate's hole, face out
        yf = face_front_y(cfg, sx * (h['eye_x'] - cfg['eyes']['d'] / 2), h['eye_z'])
        add(nm, ey.rotate((-90, 0, 0)).translate((sx * h['eye_x'], yf - cfg['eyes']['t'] - 0.05, hz + h['eye_z'])), ey, '#1a1a1a', 'black')
    ns = nose(cfg)
    rot, t = nose_place(cfg)
    add('nose', place(ns, rot, t).translate((0, 0, hz)), ns, '#c8102e', 'nose')
    for side, nm in ((1, 'boot_l'), (-1, 'boot_r')):
        bt = boot(cfg, side)
        add(nm, bt, bt.translate((-side * cfg['boots']['x'], 0, 0)).rotate((0, 0, -side * cfg['boots']['splay'])), '#1a1a1a', 'black')
    for side, nm in ((1, 'mitten_l'), (-1, 'mitten_r')):
        rot, o, th = mitten_place(cfg, side)
        mt = mitten(cfg, th)
        add(nm, place(mt, rot, o), mt, '#1a1a1a', 'black')
    return out, maze


def fit_test(cfg, pts):
    '''
    Short pieces cut from the real parts, in their print poses, to try every fit before the long prints.

    Args:
        cfg (dict): config
        pts (dict): parts()

    Returns:
        dict: name -> Manifold in its print pose
    '''
    f  = cfg['fit']
    zb = belt_z(cfg)
    body = pts['body']['m']
    head = pts['head']['print']
    tube = pts['tube']['print']
    hat  = pts['hat']['print']
    out  = {}
    z0, z1 = f['bore_z']
    out['fit_bore']     = (body ^ cyl(f['bore_r'], z0, z1)).translate((0, 0, -z0))
    out['fit_tube']     = tube ^ cyl(30, -1, f['tube_z'])
    out['fit_boss']     = (tube ^ cyl(30, f['boss_z'], 200)).translate((0, 0, -f['boss_z']))
    out['fit_socket']   = head ^ cyl(f['socket_r'], -1, f['socket_z'])
    out['fit_head_top'] = (head ^ cyl(40, f['head_top_z'], 100)).translate((0, 0, -f['head_top_z']))
    out['fit_hat']      = hat ^ cyl(40, -1, f['hat_z'])
    x, y0, y1, h = f['buckle_box']
    out['fit_buckle']   = (body ^ box(-x, x, y0, y1, zb - h, zb + h)).translate((0, 0, -(zb - h)))
    x, y0, y1, h = f['button_box']
    zt = cfg['buttons']['z'][0]
    out['fit_button']   = (body ^ box(-x, x, y0, y1, zt - h, zt + h)).translate((0, 0, -(zt - h)))
    x, y0, y1, za, zz = f['face_box']
    out['fit_face']     = (head ^ box(-x, x, y0, y1, za, zz)).translate((0, 0, -za))
    return out


def pieces(cfg):
    '''every printable piece (parts and fit-test pieces) in its print pose, the parts, and the maze'''
    pts, maze = parts(cfg)
    out = {n: p['print'] for n, p in pts.items()}
    out.update(fit_test(cfg, pts))
    return out, pts, maze


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--config', default=os.path.join(here, 'config.json'))
    parser.add_argument('--out', default=os.path.join(here, 'out', 'stl'))
    args = parser.parse_args()
    cfg  = mzm.load_cfg(args.config)
    pts, maze = parts(cfg)
    os.makedirs(args.out, exist_ok=True)
    for name, p in pts.items():
        bb = np.array(p['print'].bounding_box())
        print('%-12s %-6s vol %7.2f cm3  print size %5.1f x %5.1f x %5.1f  genus %d' %
              (name, p['plate'], p['m'].volume() / 1000, *(bb[3:] - bb[:3]), p['m'].genus()))
        to_tm(p['print']).export(os.path.join(args.out, name + '.stl'))


if __name__ == '__main__':
    main()
