#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Buckle fit test: the gold buckle at a few shaft sizes on one plate, to keep the
one that slides into the body snugly and still pulls out with the key. The
buckles carry 1, 2, 3, ... dots, in the order of --sizes, on the shoulder at the
end of the shaft (hidden once the buckle is in). Writes out/santa_buckle_test.3mf
and slices it to out/gcode/santa_buckle_test_TIME.gcode with the settings and
checks of build_project.py. Leaves config.json, the mesh cache and the other
plates alone. Nothing is sent to the printer.

Usage:
    python buckle_test.py [--sizes 14.2 14.3 14.4] [--mark 1.6 0.6 50] [--filament Grey --colour '#8a8a8a'] [--no-slice]
'''
import argparse
import copy
import os
import shutil
import sys

import numpy as np

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import santa as S
import maze as mzm
import build_project as B


def marked_buckle(cfg, shaft_d, n, mark):
    '''
    The buckle with its shaft at shaft_d and n dots on the shoulder at the shaft's end.

    Args:
        cfg     (dict) : config
        shaft_d (float): [mm] shaft diameter
        n       (int)  : number of dots
        mark    (list) : [mm] dot diameter, [mm] dot depth, [deg] angle between dots

    Returns:
        Manifold: the buckle in its print pose, face down on the bed
    '''
    c  = copy.deepcopy(cfg)
    bk = c['buckle']
    bk['shaft_d'] = shaft_d
    zb = S.belt_z(c)
    rm = (bk['tip_d'] + shaft_d) / 4
    ang  = np.radians(90.0 - mark[2] * np.arange(n))
    dots = [S.along_y(S.CS.circle(mark[0] / 2).translate((rm * np.cos(a), zb + rm * np.sin(a))),
                      bk['shaft_end_y'] - mark[1], bk['shaft_end_y'] + 0.01) for a in ang]
    m  = S.buckle(c) - S.M.batch_boolean(dots, S.OpType.Add)
    return m.rotate((90, 0, 0)).translate((0, 0, -(bk['seat_y'] - bk['face_t'])))


def main():
    cfg = mzm.load_cfg()
    ap  = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--sizes', type=float, nargs='+', default=[14.2, 14.3, 14.4],
                    help='[mm] shaft diameters, one buckle each (13.6 printed 13.3 in a hole measured 14.2)')
    ap.add_argument('--mark', type=float, nargs=3, default=[1.6, 0.6, 50.0],
                    help='dot diameter [mm], depth [mm] and angle between dots [deg]')
    ap.add_argument('--filament', default=cfg['plates']['gold']['filament'], help='spool name for the messages')
    ap.add_argument('--colour', default=cfg['plates']['gold']['colour'], help='filament colour for the 3MF and thumbnail')
    ap.add_argument('--no-slice', action='store_true', help='write the 3MF only')
    args = ap.parse_args()
    pc   = cfg['project']
    out  = os.path.join(here, 'out')

    meshes = {}
    for k, d in enumerate(args.sizes, 1):
        m  = marked_buckle(cfg, d, k, args.mark)
        tm = S.to_tm(m)
        if len(m.decompose()) != 1 or not tm.is_watertight:
            sys.exit('buckle %.2f is not one closed solid' % d)
        tm.vertices -= tm.bounds[0] * (0, 0, 1)
        meshes['buckle%d_%.2f' % (k, d)] = tm
    pos = B.layout(meshes, pc['bed'], pc['gap'])
    for name, (x, y) in pos.items():
        e = meshes[name].extents
        if not (x - e[0] / 2 > 2 and x + e[0] / 2 < pc['bed'] - 2 and y - e[1] / 2 > 2 and y + e[1] / 2 < pc['bed'] - 2):
            sys.exit('%s does not fit on the bed' % name)

    proj = B.project_settings(pc, args.colour)
    xml  = B.change_xml(None, '', '', pc['swap_gcode'])
    tmf  = os.path.join(out, 'santa_buckle_test.3mf')
    B.write_3mf(tmf, [{'name': 'buckle_test', 'meshes': meshes, 'pos': pos, 'brims': [], 'extruder': 1}], pc['bed'], proj, xml)
    print('wrote', tmf)
    if args.no_slice:
        return

    gcode, sl3 = B.slice_plate(pc['orca'], tmf, os.path.join(out, 'slice', 'buckle_test'))
    B.check_gcode(gcode, len(meshes), None, [], [])
    t = B.klipper_time(pc, gcode)
    os.makedirs(os.path.join(out, 'gcode'), exist_ok=True)
    for f in os.listdir(os.path.join(out, 'gcode')):
        if f.startswith('santa_buckle_test_'):
            os.remove(os.path.join(out, 'gcode', f))
    dst = os.path.join(out, 'gcode', 'santa_buckle_test_%s.gcode' % t)
    shutil.move(gcode, dst)
    shutil.move(sl3, os.path.join(out, 'santa_buckle_test_sliced.3mf'))
    print('buckle test: %d buckles, %s, %s g, %s: %s' % (len(meshes), t, B.filament_grams(dst), args.filament, dst))
    for k, d in enumerate(args.sizes, 1):
        print('  %d dot%s: shaft %.2f' % (k, '' if k == 1 else 's', d))


if __name__ == '__main__':
    main()
