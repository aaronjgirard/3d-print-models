#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Inlet cup for a printed loop_l whose inlet post lost its middle ("loop_repair" in config/project.json).

What is left of the post on the slide is its top: shoulder, plug, window and floor, with a ragged underside
that is lowest where the keel meets the post and higher at the back. The piece is the lower half of the post,
new, with its own socket, and a cup on top: the printed top comes down into the cup from above and is glued
in, and the track leaves through a notch that is open to the top. The cup floor is a plane a little under the
ragged underside, so the glue is a thin layer.

Everything is measured on the loop's own STL (the keel where it meets the post, the track for the notch), so
the piece fits the loop as built. Frame as in loop.py: inlet post axis at (0, 0), z = 0 at the bottom of the
outlet post.

Usage:
    python src/loop_repair.py [--loop STL] [--out DIR] [--png]
'''
import argparse
import os
import sys

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh, JoinType, OpType

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts import POST_OD, POST_ID
from drain import export
from project import load_cfg, piece_dir, prev_dir, stl_path
import blunt

R_POST, R_BORE = POST_OD / 2, POST_ID / 2
SEG = 128


def to_manifold(t):
    '''
    A trimesh as a Manifold.
    '''
    return Manifold(Mesh(vert_properties=np.asarray(t.vertices, np.float32), tri_verts=np.asarray(t.faces, np.uint32)))


def to_trimesh(m):
    '''
    A Manifold as a trimesh.
    '''
    q = m.to_mesh()
    return trimesh.Trimesh(np.array(q.vert_properties)[:, :3], np.array(q.tri_verts), process=False)


def cyl(h, r, z=0.0, r2=None):
    return Manifold.cylinder(h, r, r if r2 is None else r2, SEG).translate((0, 0, z))


def under(hd, x0, za, zb, big=300.0):
    '''
    All that is under a tilted plane across the post.

    Args:
        hd  (float): [deg] direction of the slide from the post axis
        x0  (float): [mm] distance from the axis at which the two heights are given
        za  (float): [mm] height of the plane x0 toward the slide
        zb  (float): [mm] height of the plane x0 toward the back

    Returns:
        Manifold: the half space
    '''
    tilt = float(np.degrees(np.arctan2(zb - za, 2 * x0)))
    blk  = Manifold.cube((2 * big, 2 * big, big)).translate((-big, -big, -big))
    return blk.rotate((0, tilt, 0)).translate((x0, 0, za)).rotate((0, 0, hd))


def grown(m, c):
    '''
    A solid grown by about c to the sides and downward: the union of the solid moved c in eight directions
    in plan, straight down, and down at 45 deg in the same eight directions.
    '''
    a    = np.radians(np.arange(0, 360, 45))
    d    = [(0.0, 0.0, 0.0), (0.0, 0.0, -c)]
    d   += [(c * np.cos(q), c * np.sin(q), 0.0) for q in a]
    d   += [(c * np.cos(q) / np.sqrt(2), c * np.sin(q) / np.sqrt(2), -c / np.sqrt(2)) for q in a]
    return Manifold.batch_boolean([m.translate(tuple(float(v) for v in q)) for q in d], OpType.Add)


def top_round(m, r, z_top, rho, n=16, lap=0.02, nest=0.004):
    '''
    A solid with every edge of its flat top a quarter round: the top rho of it inside the upright cylinder of
    radius r about the z axis is made again from its section just under that, drawn in a little more with
    each thin slab. Its walls must be upright over the top rho.

    Args:
        m     (Manifold): the solid
        r     (float):    [mm] radius of the cylinder
        z_top (float):    [mm] height of the flat top
        rho   (float):    [mm] radius of the round
        n     (int):      slabs the round is made of
        lap   (float):    [mm] how far each slab reaches into the one under it
        nest  (float):    [mm] a slab is this much smaller all round, and every other one twice that

    Returns:
        Manifold: the solid with its top edges rounded
    '''
    cs   = (m ^ cyl(2 * rho, r, z_top - 2 * rho)).slice(z_top - rho - 0.01)
    slab = []
    for k in range(n):
        h0, h1 = rho * k / n, rho * (k + 1) / n
        d      = rho - np.sqrt(rho ** 2 - h1 ** 2)
        c      = cs.offset(-(d + nest * (1 + k % 2)), JoinType.Round, 2.0, 64)
        if c.is_empty():
            break
        slab.append(Manifold.extrude(c, h1 - h0 + lap).translate((0, 0, z_top - rho + h0 - lap)))
    return (m - cyl(rho + 1.0, r, z_top - rho)) + Manifold.batch_boolean(slab, OpType.Add)


def build(loop, cfg):
    '''
    The cup, the printed loop as it is now, and the glue between them.

    Args:
        loop (Manifold): loop_l as built
        cfg  (dict):     project config

    Returns:
        tuple: (cup Manifold, printed loop Manifold, glue Manifold, dict of numbers)
    '''
    rp, lp, H = cfg['loop_repair'], cfg['loop'], cfg['tube_pitch']
    z0     = lp['levels'] * H                       # [mm] bottom of the inlet post
    top    = z0 + H                                 # [mm] its shoulder, where the plug starts
    hd     = float(np.degrees(np.arcsin(lp['lane'] / cfg['spans']['long']['fit'])))
    r_in   = R_POST + rp['gap']
    r_out  = r_in + rp['wall']
    rim    = top - rp['below']
    ## the track where it leaves the post, and the lowest of it at the cup wall: the keel
    a      = r_out + 4.0
    near   = (loop ^ Manifold.cube((2 * a, 2 * a, H + 30.0)).translate((-a, -a, z0 + 10.0))) - cyl(H + 60.0, R_POST + 0.1, z0 - 10.0)
    z_keel = float((near ^ cyl(H + 60.0, r_out + 0.5, z0 - 10.0)).bounding_box()[2])
    ## cup floor: under the keel at the slide, under the ragged lip at the back
    za     = z_keel - rp['under']
    zb     = top - rp['clean'] - rp['rag']
    below  = under(hd, R_POST, za, zb)
    z_fl1  = za - 0.5
    z_fl0  = z_fl1 - (r_out - R_POST)
    body   = cyl(z_fl0 - z0, R_POST, z0) + cyl(z_fl1 - z_fl0, R_POST, z_fl0, r2=r_out) + cyl(rim - z_fl1, r_out, z_fl1)
    room   = cyl(rim - z0 + 1.0, r_in, z0) - below
    ## more room round the ragged band, closed above by a step steeper than 45 deg: the hull of the wide room up
    ## to the band and the cup's own bore a little higher
    bd, rl = rp['band'], rp['relief']
    wide   = Manifold.hull((cyl(rim - z0, r_in + rl, z0) ^ under(hd, R_POST, za + bd, zb + bd)) +
                           (cyl(rim - z0, r_in, z0) ^ under(hd, R_POST, za + bd + 1.5 * rl, zb + bd + 1.5 * rl)))
    room   = room + (wide - below)
    ## the notch: the track grown by the room it gets, and everything over it, outside the cup's inside
    notch  = Manifold.hull(grown(near, rp['clear']) + near.translate((0, 0, 80.0))) - cyl(H + 60.0, r_in - 0.01, z0 - 10.0)
    ## socket, its 45 deg cone closed by a small flat
    s, cap = rp['socket'], rp['cap']
    sock   = cyl(s + 0.01, R_BORE, z0 - 0.01) + cyl(R_BORE - cap, R_BORE, z0 + s, r2=cap)
    cup    = body - room - notch - sock
    ## no sharp corners: the ends of the wall at the notch rounded as seen from above, then every edge of the
    ## rim, round those ends too, a quarter round
    rho    = rp['round']
    ## only round the notch (an upright cylinder on the slide's side of the axis that holds both ends of the
    ## wall): the back of the cup stays the plain cylinder it is
    c_n    = 0.75 * r_out
    cup    = blunt.plan_round(cup, (c_n * np.cos(np.radians(hd)), c_n * np.sin(np.radians(hd))), 0.95 * r_out, z_fl1, rim, rho=rho)
    cup    = top_round(cup, r_out + 0.5, rim, rho)
    ## the printed loop: the design less the post under its ragged underside (keel height at the slide, the
    ## end of the clean wall at the back)
    rag    = under(hd, R_POST, z_keel, top - rp['clean'])
    stub   = loop - (cyl(H, R_POST + 0.05, z0 - 1.0) ^ rag)
    glue   = (cyl(H, r_in + rp['relief'], z0) ^ rag) - below - stub - cup
    loc    = stub ^ Manifold.cube((2 * a + 20.0, 2 * a + 20.0, H + 40.0)).translate((-a - 10.0, -a - 10.0, z0 - 5.0))
    way    = max(float((cup ^ loc.translate((0, 0, float(k)))).volume()) for k in range(0, 46, 3))
    t      = to_trimesh(cup)
    info   = dict(z_keel=round(z_keel, 2), floor=[round(za, 2), round(zb, 2)], tilt_deg=round(float(np.degrees(np.arctan2(zb - za, 2 * R_POST))), 1),
                  rim=round(rim, 2), grip_back=round(rim - (top - rp['clean']), 1), across=round(2 * r_out, 1),
                  floor_thick=round(float(0.5 * (za + zb) - cap * (zb - za) / (2 * R_POST) - (z0 + s + R_BORE - cap)), 2), glue_cm3=round(float(glue.volume()) / 1000, 2),
                  hits_mm3=round(float((cup ^ loc).volume()), 3), hits_near_mm3=round(float((cup ^ grown(loc, 0.3)).volume()), 3),
                  hits_on_the_way_mm3=round(way, 3), sharp_mm3=round(blunt.sharp(cup, (0.0, 0.0), r_out + 1.0, z_fl1, rim - rho), 2),
                  bodies=len(cup.decompose()), hd=hd, z0=z0, top=top, r_out=r_out)
    return cup, stub, glue, info


def render(png, cup, stub, glue, info, cfg):
    '''
    Picture of the cup with the printed loop: apart, together, cut open along the slide, and the cup alone.
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from plinko2 import shots, crop
    old, new, gl, grey = '#8a3f9a', '#f2a01f', '#3fae5a', '#c9ccd1'
    H, z0, hd = cfg['tube_pitch'], info['z0'], info['hd']
    tube  = trimesh.load(stl_path('tube_1_v2', cfg))
    tubes = [(tube.copy().apply_translation((0, 0, k * H)), grey, False) for k in range(cfg['loop']['levels'])]
    box   = Manifold.cube((110, 90, 120)).translate((-30, -45, z0 - 45))
    loc   = lambda m: to_trimesh(m ^ box)
    half  = lambda m: m - Manifold.cube((600, 300, 600)).translate((-300, -300, -300)).rotate((0, 0, hd))
    up    = (0, 0, 1)
    foc   = (18, 2, z0 + 22)
    c, s  = np.cos(np.radians(hd)), np.sin(np.radians(hd))
    view  = [(tubes + [(loc(cup), new, False), (loc(stub).apply_translation((0, 0, 34.0)), old, False)], ((0.9, -1.0, 0.55), up, foc, 62),
              'apart, from the slide side: the printed top comes down into the cup'),
             (tubes + [(loc(cup), new, False), (loc(stub), old, False)], ((-0.75, -1.0, 0.45), up, foc, 62), 'together, from the back'),
             ([(loc(half(cup)), new, False), (loc(half(stub)), old, False), (loc(half(glue)), gl, False)], ((s, -c, 0.05), up, (6, 1, z0 + 24), 34),
              'cut open along the slide; green: glue'),
             ([(to_trimesh(cup), new, False)], ((0.8, -1.0, 0.8), up), 'the cup alone, as it prints: no supports')]
    fig   = plt.figure(figsize=(15, 13), facecolor='white')
    for k, (ms, cam, ttl) in enumerate(view):
        ax = fig.add_subplot(2, 2, k + 1)
        ax.imshow(crop(shots(ms, [cam], px=(1200, 1100))[0]))
        ax.axis('off')
        ax.set_title(ttl, fontsize=12)
    fig.suptitle(f"{cfg['loop_repair']['name']}: new lower half of loop_l's inlet post with a cup for its printed top "
                 f"(purple: printed, orange: this piece)", fontsize=14, weight='bold')
    fig.text(0.5, 0.012, f"cup {info['across']:.1f} mm across, wall {cfg['loop_repair']['wall']:.1f}; floor {info['floor'][0]:.1f} at the slide to "
             f"{info['floor'][1]:.1f} at the back; grips {info['grip_back']:.1f} mm of clean wall at the back; glue about {info['glue_cm3']:.1f} cm3",
             ha='center', fontsize=11)
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    fig.savefig(png, dpi=100)
    plt.close(fig)


