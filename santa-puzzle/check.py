#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Checks of the Santa maze box, on the real solids:

- every part is one closed solid, and no two parts overlap when Santa is closed;
- the guide pin runs the whole way out of the maze without touching the tube,
  and a move into a wall does touch it (so the check can fail);
- the maze read back from the tube's surface (a radius map, as for the
  snowman) has exactly the cells and passages the maze was made from;
- the hat goes on and locks through its bayonet, the lugs hold it down, the
  gravity pin stops it turning while it is down and clears it when it is up;
- the key goes through the buckle's slot, turns in the chamber and then hooks
  the buckle face; the buckle slides in and out; the cap screws in;
- the print poses have no islands that start in the air.

Exits with status 1 if any check fails.

Usage:
    python check.py [--quick]
'''
import argparse
import itertools
import os
import sys

import numpy as np
from manifold3d import Manifold as M, CrossSection as CS
from scipy import ndimage as nd

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import santa as S
import maze as mzm

TOL  = 0.5      # [mm3] intersection volume counted as touching
fails = []


def report(ok, text):
    print(('ok    ' if ok else 'FAIL  ') + text)
    if not ok:
        fails.append(text)


def vol(a, b):
    '''[mm3] volume of the intersection, 0 when the boxes do not meet'''
    ba, bb = np.array(a.bounding_box()), np.array(b.bounding_box())
    if np.any(ba[:3] > bb[3:]) or np.any(bb[:3] > ba[3:]):
        return 0.0
    return (a ^ b).volume()


def solids(pts):
    for name, p in pts.items():
        n = len(p['m'].decompose())
        report(n == 1 and p['m'].volume() > 0, '%s is one closed solid (%d piece%s, %.2f cm3)' %
               (name, n, '' if n == 1 else 's', p['m'].volume() / 1000))


def closed_overlaps(pts):
    worst = []
    for a, b in itertools.combinations(pts, 2):
        v = vol(pts[a]['m'], pts[b]['m'])
        if v > TOL:
            worst.append((v, a, b))
    for v, a, b in sorted(worst, reverse=True):
        report(False, 'closed: %s and %s overlap by %.2f mm3' % (a, b, v))
    report(not worst, 'closed: no two of the %d parts overlap' % len(pts))


def tube_pose(cfg, th, z):
    '''rotation [deg] and lift [mm] of the tube that put the pin at tube angle th and tube height z'''
    return cfg['body']['pin_ang'] - th, cfg['body']['pin_z'] - cfg['tube']['z0'] - z


def maze_run(cfg, pts, maze, step=0.4):
    '''move the tube along the way out (pin centre on the cell centres) and look for contact with the pin'''
    pin  = S.guide_pin(cfg)
    tube = pts['tube']['m']
    path = maze.path()
    ## unwrapped angles of the way, then the pull out past the end
    th   = [mzm.cell_ang(cfg, path[0][1])]
    for (r0, c0), (r1, c1) in zip(path[:-1], path[1:]):
        d = (c1 - c0 + maze.cols // 2) % maze.cols - maze.cols // 2
        th.append(th[-1] + d * 360.0 / maze.cols)
    zs   = [mzm.cell_z(cfg, r) for r, _ in path]
    pts_ = list(zip(th, zs)) + [(th[-1], -4.0)]
    worst, n = 0.0, 0
    rt   = cfg['tube']['od'] / 2
    for (t0, z0), (t1, z1) in zip(pts_[:-1], pts_[1:]):
        k = max(2, int(np.hypot(np.radians(t1 - t0) * rt, z1 - z0) / step))
        for f in np.linspace(0, 1, k):
            rz, dz = tube_pose(cfg, t0 + f * (t1 - t0), z0 + f * (z1 - z0))
            v = vol(pin, tube.rotate((0, 0, rz)).translate((0, 0, dz)))
            worst = max(worst, v)
            n += 1
    report(worst < 0.05, 'maze: the guide pin runs the way out (%d poses, %d moves) without touching the tube (worst %.3f mm3)'
           % (n, len(maze.moves()), worst))
    ## a move into a wall must touch: from the start, turn either way by half a cell
    t0, z0 = th[0], zs[0]
    hits = []
    for d in (+15.0, -15.0):
        rz, dz = tube_pose(cfg, t0 + d, z0)
        hits.append(vol(pin, tube.rotate((0, 0, rz)).translate((0, 0, dz))))
    report(min(hits) > 0.5, 'maze: turning at the start runs the pin into the wall (%.1f and %.1f mm3)' % tuple(hits))
    ## the body never touches the tube on the way
    body = pts['body']['m'] - pin
    worst = 0.0
    for (t, z) in pts_[::3]:
        rz, dz = tube_pose(cfg, t, z)
        worst = max(worst, vol(body, tube.rotate((0, 0, rz)).translate((0, 0, dz))))
    report(worst < 0.05, 'maze: the bore stays clear of the tube on the way (worst %.3f mm3)' % worst)


def maze_readback(cfg, pts, maze):
    '''read the passages back from the tube's surface: a cell or passage is open where the surface is below the ridge'''
    t    = cfg['tube']
    tube = pts['tube']['m'].translate((0, 0, -t['z0']))
    R    = t['od'] / 2
    rmid = (R + t['floor_r']) / 2

    def open_at(th, z):
        '''ray from outside toward the axis at (th, z): hits the surface below the groove's middle radius?'''
        a   = np.radians(th)
        o   = np.array([np.cos(a), np.sin(a), 0.0]) * (R + 2) + (0, 0, z)
        e   = np.array([np.cos(a), np.sin(a), 0.0]) * (rmid) + (0, 0, z)
        return len(tube.ray_cast(tuple(o), tuple(e))) == 0
    wrong = []
    stp = 360.0 / t['cols']
    pocket = (cfg['maze']['pocket_row'], cfg['maze']['pocket_col'])
    for r in range(t['rows']):
        for c in range(t['cols']):
            z, th = mzm.cell_z(cfg, r), mzm.cell_ang(cfg, c)
            if (r, c) == pocket:
                continue
            want = any(frozenset({(r, c), nb}) in maze.edges for nb in [(r - 1, c), (r + 1, c), (r, (c - 1) % t['cols']), (r, (c + 1) % t['cols'])])
            if open_at(th, z) != want:
                wrong.append(('cell', r, c))
            if open_at(th + stp / 2, z) != (frozenset({(r, c), (r, (c + 1) % t['cols'])}) in maze.edges):
                wrong.append(('right', r, c))
            if r + 1 < t['rows'] and open_at(th, z - t['row_pitch'] / 2) != (frozenset({(r, c), (r + 1, c)}) in maze.edges):
                wrong.append(('down', r, c))
    report(not wrong, "maze: the tube surface has exactly the maze's cells and passages (%s)" % (wrong[:6] or 'read back by ray'))


