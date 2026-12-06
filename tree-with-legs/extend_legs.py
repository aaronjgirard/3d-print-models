#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Lengthen the print-in-place legs of the Printables "Christmas tree with
articulated legs" by adding links to each chain.

Each leg lies flat on the bed along -y: tree knuckle, two links, foot. The
lowest link of each leg is copied n times at the chain pitch and the foot
(with the mesh slivers under it) is moved down the chain to the last copy.
'''
import argparse
import numpy as np
import trimesh


def classify(bodies, link_faces, foot_faces):
    '''
    Sort the split bodies into links, feet and the rest.

    Args:
        bodies     (list): trimesh bodies from split()
        link_faces (list): face counts of the lowest link of each leg
        foot_faces (list): face counts of the feet

    Returns:
        tuple: (links, feet, rest) lists of trimesh bodies.
    '''
    links = [b for b in bodies if len(b.faces) in link_faces]
    feet  = [b for b in bodies if len(b.faces) in foot_faces]
    rest  = [b for b in bodies if len(b.faces) not in link_faces + foot_faces]
    return links, feet, rest


def extend_legs(mesh, nadd, pitch, link_faces, foot_faces, foot_ymax):
    '''
    Add nadd links to each leg chain.

    Args:
        mesh       (Trimesh): input tree mesh
        nadd       (int)    : links to add per leg
        pitch      (float)  : [mm] hinge pitch along -y
        link_faces (list)   : face counts of the lowest links
        foot_faces (list)   : face counts of the feet
        foot_ymax  (float)  : [mm] slivers below this y move with the feet

    Returns:
        Trimesh: the lengthened model, shifted back to y >= 0.
    '''
    bodies            = mesh.split(only_watertight=False)
    links, feet, rest = classify(bodies, link_faces, foot_faces)
    assert len(links) == len(link_faces) and len(feet) == len(foot_faces)
    shift = np.array([0.0, -pitch, 0.0])
    out   = list(links)
    for k in range(1, nadd + 1):
        out += [l.copy().apply_translation(k * shift) for l in links]
    for b in feet + [b for b in rest if b.bounds[1][1] < foot_ymax]:
        out.append(b.copy().apply_translation(nadd * shift))
    out += [b for b in rest if b.bounds[1][1] >= foot_ymax]
    new = trimesh.util.concatenate(out)
    new.apply_translation([0.0, -new.bounds[0][1], 0.0])
    return new


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inp',   default='tree-with-legs.stl')
    p.add_argument('--out',   default='tree-with-legs-long-x1.5.stl')
    p.add_argument('--nadd',  type=int,   default=4,    help='links added per leg')
    p.add_argument('--pitch', type=float, default=7.87, help='[mm] hinge pitch')
    p.add_argument('--link_faces', type=int, nargs='+', default=[2972, 1691])
    p.add_argument('--foot_faces', type=int, nargs='+', default=[5135, 6223])
    p.add_argument('--foot_ymax',  type=float, default=8.4, help='[mm]')
    p.add_argument('--scale',      type=float, default=1.5, help='uniform scale of the result')
    a = p.parse_args()
    mesh = trimesh.load(a.inp)
    new  = extend_legs(mesh, a.nadd, a.pitch, a.link_faces, a.foot_faces, a.foot_ymax)
    new.apply_scale(a.scale)
    new.export(a.out)
    print(f'{a.out}: extents {np.round(new.extents, 2)} mm')


if __name__ == '__main__':
    main()
