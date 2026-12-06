#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Tree-top star that prints upright without supports: a five-point star in
the x-z plane, point up. The inner radius (0.51 of the outer) makes the
undersides of the side points 45 deg; the notch between the lower points is
filled with a 45 deg spike that ends on a short round post pushed into the
trunk tip. Written as
its own STL so it can be coloured as a separate part.
'''
import argparse
import numpy as np
import manifold3d as mf
import trimesh
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union


def star_outline(rad, ratio):
    '''
    Five-point star, point up, centred on the origin.

    Args:
        rad   (float): [mm] outer radius
        ratio (float): inner over outer radius

    Returns:
        ndarray: (10, 2) outline vertices.
    '''
    ang = np.radians(90 + 36 * np.arange(10))
    r   = np.where(np.arange(10) % 2 == 0, rad, rad * ratio)
    return np.c_[r * np.cos(ang), r * np.sin(ang)]


def add_spike(outline, wbot):
    '''
    Fill the notch between the two lower points with a 45 deg spike that
    narrows to a flat bottom of width wbot, so the lower points do not start
    in mid air.

    Args:
        outline (ndarray): (10, 2) star outline, x and z, point up
        wbot    (float)  : [mm] width of the flat bottom

    Returns:
        tuple: (Polygon star plus spike, z of the flat bottom).
    '''
    low  = outline[np.isclose(outline[:, 1], outline[:, 1].min())]
    xt   = np.abs(low[:, 0]).max()
    zt   = low[0, 1]
    h    = wbot / 2
    zbot = zt - (xt - h)
    spike = Polygon([(-xt, zt), (xt, zt), (h, zbot), (-h, zbot)])
    return unary_union([Polygon(outline), spike]), zbot


def make_star(tip, rad, ratio, thick, lift, wbot, post_r, post_len):
    '''
    Build the star mesh standing on the tree tip.

    Args:
        tip      (ndarray): [mm] x, y, z of the tree tip
        rad      (float)  : [mm] outer radius of the star
        ratio    (float)  : inner over outer radius
        thick    (float)  : [mm] thickness along y
        lift     (float)  : [mm] star centre above the tip
        wbot     (float)  : [mm] flat bottom width of the spike
        post_r   (float)  : [mm] radius of the post into the trunk
        post_len (float)  : [mm] post length below the spike

    Returns:
        Trimesh: the star.
    '''
    out        = star_outline(rad, ratio)
    poly, zbot = add_spike(out, wbot)
    poly       = orient(poly, 1.0)
    sec  = mf.CrossSection([np.asarray(poly.exterior.coords)[:-1]])
    body = sec.extrude(thick).translate([0, 0, -thick / 2]).rotate([90, 0, 0])
    post = mf.Manifold.cylinder(post_len + 0.5, post_r, post_r, 48).translate([0, 0, zbot - post_len])
    star = (body + post).translate([tip[0], tip[1], tip[2] + lift])
    m    = star.to_mesh()
    return trimesh.Trimesh(m.vert_properties[:, :3], m.tri_verts)


def tree_tip(model, band):
    '''
    Tip of the tree: top z and the mean x, y of the vertices within band of it.
    '''
    v   = trimesh.load(model).vertices
    top = v[:, 2].max()
    w   = v[v[:, 2] > top - band]
    return np.array([w[:, 0].mean(), w[:, 1].mean(), top])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',    default='tree-with-legs-long-x1.5.stl')
    p.add_argument('--out',      default='star_x1.5.stl')
    p.add_argument('--rad',      type=float, default=10.0, help='[mm] outer radius')
    p.add_argument('--ratio',    type=float, default=0.51, help='inner over outer radius, 0.51 = 45 deg side undersides')
    p.add_argument('--thick',    type=float, default=4.0,  help='[mm]')
    p.add_argument('--lift',     type=float, default=4.0,  help='[mm] centre above tip')
    p.add_argument('--wbot',     type=float, default=2.0,  help='[mm] spike bottom width')
    p.add_argument('--post_r',   type=float, default=2.3,  help='[mm] covers the 2 x thick spike bottom')
    p.add_argument('--post_len', type=float, default=6.0,  help='[mm]')
    p.add_argument('--band',     type=float, default=3.0,  help='[mm] tip search band')
    a    = p.parse_args()
    tip  = tree_tip(a.model, a.band)
    star = make_star(tip, a.rad, a.ratio, a.thick, a.lift, a.wbot, a.post_r, a.post_len)
    star.export(a.out)
    print(f'{a.out}: tip {np.round(tip, 2)}, bounds {np.round(star.bounds, 2).tolist()}, watertight {star.is_watertight}')


if __name__ == '__main__':
    main()
