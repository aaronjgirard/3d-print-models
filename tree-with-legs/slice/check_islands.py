#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Find floating islands in a G-code: connected pieces of a layer's extrusion
that rest on nothing in the layer below (and are not on the bed).

    python slice/check_islands.py file.gcode --zmax 20
'''
import argparse
import re
from shapely.geometry import LineString
from shapely.ops import unary_union

MOVE = re.compile(r'([XYE])([-\d.]+)')


def layers(path, zmax):
    '''
    Extrusion segments per layer up to zmax.

    Returns:
        dict: z -> list of LineString.
    '''
    x = y = z = 0.0
    out = {}
    for l in open(path):
        if l.startswith(';Z:'):
            z = round(float(l[3:]), 3)
            continue
        if not l.startswith('G1') or z > zmax:
            continue
        v  = dict(MOVE.findall(l.split(';')[0]))
        nx = float(v.get('X', x))
        ny = float(v.get('Y', y))
        if float(v.get('E', 0)) > 0 and (nx, ny) != (x, y):
            out.setdefault(z, []).append(LineString([(x, y), (nx, ny)]))
        x, y = nx, ny
    return out


def islands(path, zmax, width, min_area, zbed):
    '''
    Pieces with no overlap with the layer below.

    Args:
        path     (str)  : G-code file
        zmax     (float): [mm] highest layer to check
        width    (float): [mm] extrusion width
        min_area (float): [mm2] ignore smaller pieces
        zbed     (float): [mm] layers up to this rest on the bed

    Returns:
        list: (z, x, y, area) of each island.
    '''
    lay   = layers(path, zmax)
    found = []
    below = None
    for z in sorted(lay):
        blob = unary_union([s.buffer(width / 2) for s in lay[z]])
        if below is not None and z > zbed:
            for g in getattr(blob, 'geoms', [blob]):
                if g.area >= min_area and not g.intersects(below):
                    c = g.centroid
                    found.append((z, round(c.x, 2), round(c.y, 2), round(g.area, 2)))
        below = blob
    return found


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('gcode')
    p.add_argument('--zmax',     type=float, default=20.0, help='[mm]')
    p.add_argument('--width',    type=float, default=0.42, help='[mm]')
    p.add_argument('--min_area', type=float, default=0.05, help='[mm2]')
    p.add_argument('--zbed',     type=float, default=0.35, help='[mm] first layer top')
    a     = p.parse_args()
    found = islands(a.gcode, a.zmax, a.width, a.min_area, a.zbed)
    for f in found:
        print(f'island z={f[0]} at x={f[1]} y={f[2]} area={f[3]} mm2')
    print(f'{len(found)} islands up to z={a.zmax}')


if __name__ == '__main__':
    main()
