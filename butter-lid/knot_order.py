#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Reorder the first two layers of a sliced butter-lid G-code around the knot.
Layer 1 prints the knot's loops last, so the rings round the knot are on the
plate first. Layer 2 starts with straight lines across the knot, laid over
the still-warm loops to hold them down, in place of Orca's own layer 2 paths
there; then the rest of layer 2 prints as sliced.

Only the extrusion lines of the knot's runs are moved or dropped; the
retract, travel and deretract around them stay, so the retraction state of
the file is unchanged. Inserted blocks retract, travel and deretract on their
own and leave the retraction, acceleration and height as they found them.

Usage:
    python knot_order.py in.gcode [out.gcode] [--flipped] [--centre 110 110]
'''
import argparse
import re

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon

import butter

AXES = re.compile(r'([XYZEF])([-\d.]+)')


def knot_polygon(flipped, centre):
    '''
    Knot outline (knot_oval at full size) in bed coordinates.

    Args:
        flipped (bool) : the part prints top face down (the lid)
        centre  (tuple): [mm] bed position of the part's origin

    Returns:
        Polygon: the outline
    '''
    pts = np.asarray(butter.knot_oval(1.0).to_polygons()[0], float)
    if flipped:
        pts[:, 1] *= -1
    return Polygon(pts + np.asarray(centre))


def header(lines, key, default):
    '''Value of a "; key = value" line of Orca's settings block.'''
    for l in lines:
        if l.startswith('; %s = ' % key):
            return l.split('=', 1)[1].strip()
    return default


def scan(lines):
    '''
    Walk the file and collect every extrusion run with the state it starts in.

    Returns:
        list: dicts with i0, i1 (line range of the run's moves), start (x, y),
              pts (points), f, type, width, accel; and the state before each
              line (x, y, z, retraction since the last extrusion, accel)
    '''
    x = y = z = 0.0
    f, typ, wid, acc, ret, ret_ext = 0.0, '', '', '', 0.0, 0.0
    st = []
    runs, cur = [], None
    for i, l in enumerate(lines):
        ## retraction counted from the last extrusion, where the nozzle is known to be primed
        st.append((x, y, z, ret - ret_ext, acc))
        if l.startswith(';TYPE:'):
            typ = l[6:].strip()
        elif l.startswith(';WIDTH:'):
            wid = l[7:].strip()
        elif l.startswith('SET_VELOCITY_LIMIT') and 'ACCEL=' in l:
            acc = l.split('ACCEL=')[1].split()[0]
        if not l.startswith(('G1', 'G0')) or l.startswith(('G10', 'G11')):
            continue
        d = {k: float(v) for k, v in AXES.findall(l.split(';')[0])}
        moves = 'X' in d or 'Y' in d
        nx, ny = d.get('X', x), d.get('Y', y)
        ext = moves and d.get('E', 0) > 0 and (nx, ny) != (x, y)
        if ext:
            if cur is None:
                cur = dict(i0=i, start=(x, y), pts=[(x, y)], f=f, type=typ, width=wid, accel=acc)
            cur['pts'].append((nx, ny))
            cur['i1'] = i + 1
            ret_ext = ret
        elif moves or 'Z' in d or 'E' in d:
            if cur is not None:
                runs.append(cur)
                cur = None
            if 'E' in d and not ext:
                ret -= d['E']
        if 'F' in d:
            f = d['F']
        x, y, z = nx, ny, d.get('Z', z)
    if cur is not None:
        runs.append(cur)
    return runs, st


def hold_down(poly, angle, width, epm):
    '''
    Straight back-and-forth lines across the knot, along its long axis.

    Args:
        poly  (Polygon): knot outline
        angle (float)  : [deg] line direction
        width (float)  : [mm] line width (spacing 0.9 of it)
        epm   (float)  : [mm/mm] filament per mm of line

    Returns:
        list: (x, y, e) points, the first one a travel target (e = 0)
    '''
    c = poly.centroid
    flat = affinity.rotate(poly.buffer(-0.15), -angle, origin=c)
    x0, y0, x1, y1 = flat.bounds
    pts, flip = [], False
    for yy in np.arange(y0 + 0.45 * width, y1, 0.9 * width):     # 10% overlap, as solid infill packs
        seg = flat.intersection(LineString([(x0 - 1, yy), (x1 + 1, yy)]))
        if seg.is_empty:
            continue
        seg = max(getattr(seg, 'geoms', [seg]), key=lambda g: g.length)
        a, b = list(seg.coords)[0], list(seg.coords)[-1]
        pts += [b, a] if flip else [a, b]
        flip = not flip
    back = [affinity.rotate(LineString([p, p]), angle, origin=c).coords[0] for p in pts]
    out = [(back[0][0], back[0][1], 0.0)]
    for p, q in zip(back[:-1], back[1:]):
        out.append((q[0], q[1], epm * np.hypot(q[0] - p[0], q[1] - p[1])))
    return out


