#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
A short test print of a built piece: the piece cut off at top mm, with the landings
under that height, so stair-stepped landings, their tree tips and the trees can be
tried in an hour or two before the long print.

    python code/test_piece.py --name marble_clover --top 32
    python code/slice_prep.py --name marble_clover_test --levels 2 --angle 45 --out slice/stairs
    python code/slice_stairs.py --dir slice/stairs/marble_clover_test --name marble_clover_test --landings marble_clover_test_landings.json
'''
import argparse
import json

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--name', required=True)                          # built piece: <name>.stl, <name>_landings.json
    ap.add_argument('--top' , type=float, default=32.0)               # [mm] cut height
    ap.add_argument('--keep', type=float, default=3.0)                # [mm] landings kept this far under the cut
    a = ap.parse_args()
    t = trimesh.load(a.name + '.stl')
    ## cut with manifold3d, which keeps the solid closed
    m = Manifold(Mesh(vert_properties=np.asarray(t.vertices, np.float32), tri_verts=np.asarray(t.faces, np.uint32)))
    m = m.trim_by_plane((0.0, 0.0, -1.0), -a.top)
    mm = m.to_mesh()
    c = trimesh.Trimesh(np.array(mm.vert_properties)[:, :3], np.array(mm.tri_verts), process=False)
    c.export(a.name + '_test.stl')
    L = [g for g in json.load(open(a.name + '_landings.json')) if g['z'] < a.top - a.keep]
    json.dump(L, open(a.name + '_test_landings.json', 'w'))
    print('%s_test.stl: %.1f x %.1f x %.1f mm, %.1f cm3, watertight %s, %d bodies, %d landings'
          % (a.name, *c.extents, c.volume / 1000, c.is_watertight, len(c.split(only_watertight=False)), len(L)))


if __name__ == '__main__':
    main()
