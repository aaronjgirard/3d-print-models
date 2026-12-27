## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Check a sliced plate ("plates" in config/project.json) in its G-code: every object is there, at its
place, and what each prints at any height (piece, brim, supports) stays gap from what the others print
and margin inside the bed. For a plate with a "base" the items must print no support, and an item
with "brim_width" 0 no brim.

Usage:
    python src/plate_gcode.py --plate eight_short_l_spacers [--gcode FILE]
'''
import argparse
import os
import sys

import numpy as np
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from project import load_cfg, root

CELL = 0.5      # [mm] grid the printed lines are drawn on


def tracks(path):
    '''
    Extruding moves of a G-code file by object.

    Returns:
        tuple: {object name: (n, 4) array x0, y0, x1, y1 [mm]}, {object name: set of line types},
               (n, 4) array of the brim moves, which the slicer prints outside the objects
    '''
    seg, typ, brim = {}, {}, []
    x = y = e = 0.0
    rel = True
    obj = kind = None
    with open(path, errors='ignore') as f:
        for ln in f:
            c = ln[:2]
            if c == 'EX':
                if ln.startswith('EXCLUDE_OBJECT_START'):
                    obj = ln.split('NAME=')[1].strip()
                elif ln.startswith('EXCLUDE_OBJECT_END'):
                    obj = None
            elif c == ';T' and ln.startswith(';TYPE:'):
                kind = ln[6:].strip()
                if obj:
                    typ.setdefault(obj, set()).add(kind)
            elif c == 'M8':
                rel = ln.startswith('M83') or (rel and not ln.startswith('M82'))
            elif c == 'G9' and ln.startswith('G92') and 'E' in ln:
                e = 0.0
            if not ln.startswith('G1 '):
                continue
            nx, ny, de = x, y, 0.0
            for w in ln.split(';')[0].split()[1:]:
                if w[0] == 'X':
                    nx = float(w[1:])
                elif w[0] == 'Y':
                    ny = float(w[1:])
                elif w[0] == 'E':
                    v  = float(w[1:])
                    de = v if rel else v - e
                    e  = e if rel else v
            if obj and de > 0.0:
                seg.setdefault(obj, []).append((x, y, nx, ny))
            elif kind == 'Brim' and de > 0.0:
                brim.append((x, y, nx, ny))
            x, y = nx, ny
    return {k: np.array(v) for k, v in seg.items()}, typ, np.array(brim).reshape(-1, 4)


def cover(sg, bed):
    '''
    Bed cells the moves print on.
    '''
    n   = (int(bed[0] / CELL), int(bed[1] / CELL))
    occ = np.zeros(n, bool)
    stp = np.maximum(np.ceil(np.hypot(sg[:, 2] - sg[:, 0], sg[:, 3] - sg[:, 1]) / CELL).astype(int), 1)
    for k in range(stp.max() + 1):
        m = stp >= k
        p = sg[m, :2] + (k / stp[m])[:, None] * (sg[m, 2:] - sg[m, :2])
        i = np.clip((p / CELL).astype(int), 0, np.array(n) - 1)
        occ[i[:, 0], i[:, 1]] = True
    return occ


def main():
    cfg = load_cfg()
    ap  = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--plate', required=True)
    ap.add_argument('--gcode', default=None)                       # default out/plate_1.gcode in the plate's dir
    a   = ap.parse_args()
    pl  = cfg['plates'][a.plate]
    bed, mg, gap = pl['bed'], pl['margin'], pl['gap']
    seg, typ, brim = tracks(a.gcode or os.path.join(root, pl['dir'], 'out', 'plate_1.gcode'))
    occ = {k: cover(v, bed) for k, v in seg.items()}
    body = {k: o.copy() for k, o in occ.items()}                   # without the brim, which the bed edge can cut off
    far = {k: ndimage.distance_transform_edt(~o) * CELL for k, o in occ.items()}
    ## each brim move belongs to the object it is nearest to
    if len(brim):
        keys = list(seg)
        mid  = np.clip(((brim[:, :2] + brim[:, 2:]) / 2 / CELL).astype(int), 0, np.array(occ[keys[0]].shape) - 1)
        own  = np.argmin([far[k][mid[:, 0], mid[:, 1]] for k in keys], axis=0)
        for j, k in enumerate(keys):
            if (own == j).any():
                typ.setdefault(k, set()).add('Brim')
                occ[k] |= cover(brim[own == j], bed)
        far = {k: ndimage.distance_transform_edt(~o) * CELL for k, o in occ.items()}
    ax  = [(np.arange(o) + 0.5) * CELL for o in next(iter(occ.values())).shape]
    gx, gy = np.meshgrid(*ax, indexing='ij')
    rim = np.minimum.reduce([gx, gy, bed[0] - gx, bed[1] - gy])

    want = len(pl['items']) + (1 if pl.get('base') else 0)
    ok   = len(seg) == want
    print(f"{len(seg)} objects in the G-code, {want} on the plate{'' if ok else ': WRONG NUMBER'}")
    for i, it in enumerate(pl['items']):
        nm  = f"{it['stl']}_{i}"
        key = next((k for k in seg if k.startswith(nm + '.stl')), None)
        if key is None:
            print(f'{nm:14s} NOT IN THE G-CODE'); ok = False
            continue
        o    = occ[key]
        cen  = (gx[body[key]].min() + gx[body[key]].max()) / 2, (gy[body[key]].min() + gy[body[key]].max()) / 2
        near = min((far[k][o].min(), k) for k in seg if k != key)
        edge = rim[o].min()
        sup  = sorted(t for t in typ.get(key, ()) if 'upport' in t)
        brim = 'Brim' in typ.get(key, ())
        bad  = []
        if np.hypot(cen[0] - it['at'][0], cen[1] - it['at'][1]) > 1.0:
            bad.append('NOT AT ITS PLACE')
        if near[0] < gap - CELL:
            bad.append('TOO CLOSE')
        if edge < mg - CELL:
            bad.append('TOO NEAR THE BED EDGE')
        if pl.get('base') and sup:
            bad.append('PRINTS SUPPORT')
        if float(it.get('settings', {}).get('brim_width', pl['brim'])) == 0.0 and brim:
            bad.append('PRINTS A BRIM')
        print(f"{nm:14s} at {cen[0]:5.1f} {cen[1]:5.1f}, {near[0]:5.1f} mm from {near[1].split('.stl')[0].split('_id_')[0]}, "
              f"{edge:5.1f} mm inside the bed, {'brim' if brim else 'no brim'}, {'support' if sup else 'no support'}"
              + ''.join(f'  {b}' for b in bad))
        ok = ok and not bad
    print('checks passed' if ok else 'CHECKS FAILED')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