def hat_moves(cfg, pts):
    b, g = cfg['boss'], cfg['gravity']
    head = pts['head']['m']
    hat  = pts['hat']['m']
    pin  = pts['gravity_pin']['m']
    ## upside down: the pin rests at the apex end of the bore; moving with the hat
    up   = cfg['hat']['apex_z'] - cfg['pompom']['peg_len'] - (g['step_z'] + g['body_len']) - 0.2
    pin_up = pin.translate((0, 0, up))
    worst = 0.0
    for dz in np.linspace(12, 0, 25):
        worst = max(worst, vol(head, (hat + pin_up).rotate((0, 0, b['lock_turn'])).translate((0, 0, dz))))
    report(worst < 0.05, 'hat: goes down onto the head at the entry angle (worst %.3f mm3)' % worst)
    worst = 0.0
    for a in np.linspace(b['lock_turn'], 0, 26):
        worst = max(worst, vol(head, (hat + pin_up).rotate((0, 0, a))))
    report(worst < 0.05, 'hat: turns %.0f deg to lock with the pin held up (worst %.3f mm3)' % (b['lock_turn'], worst))
    v = vol(head, hat.translate((0, 0, 1.0)))
    report(v > 1.0, 'hat: locked, the lugs stop it lifting 1 mm (%.1f mm3)' % v)
    v = vol(head, pin.rotate((0, 0, 6.0)))
    report(v > 0.5, 'hat: locked with the pin down, turning 6 deg runs the pin into its hole (%.1f mm3)' % v)
    ## the pin must clear the boss once it has slid back by its travel
    tr = travel(cfg)
    v  = max(vol(head, pin.translate((0, 0, tr)).rotate((0, 0, a))) for a in np.linspace(0, b['lock_turn'], 11))
    report(v < 0.05 and tr < up, 'hat: upside down the pin slides back %.1f mm (room %.1f) and clears the boss (%.3f mm3)' % (tr, up, v))
    v = vol(hat, pin_up) + vol(hat, pin)
    report(v < 0.05, 'hat: the pin is free in its bore at both ends of its travel (%.3f mm3)' % v)


