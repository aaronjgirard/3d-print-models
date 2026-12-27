## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Plinko with one inlet and two outlets ("plinko2" in config/project.json).

The marble drops down the raised inlet post, lands on a floor tilted toward the
window and rolls out onto a peg board. Triangular pegs point uphill; a divider
at the foot sends each marble into one of two receiver posts on the bed, span
apart, whose windows face up the tray. The receivers' midpoint is length from
the inlet (the clicky ramp spacing), and the tray slope is whatever takes the
floor from the inlet window to the receiver windows over that length (about
43 deg on three tubes).

Pegs and walls are vertical prisms, so every clearance is checked as the
horizontal gap seen from above. The tray underside is steeper than 30 deg and
the divider walls stand on the bed, so only the raised inlet post needs a tree.
Every window is open to the top through the shoulder and a C plug, its top
corners rounded.

Usage:
    python src/plinko2.py [--out pieces/plinko] [--prev pieces/plinko/preview] [--name plinko_2out_v2]
        [--levels N] [--png FILE] [--check]
'''
import argparse
import os
import sys

import numpy as np
import trimesh
from shapely.geometry import Polygon, Point, box as sbox
from shapely.ops import unary_union, nearest_points
from manifold3d import Manifold, CrossSection, FillRule

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rounds import slot_cutter
from parts import POST_OD, POST_ID, PLUG_OD, PLUG_ID, PLUG_LEN, PLUG_SLOT_R, SHOULDER, SOCKET, MARBLE
from parts import Piece, cyl, box, export
from project import load_cfg, piece_dir, prev_dir, stl_path


def geom(par):
    '''
    Key heights and positions from the config block. x runs down the tray, y across, all in plan.

    Args:
        par (dict): "plinko2" block plus "pitch"

    Returns:
        dict: the block with derived values added
    '''
    g = dict(par)
    rp = g['rp'] = POST_OD / 2
    g['rb']  = POST_ID / 2
    g['z0']  = par['levels'] * par['pitch']                       # inlet post bottom
    g['zt']  = g['z0'] + par['pitch']                             # inlet post top (shoulder top)
    g['se']  = g['z0'] + par['sill_e']                            # inlet floor at its bore wall
    g['zk']  = g['se'] - par['floor_tilt'] * (rp - g['rb'])       # tray floor at the inlet outer wall
    hw       = par['win_w'] / 2
    ch       = np.sqrt(rp ** 2 - hw ** 2)                         # window chord from the post axis
    g['x_top'] = ch - par['win_up']                               # tray end wall flush with the widened inlet window edges
    g['ww']  = np.sqrt(rp ** 2 - g['x_top'] ** 2)                 # half width of the inlet window at the marble
    ## outlets: receivers length down the tray from the inlet, span apart, windows facing up the tray;
    ## the slope takes the floor from zk at the inlet wall to sill_r at the receivers' uphill walls
    g['yR']  = par['span'] / 2
    g['yo']  = g['yR'] + hw                                       # outer window edges = side walls
    g['yi']  = g['yR'] - hw                                       # inner window edges = divider
    g['C']   = np.array([par['length'], g['yR']])                 # right receiver centre
    g['x_fun'] = g['x_top'] + (g['yo'] - g['ww']) / np.tan(np.radians(par['funnel']))   # side walls reach full width
    g['xwe'] = par['length'] - ch                                 # window edges on the receiver wall
    g['k']   = (g['zk'] - par['sill_r']) / (par['length'] - 2 * rp)   # fall per mm of x
    g['theta'] = np.degrees(np.arctan(g['k']))
    g['c']   = np.cos(np.arctan(g['k']))
    return g


def ftop(g, x):
    '''
    Tray floor height at x.
    '''
    return g['zk'] - g['k'] * (x - g['rp'])


def mirror(p):
    '''
    Reflect a plan point across the centre line.
    '''
    return np.array([p[0], -p[1]])


def pegs(g):
    '''
    Peg footprints: triangles peg_b wide (y) and peg_h long (x), tip uphill, and wall deflectors
    defl deep (from defl_up above the row to defl_dn below it) on the rows flagged for them.

    Returns:
        dict: name -> shapely Polygon
    '''
    b, h, yo = g['peg_b'], g['peg_h'], g['yo']
    out = {}
    for i, (x, ys, dfl) in enumerate(g['rows']):
        for j, y in enumerate(ys):
            out[f'peg{i}{j}'] = Polygon([(x, y), (x + h, y - b / 2), (x + h, y + b / 2)])
        if dfl:
            for sg, side in ((-1, 'L'), (1, 'R')):
                out[f'defl{i}{side}'] = Polygon([(x - g['defl_up'], sg * (yo + 1)), (x + g['defl_dn'], sg * (yo - g['defl'])),
                                                 (x + g['defl_dn'], sg * (yo + 1))])
    return out


def cavity(g):
    '''
    Where the marble rolls, in plan: the board, funnelling out from the inlet window edges, the divider from
    div_tip to the inner window edges, and the two window lanes running on to the receiver centres.
    '''
    xr     = g['C'][0]
    wt     = [(g['x_top'], g['ww']), (g['x_fun'], g['yo'])]
    right  = wt + [(g['xwe'], g['yo']), (xr, g['yo']), (xr, g['yi']), (g['xwe'], g['yi']), (g['div_tip'], 0.0)]
    left   = [tuple(mirror(p)) for p in right[::-1]]
    return Polygon(left[1:] + right)


def walls(g):
    '''
    Everything outside the cavity that the marble can touch, as left wall, right wall (each with its
    deflectors) and V (the divider).
    '''
    out = sbox(g['x_top'], -300, g['xwe'] + 1, 300).difference(cavity(g))
    for sg in (-1, 1):
        out = out.difference(Point(g['C'][0], sg * g['C'][1]).buffer(g['rp'] + 0.5))
    it = {}
    for p in getattr(out, 'geoms', [out]):
        if p.area < 1.0:
            continue
        nm = 'V' if p.buffer(0.1).contains(Point(g['div_tip'] + 3, 0)) else ('wallL' if p.centroid.y < 0 else 'wallR')
        it[nm] = unary_union([it[nm], p]) if nm in it else p
    for n, p in pegs(g).items():
        if n.startswith('defl'):
            it['wall' + n[-1]] = unary_union([it['wall' + n[-1]], p])
    return it


def gap_check(g):
    '''
    Horizontal clear gap between every pair of obstacles.

    Returns:
        list: (gap [mm], name a, name b), smallest first
    '''
    it  = {n: p for n, p in pegs(g).items() if not n.startswith('defl')}
    it.update(walls(g))
    nm  = list(it)
    out = [(it[a].distance(it[b]), a, b) for i, a in enumerate(nm) for b in nm[i + 1:]]
    return sorted(out)


def to_cs(poly):
    '''
    shapely (Multi)Polygon to a CrossSection.
    '''
    rings = []
    for p in getattr(poly, 'geoms', [poly]):
        rings.append(np.array(p.exterior.coords)[:-1])
        rings += [np.array(r.coords)[:-1] for r in p.interiors]
    return CrossSection(rings, FillRule.EvenOdd)


def shear(m, k, c0):
    '''
    Map z to z - k x + c0, so a slab from z = 0 follows the tray floor.
    '''
    return m.transform(np.array([[1, 0, 0, 0], [0, 1, 0, 0], [-k, 0, 1, c0]], float))


def plug_open(pc, x, y, top, ang, w):
    '''
    Shoulder and plug with the window slot through them (top corners rounded), added late.

    Args:
        ang (float): [deg] direction the slot faces
        w   (float): slot width
    '''
    e  = 0.01
    sh = (cyl(SHOULDER, POST_OD / 2, 0, 0, top - SHOULDER)
          - cyl(SHOULDER + 2 * e, POST_ID / 2 + e, 0, 0, top - SHOULDER - e, r2=PLUG_ID / 2 - e))
    rg = cyl(PLUG_LEN, PLUG_OD / 2, 0, 0, top) - cyl(PLUG_LEN + 2, PLUG_ID / 2, 0, 0, top - 1)
    sl = slot_cutter(0.0, POST_OD / 2 + 1, 0.0, top - SHOULDER - 1, top + PLUG_LEN, w, PLUG_SLOT_R)
    pc.late.append(((sh + rg) - sl).rotate((0, 0, ang)).translate((x, y, 0)))


def build(g):
    '''
    Build the piece.

    Returns:
        tuple: Manifold, list of marble centres
    '''
    rb, rp, k, c = g['rb'], g['rp'], g['k'], g['c']
    wl, w        = g['wall'], g['win_w']
    P, zt, se    = g['pitch'], g['zt'], g['se']
    s            = g['floor_tilt']
    c0           = g['zk'] + k * rp

    ## tray: the cavity grown by the wall thickness, between the floor underside and the wall tops,
    ## minus the cavity above the floor; the two outer corners at the inlet end rounded corner_r
    ## (the cavity corners inside them corner_r - wall); the divider walls stand on the bed
    xm   = g['x_top'] + 20
    rnd  = lambda b, r: unary_union([b.buffer(-r).buffer(r, quad_segs=16).intersection(sbox(-50, -300, xm, 300)),
                                     b.intersection(sbox(xm, -300, 400, 300))])
    cav  = rnd(cavity(g), g['corner_r'] - wl)
    blk  = cav.buffer(wl, quad_segs=16)
    xr   = g['C'][0] + 30
    vreg = Polygon([(g['div_tip'], 0.0), (g['xwe'], g['yi']), (xr, g['yi']), (xr, -g['yi']), (g['xwe'], -g['yi'])])
    half = shear(Manifold.cube((600, 600, 400)).translate((-100, -300, -400)), k, c0)     # below the floor
    skrt = to_cs(blk.intersection(vreg)).extrude(400) ^ half
    blk  = shear(to_cs(blk).extrude((g['floor'] + g['wall_h']) / c), k, c0 - g['floor'] / c)
    cav  = cav.difference(unary_union(list(pegs(g).values())))
    cut  = shear(to_cs(cav).extrude(400), k, c0)
    tray = ((blk + skrt) - cut) ^ box(-50, 400, -300, 300, 0, zt)
    ## nothing of the tray inside a receiver post's footprint at any height (the tray walls there stand above the post top)
    for sg in (-1, 1):
        tray = tray - cyl(400, rp, g['C'][0], sg * g['C'][1], -1)

    pc = Piece()
    pc.solid.append(tray)

    ## inlet post: socket under a 45 deg cone, landing floor tilted toward the window, window open to the top
    z0 = g['z0']
    fl = lambda x: se + s * (rb - x)
    pc.solid.append(cyl(P, rp, 0, 0, z0))
    pc.cut.append(cyl(SOCKET + 0.01, rb, 0, 0, z0 - 0.01) + cyl(rb, rb, 0, 0, z0 + SOCKET, r2=0.0))
    hp = [(x, y, z) for x in (-rb - 1, rb + 1) for y in (-rb - 1, rb + 1) for z in (fl(x), zt + 2)]
    pc.cut.append(cyl(zt + 1 - se + 20, rb, 0, 0, se - 20) ^ Manifold.hull_points(np.array(hp, float)))
    wp = [(x, y, z) for x in (0.0, rp + 0.5) for y in (-w / 2, w / 2) for z in (fl(x), zt + 1)]
    pc.cut.append(Manifold.hull_points(np.array(wp, float)))
    ## at the marble the window is widened so its edges are win_up further uphill (the post wall would
    ## close around the ball at the exit); win_h above the sill a 45 deg top narrows it back to the slot
    ww, zw = g['ww'], se + g['win_h']
    wp = [(x, sy * hy, z) for x in (0.0, rp + 0.5) for sy in (-1, 1)
          for hy, z in ((ww, fl(x)), (ww, zw), (w / 2, zw + ww - w / 2))]
    pc.cut.append(Manifold.hull_points(np.array(wp, float)))
    plug_open(pc, 0.0, 0.0, zt, 0.0, w)

    ## receiver posts on the bed: open bore, window facing up the tray, its floor the tray floor, open to the top
    for sg in (-1, 1):
        C = g['C'] * np.array([1, sg])
        d = np.array([-1.0, 0.0])                                     # from the centre up the tray
        p = np.array([-d[1], d[0]])
        pc.solid.append(cyl(P, rp, C[0], C[1], 0))
        pc.cut.append(cyl(P + 0.02, rb, C[0], C[1], -0.01))
        wp = []
        for a in (0.0, rp + 3):
            for b in (-w / 2, w / 2):
                q = C + a * d + b * p
                wp += [(q[0], q[1], ftop(g, q[0])), (q[0], q[1], P + 1)]
        pc.cut.append(Manifold.hull_points(np.array(wp, float)))
        plug_open(pc, C[0], C[1], P, np.degrees(np.arctan2(d[1], d[0])), w)

    m = pc.build() ^ box(-50, 400, -300, 300, 0, 400)

    ## marbles: one on the landing floor, a few on the board, one in the left window lane
    r   = MARBLE / 2
    nf  = np.array([s, 0, 1]) / np.hypot(s, 1)
    mb  = [tuple(np.array([-2.0, 0, fl(-2.0)]) + r * nf)]
    obp = unary_union(list(pegs(g).values()) + list(walls(g).values()))
    for x, y in ((18.0, 0.0), (40.0, -14.0), (62.0, 24.0), (88.0, -30.0), (128.0, 12.0), (g['xwe'] - 6, -g['yR'])):
        if Point(x, y).buffer(r - 0.2).intersects(obp):
            continue
        mb.append((x, y, ftop(g, x) + r / c))
    return m, mb


def islands(t, h=0.2):
    '''
    Regions that start in the air: polygons in a layer that touch nothing in the layer below.

    Returns:
        list: (z, area, x, y) per island
    '''
    zs   = np.arange(h / 2, t.bounds[1][2], h)
    secs = t.section_multiplane(plane_origin=[0, 0, 0], plane_normal=[0, 0, 1], heights=zs)
    out, prev = [], None
    for z, sc in zip(zs, secs):
        polys = [] if sc is None else list(sc.polygons_full)
        if prev is not None:
            for p in polys:
                if not p.buffer(0.05).intersects(prev):
                    out.append((z, p.area, p.centroid.x, p.centroid.y))
        prev = unary_union(polys) if polys else Polygon()
    return out


def flat_under(t, ang=45.0, tol=0.5):
    '''
    Area of downward faces flatter than ang deg, not on the bed.
    '''
    nz  = t.face_normals[:, 2]
    zc  = t.triangles_center[:, 2]
    sel = (nz < -np.cos(np.radians(90 - ang - tol))) & (zc > 0.05)
    return t.area_faces[sel].sum()


def shots(meshes, views, px=(1400, 1100)):
    '''
    Off-screen pyvista renders of coloured meshes, one per view.

    Args:
        meshes (list): (trimesh, colour, outline) triples; outline draws the feature edges
        views  (list): (direction to the camera, view-up vector[, focal point, half height]) tuples;
                       without the last two the view takes in every mesh
        px     (tuple): image size [pixels]

    Returns:
        list: RGB images
    '''
    import pyvista as pv
    pv.OFF_SCREEN = True
    poly = []
    for m, col, ed in meshes:
        f = np.c_[np.full(len(m.faces), 3), m.faces].ravel()
        poly.append((pv.PolyData(np.asarray(m.vertices, float), f), col, ed))
    allv = np.vstack([np.asarray(m.vertices) for m, _, _ in meshes])
    cen  = (allv.min(0) + allv.max(0)) / 2
    rad  = np.linalg.norm(allv.max(0) - allv.min(0)) / 2
    out  = []
    for v in views:
        d, up = v[0], v[1]
        foc   = np.asarray(v[2], float) if len(v) > 2 else cen
        pl = pv.Plotter(off_screen=True, window_size=px)
        pl.set_background('white')
        for pd, col, ed in poly:
            pl.add_mesh(pd, color=col, smooth_shading=False, specular=0.15, ambient=0.25)
            if ed:
                fe = pd.extract_feature_edges(feature_angle=30, boundary_edges=False, non_manifold_edges=False, manifold_edges=False)
                pl.add_mesh(fe, color='#4a2a0c', line_width=1.5)
        d = np.asarray(d, float) / np.linalg.norm(d)
        pl.camera_position = [tuple(foc + 4 * rad * d), tuple(foc), tuple(up)]
        pl.enable_parallel_projection()
        pl.reset_camera_clipping_range()
        pl.camera.parallel_scale = v[3] if len(v) > 3 else 1.05 * rad
        out.append(pl.screenshot(return_img=True))
        pl.close()
    return out


def crop(img, pad=20):
    '''
    Trim white margins.
    '''
    nz = np.where((img < 250).any(axis=2))
    if len(nz[0]) == 0:
        return img
    r0, r1 = max(nz[0].min() - pad, 0), min(nz[0].max() + pad, img.shape[0])
    c0, c1 = max(nz[1].min() - pad, 0), min(nz[1].max() + pad, img.shape[1])
    return img[r0:r1, c0:c1]


def render(png, piece, tubes, marbles, g, gaps, name):
    '''
    Picture of the piece on its tubes: 3D view with close-ups of the inlet end and an outlet,
    side view, and the plan from above with the smallest gaps.
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    bed  = trimesh.creation.box(extents=(260, 260, 1.0)).apply_translation((75, 0, -0.5))
    mesh = [(piece, '#e8913a', True), (tubes, '#9aa0a8', True), (marbles, '#c62828', False)]
    di   = (0.75, -0.55, 0.55)
    C    = g['C']
    iso, zin, zout = shots(mesh + [(bed, '#e6e6e6', False)], [(di, (0, 0, 1)),
                                                              (di, (0, 0, 1), (10.0, 0.0, g['zt'] - 14), 42),
                                                              ((-0.3, -0.12, 0.95), (1, 0, 0), (C[0] - 6, -C[1], 30.0), 34)])
    side, = shots(mesh, [((0, -1, 0), (0, 0, 1))])

    fig = plt.figure(figsize=(20, 11.5), dpi=100, facecolor='white')
    lay = [([0.00, 0.33, 0.46, 0.57], iso , f"on {g['levels']} tube_1_v2, outlets on the ground"),
           ([0.01, 0.01, 0.22, 0.31], zin , 'inlet end: rounded corners, wall flush with the window'),
           ([0.24, 0.01, 0.22, 0.31], zout, 'outlet: window faces up the tray, open to the top'),
           ([0.47, 0.55, 0.22, 0.36], side, 'side')]
    for rect, img, ttl in lay:
        ax = fig.add_axes(rect)
        ax.imshow(crop(img))
        ax.set_title(ttl, fontsize=12)
        ax.set_axis_off()
    fig.text(0.01, 0.965, name, fontsize=20, weight='bold')
    fig.text(0.01, 0.935, f"{piece.extents[0]:.0f} x {piece.extents[1]:.0f} x {piece.extents[2]:.0f} mm, "
             f"inlet on {g['levels']} single tube{'s' if g['levels'] > 1 else ''} ({g['z0']:.1f} mm), {g['length']:.1f} mm from the outlets' midpoint "
             f"(clicky span), outlets {g['span']:.0f} mm apart, tray {g['theta']:.1f} deg", fontsize=13)

    ## plan: walls, V, pegs, posts, smallest gaps
    ax = fig.add_axes([0.47, 0.04, 0.52, 0.48])
    wl = walls(g)
    tr = cavity(g).buffer(g['wall'])
    for p in wl.values():
        q = p.intersection(tr)
        for pp in getattr(q, 'geoms', [q]):
            if pp.geom_type == 'Polygon' and not pp.is_empty:
                ax.fill(*pp.exterior.xy, color='#bbbbbb', ec='#555', lw=0.8)
    pg = pegs(g)
    for p in pg.values():
        ax.fill(*p.exterior.xy, color='#d9822b', ec='#7a4a1a', lw=0.8)
    for sg in (-1, 1):
        ax.add_patch(plt.Circle((C[0], sg * C[1]), g['rp'], fc='#e8913a', ec='#7a4a1a', lw=1.0))
        ax.add_patch(plt.Circle((C[0], sg * C[1]), g['rb'], fc='#9ecae1', ec='none'))
    ax.add_patch(plt.Circle((0, 0), g['rp'], fc='#e8913a', ec='#7a4a1a', lw=1.0))
    ax.add_patch(plt.Circle((0, 0), g['rb'], fc='#9ecae1', ec='none'))
    ax.add_patch(plt.Circle((-8, -40), MARBLE / 2, color='#c62828', alpha=0.85))
    ax.text(-8, -52, 'marble 14.5', ha='center', fontsize=9)
    obs, shown = dict(pg, **wl), []
    for d, a, b in gaps:
        if len(shown) >= 12 or d > g['min_gap'] + 5:
            break
        qa, qb = nearest_points(obs[a], obs[b])
        mid = np.array([(qa.x + qb.x) / 2, (qa.y + qb.y) / 2])
        if any(np.linalg.norm(mid - q) < 4 for q in shown):
            continue
        shown.append(mid)
        ax.plot([qa.x, qb.x], [qa.y, qb.y], color='#1565c0', lw=1.2)
        ax.text(mid[0] + 1.5, mid[1], f'{d:.1f}', color='#1565c0', fontsize=9)
    ax.set_aspect('equal')
    ax.set_xlim(-18, C[0] + 18)
    ax.set_ylim(-C[1] - 24, C[1] + 24)
    ax.set_xlabel('down the tray, x [mm]')
    ax.set_ylabel('across, y [mm]')
    ax.set_title(f'plan from above: smallest horizontal gap {gaps[0][0]:.1f} mm (marble 14.5)', fontsize=12)
    fig.savefig(png, dpi=100, facecolor='white')
    plt.close(fig)


