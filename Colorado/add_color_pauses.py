## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Insert a filament-swap pause at the start of each colour band in an
OrcaSlicer G-code sliced with the cli_slice presets. Band heights come from
the config through make_colorado.band_table, and each pause goes before the
first layer whose bottom is at or above that band's cut height (right after
the layer change lines that set CURRENT_LAYER). Layers already paused by this
script are skipped, so rerunning is safe.

Usage:
    python add_color_pauses.py file.gcode [--config config.json] [--vexag 10]
        [--zmode sqrt] [--sqrt-zero 1000] [--cmd PAUSE]
'''
import argparse
import os

import make_colorado as mc

tag = '; add_color_pauses.py'


def layer_bottoms(lines):
    '''
    Bottom height of every layer, from the ;Z: line before each CURRENT_LAYER.

    Args:
        lines (list): G-code lines

    Returns:
        dict: layer number -> (line index of CURRENT_LAYER, bottom z [mm])
    '''
    out, z, top = {}, None, 0.0
    for i, l in enumerate(lines):
        if l.startswith(';Z:'):
            z = float(l[3:])
        elif l.startswith('SET_PRINT_STATS_INFO CURRENT_LAYER='):
            n      = int(l.strip().split('=')[1])
            out[n] = (i, top)
            top    = z
    return out


def add_pauses(path, bands, cmd):
    '''
    Insert the pause before each band's first layer, in place.

    Args:
        path  (str) : G-code file
        bands (list): band_table rows (the first band, at z = 0, needs no pause)
        cmd   (str) : G-code command(s) to insert, lines split by ';;'

    Returns:
        list: (band name, layer, bottom z, inserted) per band after the first
    '''
    with open(path) as fh:
        lines = fh.readlines()
    bot  = layer_bottoms(lines)
    done = {l.split('layer ')[1].split(',')[0] for l in lines if l.startswith(tag)}
    rep, ins = [], []
    for r in bands:
        if r['z_cut'] <= 0:
            continue
        n = min(k for k, (_, zb) in bot.items() if zb >= r['z_cut'] - 1e-3)
        if str(n) in done:
            rep.append((r['name'], n, bot[n][1], False))
            continue
        new = ['%s: layer %d, bottom z %.2f, load %s\n' % (tag, n, bot[n][1], r['name']),
               'M117 Load %s\n' % r['name']]
        new += [c.strip() + '\n' for c in cmd.split(';;')]
        ins.append((bot[n][0] + 1, new))
        rep.append((r['name'], n, bot[n][1], True))
    for i, new in sorted(ins, reverse=True):
        lines[i:i] = new
    with open(path, 'w') as fh:
        fh.writelines(lines)
    return rep


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap   = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('gcode')
    ap.add_argument('--config'   , default=os.path.join(here, 'config.json'))
    ap.add_argument('--vexag'    , type=float, default=None, help='must match the model build')
    ap.add_argument('--zmode'    , choices=['linear', 'sqrt'], default=None, help='must match the model build')
    ap.add_argument('--sqrt-zero', type=float, default=None, help='must match the model build')
    ap.add_argument('--cmd'      , default='PAUSE')
    args = ap.parse_args()
    cfg  = mc.load_config(args.config)
    mc.apply_overrides(cfg, args)
    s    = mc.make_frame(cfg)['s']
    for name, n, zb, new in add_pauses(args.gcode, mc.band_table(cfg, s), args.cmd):
        print('%-7s layer %3d (from z %.2f mm): %s' % (name, n, zb, 'pause inserted' if new else 'already paused'))


if __name__ == '__main__':
    main()
