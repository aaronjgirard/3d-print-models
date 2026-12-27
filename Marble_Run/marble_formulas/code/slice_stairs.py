#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Slice a formula piece with a stair-stepped keel (stairs.py): a support blocker over
each post, and for each landing a blocker under its face, so it prints as a bridge,
and a small enforcer at its high end, where its one tree tip goes. No keel ridge
enforcer. Uses the repo's src/post_supports.py for the post blockers, the project
patch and the Orca call.

Run after code/slice_prep.py has placed the piece (it writes place.json and supports.json):
    python code/slice_stairs.py --dir slice/marble_clover --name marble_clover --landings marble_clover_landings.json
'''
import argparse
import json
import os
import shutil
import sys
import tempfile

import numpy as np
import trimesh
from shapely.geometry import LineString, Point

par = {
    'tip_r'   : 3.0,        # [mm] enforcer radius at a landing's high end
    'face_w'  : 6.0,        # [mm] blocker half width either side of a landing's line
    'clear'   : 4.0,        # [mm] blocker kept this far from the tip centre
    'slab'    : 0.6,        # [mm] blocker and enforcer reach above and below the face
}


def prism(poly, z0, z1):
    '''
    Upright prism of a shapely polygon from z0 to z1.
    '''
    return trimesh.creation.extrude_polygon(poly, z1 - z0).apply_translation([0, 0, z0])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dir'     , required=True)                      # slice folder from slice_prep.py
    ap.add_argument('--name'    , required=True)                      # piece name: stl/<name>_0.stl, <name>.3mf
    ap.add_argument('--landings', required=True)                      # json from the formula build
    ap.add_argument('--src'     , default='../src')                   # the repo's marble run source
    ap.add_argument('--orca'    , default='/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer')
    a = ap.parse_args()
    sys.path.insert(0, a.src)
    from post_supports import blockers, patch, orca

    cfg  = json.load(open(os.path.join(a.dir, 'supports.json')))
    tf   = np.array(json.load(open(os.path.join(a.dir, 'place.json')))['tf'])
    sd   = os.path.join(a.dir, 'stl')
    sets = ['--load-settings', f"{a.dir}/printer.json;{a.dir}/process.json", '--load-filaments', f'{a.dir}/filament.json']
    xy   = lambda v: (tf @ np.r_[v[0], v[1], 0.0, 1.0])[:2]
    dz   = tf[2, 3]

    files, kinds = [], []
    for i, b in enumerate(blockers(cfg['posts'], cfg['r']), 1):
        f = f'block_post_{i}.stl'
        b.export(os.path.join(sd, f)); files.append(f); kinds.append((f, 'support_blocker', f'support blocker, post {i}'))

    ## per landing: blocker under the face away from the tip, enforcer at the tip
    blk, enf = [], []
    for g in json.load(open(a.landings)):
        z    = g['z'] + dz
        line = LineString([xy(v) for v in g['line']])
        tip  = Point(*xy(g['tip']))
        face = line.buffer(par['face_w']).difference(tip.buffer(par['clear']))
        for pg in getattr(face, 'geoms', [face]):
            if pg.area > 1.0:
                blk.append(prism(pg, z - par['slab'], z + par['slab']))
        enf.append(prism(tip.buffer(par['tip_r']), z - par['slab'], z + par['slab']))
    for f, parts, kind, show in (('block_faces.stl', blk, 'support_blocker', 'support blocker, landing faces'),
                                 ('enforce_tips.stl', enf, 'support_enforcer', 'support enforcer, landing tips')):
        trimesh.util.concatenate(parts).export(os.path.join(sd, f))
        files.append(f); kinds.append((f, kind, show))

    with tempfile.TemporaryDirectory() as tmp:
        orca(a.orca, ['--assemble', '--arrange', '0', '--outputdir', tmp, '--export-3mf', 'assembled.3mf'] + sets
             + [os.path.join(sd, f'{a.name}_0.stl')] + [os.path.join(sd, f) for f in files])
        patch(os.path.join(tmp, 'assembled.3mf'), os.path.join(a.dir, f'{a.name}.3mf'), a.name, kinds, cfg['license'])
    out = os.path.join(a.dir, 'out')
    shutil.rmtree(out, ignore_errors=True)
    orca(a.orca, ['--slice', '0', '--outputdir', out] + sets + [os.path.join(a.dir, f'{a.name}.3mf')])
    g = open(os.path.join(out, 'plate_1.gcode')).read().splitlines()
    print(f'landings {len(enf)}: {len(blk)} face blockers, {len(enf)} tip enforcers; post blockers {len(cfg["posts"])}')
    for key in ('; total filament used [g]', '; estimated printing time (normal mode)', '; total layers count'):
        print(next((l for l in g if l.startswith(key)), key + ' ?'))


if __name__ == '__main__':
    main()
