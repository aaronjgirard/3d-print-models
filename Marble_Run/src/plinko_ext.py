## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Outlet extension for the two-outlet plinko ("plinko_ext" in config/project.json).

One tube tall: two posts on the bed, reach apart, each one tube pitch tall with
a plug on top. The inlet post goes under one receiver of plinko_2out_v2, its
plug in that receiver's socket. The marble drops in onto a floor tilted toward
the window and rolls down a straight trough into the outlet post.

reach is the fit span (spans.long.fit) less the plinko's outlet spacing, so with
the piece pointing away from the plinko's other outlet, that outlet and this
piece's outlet are exactly the fit span apart. A single tube under the other
outlet keeps the plinko level.

The inlet (tilted floor, widened window, C plug) is the plinko's. Under its
floor the trough is a 45 deg keel on a thin web that stands on the bed, and both
windows are open to the top, so nothing starts in the air and the piece prints
without support.

Usage:
    python src/plinko_ext.py [--out pieces/plinko] [--prev pieces/plinko/preview] [--name plinko_out_ext]
        [--reach MM] [--png FILE]
'''
import argparse
import os
import sys

import numpy as np
import trimesh
from shapely import affinity
from shapely.geometry import Polygon, Point
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from manifold3d import Manifold

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plinko2
from plinko2 import plug_open, shear, to_cs, islands, flat_under, shots, crop
from parts import POST_OD, POST_ID, PLUG_LEN, SOCKET, MARBLE
from parts import Piece, cyl, box, export
from project import load_cfg, piece_dir, prev_dir, stl_path


def geom(par):
    '''
    Key heights and positions. x runs from the inlet post to the outlet post, y across, in plan.

    Args:
        par (dict): "plinko2" block updated with "plinko_ext", plus "pitch" and "reach"

    Returns:
        dict: the block with derived values added
    '''
    g  = dict(par)
    rp = g['rp'] = POST_OD / 2
    rb = g['rb'] = POST_ID / 2
    hw = par['win_w'] / 2
    ch = np.sqrt(rp ** 2 - hw ** 2)                               # window chord from a post axis
    g['zt']    = par['pitch']                                     # post tops (shoulder top)
    g['se']    = par['sill_e']                                    # inlet floor at its bore wall
    g['zk']    = g['se'] - par['floor_tilt'] * (rp - rb)          # trough floor at the inlet outer wall
    g['x_top'] = ch - par['win_up']                               # trough starts at the widened inlet window edges
    g['ww']    = np.sqrt(rp ** 2 - g['x_top'] ** 2)               # half width of the inlet window at the marble
    g['xwe']   = par['reach'] - ch                                # window edges on the outlet wall
    g['k']     = (g['zk'] - par['sill_r']) / (par['reach'] - 2 * rp)    # fall per mm of x
    g['wm']    = (hw - g['ww']) / (g['xwe'] - g['x_top'])         # lane edge slope in plan (negative, it narrows)
    g['wo0']   = g['ww'] - g['wm'] * g['x_top'] + par['wall'] * np.hypot(1, g['wm'])    # outer wall face half width at x = 0
    g['theta'] = np.degrees(np.arctan(g['k']))
    g['c']     = np.cos(np.arctan(g['k']))
    return g


def ftop(g, x):
    '''
    Trough floor height at x.
    '''
    return g['zk'] - g['k'] * (x - g['rp'])


def lane(g):
    '''
    Where the marble rolls, in plan: from the widened inlet window edges, narrowing
    evenly to the outlet window, then on to the outlet post centre.
    '''
    hw = g['win_w'] / 2
    r  = [(g['x_top'], g['ww']), (g['xwe'], hw), (g['reach'], hw)]
    return Polygon([(x, -y) for x, y in r] + r[::-1])


def body(g):
    '''
    Trough outline in plan: the lane grown by the wall, joined by its tangents to a circle
    embed inside the inlet post, so no corner stands out beside the post and no faces coincide.
    '''
    return unary_union([Point(0, 0).buffer(g['rp'] - g['embed'], quad_segs=32), lane(g).buffer(g['wall'], quad_segs=16)]).convex_hull


def build(g):
    '''
    Build the piece.

    Returns:
        tuple: Manifold, list of marble centres
    '''
    rb, rp, k, c = g['rb'], g['rp'], g['k'], g['c']
    w, L         = g['win_w'], g['reach']
    P, zt, se    = g['pitch'], g['zt'], g['se']
    s            = g['floor_tilt']
    c0           = g['zk'] + k * rp

    ## trough: the lane cut out above the floor, nothing of it inside the outlet post's footprint.
    ## under the floor a 45 deg keel on a web that stands on the bed: each side of the web is cut away
    ## below the plane that falls at 45 deg from the foot of the outer wall face toward the centre line
    under = shear(Manifold.cube((600, 600, 400)).translate((-100, -300, -400)), k, c0 + g['wall_h'] / c)
    tro   = (to_cs(body(g)).extrude(400) ^ under) - shear(to_cs(lane(g)).extrude(400), k, c0)
    tro   = (tro ^ box(-50, L + 50, -100, 100, 0, zt)) - cyl(400, rp, L, 0, -1)
    zf    = c0 - g['floor'] / c - g['wo0']                        # keel plane height at x = 0, y = 0
    for sy in (-1, 1):
        pl = Manifold.cube((600, 600, 400)).translate((-100, -300, -400)).transform(
             np.array([[1, 0, 0, 0], [0, 1, 0, 0], [-(k + g['wm']), sy, 1, zf]], float))
        y0, y1 = sorted((sy * g['web'] / 2, sy * 100.0))
        tro    = tro - (pl ^ box(g['x_top'], L, y0, y1, -1, 400))

    pc = Piece()
    pc.solid.append(tro)

    ## inlet post: socket under a 45 deg cone, floor tilted toward the window, window open to the top
    fl = lambda x: se + s * (rb - x)
    pc.solid.append(cyl(P, rp, 0, 0, 0))
    pc.cut.append(cyl(SOCKET + 0.01, rb, 0, 0, -0.01) + cyl(rb, rb, 0, 0, SOCKET, r2=0.0))
    hp = [(x, y, z) for x in (-rb - 1, rb + 1) for y in (-rb - 1, rb + 1) for z in (fl(x), zt + 2)]
    pc.cut.append(cyl(zt + 1 - SOCKET, rb, 0, 0, SOCKET) ^ Manifold.hull_points(np.array(hp, float)))
    wp = [(x, y, z) for x in (0.0, rp + 0.5) for y in (-w / 2, w / 2) for z in (fl(x), zt + 1)]
    pc.cut.append(Manifold.hull_points(np.array(wp, float)))
    ## at the marble the window is as wide as the trough start; win_h above the sill a 45 deg top
    ## narrows it back to the slot, which runs up through the shoulder and the plug
    ww, zw = g['ww'], se + g['win_h']
    wp = [(x, sy * hy, z) for x in (0.0, rp + 0.5) for sy in (-1, 1)
          for hy, z in ((ww, fl(x)), (ww, zw), (w / 2, zw + ww - w / 2))]
    pc.cut.append(Manifold.hull_points(np.array(wp, float)))
    plug_open(pc, 0.0, 0.0, zt, 0.0, w)

    ## outlet post: open bore, window facing the trough, its floor the trough floor, open to the top
    pc.solid.append(cyl(P, rp, L, 0, 0))
    pc.cut.append(cyl(P + 0.02, rb, L, 0, -0.01))
    wp = [(x, y, z) for x in (L, L - rp - 3) for y in (-w / 2, w / 2) for z in (ftop(g, x), P + 1)]
    pc.cut.append(Manifold.hull_points(np.array(wp, float)))
    plug_open(pc, L, 0.0, P, 180.0, w)

    m = pc.build() ^ box(-50, L + 50, -100, 100, 0, 400)

    ## marbles: on the inlet floor, part way down the trough, at the outlet window
    r  = MARBLE / 2
    nf = np.array([s, 0, 1]) / np.hypot(s, 1)
    mb = [tuple(np.array([-2.0, 0, fl(-2.0)]) + r * nf)]
    mb += [(x, 0.0, ftop(g, x) + r / c) for x in (0.45 * L, g['xwe'] - 4)]
    return m, mb


def section(t, x):
    '''
    Cross-section of a mesh by the plane at x.

    Returns:
        shapely shape in (y, z), holes kept
    '''
    sec = t.section(plane_origin=[x, 0, 0], plane_normal=[1, 0, 0])
    out = Polygon()
    if sec is None:
        return out
    for p in sorted((Polygon(d[:, 1:]).buffer(0) for d in sec.discrete if len(d) > 3), key=lambda p: -p.area):
        out = out.symmetric_difference(p)
    return out


def fill(ax, shp, **kw):
    '''
    Draw a shapely shape with its holes.
    '''
    from matplotlib.path import Path
    from matplotlib.patches import PathPatch
    for p in getattr(shp, 'geoms', [shp]):
        if p.geom_type != 'Polygon' or p.is_empty:
            continue
        vs, cs = [], []
        for rg in [orient(p).exterior] + list(orient(p).interiors):
            xy = np.asarray(rg.coords)
            vs.append(xy)
            cs.append([Path.MOVETO] + [Path.LINETO] * (len(xy) - 2) + [Path.CLOSEPOLY])
        ax.add_patch(PathPatch(Path(np.vstack(vs), np.concatenate(cs)), **kw))


def dim(ax, p0, p1, off, txt, col='#111111', fs=12):
    '''
    Dimension between two points: extension lines out to a line off to the left of
    p0 -> p1 (negative for the right), arrows at both ends, text on the line.
    '''
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    u      = (p1 - p0) / np.linalg.norm(p1 - p0)
    n      = np.array([-u[1], u[0]])
    q0, q1 = p0 + off * n, p1 + off * n
    for p, q in ((p0, q0), (p1, q1)):
        e = q + 2.5 * np.sign(off) * n
        ax.plot([p[0], e[0]], [p[1], e[1]], color=col, lw=0.7, zorder=6)
    ax.annotate('', q0, q1, arrowprops=dict(arrowstyle='<|-|>', color=col, lw=1.3, shrinkA=0, shrinkB=0), zorder=7)
    ang = np.degrees(np.arctan2(u[1], u[0]))
    ang = ang - 180 if ang > 90 else ang + 180 if ang <= -90 else ang
    ax.text(*((q0 + q1) / 2), txt, rotation=ang, ha='center', va='center', fontsize=fs, color=col, zorder=8,
            bbox=dict(fc='white', ec='none', pad=1.2))


def render(png, t, mb, g, cfg, name):
    '''
    Picture of the piece under one outlet of the plinko, with measurements: plan from above,
    sections through the outlets and across the trough, and 3D views of the pair, the piece alone
    and the piece cut open.
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    P, L, rp, rb = g['pitch'], g['reach'], g['rp'], g['rb']
    on   = g['on']
    p2   = dict(cfg['plinko2'], pitch=P, levels=on['levels'])
    pg   = plinko2.geom(p2)
    Cx, yR = pg['C']
    col  = {'plinko': '#e8913a', 'ext': '#2f7fc1', 'tube': '#9aa0a8', 'marble': '#c62828'}

    ## the pair: plinko raised one pitch, the piece under its +y outlet pointing away from the other,
    ## a single tube under the other outlet, one more tube under the inlet
    rot  = trimesh.transformations.rotation_matrix(np.pi / 2, (0, 0, 1))
    put  = trimesh.transformations.translation_matrix((Cx, yR, 0)) @ rot
    ext  = t.copy().apply_transform(put)
    pl   = trimesh.load(stl_path(on['stl'], cfg)).apply_translation((0, 0, P))
    tube = trimesh.load(stl_path('tube_1_v2', cfg))
    tb   = [tube.copy().apply_translation((0, 0, i * P)) for i in range(on['levels'] + 1)]
    tb  += [tube.copy().apply_translation((Cx, -yR, 0))]
    tubes = trimesh.util.concatenate(tb)
    ball = lambda p: trimesh.creation.icosphere(subdivisions=3, radius=MARBLE / 2).apply_translation(p)
    mse  = trimesh.util.concatenate([ball(p) for p in mb])
    msw  = mse.copy().apply_transform(put)
    pm   = os.path.join(prev_dir(on['stl'], cfg), on['stl'] + '_marble.stl')
    if os.path.exists(pm):
        msw = trimesh.util.concatenate([msw, trimesh.load(pm).apply_translation((0, 0, P))])
    bed  = trimesh.creation.box(extents=(300, 300, 1.0)).apply_translation((95, 45, -0.5))
    pair = [(pl, col['plinko'], True), (ext, col['ext'], True), (tubes, col['tube'], True), (msw, col['marble'], False)]
    iso, = shots(pair + [(bed, '#e6e6e6', False)], [((0.72, 0.62, 0.50), (0, 0, 1))])
    half = trimesh.intersections.slice_mesh_plane(t, plane_normal=[0, 1, 0], plane_origin=[0, 0, 0], cap=True)
    solo, = shots([(t, col['ext'], True), (mse, col['marble'], False)], [((0.25, -0.45, 0.85), (0, 0, 1))], px=(1400, 800))
    cut,  = shots([(half, col['ext'], True), (mse, col['marble'], False)], [((0.15, -0.90, 0.35), (0, 0, 1))], px=(1400, 800))

    fig = plt.figure(figsize=(22, 13), dpi=100, facecolor='white')
    fig.text(0.012, 0.962, f'{name} under one outlet of {on["stl"]}', fontsize=21, weight='bold')
    fig.text(0.012, 0.932, f"one tube tall ({P:.1f} mm, {P + PLUG_LEN:.1f} with the plug), posts {L:.1f} mm apart = {g['fit']:.1f} (normal piece distance, "
             f"new) less the {pg['span']:.1f} between the plinko's outlets; trough {g['theta']:.1f} deg, "
             f"{t.extents[0]:.1f} x {t.extents[1]:.1f} x {t.extents[2]:.1f} mm, no support", fontsize=13)

    ## plan from above
    ax  = fig.add_axes([0.012, 0.04, 0.46, 0.86])
    tr  = plinko2.cavity(pg).buffer(pg['wall'])
    fill(ax, tr, fc='#f6d9b8', ec='#7a4a1a', lw=0.8)
    for p in plinko2.walls(pg).values():
        fill(ax, p.intersection(tr), fc='#c9a57a', ec='#7a4a1a', lw=0.6)
    for p in plinko2.pegs(pg).values():
        fill(ax, p, fc=col['plinko'], ec='#7a4a1a', lw=0.6)
    place = lambda shp: affinity.translate(affinity.rotate(shp, 90, origin=(0, 0)), Cx, yR)
    fill(ax, place(body(g)), fc='#bcd9f2', ec='#1b4f80', lw=0.9)
    fill(ax, place(lane(g)), fc='#eaf4fc', ec='#1b4f80', lw=0.6)
    posts = [((0, 0), col['plinko']), ((Cx, yR), col['plinko']), ((Cx, -yR), col['plinko']), ((Cx, yR + L), col['ext'])]
    for (x, y), fc in posts:
        ax.add_patch(plt.Circle((x, y), rp, fc=fc, ec='#333', lw=1.0, zorder=3))
        ax.add_patch(plt.Circle((x, y), rb, fc='white', ec='none', zorder=4))
        ax.plot([x - 4, x + 4], [y, y], color='#333', lw=0.8, zorder=5)
        ax.plot([x, x], [y - 4, y + 4], color='#333', lw=0.8, zorder=5)
    ax.add_patch(plt.Circle(place(Point(0.45 * L, 0)).coords[0], MARBLE / 2, color=col['marble'], zorder=5))
    ax.text(0, -rp - 9, 'plinko inlet', ha='center', fontsize=11)
    ax.text(Cx - 20, -yR, 'plinko outlet,\non a single tube', ha='right', va='center', fontsize=11)
    ax.text(Cx - 20, yR + 6, 'plinko outlet,\non the new piece', ha='right', va='center', fontsize=11)
    ax.text(Cx - 20, yR + L, "new piece's outlet", ha='right', va='center', fontsize=11, color='#1b4f80')
    ax.text(Cx - 20, yR + 0.55 * L, f'{name}\npointing straight away\nfrom the other outlet', ha='right', va='center', fontsize=11, color='#1b4f80')
    dim(ax, (0, 0), (Cx, 0), yR + rp + 16, f"{pg['length']:.1f}  inlet to the outlets' midpoint (as printed)")
    ax.plot([Cx, Cx], [-yR, yR], color='#333', lw=0.6, ls=(0, (6, 3)), zorder=5)
    dim(ax, (Cx, -yR), (Cx, yR), -30, f"{pg['span']:.1f}")
    dim(ax, (Cx, yR), (Cx, yR + L), -30, f'{L:.1f}', col='#1b4f80')
    dim(ax, (Cx, -yR), (Cx, yR + L), -54, f"{pg['span'] + L:.1f}  outlet to outlet = normal piece distance", col='#b71c1c', fs=13)
    ax.set_aspect('equal')
    ax.set_xlim(-24, Cx + 66)
    ax.set_ylim(-yR - rp - 30, yR + L + rp + 12)
    ax.set_title('from above [mm]', fontsize=13)
    ax.set_axis_off()

    ## section across the trough, half way along
    xa  = 0.5 * L
    wo  = g['wo0'] + g['wm'] * xa
    zfl = ftop(g, xa)
    zr  = zfl - g['floor'] / g['c'] - wo + g['web'] / 2
    ax  = fig.add_axes([0.015, 0.52, 0.21, 0.36])
    fill(ax, section(t, xa), fc=col['ext'], ec='#333', lw=0.6)
    ax.add_patch(plt.Circle((0, zfl + MARBLE / 2 / g['c']), MARBLE / 2, color=col['marble'], zorder=5))
    ax.plot([-wo - 12, wo + 12], [0, 0], color='#333', lw=1.0)
    dim(ax, (-wo, 0), (wo, 0), -8, f'{2 * wo:.1f}', fs=10)
    dim(ax, (wo, 0), (wo, zfl), -9, f'floor {zfl:.1f}', fs=10)
    dim(ax, (-wo, 0), (-wo, zr), 9, f'web {zr:.1f}', fs=10)
    ax.text(0, zfl + g['wall_h'] + 7, f"across the trough, half way:\n45 deg keel on a {g['web']:.1f} mm web", ha='center', fontsize=11, color='#1b4f80')
    ax.set_aspect('equal')
    ax.set_xlim(-wo - 22, wo + 22)
    ax.set_ylim(-14, zfl + g['wall_h'] + 14)
    ax.set_axis_off()

    ## 3D views
    for rect, img, ttl in (([0.49, 0.50, 0.27, 0.40], iso, f"the pair: plinko inlet on {on['levels'] + 1} single tubes"),
                           ([0.77, 0.71, 0.22, 0.19], solo, f'{name} alone'),
                           ([0.77, 0.49, 0.22, 0.19], cut, 'cut along its centre')):
        ax = fig.add_axes(rect)
        ax.imshow(crop(img))
        ax.set_title(ttl, fontsize=13)
        ax.set_axis_off()

    ## section through the outlets, seen from the downhill end (the plinko's across-tray axis runs left to right)
    ax = fig.add_axes([0.49, 0.03, 0.50, 0.44])
    xs = Cx + 0.4
    fill(ax, section(tubes, xs), fc=col['tube'], ec='#333', lw=0.6)
    fill(ax, section(pl, xs), fc=col['plinko'], ec='#333', lw=0.6)
    fill(ax, section(ext, xs), fc=col['ext'], ec='#333', lw=0.6)
    ax.add_patch(plt.Circle((yR + 0.45 * L, ftop(g, 0.45 * L) + MARBLE / 2 / g['c']), MARBLE / 2, color=col['marble'], zorder=5))
    ax.plot([-yR - 40, yR + L + 40], [0, 0], color='#333', lw=1.0)
    for y in (-yR, yR, yR + L):
        ax.plot([y, y], [-4, 2 * P + 16], color='#333', lw=0.6, ls=(0, (8, 3, 2, 3)))
    zd = 2 * P + 10
    dim(ax, (-yR, zd), (yR, zd), 8, f"{pg['span']:.1f}")
    dim(ax, (yR, zd), (yR + L, zd), 8, f'{L:.1f}', col='#1b4f80')
    dim(ax, (-yR, zd), (yR + L, zd), 26, f"{pg['span'] + L:.1f}  = normal piece distance ({pg['length']:.1f} + {g['fit'] - pg['length']:.1f})", col='#b71c1c', fs=13)
    ye = yR + L + rp
    dim(ax, (ye, 0), (ye, P), -12, f'{P:.1f}')
    dim(ax, (ye, 0), (ye, P + PLUG_LEN), -30, f'{P + PLUG_LEN:.1f}')
    dim(ax, (yR - rp, 0), (ye, 0), -12, f'{L + 2 * rp:.1f} long')
    ax.text(yR + 0.5 * L, g['zt'] + 9, f"trough floor {g['zk']:.1f} down to {g['sill_r']:.1f} mm, {g['theta']:.1f} deg (this cut runs along the keel's web)", ha='center', fontsize=11, color='#1b4f80')
    ax.text(-yR, P / 2, 'tube_1_v2', ha='center', va='center', fontsize=10, rotation=90,
            bbox=dict(fc='white', ec='none', pad=1.0))
    ax.text(0, P + 30, on['stl'], ha='center', va='center', fontsize=10, bbox=dict(fc='white', ec='none', pad=1.0))
    ax.set_aspect('equal')
    ax.set_xlim(-yR - 44, ye + 44)
    ax.set_ylim(-22, zd + 36)
    ax.set_title("section through the outlets, seen from the plinko's downhill end [mm]", fontsize=13)
    ax.set_axis_off()
    fig.savefig(png, dpi=100, facecolor='white')
    plt.close(fig)


