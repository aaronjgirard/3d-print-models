## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
checks on the sliced G-code: where the seams of the pot's outside and inside
walls are (they belong on the back), how many travels lift the nozzle, and
pictures of the first layer and of a layer through the leg hinges.

usage: python gcode_check.py [--gcode file.gcode] [--out out/renders]
'''
import argparse
import glob
import json
import os

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection

import planter as pl


def parse(path):
    '''
    Read the extrusion moves of a G-code file.

    Returns:
        tuple: (moves, starts, travels). moves: list of (layer, type, x0, y0, x1, y1); starts: list of
        (layer, z, type, x, y), the first point of every extruded path; travels: list of (length, lifted).
    '''
    moves, starts, travels = [], [], []
    layer, typ, z_lay   = -1, '', 0.0
    x, y, z             = 0.0, 0.0, 0.0
    extruding           = False
    for line in open(path):
        if line.startswith(';LAYER_CHANGE'):
            layer += 1
        elif line.startswith(';Z:'):
            z_lay = float(line[3:])
        elif line.startswith(';TYPE:'):
            typ, extruding = line[6:].strip(), False
        cmd = line.split(';')[0].split()
        if not cmd or cmd[0] not in ('G0', 'G1'):
            continue
        nx, ny, nz, de = x, y, z, 0.0
        for tok in cmd[1:]:
            if   tok[0] == 'X': nx = float(tok[1:])
            elif tok[0] == 'Y': ny = float(tok[1:])
            elif tok[0] == 'Z': nz = float(tok[1:])
            elif tok[0] == 'E': de = float(tok[1:])
        moved = nx != x or ny != y
        if de > 0 and moved and layer >= 0:
            if not extruding:
                starts.append((layer, z_lay, typ, x, y))
            moves.append((layer, typ, x, y, nx, ny))
            extruding = True
        elif moved and layer >= 0:
            travels.append((np.hypot(nx - x, ny - y), max(z, nz) > z_lay + 0.05))
            extruding = False
        x, y, z = nx, ny, nz
    return moves, starts, travels


def seam_report(par, starts, axis, out):
    '''
    Angle round the pot of every outer wall start on the pot's outside and inside surfaces
    (0 deg = front, 180 deg = back), with a picture from above.
    '''
    pts = np.array([(lay, z, x - axis[0], y - axis[1]) for lay, z, typ, x, y in starts if typ == 'Outer wall'])
    rad = np.hypot(pts[:, 2], pts[:, 3])
    ang = np.degrees(np.arctan2(pts[:, 2], -pts[:, 3]))           # 0 at the front (-y), +-180 at the back
    res = {}
    fig, ax = plt.subplots(figsize=(7.5, 7.5))
    for name, r_ref, color in (('outside', pl.r_out(par, pts[:, 1]), '#c0392b'), ('inside', pl.r_in(par, pts[:, 1]), '#1f4e9c')):
        ## the wall's own surface: within one extrusion width of it, above the bottom round and the arms
        sel  = (np.abs(rad - r_ref) < 0.6) & (pts[:, 1] > par['z_seat'] + 2)
        back = np.abs(np.abs(ang[sel]) - 180) < 10
        res[name] = (int(sel.sum()), int(back.sum()))
        print(f'{name} wall: {sel.sum()} seam starts, {back.sum()} within 10 deg of the back'
              f' ({100 * back.mean():.1f}%); farthest from the back {np.abs(np.abs(ang[sel]) - 180).max():.1f} deg')
        ax.plot(pts[sel, 2], pts[sel, 3], '.', ms=3, color=color, label=f'{name} wall seams ({sel.sum()})')
    other = np.abs(rad - pl.r_out(par, pts[:, 1])) > 0.6
    ax.plot(pts[other, 2], pts[other, 3], '.', ms=1.5, color='0.7', zorder=0, label='other outer wall starts')
    tht = np.linspace(0, 2 * np.pi, 200)
    ax.plot(pl.r_out(par, par['hgt']) * np.cos(tht), pl.r_out(par, par['hgt']) * np.sin(tht), 'k', lw=0.6)
    ax.text(0, -pl.r_out(par, par['hgt']) - 6, 'front (face)', ha='center', va='top')
    ax.text(0, pl.r_out(par, par['hgt']) + 6, 'back', ha='center', va='bottom')
    ax.set_aspect('equal')
    ax.set_xlabel('x from the pot axis [mm]')
    ax.set_ylabel('y from the pot axis [mm]')
    ax.set_title('seams seen from above, every layer')
    ax.legend(loc='center', fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'gcode_seam.png'), dpi=110)
    plt.close(fig)
    return res


def layer_plots(par, moves, axis, out, layers=(0, 22)):
    '''
    Toolpaths of the first layer and of a layer through the leg hinge axes.
    '''
    colors = {'Bottom surface': '#1f4e9c', 'Internal solid infill': '#2a7a2a', 'Outer wall': '#555555',
              'Inner wall': '#aaaaaa', 'Gap infill': '#c0392b', 'Skirt': '#8e44ad', 'Brim': '#8e44ad'}
    fig, axs = plt.subplots(1, 2, figsize=(18, 9))
    for ax, lay in zip(axs, layers):
        segs = [mv for mv in moves if mv[0] == lay]
        for typ in sorted(set(mv[1] for mv in segs)):
            lines = [((mv[2], mv[3]), (mv[4], mv[5])) for mv in segs if mv[1] == typ]
            ax.add_collection(LineCollection(lines, colors=colors.get(typ, '#e67e22'), linewidths=0.6,
                                             label=f'{typ} ({len(lines)})'))
        ax.set_aspect('equal')
        ax.set_xlim(axis[0] - 32, axis[0] + 32)
        ax.set_ylim(axis[1] + par['hip_y'] - 3.2 * par['pitch'] - 12, axis[1] + par['hip_y'] + 16)
        ax.set_xlabel('bed x [mm]')
        ax.set_ylabel('bed y [mm]')
        ax.set_title(f'layer {lay + 1}, legs and hip brackets')
        ax.legend(loc='upper right', fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'gcode_layers.png'), dpi=80)
    plt.close(fig)


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--config', default=None, help='config file (default config.json beside this script)')
    arg.add_argument('--gcode', default=None, help='G-code file (default: the newest tongue_planter*.gcode in out/package)')
    arg.add_argument('--place', default=os.path.join(pl.here, 'out', 'stl', 'placement.json'), help='from export.py')
    arg.add_argument('--out', default=os.path.join(pl.here, 'out', 'renders'), help='output folder')
    arg = arg.parse_args()
    par  = pl.load_par(arg.config)
    axis = json.load(open(arg.place))['axis']
    found = sorted(glob.glob(os.path.join(pl.here, 'out', 'package', 'tongue_planter*.gcode')), key=os.path.getmtime)
    moves, starts, travels = parse(arg.gcode or found[-1])
    seam_report(par, starts, axis, arg.out)
    trav = np.array(travels)
    long = trav[:, 0] > 2.0
    print(f'travels over 2 mm: {long.sum()}, lifted: {100 * trav[long, 1].mean():.0f}%')
    layer_plots(par, moves, axis, arg.out)
    print('wrote gcode_seam.png and gcode_layers.png to', arg.out)


if __name__ == '__main__':
    main()
