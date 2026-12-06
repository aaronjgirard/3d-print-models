#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Scarf joint seam test: two identical round cylinders on one plate, A with the usual seam
(aligned, no scarf) and S with OrcaSlicer's scarf joint on the outer wall. Builds the STLs,
the Orca project (S gets the scarf as a per-object setting), slices it with
cli_slice/slice.sh, and draws where each layer's seam is on both from the G-code.

Usage:
    python seam_test.py [--d 30] [--h 25] [--orca PATH] [--no-slice]
'''
import argparse
import os
import re
import subprocess
import sys

import numpy as np
import trimesh
from manifold3d import Manifold, CrossSection, FillRule, set_circular_segments
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath

here = os.path.dirname(os.path.abspath(__file__))
repo = os.path.dirname(os.path.dirname(here))
par  = {
    'd'      : 30.0,                      # [mm] cylinder diameter
    'h'      : 25.0,                      # [mm] cylinder height
    'letter' : 14.0,                      # [mm] letter height on top
    'raise'  : 0.8,                       # [mm] letter relief
    'gap'    : 50.0,                      # [mm] between the two axes
    'scarf'  : {'seam_slope_type': 'external'},
}


def piece(label, p):
    '''
    Cylinder with a raised letter on top.
    '''
    set_circular_segments(256)
    m  = Manifold.cylinder(p['h'], p['d'] / 2)
    tp = TextPath((0, 0), label, size=p['letter'], prop=FontProperties(family='DejaVu Sans', weight='bold'))
    polys = [q for q in tp.to_polygons() if len(q) > 2]
    cs = CrossSection(polys, FillRule.EvenOdd)
    b  = cs.bounds()
    cs = cs.translate((-(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2))
    return m + Manifold.extrude(cs, p['raise']).translate((0, 0, p['h']))


def export(m, path):
    mesh = m.to_mesh()
    trimesh.Trimesh(np.array(mesh.vert_properties)[:, :3], np.array(mesh.tri_verts), process=False).export(path)


def seams(gcode):
    '''
    Start point of the outer wall on every layer of each object.

    Returns:
        dict: object name -> (n, 3) array of x, y, z
    '''
    obj, typ, z, last, out, start = None, None, 0.0, None, {}, False
    for line in open(gcode):
        if line.startswith('EXCLUDE_OBJECT_START NAME='):
            obj = line.split('=', 1)[1].strip()
            continue
        if line.startswith('EXCLUDE_OBJECT_END'):
            obj = None
            continue
        if line.startswith(';TYPE:'):
            typ   = line[6:].strip()
            start = typ == 'Outer wall'
            continue
        if line.startswith(';Z:'):
            z = float(line[3:])
            continue
        if line.startswith(('G1', 'G0')):
            m = dict(re.findall(r'([XYZ])(-?[\d.]+)', line))
            if 'X' in m and 'Y' in m:
                if start and obj and 'E' in line:
                    out.setdefault(obj, []).append((*last, z))
                    start = False
                last = (float(m['X']), float(m['Y']))
    return {k: np.array(v) for k, v in out.items()}


def loop(gcode, name, z_at):
    '''
    The outer wall of one layer of one object: nozzle x, y and height for each extruding move.
    '''
    obj, typ, z, zc, last, out, take = None, None, 0.0, 0.0, None, [], False
    for line in open(gcode):
        if line.startswith('EXCLUDE_OBJECT_START NAME='):
            obj = line.split('=', 1)[1]
            continue
        if line.startswith('EXCLUDE_OBJECT_END'):
            obj = None
            continue
        if line.startswith(';TYPE:'):
            typ = line[6:].strip()
            continue
        if line.startswith(';Z:'):
            z, zc = float(line[3:]), float(line[3:])
            continue
        if line.startswith(('G1', 'G0')):
            m = dict(re.findall(r'([XYZE])(-?[\d.]+)', line))
            if 'Z' in m:
                zc = float(m['Z'])
            take = obj is not None and f'seam_{name}' in obj and typ == 'Outer wall' and abs(z - z_at) < 0.11
            if take and 'E' in m and float(m['E']) > 0 and 'X' in m:
                if last is not None and not out:
                    out.append((*last, zc))
                out.append((float(m['X']), float(m['Y']), zc))
            if 'X' in m and 'Y' in m:
                last = (float(m['X']), float(m['Y']))
    return np.array(out), z_at


def picture(gcode, png, p, centres):
    '''
    Top: where the seam is on every layer of A and S, unrolled round the cylinder. Bottom: the
    nozzle's height along one loop of the outer wall half way up, against the distance along it.
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    sm  = seams(gcode)
    fig, ax = plt.subplots(2, 2, figsize=(13, 9), gridspec_kw=dict(height_ratios=[1, 0.8]))
    for j, (name, c) in enumerate(centres.items()):
        key = next(k for k in sm if f'seam_{name}' in k)
        q   = sm[key]
        ang = np.degrees(np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0]))
        a   = ax[0, j]
        a.scatter(ang, q[:, 2], s=6, c='#2f6fd6')
        a.set_xlim(-180, 180)
        a.set_xlabel('round the cylinder [deg], 0 = toward +x on the bed (the right of the letter)')
        a.set_ylabel('height [mm]')
        a.set_title(f"{name}: {'usual seam (aligned)' if name == 'A' else 'scarf joint on the outer wall'}: where each layer's seam is")
        a.grid(alpha=0.3)
        lp, zl = loop(gcode, name, 12.45)
        if len(lp):
            d  = np.r_[0, np.cumsum(np.linalg.norm(np.diff(lp[:, :2], axis=0), axis=1))]
            b  = ax[1, j]
            b.plot(d, lp[:, 2] - zl, color='#c0504d', lw=2)
            b.set_xlabel('along one loop of the outer wall [mm] (the seam is at both ends)')
            b.set_ylabel('nozzle height above the layer [mm]')
            b.set_ylim(-0.25, 0.1)
            b.set_title(f'{name}: nozzle height along the outer wall at z = {zl:.2f} mm')
            b.grid(alpha=0.3)
    fig.suptitle('Scarf seam test, from the G-code\nA: each loop of the outer wall starts and stops at full height (a small bump or gap '
                 'where they meet)\nS: the loop starts low and climbs over 20 mm, and its end runs back over the start (no bump)', fontsize=11)
    fig.tight_layout()
    fig.savefig(png, dpi=110)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--d', type=float, default=par['d'])
    ap.add_argument('--h', type=float, default=par['h'])
    ap.add_argument('--orca', default='/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer')
    ap.add_argument('--no-slice', action='store_true')
    a = ap.parse_args()
    p = dict(par, d=a.d, h=a.h)
    sys.path.insert(0, os.path.join(repo, 'Marble_Run', 'src'))
    from plate import orca_project
    os.makedirs(os.path.join(here, 'stl'), exist_ok=True)
    centres, stls = {}, []
    for k, name in enumerate(('A', 'S')):
        c  = (110.0 + (k - 0.5) * p['gap'], 110.0)
        fn = os.path.join(here, 'stl', f'seam_{name}.stl')
        export(piece(name, p).translate((*c, 0)), fn)
        centres[name], stls = c, stls + [fn]
    prj = os.path.join(here, 'seam_test.3mf')
    orca_project(a.orca, os.path.join(here, 'presets'), stls, {'seam_S': par['scarf']}, prj, 'Apache-2.0')
    print('wrote', prj)
    if a.no_slice:
        return
    out = os.path.join(here, 'out')
    subprocess.run(['bash', os.path.join(repo, 'cli_slice', 'slice.sh'), os.path.relpath(os.path.join(here, 'presets'), os.path.join(repo, 'cli_slice')),
                    prj, '0', out, '--arrange', '0'], check=True, env=dict(os.environ, OPEN='0'))
    picture(os.path.join(out, 'plate_1.gcode'), os.path.join(here, 'seams_in_gcode.png'), p, centres)
    print('wrote', os.path.join(here, 'seams_in_gcode.png'))


if __name__ == '__main__':
    main()