def main():
    cfg = load_cfg()
    par = dict(cfg['plinko2'])
    par.update(cfg['plinko_ext'])
    fit = cfg['spans']['long']['fit']
    ap  = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out'  , default=None)                                   # printable STL, default the piece folder in the config
    ap.add_argument('--prev' , default=None)                                   # marbles, default its preview folder
    ap.add_argument('--name' , default='plinko_out_ext')
    ap.add_argument('--reach', type=float, default=fit - par['span'])          # [mm] post centre to centre
    ap.add_argument('--png'  , default=None)                                   # picture of the piece under the plinko
    a = ap.parse_args()
    a.out, a.prev = a.out or piece_dir(a.name, cfg), a.prev or prev_dir(a.name, cfg)
    par.update(pitch=cfg['tube_pitch'], reach=a.reach, fit=fit)
    g = geom(par)
    print(f"reach {g['reach']:.1f} = fit {fit:.1f} - outlet spacing {par['span']:.1f}; trough {g['theta']:.2f} deg, floor {g['zk']:.2f} "
          f"to {g['sill_r']:.2f}, lane {2 * g['ww']:.1f} to {g['win_w']:.1f} wide (marble {MARBLE})")
    m, mb = build(g)
    path  = os.path.join(a.out, a.name + '.stl')
    t     = export(m, path)
    nb    = len(t.split(only_watertight=False))
    ms    = trimesh.util.concatenate([trimesh.creation.icosphere(subdivisions=3, radius=MARBLE / 2).apply_translation(p) for p in mb])
    ms.export(os.path.join(a.prev, a.name + '_marble.stl'))
    isl   = islands(t)
    print(a.name, 'watertight', t.is_watertight, 'bodies', nb, 'extents', np.round(t.extents, 1), 'volume', round(t.volume / 1000, 1), 'cm3')
    print(f'  flatter than 45 deg underneath: {flat_under(t):.0f} mm2; islands: {len(isl)}')
    for z, ar, x, y in isl[:10]:
        print(f'    z {z:6.1f}  area {ar:7.1f}  at ({x:6.1f}, {y:6.1f})')
    if a.png:
        render(a.png, t, mb, g, cfg, a.name)
        print('wrote', a.png)
    if isl or nb != 1 or not t.is_watertight:
        sys.exit('CHECKS FAILED: the piece must be one watertight body with nothing starting in the air')


if __name__ == '__main__':
    main()
