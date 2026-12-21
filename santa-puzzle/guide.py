#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Build the assembly guide (out/santa_maze_box_guide.pdf) from guide/guide.typ.
The numbers it quotes (the maze moves, the plates and their print times, the
room for the money, Santa's size) are written to out/guide/data.json from the
config, the maze and the sliced G-code, so the guide always matches the model.
Run render.py, maze.py and build_project.py first.

Usage:
    python guide.py
'''
import json
import os
import re
import subprocess
import sys

import numpy as np

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import maze as mzm
import santa as S


def colour_grams(path, total):
    '''
    [g] filament used before and after each colour change in a G-code (relative E): the extrusion
    from the first layer on, split at the colour change tags, in grams; whatever the slicer's total
    has on top (extrusion before the first layer) is counted to the first filament.

    Args:
        path  (str)  : G-code file
        total (float): [g] the slicer's total

    Returns:
        list: grams per filament, in print order
    '''
    area = np.pi * (1.75 / 2) ** 2
    dens = 1.24
    for l in open(path):
        if l.startswith('; filament_density:'):
            dens = float(l.split(':')[1])
        elif l.startswith('; filament_diameter:'):
            area = np.pi * (float(l.split(':')[1]) / 2) ** 2
            break
    out, e, on = [], 0.0, False
    for l in open(path, errors='replace'):
        if l.startswith(';LAYER_CHANGE') or l.startswith(';Z:'):
            on = True
        elif l.startswith('; COLOR_CHANGE'):
            out.append(e)
            e = 0.0
        elif on and l[:3] in ('G0 ', 'G1 ', 'G2 ', 'G3 '):
            m = re.search(r' E(-?[\d.]+)', l)
            if m:
                e += float(m.group(1))
    out.append(e)
    g     = [x * area * dens / 1000 for x in out]
    g[0] += total - sum(g)
    return g


def grams(x):
    return ('%.0f' if x >= 10 else '%.1f') % x


def plate_rows(cfg):
    '''per plate: label, filament with its grams, time, total grams, from the newest G-code of each plate'''
    gdir = os.path.join(here, 'out', 'gcode')
    rows = []
    for pl, spec in cfg['plates'].items():
        hit = [f for f in os.listdir(gdir) if re.match(r'santa_%s_[0-9hm]+\.gcode$' % pl, f)] if os.path.isdir(gdir) else []
        if not hit:
            sys.exit('no G-code for plate %s: run build_project.py' % pl)
        f    = os.path.join(gdir, hit[0])
        t    = re.search(r'_([0-9hm]+)\.gcode$', hit[0]).group(1).replace('h', ' h ').replace('m', ' min').strip()
        tot  = float(next((l.split('=')[1].strip() for l in open(f) if l.startswith('; total filament used [g]')), '0'))
        names = [spec['filament']] + ([spec['swap']['name']] if 'swap' in spec else [])
        per  = colour_grams(f, tot)
        if len(per) != len(names):
            sys.exit('plate %s: %d colour changes in the G-code for %d filaments' % (pl, len(per) - 1, len(names)))
        fil  = ', then '.join('%s %s g' % (n, grams(x)) for n, x in zip(names, per))
        if 'swap' in spec:
            fil += ' (from %.1f mm)' % (cfg['layers']['swap_z'] + cfg['layers']['step'])
        rows.append({'plate': pl, 'label': spec['label'], 'filament': fil, 'time': t, 'grams': grams(tot),
                     'per': list(zip(names, per))})
    return rows


def colour_totals(rows):
    '''[g] per filament over the Santa plates (the fit test left out)'''
    tot = {}
    for r in rows:
        if r['plate'] == 'fit':
            continue
        for n, x in r['per']:
            tot[n] = tot.get(n, 0.0) + x
    return [{'filament': n, 'grams': grams(x)} for n, x in tot.items()]


def main():
    cfg  = mzm.load_cfg()
    pts, maze = S.parts(cfg)
    opn, cls = mzm.describe(maze, cfg)
    rows = plate_rows(cfg)
    t    = cfg['tube']
    bb   = None
    for p in pts.values():
        b  = p['m'].bounding_box()
        bb = list(b) if bb is None else [min(bb[i], b[i]) for i in range(3)] + [max(bb[i + 3], b[i + 3]) for i in range(3)]
    data = {
        'opening' : opn,
        'closing' : cls,
        'plates'  : rows,
        'colours' : colour_totals(rows),
        'roll_d'  : '%.1f' % (2 * t['cavity_r']),
        'roll_len': '%.0f' % (t['cavity_top'] - cfg['thread']['len']),
        'height'  : '%.0f' % (bb[5] - bb[2]),
        'width'   : '%.0f' % (bb[3] - bb[0]),
        'swap_z'  : '%.1f' % (cfg['layers']['swap_z'] + cfg['layers']['step']),
        'swap_layer': int(round((cfg['layers']['swap_z'] + cfg['layers']['step']) / cfg['layers']['step'])),
        'pin_len' : '%.0f' % (cfg['arms']['pin_depth'] + cfg['mittens']['pin_depth'] - 0.5),
        'lock_turn': '%.0f' % cfg['boss']['lock_turn'],
        'n_moves' : len(opn),
    }
    os.makedirs(os.path.join(here, 'out', 'guide'), exist_ok=True)
    with open(os.path.join(here, 'out', 'guide', 'data.json'), 'w') as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    pdf = os.path.join(here, 'out', 'santa_maze_box_guide.pdf')
    r   = subprocess.run(['typst', 'compile', '--root', here, os.path.join(here, 'guide', 'guide.typ'), pdf],
                         capture_output=True, text=True)
    if r.returncode:
        sys.exit('typst failed:\n' + r.stderr)
    print('wrote', pdf)


if __name__ == '__main__':
    main()
