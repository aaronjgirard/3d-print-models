## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Write the print-pose STLs: one per part in out/stl, and the plates in out/plate with the layout baked
in (bed coordinates, 220 x 220 bed): plate "main" (base, arm, rods, caps), plate "wheels" (4 wheels, so
they can go in another color), and plate "fit" (the fit coupon).
'''
import os
import argparse
import numpy as np
import trimesh
from manifold3d import Manifold as M
import catapult as C
import fit_coupon as F

BED = 220.0     # [mm] bed size
GAP =   6.0     # [mm] gap between parts on a plate


def to_trimesh(m):
    mesh = m.to_mesh()
    return trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3], faces=np.asarray(mesh.tri_verts), process=False)


def on_bed(m):
    b = m.bounding_box()
    return m.translate((-b[0], -b[1], -b[2]))


def rod_print(m):
    '''Assembly-pose rod (along y, flat down) turned to lie along x.'''
    return on_bed(m.rotate((0, 0, 90)))


def print_parts(d):
    return {'base': on_bed(d['base']), 'arm': on_bed(d['arm']), 'wheel': on_bed(d['wheel']),
            'cap': on_bed(d['cap']), 'axle': rod_print(d['axle']), 'pivot_rod': rod_print(d['pivot'])}


def rows_layout(rows):
    '''rows: list of lists of (name, manifold on bed). Packs left to right, rows bottom to top, centered.'''
    placed, y = [], 0.0
    for row in rows:
        x, h = 0.0, 0.0
        for n, m in row:
            b = m.bounding_box()
            placed.append((n, m.translate((x, y, 0))))
            x += b[3] + GAP
            h  = max(h, b[4])
        y += h + GAP
    lo    = np.min([m.bounding_box()[:3] for _, m in placed], axis=0)
    hi    = np.max([m.bounding_box()[3:] for _, m in placed], axis=0)
    shift = (BED / 2 - (lo[0] + hi[0]) / 2, BED / 2 - (lo[1] + hi[1]) / 2, 0)
    out   = [(n, m.translate(shift)) for n, m in placed]
    for n, m in out:
        b = m.bounding_box()
        assert b[0] > 5 and b[1] > 5 and b[3] < BED - 5 and b[4] < BED - 5, 'off the bed: %s' % n
    return out


def plates(pp, fit):
    main   = [[('arm', pp['arm'])],
              [('axle_1', pp['axle']), ('axle_2', pp['axle'])],
              [('pivot_rod', pp['pivot_rod']), ('cap_1', pp['cap']), ('cap_2', pp['cap'])],
              [('base', pp['base'])]]
    wheels = [[('wheel_1', pp['wheel']), ('wheel_2', pp['wheel'])],
              [('wheel_3', pp['wheel']), ('wheel_4', pp['wheel'])]]
    fitp   = [[(n, on_bed(m)) for n, m in fit.items()]]
    return {'main': rows_layout(main), 'wheels': rows_layout(wheels), 'fit': rows_layout(fitp)}


def write(m, path):
    tm = to_trimesh(m)
    assert tm.is_watertight and tm.is_volume, path
    tm.export(path)
    return tm


def main(out):
    d  = C.build()
    pp = print_parts(d)
    os.makedirs(os.path.join(out, 'stl'), exist_ok=True)
    for n, m in pp.items():
        tm = write(m, os.path.join(out, 'stl', 'catapult_%s.stl' % n))
        print('%-10s %s  %.1f cm3' % (n, np.round(tm.extents, 1).tolist(), tm.volume / 1000))
    for pn, items in plates(pp, F.build(d['par'])).items():
        pdir = os.path.join(out, 'plate', pn)
        os.makedirs(pdir, exist_ok=True)
        for f in os.listdir(pdir):
            os.remove(os.path.join(pdir, f))
        for n, m in items:
            write(m, os.path.join(pdir, '%s.stl' % n))
        print('plate %-6s %d parts' % (pn, len(items)))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(C.HERE, 'out'))
    main(ap.parse_args().out)