def travel(cfg):
    '''[mm] how far the gravity pin has to slide back before the hat can turn'''
    b, g = cfg['boss'], cfg['gravity']
    hc   = g['tip'] / 2 + g['clear']
    ## the cavity roof over the inner edge of the narrow bore, in the hat frame
    k    = b['r'] + b['cyl_h'] + b['clear'] * np.sqrt(2)
    roof = k - (g['r'] - hc)
    tip  = g['step_z'] - g['tip_len']
    return roof - tip + 0.3


def key_moves(cfg, pts):
    bk, k = cfg['buckle'], cfg['key']
    zb   = S.belt_z(cfg)
    plug = pts['buckle']['m']
    ## key along +y, bar horizontal (along x), thickness along z: lying flat, its tip toward +y
    key  = S.key(cfg).translate((0, 0, -k['t'] / 2)).rotate((0, 0, 180)).translate((0, 0, zb))
    kb   = np.array(key.bounding_box())
    tip  = kb[4]
    y_out = bk['seat_y'] - bk['face_t']
    worst = 0.0
    depth = bk['face_t'] + 0.6 + k['bar_h']
    for d in np.linspace(-2, depth, 30):
        worst = max(worst, vol(plug, key.translate((0, y_out - tip + d, 0))))
    report(worst < 0.05, 'key: goes %.1f mm into the buckle slot (worst %.3f mm3)' % (depth, worst))
    kin = key.translate((0, y_out - tip + depth, 0))
    worst = 0.0
    for a in np.linspace(0, 90, 19):
        worst = max(worst, vol(plug, kin.translate((0, 0, -zb)).rotate((0, a, 0)).translate((0, 0, zb))))
    report(worst < 0.05, 'key: turns a quarter turn in the chamber (worst %.3f mm3)' % worst)
    turned = kin.translate((0, 0, -zb)).rotate((0, 90, 0)).translate((0, 0, zb))
    v = vol(plug, turned.translate((0, -1.0, 0)))
    report(v > 0.5, 'key: turned, pulling it hooks the buckle face (%.1f mm3)' % v)
    ## the buckle slides straight out of the body and belt (the tube moved away, as when the maze is solved)
    others = pts['body']['m'] + pts['belt']['m']
    worst = max(vol(others, plug.translate((0, -d, 0))) for d in np.linspace(0, 30, 31))
    report(worst < 0.05, 'buckle: slides out of its hole (worst %.3f mm3)' % worst)
    v = vol(pts['tube']['m'].rotate((0, 0, 8)), plug)
    report(v > 0.5, 'buckle: in, it stops the tube turning 8 deg (%.1f mm3)' % v)
    ## key in the cap slot, and the key stored in the head is free
    v = vol(pts['key']['m'], pts['head']['m'] + pts['hat']['m'])
    report(v < 0.05, 'key: stored in the head under the hat (%.3f mm3)' % v)


def cap_moves(cfg, pts):
    th   = cfg['thread']
    tube = pts['tube']['m']
    cap  = pts['cap']['m']
    worst = 0.0
    for a in np.linspace(0, 720, 49):
        dz = -a / 360.0 * th['pitch']
        worst = max(worst, vol(tube, cap.translate((0, 0, -cfg['tube']['z0'])).rotate((0, 0, -a)).translate((0, 0, cfg['tube']['z0'] + dz))))
    report(worst < 0.05, 'cap: unscrews two turns without touching the tube (worst %.3f mm3)' % worst)


def islands(name, m, first=0.2, step=0.2):
    '''layers whose outline has a piece that does not stand on the layer below'''
    bb  = m.bounding_box()
    zs  = np.arange(bb[2] + first / 2, bb[5], step)
    prev, bad = None, []
    for z in zs:
        cs = m.slice(z)
        if prev is not None:
            for part in cs.decompose():
                if part.area() > 0.05 and (part ^ prev).area() < 0.02:
                    bad.append(round(z, 2))
        prev = cs
    report(not bad, 'print: %s has no island starting in the air%s' % (name, '' if not bad else ' (at z %s)' % bad[:6]))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--quick', action='store_true', help='skip the slow island check')
    args = parser.parse_args()
    cfg  = mzm.load_cfg()
    pts, maze = S.parts(cfg)
    solids(pts)
    closed_overlaps(pts)
    maze_run(cfg, pts, maze)
    maze_readback(cfg, pts, maze)
    hat_moves(cfg, pts)
    key_moves(cfg, pts)
    cap_moves(cfg, pts)
    if not args.quick:
        for name, p in pts.items():
            islands(name, p['print'])
    print('\n%d check%s failed' % (len(fails), '' if len(fails) == 1 else 's') if fails else '\nall checks passed')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
