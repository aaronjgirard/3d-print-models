## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
write the STLs in print position, centered on the bed: the pot, the legs, and
a fit test (one leg on a block).

usage: python export.py [--config config.json] [--out out/stl] [--bed 110 110]
'''
import argparse
import json
import os

import numpy as np
import trimesh
import manifold3d as m3
from manifold3d import Manifold as mfd

import planter as pl


def to_trimesh(solid):
    mesh = solid.to_mesh()
    return trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3], faces=np.asarray(mesh.tri_verts),
                           process=False)


def center_shift(solid, bed):
    '''
    Shift that puts the middle of a solid's footprint on the bed center.
    '''
    box = solid.bounding_box()
    return (bed[0] - (box[0] + box[3]) / 2, bed[1] - (box[1] + box[4]) / 2, 0.0)


def write(path, solid):
    mesh = to_trimesh(solid)
    assert mesh.is_watertight and mesh.is_volume, path
    mesh.export(path)
    print(os.path.basename(path), np.round(mesh.bounds, 2).tolist(), 'volume %.1f cm3' % (mesh.volume / 1000))


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--config', default=None, help='config file (default config.json beside this script)')
    arg.add_argument('--out', default=os.path.join(pl.here, 'out', 'stl'), help='output folder')
    arg.add_argument('--bed', type=float, nargs=2, default=(110.0, 110.0), help='bed center [mm]')
    arg = arg.parse_args()
    os.makedirs(arg.out, exist_ok=True)
    par   = pl.load_par(arg.config)
    parts = pl.build(par)
    legs  = mfd.batch_boolean(parts['legs'], m3.OpType.Add)
    shift = center_shift(parts['body'] + legs, arg.bed)
    write(os.path.join(arg.out, 'planter_pot.stl'), parts['body'].translate(shift))
    write(os.path.join(arg.out, 'planter_legs.stl'), legs.translate(shift))
    ## where the pot axis is on the bed, for gcode_check.py
    json.dump({'axis': [shift[0], shift[1]]}, open(os.path.join(arg.out, 'placement.json'), 'w'))

    ## fit test: the leg lies along +y, bracket and links as two stls so the links stay loose
    test  = pl.leg_test(par)
    links = mfd.batch_boolean(test[1:], m3.OpType.Add)
    shift = center_shift(test[0] + links, arg.bed)
    write(os.path.join(arg.out, 'leg_test_block.stl'), test[0].translate(shift))
    write(os.path.join(arg.out, 'leg_test_links.stl'), links.translate(shift))


if __name__ == '__main__':
    main()