def reorder(lines, poly, angle, rlen, rspd, dspd):
    '''
    Move the knot's layer 1 runs to the end of layer 1, and replace its layer 2
    runs by hold-down lines at the start of layer 2.

    Returns:
        tuple: new lines, report dict
    '''
    lay = [i for i, l in enumerate(lines) if l.startswith(';LAYER_CHANGE')]
    assert len(lay) >= 3, 'need at least two full layers'
    runs, st = scan(lines)
    zone = poly.buffer(0.25)
    inside = [r for r in runs if all(zone.contains(_pt(p)) for p in r['pts'])]
    l1 = [r for r in inside if lay[0] < r['i0'] < lay[1]]
    l2 = [r for r in inside if lay[1] < r['i0'] < lay[2]]
    assert l1, 'no knot runs found on layer 1'

    ## filament per mm of Orca's own layer 2 solid infill, for the hold-down lines
    eps = []
    for r in runs:
        if lay[1] < r['i0'] < lay[2] and r['type'] == 'Internal solid infill':
            for i in range(r['i0'], r['i1']):
                d = {k: float(v) for k, v in AXES.findall(lines[i].split(';')[0])}
                px, py = st[i][0], st[i][1]
                ln = np.hypot(d.get('X', px) - px, d.get('Y', py) - py)
                if 'E' in d and ln > 1:
                    eps.append(d['E'] / ln)
    epm = float(np.median(eps))
    width = float(header(lines, 'internal_solid_infill_line_width', '0.4'))

    drop = set()
    for r in l1 + l2:
        drop |= {i for i in range(r['i0'], r['i1']) if lines[i].startswith(('G1', 'G0'))}

    ## layer 1: the knot's runs, at the end of the layer
    i_end = lay[1]
    _, _, z1, r0, acc0 = st[i_end]
    blk = ['; knot_order: knot loops last on layer 1']
    for r in l1:
        blk += ['G1 E-%.3f F%d' % (rlen, rspd * 60), 'G1 X%.3f Y%.3f F6000' % r['start'], 'G1 E%.3f F%d' % (rlen, dspd * 60),
                ';TYPE:' + r['type'], ';WIDTH:' + r['width'], 'SET_VELOCITY_LIMIT ACCEL=' + r['accel'], 'G1 F%g' % r['f']]
        blk += [lines[i] for i in range(r['i0'], r['i1']) if lines[i].startswith(('G1', 'G0'))]
    blk = _wrap(blk, r0, 0.0, rlen, rspd, dspd, acc0)

    ## layer 2: hold-down lines first, right after the object starts on the new layer
    i_start = next(i for i in range(lay[1], lay[2]) if lines[i].startswith('EXCLUDE_OBJECT_START')) + 1
    z2 = float(next(l for l in lines[lay[1]:lay[2]] if l.startswith(';Z:'))[3:])
    _, _, zs, r2, acc2 = st[i_start]
    hd = hold_down(poly, angle, width, epm)
    blk2 = ['; knot_order: straight lines over the knot first on layer 2', 'G1 Z%.3f F600' % z2,
            'G1 X%.3f Y%.3f F6000' % hd[0][:2], 'G1 E%.3f F%d' % (rlen, dspd * 60),
            ';TYPE:Internal solid infill', ';WIDTH:%g' % width, 'SET_VELOCITY_LIMIT ACCEL=2000', 'G1 F1500']
    blk2 += ['G1 X%.3f Y%.3f E%.5f' % p for p in hd[1:]]
    blk2 = _wrap(blk2, r2, rlen, rlen, rspd, dspd, acc2)

    out = []
    for i, l in enumerate(lines):
        if i == i_end:
            out += blk
        if i == i_start:
            out += blk2
        if i not in drop:
            out.append(l)
    rep = dict(layer1_runs=len(l1), layer2_runs_dropped=len(l2), hold_down_lines=len(hd) - 1, epm=epm,
               e_hold=sum(p[2] for p in hd), e_dropped_l2=sum(_e(lines[i]) for r in l2 for i in range(r['i0'], r['i1'])))
    return out, rep


def _pt(p):
    return Point(p)


def _e(line):
    m = re.search(r'E([-\d.]+)', line.split(';')[0]) if line.startswith(('G1', 'G0')) else None
    return float(m.group(1)) if m and float(m.group(1)) > 0 else 0.0


def _wrap(blk, r0, assumes, rlen, rspd, dspd, acc0):
    '''
    Make an inserted block leave the file as it found it. The block starts
    expecting the nozzle retracted by `assumes` and ends unretracted; the
    file is retracted by r0 where it goes in. Adjust before, restore r0 and
    the acceleration after.
    '''
    pre = assumes - r0
    head = blk[:1]
    if pre > 1e-6:
        head.append('G1 E-%.3f F%d' % (pre, rspd * 60))
    elif pre < -1e-6:
        head.append('G1 E%.3f F%d' % (-pre, dspd * 60))
    tail = ['G1 E-%.3f F%d' % (r0, rspd * 60)] if r0 > 1e-6 else []
    tail += ['SET_VELOCITY_LIMIT ACCEL=' + acc0] if acc0 else []
    return head + blk[1:] + tail + ['; knot_order: end']


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src', help='sliced G-code')
    ap.add_argument('dst', nargs='?', help='output (default: replace src)')
    ap.add_argument('--flipped', action='store_true', help='the part prints top face down (the lid)')
    ap.add_argument('--centre', nargs=2, type=float, default=(110.0, 110.0), help='[mm] bed position of the part origin')
    a = ap.parse_args()
    lines = open(a.src).read().split('\n')
    poly = knot_polygon(a.flipped, a.centre)
    out, rep = reorder(lines, poly, butter.knot_axis(a.flipped), float(header(lines, 'retraction_length', '0.8')),
                       float(header(lines, 'retraction_speed', '40')), float(header(lines, 'deretraction_speed', '40')))
    open(a.dst or a.src, 'w').write('\n'.join(out))
    print('knot_order: %(layer1_runs)d knot runs moved to the end of layer 1; %(layer2_runs_dropped)d layer 2 runs '
          'replaced by %(hold_down_lines)d hold-down moves (E %(e_hold).3f for %(e_dropped_l2).3f dropped)' % rep)


if __name__ == '__main__':
    main()