def main():
    cfg  = load_cfg()
    name = cfg['loop_repair']['name']
    ap   = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--loop', default=None)                                   # the loop's STL, default pieces/loop/loop_l.stl
    ap.add_argument('--out' , default=None)                                   # default pieces/loop/repair
    ap.add_argument('--png' , action='store_true')                            # picture in the loop's preview folder
    a    = ap.parse_args()
    loop = to_manifold(trimesh.load(a.loop or stl_path('loop_l', cfg)))
    cup, stub, glue, info = build(loop, cfg)
    out  = a.out or os.path.join(piece_dir('loop_l', cfg), 'repair')
    os.makedirs(out, exist_ok=True)
    t    = export(cup, os.path.join(out, name + '.stl'))
    print(f"{name}: watertight {t.is_watertight}, bodies {info['bodies']}, extents {np.round(t.extents, 1).tolist()}, "
          f"z {t.bounds[0][2]:.1f} to {t.bounds[1][2]:.1f}, {t.volume / 1000:.1f} cm3")
    print({k: v for k, v in info.items() if k not in ('hd', 'z0', 'top', 'r_out')})
    from plinko2 import islands, flat_under
    b    = t.copy().apply_translation((0, 0, -t.bounds[0][2]))
    isl  = islands(b)
    print(f'  standing on its socket: flatter than 45 deg underneath {flat_under(b):.0f} mm2; islands: {len(isl)}',
          [tuple(round(float(q), 1) for q in i) for i in isl[:8]])
    if a.png:
        png = os.path.join(prev_dir('loop_l', cfg), name + '.png')
        render(png, cup, stub, glue, info, cfg)
        print(f'wrote {png}')


if __name__ == '__main__':
    main()