def main():
    cfg  = load_cfg()
    par  = dict(cfg['plinko2'])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out'  , default=None)                       # printable STL, default the piece folder in the config
    ap.add_argument('--prev' , default=None)                       # marbles, default its preview folder
    ap.add_argument('--name' , default='plinko_2out_v2')
    ap.add_argument('--levels', type=int, default=par['levels'])   # tubes under the inlet post
    ap.add_argument('--png'  , default=None)                       # picture of the piece on its tubes
    ap.add_argument('--check', action='store_true')                # gaps only, no mesh
    a = ap.parse_args()
    a.out, a.prev = a.out or piece_dir(a.name, cfg), a.prev or prev_dir(a.name, cfg)
    par['pitch']  = cfg['tube_pitch']
    par['levels'] = a.levels
    g    = geom(par)
    gaps = gap_check(g)
    print(f"tray {g['theta']:.2f} deg, receivers at ({g['C'][0]:.1f}, +-{g['C'][1]:.1f}), window edges x {g['xwe']:.1f}, "
          f"divider tip x {g['div_tip']:.1f}, inlet bottom {g['z0']:.1f}")
    for d, a1, b1 in gaps[:10]:
        print(f'  gap {d:5.1f}  {a1} {b1}')
    if a.check:
        return
    m, mb = build(g)
    t     = export(m, os.path.join(a.out, a.name + '.stl'))
    ## drop the zero-area slivers the export leaves along coincident cuts
    t     = max(t.split(only_watertight=False), key=lambda b: len(b.faces))
    t.export(os.path.join(a.out, a.name + '.stl'))
    ms    = trimesh.util.concatenate([trimesh.creation.icosphere(subdivisions=3, radius=MARBLE / 2).apply_translation(p) for p in mb])
    ms.export(os.path.join(a.prev, a.name + '_marble.stl'))
    isl = islands(t)
    print(a.name, 'watertight', t.is_watertight, 'bodies', len(t.split(only_watertight=False)),
          'extents', np.round(t.extents, 1), 'volume', round(t.volume / 1000, 1), 'cm3')
    print(f'  flatter than 45 deg underneath: {flat_under(t):.0f} mm2; islands: {len(isl)}')
    for z, ar, x, y in isl[:10]:
        print(f'    z {z:6.1f}  area {ar:7.1f}  at ({x:6.1f}, {y:6.1f})')
    if a.png:
        tube  = trimesh.load(stl_path('tube_1_v2', cfg))
        tubes = trimesh.util.concatenate([tube.copy().apply_translation((0, 0, i * g['pitch'])) for i in range(g['levels'])])
        render(a.png, t, tubes, ms, g, gaps, a.name)
        print('wrote', a.png)


if __name__ == '__main__':
    main()
