#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Funnel drain ("drain" in config/project.json): replaces the set's swirl drains, two tall,
posts at the long span. Marbles come down a tower into the inlet post (upper level), roll
out of a tall window, run an S-bend chute and join the rim of a shallow funnel over the
drain post (lower level), circle, pass each other and drop down the post through the hole.

Inlet post axis at (0, 0), drain post axis at (span, 0), z = 0 at the bottom of the drain
post. Units mm.

Usage:
    python src/drain.py [--name drain_funnel_l] [--out DIR] [--png]
'''
import argparse
import os
import sys

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh, CrossSection, FillRule, JoinType, OpType

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts import cyl, box, union, add_plug, POST_OD, POST_ID, PLUG_LEN, PLUG_SLOT_R, SOCKET, SHOULDER
from rounds import slot_cutter
from sweep import sections, sweep
from rounding import round_edges
from project import load_cfg, piece_dir, prev_dir, stl_path
import entry

R_POST, R_BORE = POST_OD / 2, POST_ID / 2


def lane(p, ri, t):
    '''
    Cross section of one side of the channel, (u across, outward positive; v up from the floor
    in the middle): the round floor quarter of radius ri, the wall t thick up to wall_h with a lip
    turned in lip mm on a 45 deg underside, and solid under it down to a 45 deg keel. It starts
    1 mm past the middle so two mirrored halves overlap. Rounded: cove under the lip, every
    corner by edge.
    '''
    hw, lip = p['wall_h'], p['lip']
    a    = np.linspace(-np.arcsin(1 / ri), np.pi / 2, 40)
    arc  = np.c_[ri * np.sin(a), ri * (1 - np.cos(a))]
    poly = np.r_[arc, [(ri, hw - lip - t), (ri - lip, hw - t), (ri - lip, hw), (ri + t, hw), (ri + t, -t),
                       (-1.0, -2 * t - ri - 1.0)]]
    if np.sum(poly[:, 0] * np.roll(poly[:, 1], -1) - np.roll(poly[:, 0], -1) * poly[:, 1]) < 0:
        poly = poly[::-1]
    cs = CrossSection([poly], FillRule.Positive)
    cs = cs.offset(p['cove'], JoinType.Round).offset(-p['cove'], JoinType.Round)
    cs = cs.offset(-p['edge'], JoinType.Round).offset(p['edge'], JoinType.Round)
    return [np.asarray(q) for q in cs.to_polygons()]


def mirror(polys):
    '''
    The same section for the other side (u to -u), still counterclockwise.
    '''
    return [(q * (-1, 1))[::-1] for q in polys]


def path(p, span, ri, step=1.0):
    '''
    Plan of the chute: straight along +x for lead mm out of the inlet axis, then a cubic (with an
    S wiggle) that ends at the entry point E on the bowl's lane, the circle R - ri about the drain
    post axis, at entry deg, heading along that circle (clockwise): tangent to the bowl.

    Returns:
        dict: xy (n, 2) points one step apart, nrm (n, 2) unit vectors across (left), s (n,) length,
              i_w first point outside the inlet post, r_c lane radius
    '''
    f    = np.array((span, 0.0))
    r_c  = p['R'] - ri
    te   = np.radians(p['entry'])
    e    = f + r_c * np.array((np.cos(te), np.sin(te)))
    de   = np.array((np.sin(te), -np.cos(te)))
    tt   = np.linspace(0, 1, 20001)[:, None]
    p0   = np.array((p['lead'], 0.0))
    p1, p2 = p0 + (p['handle'][0], 0.0), e - p['handle'][1] * de
    q    = (1 - tt) ** 3 * p0 + 3 * (1 - tt) ** 2 * tt * p1 + 3 * (1 - tt) * tt ** 2 * p2 + tt ** 3 * e
    ch   = (e - p0) / np.linalg.norm(e - p0)
    q    = q + p['wiggle'] * 4 * tt * (1 - tt) * np.sin(2 * np.pi * tt) * np.array((-ch[1], ch[0]))
    pts  = np.r_[np.linspace(0, 1, 100)[:-1, None] * p0, q]
    ln   = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    s    = np.r_[np.arange(0, ln[-1], step), ln[-1]]
    xy   = np.c_[np.interp(s, ln, pts[:, 0]), np.interp(s, ln, pts[:, 1])]
    tg   = np.gradient(xy, axis=0)
    tg  /= np.linalg.norm(tg, axis=1, keepdims=True)
    return dict(xy=xy, nrm=np.c_[-tg[:, 1], tg[:, 0]], s=s, r_c=r_c,
                i_w=int(np.argmax(np.linalg.norm(xy, axis=1) > R_POST)))


def chute_z(s, s_w, length, z_w, slope):
    '''
    Height of the chute floor along its length s: z_w inside the inlet post, then falling from the
    post wall (s_w) with a slope that eases evenly from slope[0] deg to slope[1] deg over length mm.
    '''
    ga, gb = np.tan(np.radians(slope[0])), np.tan(np.radians(slope[1]))
    x  = np.clip(np.asarray(s, float) - s_w, 0, None)
    return z_w - ga * x - (gb - ga) * x ** 2 / (2 * length)


def funnel_z(r, p, z_hole):
    '''
    Height of the bowl floor at radius r, inside the lane.
    '''
    return z_hole + p['A'] * (1 / R_BORE - 1 / r)


def bowl_profile(p, ri, t, z_hole, solid=True, zo=None):
    '''
    Half section (radius, height) of the round bowl over the drain post: the funnel floor from the
    hole out to the lane (radius R - ri), the lane's round quarter of radius ri up to the wall at R,
    the wall t thick up to wall_h over the lane with the lip turned in lip mm on a 45 deg underside,
    and a 45 deg cone under it all down to the bed, the outer wall coming straight down to zo first; or
    (solid False) the open space above the floor
    inside the wall and the lip, carried straight up inside the lip.
    '''
    R, hw, lip = p['R'], p['wall_h'], p['lip']
    r_c  = R - ri
    z_c  = funnel_z(r_c, p, z_hole)
    r    = np.linspace(R_BORE, r_c, 120)
    a    = np.linspace(0, np.pi / 2, 40)
    fl   = np.r_[np.c_[r, funnel_z(r, p, z_hole)], np.c_[r_c + ri * np.sin(a), z_c + ri * (1 - np.cos(a))][1:]]
    if solid:
        zo   = min(z_c - t - 1.0, zo if zo is not None else np.inf)
        r0   = max(R + t - zo, R_POST)
        prof = np.r_[[(R_BORE, 0.0), (r0, 0.0), (R + t, zo), (R + t, z_c + hw), (R - lip, z_c + hw), (R - lip, z_c + hw - t),
                      (R, z_c + hw - lip - t)], fl[::-1]]
    else:
        prof = np.r_[[(0.0, z_hole), (R_BORE, z_hole)], fl[1:], [(R, z_c + hw - lip - t), (R - lip, z_c + hw - t),
                                                                  (R - lip, 400.0), (0.0, 400.0)]]
    if np.sum(prof[:, 0] * np.roll(prof[:, 1], -1) - np.roll(prof[:, 0], -1) * prof[:, 1]) < 0:
        prof = prof[::-1]
    cs = CrossSection([prof], FillRule.Positive)
    if solid:
        cs = cs.offset(p['cove'], JoinType.Round).offset(-p['cove'], JoinType.Round)
        cs = cs.offset(-p['edge'], JoinType.Round).offset(p['edge'], JoinType.Round)
    else:
        cs = cs.offset(0.05, JoinType.Round)
    return cs, z_c


def chute_air(p, ri, t):
    '''
    The open space of the chute, (u across, v up from the floor in the middle): inside the round
    floor and the walls, under the lips, and straight up between the lips.
    '''
    hw, lip = p['wall_h'], p['lip']
    a    = np.linspace(-np.pi / 2, np.pi / 2, 61)
    arc  = np.c_[ri * np.sin(a), ri * (1 - np.cos(a))]
    poly = np.r_[arc, [(ri, hw - lip - t), (ri - lip, hw - t), (ri - lip, 400.0), (-(ri - lip), 400.0),
                       (-(ri - lip), hw - t), (-ri, hw - lip - t)]]
    if np.sum(poly[:, 0] * np.roll(poly[:, 1], -1) - np.roll(poly[:, 0], -1) * poly[:, 1]) < 0:
        poly = poly[::-1]
    return [np.asarray(q) for q in CrossSection([poly], FillRule.Positive).offset(0.05, JoinType.Round).to_polygons()]


def heightfield(xs, ys, Z, z_bot):
    '''
    Closed solid between a flat bottom at z_bot and the surface Z over the grid xs by ys.
    '''
    nx, ny = len(xs), len(ys)
    X, Y   = np.meshgrid(xs, ys, indexing='ij')
    v      = np.r_[np.c_[X.ravel(), Y.ravel(), Z.ravel()], np.c_[X.ravel(), Y.ravel(), np.full(nx * ny, z_bot)]]
    k      = lambda i, j, b: b * nx * ny + i * ny + j
    f      = []
    for i in range(nx - 1):
        for j in range(ny - 1):
            a, b, c, d = k(i, j, 0), k(i + 1, j, 0), k(i + 1, j + 1, 0), k(i, j + 1, 0)
            f += [(a, b, c), (a, c, d)]
            a, b, c, d = k(i, j, 1), k(i + 1, j, 1), k(i + 1, j + 1, 1), k(i, j + 1, 1)
            f += [(a, c, b), (a, d, c)]
    ## the four sides
    rim = [(i, 0) for i in range(nx - 1)] + [(nx - 1, j) for j in range(ny - 1)] + \
          [(i, ny - 1) for i in range(nx - 1, 0, -1)] + [(0, j) for j in range(ny - 1, 0, -1)]
    for (i0, j0), (i1, j1) in zip(rim, rim[1:] + rim[:1]):
        a, b, c, d = k(i0, j0, 0), k(i1, j1, 0), k(i1, j1, 1), k(i0, j0, 1)
        f += [(a, d, b), (b, d, c)]
    m = Manifold(Mesh(vert_properties=np.array(v, np.float32), tri_verts=np.array(f, np.uint32)))
    if m.volume() < 0 or m.is_empty():
        m = Manifold(Mesh(vert_properties=np.array(v, np.float32), tri_verts=np.array(f, np.uint32)[:, ::-1]))
    return m


def inlet(p, pitch, z0, ri):
    '''
    Inlet post on the upper level: socket, a flat bridge over it for a floor that rises toward
    the back, open above to the top; plug on top.

    Returns:
        tuple: (solid, cut, late) Manifolds, floor height at the window
    '''
    z_s  = z0 + SOCKET
    z_w  = z_s + p['bridge']
    top  = z0 + pitch
    body = cyl(pitch, R_POST, 0, 0, z0)
    cut  = cyl(SOCKET + 0.01, R_BORE, 0, 0, z0 - 0.01) + cyl(top - z_s + 1, R_BORE, 0, 0, z_s)
    ## floor: flat underside on the socket; on top a trough of the chute's own round section across (radius ri),
    ## rising rise mm toward the back, so it runs into the chute at the window with no step
    g    = np.linspace(-R_BORE - 1, R_BORE + 1, 105)
    X, Y = np.meshgrid(g, g, indexing='ij')
    yc   = 0.86 * ri
    ay   = np.abs(Y)
    tro  = np.where(ay <= yc, ri - np.sqrt(np.maximum(ri ** 2 - ay ** 2, 0)),
                    ri - np.sqrt(ri ** 2 - yc ** 2) + (ay - yc) * yc / np.sqrt(ri ** 2 - yc ** 2))
    Z    = z_w + p['rise'] * ((R_BORE - X) / (2 * R_BORE)).clip(0, 1) ** 2 + tro
    fl   = heightfield(g, g, Z, z_s - 0.5) ^ cyl(40, R_BORE + 0.01, 0, 0, z_s - 0.5)
    return body, cut, fl, z_w


def build(cfg, span):
    '''
    The whole piece: inlet post, chute and round bowl. The chute ends tangent to the bowl's lane; the
    two solids are joined and then both open spaces are taken out, so where they overlap the floor
    is the lower of the two, the bowl wall opens exactly where the chute's channel passes, and the
    chute's inner wall stops at the bowl.

    Returns:
        tuple: (Manifold, dict of numbers worth reporting)
    '''
    p     = cfg['drain']
    tr    = cfg['refit']['track']
    pitch = cfg['tube_pitch']
    ri, t = tr['r_in'], p['wall_t']
    body, icut, floor, z_w = inlet(p, pitch, pitch, ri)
    w     = path(p, span, ri)
    xy, s, n, i_w = w['xy'], w['s'], len(w['s']), w['i_w']
    ## the chute falls steep at the inlet and shallower toward the bowl (slope deg, start and end) to the entry
    ## point, which sets the lane height; the funnel floor runs from there down to the hole at z_hole, so A follows
    z      = chute_z(s, s[i_w], s[-1] - s[i_w], z_w, p['slope'])
    z_e    = z[-1]
    z_hole = p['z_hole']
    p      = dict(p, A=(z_e - z_hole) / (1 / R_BORE - 1 / w['r_c']))
    st     = dict(p=np.c_[xy, z], n=np.c_[w['nrm'], 0 * z])
    sec    = lane(p, ri, t)
    i0     = int(np.argmax(np.linalg.norm(xy, axis=1) > R_BORE - 3.0))
    chute  = sweep(sec, st, i0, n - 1, tr['chunk']) + sweep(mirror(sec), st, i0, n - 1, tr['chunk'])
    ## inside the bowl wall the bowl carries everything; the chute's keel would only hang below its cone there
    chute  = chute - cyl(400, p['R'] + t - 0.3, span, 0, -50)
    ## the bowl's outer wall comes straight down to just under the chute's keel where the chute meets it, so the
    ## keel runs into the wall instead of hanging beside the bowl's cone: it grows up from below
    k_c    = int(np.argmax(np.linalg.norm(xy - (span, 0), axis=1) < p['R'] + t))
    z_k    = z[k_c] - (2 * t + ri + 1.0) - 1.5
    cs, z_c = bowl_profile(p, ri, t, z_hole, zo=z_k)
    bowl   = Manifold.revolve(cs, 360).translate((span, 0, 0))
    b_air  = Manifold.revolve(bowl_profile(p, ri, t, z_hole, solid=False)[0], 360).translate((span, 0, 0))
    c_air  = sweep(chute_air(p, ri, t), st, i0, n - 1, tr['chunk'])
    ## fill between the outside of the chute's inner wall and the outside of the bowl wall while the gap is small
    a_in   = xy - (ri + t - 0.3) * w['nrm']
    gap    = np.linalg.norm(a_in - (span, 0), axis=1) - (p['R'] + t)
    k1     = int(np.argmax(gap < 0)) if (gap < 0).any() else n - 1
    k0     = k1 - int(np.argmax(gap[:k1][::-1] > p['fill']))
    m      = body + bowl + chute
    if k1 - k0 > 2:
        ## a cap over the top of the slot: across it a triangle, flat on top, a 45 deg V underneath, so it needs
        ## no support; the triangles one station apart are hulled into one strip
        z_top = z_c + p['wall_h']
        tri   = []
        for k in range(k0, k1 + 1):
            a_k = a_in[k] + 0.6 * w['nrm'][k]
            u   = (a_in[k] - (span, 0)) / np.linalg.norm(a_in[k] - (span, 0))
            b_k = np.array((span, 0)) + (p['R'] + t - 0.6) * u
            mid = (a_k + b_k) / 2
            dep = np.linalg.norm(a_k - b_k) / 2 + 0.5
            tri.append(np.array([(*a_k, z_top), (*b_k, z_top), (*mid, z_top - dep)]))
        fill  = Manifold.batch_boolean([Manifold.hull_points(np.r_[tri[i], tri[i + 1]]) for i in range(len(tri) - 1)], OpType.Add)
        m     = m + fill
    m      = m - icut - c_air - b_air
    m      = m + floor
    ## plug on top of the inlet post, cut by the chute's open space: one straight slot through wall, shoulder and plug
    pc = type('pc', (), {'late': []})()
    add_plug(pc, 0, 0, 2 * pitch)
    m  = m + (pc.late[0] - c_air)
    ## edges round the inlet window and slot
    m, v_win = round_edges(m, (-R_BORE - 1, -R_POST - 1, pitch + SOCKET), (R_POST + 10, R_POST + 1, 2 * pitch + PLUG_LEN + 0.5), p['round'])
    d1  = np.gradient(xy, axis=0)
    d2  = np.gradient(d1, axis=0)
    rad = np.abs((d1[:, 0] ** 2 + d1[:, 1] ** 2) ** 1.5 / (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0] + 1e-12))
    ## how close the chute's outside comes to the bowl wall before the entry stretch, both sides
    far  = np.linalg.norm(xy - (span, 0), axis=1) > p['R'] + ri + t + 15
    out  = np.minimum(np.linalg.norm(xy + (ri + t) * w['nrm'] - (span, 0), axis=1),
                      np.linalg.norm(xy - (ri + t) * w['nrm'] - (span, 0), axis=1)) - (p['R'] + t)
    info = dict(rounded_mm3=v_win, z_hole=z_hole, z_lane=z_c, z_wall_foot=z_k, A=p['A'],
                rim_deg=float(np.degrees(np.arctan(p['A'] / w['r_c'] ** 2))), z_floor=z_w, headroom=2 * pitch - z_w,
                chute=float(s[-1] - s[i_w]), slope_in=p['slope'][0], slope_out=p['slope'][1], tightest=float(rad[i_w:n - 3].min()),
                clear=float(out[i_w:][far[i_w:]].min()) if far[i_w:].any() else 0.0)
    ## the way out of the inlet post, from its axis (entry.py): the chute beside the inlet floor's line, and what a
    ## marble rolled down the middle of that floor and out through the wall touches; the chute's floor is level
    ## through the wall and falls from the post's outside
    tg   = np.c_[w['nrm'][:, 1], -w['nrm'][:, 0]]
    zf   = lambda d: np.where(d < R_BORE, entry.floor(d, z_w, p['rise'], 0.0), chute_z(d, s[i_w], s[-1] - s[i_w], z_w, p['slope']))
    info.update(entry.check(m, xy, tg, z_w, p['rise'], float(np.radians(p['slope'][0])), cfg['marble'] / 2, zf=zf))
    return m, info


def export(m, path):
    mesh = m.to_mesh()
    t    = trimesh.Trimesh(np.array(mesh.vert_properties)[:, :3], np.array(mesh.tri_verts), process=False)
    t.export(path)
    return t


def render(png, t, info, cfg, span):
    '''
    Picture of the piece with a tube under and one on the inlet post and a few marbles:
    three views and a cut through both post axes.
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon, Circle
    from plinko2 import shots, crop
    p, H, rm = cfg['drain'], cfg['tube_pitch'], cfg['marble'] / 2
    tube = trimesh.load(stl_path('tube_1_v2', cfg))
    tubes = [tube.copy(), tube.copy().apply_translation((0, 0, 2 * H))]
    w   = path(p, span, cfg['refit']['track']['r_in'])
    xy, iw, im = w['xy'], w['i_w'], len(w['xy']) - 1
    fz  = lambda r: info['z_hole'] + info['A'] * (1 / R_BORE - 1 / r)
    cs  = [(0, 0, info['z_floor'] + rm + 2), (-2, 0, info['z_floor'] + 3 * rm + 2)]
    cz  = chute_z(w['s'], w['s'][iw], w['s'][-1] - w['s'][iw], info['z_floor'], p['slope'])
    cs += [(*xy[i], cz[i] + rm) for i in (iw + 40, iw + 85, im - 25)]
    cs += [(span + r * np.cos(a), r * np.sin(a), fz(r) + rm + 0.6) for r, a in ((52, 0.3), (36, 2.5), (24, 4.4))]
    mk  = []
    for c in cs:
        b = trimesh.creation.icosphere(subdivisions=3, radius=rm)
        mk.append(b.apply_translation(c))
    ms   = [(t, '#4a7fc1', True)] + [(tb, '#c9ccd1', False) for tb in tubes] + [(trimesh.util.concatenate(mk), '#f2b134', False)]
    imgs = shots(ms, [((1, -1.6, 0.9), (0, 0, 1)), ((0, 0, 1), (0, 1, 0)), ((0, -1, 0.05), (0, 0, 1))])
    fig  = plt.figure(figsize=(16, 11))
    ax   = [fig.add_subplot(2, 2, k) for k in (1, 2, 3, 4)]
    for a, im, tt in zip(ax, imgs, ['blue: the piece, grey: a tube under and one on the inlet post, yellow: marbles',
                                    'from above', 'from the side']):
        a.imshow(crop(im))
        a.axis('off')
        a.set_title(tt, fontsize=10)
    a = ax[3]
    for m, fc, ec in [(t, '#4a7fc1', '#1d3c66')] + [(tb, '#c9ccd1', '#666') for tb in tubes]:
        for e in m.section(plane_origin=(0, 0, 0), plane_normal=(0, 1, 0)).discrete:
            a.add_patch(Polygon(e[:, [0, 2]], closed=True, fc=fc, ec=ec, lw=0.5))
    for c in [cs[0], cs[1], (span, 0, 10)]:
        a.add_patch(Circle((c[0], c[2]), rm, fc='#f2b134', ec='k', lw=0.5))
    a.annotate(f"{info['headroom']:.0f} mm: 2 marbles fit\nunder the tube on top", (12, info['z_floor'] + 20), (30, 125),
               arrowprops=dict(arrowstyle='->'), fontsize=9)
    a.annotate(f"funnel {info['z_lane'] - info['z_hole']:.0f} mm deep: {info['rim_deg']:.0f} deg at the wall,\nsteep at the hole",
               (span + 40, fz(40)), (span - 120, 110), arrowprops=dict(arrowstyle='->'), fontsize=9)
    a.set_xlim(-25, span + 65)
    a.set_ylim(-3, 150)
    a.set_aspect('equal')
    a.set_title('cut straight through both posts', fontsize=10)
    a.set_xlabel('mm')
    a.set_ylabel('height [mm]')
    fig.suptitle(f"drain_funnel_l: inlet on the upper level, chute easing from {p['slope'][0]:.0f} to {p['slope'][1]:.0f} deg, round bowl {2 * p['R']:.0f} mm across "
                 f"over the drain post (two tall, posts {span} apart)", fontsize=12)
    fig.tight_layout()
    fig.savefig(png, dpi=110)


def main():
    cfg = load_cfg()
    ap  = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--name', default='drain_funnel_l')
    ap.add_argument('--out' , default=None)                                   # default the piece's folder
    ap.add_argument('--png' , action='store_true')                            # picture in the preview folder
    a   = ap.parse_args()
    m, info = build(cfg, cfg['spans']['long']['fit'])
    out = a.out or piece_dir(a.name, cfg)
    t   = export(m, os.path.join(out, a.name + '.stl'))
    print(f"{a.name}: watertight {t.is_watertight}, bodies {len(t.split(only_watertight=False))}, "
          f"extents {np.round(t.extents, 1).tolist()}, {t.volume / 1000:.1f} cm3")
    print({k: round(float(v), 1) if np.isscalar(v) else v for k, v in info.items()})
    if a.png:
        png = os.path.join(prev_dir(a.name, cfg), a.name + '.png')
        render(png, t, info, cfg, cfg['spans']['long']['fit'])
        print('wrote', png)


if __name__ == '__main__':
    main()
