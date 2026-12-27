## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Dual plug: a short tube section with a plug on both ends ("dual_plug" in
config/project.json), to finish a tube whose print stopped short.

The lower plug is glued into the open top of the short tube: a tube's bore runs
straight through, so its cut top takes a plug the way a socket does. The body
makes up the missing height, tubes * tube_pitch - have, and carries the
connector plug on top, so the glued tube stands tubes pitches tall.

It prints as it stands, glue plug tip on the bed, and nothing starts in the
air: the ledge that meets the tube's rim is a 45 deg cone, the closed end of
the glue plug's gap is a 45 deg point, and the bore is the plug bore straight
through. Both plugs keep the gap, and the two corners of the gap at each plug
tip are rounded.

Usage:
    python src/dual_plug.py [--have MM] [--tubes N] [--name dual_plug]
        [--out tubes] [--png FILE] [--joint FILE]
'''
import argparse
import os
import sys

import numpy as np
import trimesh
from shapely import affinity
from manifold3d import Manifold, CrossSection

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts import POST_OD, POST_ID, PLUG_OD, PLUG_ID, PLUG_LEN, PLUG_SLOT, PLUG_SLOT_R, SHOULDER
from parts import Piece, cyl, add_plug, export
from plinko2 import islands, flat_under, shots, crop
from plinko_ext import section, fill, dim
from project import load_cfg, piece_dir
from rounds import slot_cutter


def geom(par):
    '''
    Key heights, in print coordinates: z = 0 at the glue plug tip on the bed.

    Args:
        par (dict): "dual_plug" block of the config plus "pitch"

    Returns:
        dict: the block with derived values added
    '''
    g = dict(par)
    g['body'] = par['tubes'] * par['pitch'] - par['have']     # [mm] height added between the two plugs
    g['seat'] = (POST_OD - PLUG_OD) / 2                       # [mm] height of the 45 deg cone on the rim
    g['zr']   = par['glue_len']                               # [mm] rim of the short tube
    g['zt']   = g['zr'] + g['body']                           # [mm] base of the top plug
    g['ztip'] = g['zt'] + PLUG_LEN                            # [mm] tip of the top plug
    if g['body'] < g['seat'] + SHOULDER:
        sys.exit(f"body {g['body']:.2f} mm is too short: it needs at least {g['seat'] + SHOULDER:.2f} mm")
    if par['glue_len'] < PLUG_SLOT / 2 + PLUG_SLOT_R + par['lead']:
        sys.exit(f"glue_len {par['glue_len']:.1f} mm leaves no room for the gap's 45 deg point")
    return g


def vee(x1, hw):
    '''
    Cut that closes a gap in a 45 deg point: along +x from the axis to x1, a
    triangle with its point at z = 0 and hw to each side at z = hw.

    Args:
        x1 (float): [mm] end of the cut along x
        hw (float): [mm] half width of the gap

    Returns:
        Manifold: the cutter
    '''
    prof = Manifold.extrude(CrossSection([[(0.0, 0.0), (hw, hw), (-hw, hw)]]), x1)
    ## profile (u, v) and extrusion w map to world (y, z) and x
    return prof.transform(np.array([[0.0, 0.0, 1.0, 0.0], [1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]]))


def glue_plug(g):
    '''
    Plug that points down, solid through the bore: tip on z = 0 with a lead-in
    on its rim, base at glue_len. The gap faces +x, its two corners at the tip
    rounded, its closed end a 45 deg point at the base.
    '''
    ln, ld = g['glue_len'], g['lead']
    ro, hw = PLUG_OD / 2, PLUG_SLOT / 2
    ## built tip up, then turned over
    ring = cyl(ln - ld, ro) + cyl(ld, ro, z=ln - ld, r2=ro - ld)
    gap  = slot_cutter(0.0, ro + 1, 0.0, hw, ln, PLUG_SLOT, PLUG_SLOT_R) + vee(ro + 1, hw)
    return (ring - gap).mirror((0.0, 0.0, 1.0)).translate((0.0, 0.0, ln))


def build(g):
    '''
    The piece: glue plug, 45 deg seat, body, connector plug, one bore through all of it.
    '''
    pc = Piece()
    pc.solid.append(glue_plug(g))
    pc.solid.append(cyl(g['seat'], PLUG_OD / 2, z=g['zr'], r2=POST_OD / 2))
    pc.solid.append(cyl(g['body'] - g['seat'], POST_OD / 2, z=g['zr'] + g['seat']))
    add_plug(pc, 0, 0, g['zt'])
    return pc.build() - cyl(g['ztip'] + 2, PLUG_ID / 2, z=-1)


def short_tube(g, bore=POST_ID):
    '''
    The tube the piece goes into: have tall, open at the top.
    '''
    return cyl(g['have'], POST_OD / 2) - cyl(g['have'] + 2, bore / 2, z=-1)


def fit(g, m):
    '''
    Overlap of the piece with the short tube when it is pushed home.

    Returns:
        tuple: press-fit overlap [mm3], its lowest and highest z [mm], and the
               overlap [mm3] with the tube wall outside the plug's own diameter
    '''
    home  = m.translate((0.0, 0.0, g['have'] - g['zr']))
    press = short_tube(g) ^ home
    wall  = short_tube(g, PLUG_OD + 0.002) ^ home
    box   = press.bounding_box()
    return press.volume(), box[2], box[5], wall.volume()


def tri(m):
    '''
    Manifold to a trimesh.
    '''
    mesh = m.to_mesh()
    return trimesh.Trimesh(np.array(mesh.vert_properties)[:, :3], np.array(mesh.tri_verts))


def cut(t, z0=0.0):
    '''
    Section of a mesh by the plane through its axis and the gap, as a shape in
    (x, z) raised z0, the gap side to the right.
    '''
    r = t.copy()
    r.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, (0, 0, 1)))
    return affinity.translate(section(r, 0.05), 0.0, z0)


def render(png, t, tube, g, name):
    '''
    Picture with measurements: the piece glued into the short tube, the piece
    alone as it prints (both cut through the gaps), and a view of it from the gap side.
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    col = {'piece': '#d9822b', 'tube': '#b4b9c1'}
    H, B, L  = g['have'], g['body'], g['glue_len']
    rp, z0   = POST_OD / 2, g['have'] - g['zr']
    fig = plt.figure(figsize=(17, 10.5))

    ## glued into the short tube
    ax = fig.add_axes([0.01, 0.03, 0.27, 0.88])
    fill(ax, cut(tube), fc=col['tube'], ec='#555b63', lw=0.8)
    fill(ax, cut(t, z0), fc=col['piece'], ec='#4a2a0c', lw=0.8)
    dim(ax, (-rp, 0), (-rp, H), 12, f'{H:.1f}')
    dim(ax, (-rp, H), (-rp, H + B), 12, f'{B:.1f}')
    dim(ax, (rp, 0), (rp, H + B), -12, f"{H + B:.1f} = {g['tubes']} x {g['pitch']:.1f}")
    dim(ax, (rp, H + B), (rp, H + B + PLUG_LEN), -12, f'{PLUG_LEN:.1f}')
    dim(ax, (rp, H - L), (rp, H), -28, f'{L:.1f}')
    for z, txt in ((H / 2, 'short tube'), (H + B / 2, 'added')):
        ax.text(-rp - 20, z, txt, rotation=90, ha='center', va='center', fontsize=11)
    ax.text(rp + 36, H - L / 2, 'glued in', rotation=90, ha='center', va='center', fontsize=11)
    ax.set_aspect('equal')
    ax.set_xlim(-rp - 28, rp + 42)
    ax.set_ylim(-6, H + B + PLUG_LEN + 6)
    ax.set_title('glued into the short tube [mm]', fontsize=13)
    ax.set_axis_off()

    ## the piece as it prints
    ax = fig.add_axes([0.28, 0.03, 0.40, 0.88])
    fill(ax, cut(t), fc=col['piece'], ec='#4a2a0c', lw=0.9)
    for za, zb, txt in ((0, L, 'glue plug'), (L, g['zt'], 'body'), (g['zt'], g['ztip'], 'plug')):
        dim(ax, (-rp, za), (-rp, zb), 8, f'{zb - za:.1f}')
        ax.text(-rp - 13, (za + zb) / 2, txt, ha='right', va='center', fontsize=11)
    dim(ax, (rp, 0), (rp, g['ztip']), -24, f"{g['ztip']:.1f}")
    dim(ax, (-rp, g['zt']), (rp, g['zt']), -14, f'{POST_OD:.1f}')
    dim(ax, (-PLUG_OD / 2, 0), (PLUG_OD / 2, 0), -6, f'{PLUG_OD:.2f}')
    dim(ax, (-PLUG_ID / 2, 0), (PLUG_ID / 2, 0), -12, f'{PLUG_ID:.1f} bore')
    ax.annotate(f"45 deg seat, {g['seat']:.1f} high,\nmeets the tube's rim", (-rp + 0.8, L + g['seat'] / 2), (-rp - 13, L + 5.5),
                fontsize=11, ha='right', va='center', arrowprops=dict(arrowstyle='-', color='#111111', lw=0.8))
    ax.annotate('gap closes in\na 45 deg point', (PLUG_OD / 2 - 1.0, L - 0.3), (rp + 4, L - 7),
                fontsize=11, ha='left', va='center', arrowprops=dict(arrowstyle='-', color='#111111', lw=0.8))
    ax.plot([-rp - 12, rp + 12], [0, 0], color='#777777', lw=1.2)
    ax.text(rp + 12, 0.6, 'bed', fontsize=10, color='#555555', ha='right', va='bottom')
    ax.set_aspect('equal')
    ax.set_xlim(-rp - 36, rp + 32)
    ax.set_ylim(-17, g['ztip'] + 6)
    ax.set_title('as it prints, cut through the gaps [mm]', fontsize=13)
    ax.set_axis_off()

    ## from the gap side
    ax  = fig.add_axes([0.69, 0.03, 0.30, 0.88])
    img = shots([(t, col['piece'], True)], [((1.0, -0.45, 0.35), (0, 0, 1))], px=(1000, 1400))[0]
    ax.imshow(crop(img))
    ax.set_title('from the gap side', fontsize=13)
    ax.set_axis_off()

    fig.suptitle(f"{name}: plug on both ends, makes a {H:.1f} mm tube {g['tubes']} tubes tall", fontsize=15)
    fig.savefig(png, dpi=100, facecolor='white')
    plt.close(fig)


def joint(png, t, tube, g, name):
    '''
    Picture of the joint on the glued tube: the whole tube, the joint close up from
    above and from below, and a cut through the wall there with the V groove marked.
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon as patch

    col = {'piece': '#1e63c6', 'tube': '#cdbbe8', 'groove': '#d62728'}
    H, sh  = g['have'], g['seat']
    rp, rq = POST_OD / 2, PLUG_OD / 2
    home   = t.copy()
    home.apply_translation((0.0, 0.0, H - g['zr']))
    up, at = (0, 0, 1), (0.0, 0.0, H + 2.0)
    views  = [((1.0, -0.7, 0.30), up), ((1.0, -0.7, 0.45), up, at, 24.0), ((1.0, -0.7, -0.30), up, at, 24.0)]
    imgs   = shots([(tube, col['tube'], True), (home, col['piece'], True)], views, px=(900, 1300))
    fig    = plt.figure(figsize=(19, 9.5))

    ## the glued tube, then the joint from above and from below
    box = ([0.01, 0.03, 0.15, 0.86], [0.17, 0.03, 0.24, 0.86], [0.42, 0.03, 0.24, 0.86])
    ttl = ('the glued tube', 'the joint, seen from above', 'the joint, seen from below')
    for b, tt, im in zip(box, ttl, imgs):
        ax = fig.add_axes(b)
        ax.imshow(crop(im))
        ax.set_title(tt, fontsize=13)
        ax.set_axis_off()

    ## cut through the wall at the joint
    ax = fig.add_axes([0.68, 0.05, 0.31, 0.84])
    fill(ax, cut(tube), fc=col['tube'], ec='#5b4a78', lw=1.0)
    fill(ax, cut(home), fc=col['piece'], ec='#0d2f63', lw=1.0)
    ax.add_patch(patch([(-rq, H), (-rp, H), (-rp, H + sh)], closed=True, fc=col['groove'], ec=col['groove'], alpha=0.45, lw=1.2, zorder=5))
    arrow = dict(arrowstyle='-|>', color='#111111', lw=1.0)
    ax.annotate(f'V groove all around,\n{sh:.1f} wide and {sh:.1f} high', (-rp + 0.45, H + 0.45), (-rp - 5.0, H + 4.6),
                fontsize=14, ha='center', va='center', color=col['groove'], arrowprops=dict(arrow, color=col['groove']))
    ax.text(-rp - 5.0, H + 7.3, 'its sloped face is the 45 deg cone\nthat prints with no support', ha='center', va='center', fontsize=10.5)
    ax.annotate(f"top of the short tube, {H:.1f}", (-rp + 0.9, H), (-rp - 5.0, H - 3.6),
                fontsize=11, ha='center', va='center', arrowprops=arrow)
    for x, z, txt, c in ((-rp + 1.0, H - 8.0, 'short tube wall', '#2b2140'), (-rq + 1.05, H - 8.0, 'glue plug', 'white'),
                         (-rp + 2.0, H + 7.0, 'dual plug body', 'white')):
        ax.text(x, z, txt, rotation=90, ha='center', va='center', fontsize=11, color=c, zorder=8)
    ax.text(-rp - 4.6, H - 10.5, 'outside', ha='center', fontsize=12, color='#555555')
    ax.text(-PLUG_ID / 2 + 2.6, H - 10.5, 'bore', ha='center', fontsize=12, color='#555555')
    ax.set_aspect('equal')
    ax.set_xlim(-rp - 9.5, -PLUG_ID / 2 + 5.0)
    ax.set_ylim(H - 12.0, H + 12.0)
    ax.set_title('cut through the wall at the joint [mm]', fontsize=13)
    ax.set_axis_off()

    fig.suptitle(f"{name}: where it meets the {H:.1f} mm tube", fontsize=15)
    fig.savefig(png, dpi=100, facecolor='white')
    plt.close(fig)


def main():
    cfg = load_cfg()
    par = dict(cfg['dual_plug'])
    ap  = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--have' , type=float, default=par['have'])                # [mm] measured height of the short tube
    ap.add_argument('--tubes', type=int, default=par['tubes'])                 # pitches the finished tube stands
    ap.add_argument('--name' , default='dual_plug')
    ap.add_argument('--out'  , default=None)                                   # printable STL, default the piece folder in the config
    ap.add_argument('--png'  , default=None)                                   # picture, e.g. pieces/tubes/preview/dual_plug.png
    ap.add_argument('--joint', default=None)                                   # picture of the joint on the glued tube
    a = ap.parse_args()
    par.update(have=a.have, tubes=a.tubes, pitch=cfg['tube_pitch'])
    g = geom(par)
    m = build(g)
    t = export(m, os.path.join(a.out or piece_dir(a.name, cfg), a.name + '.stl'))
    nb  = len(t.split(only_watertight=False))
    isl = islands(t)
    vol, zlo, zhi, wall = fit(g, m)
    print(f"body {g['body']:.2f} = {g['tubes']} x {g['pitch']:.1f} - {g['have']:.1f}; glue plug {g['glue_len']:.1f}, seat {g['seat']:.3f}, "
          f"plug {PLUG_LEN:.1f}; piece {g['ztip']:.2f} tall")
    print(a.name, 'watertight', t.is_watertight, 'bodies', nb, 'extents', np.round(t.extents, 2), 'volume', round(t.volume / 1000, 2), 'cm3')
    print(f'  flatter than 45 deg underneath: {flat_under(t):.1f} mm2; islands: {len(isl)}')
    print(f"  in the tube: seat top {g['have'] + g['body']:.2f}, plug tip {g['have'] + g['body'] + PLUG_LEN:.2f}; press fit {vol:.1f} mm3 "
          f"from z {zlo:.2f} to {zhi:.2f}; into the tube wall past the plug diameter: {wall:.3f} mm3")
    if a.png:
        os.makedirs(os.path.dirname(os.path.abspath(a.png)), exist_ok=True)
        render(a.png, t, tri(short_tube(g)), g, a.name)
        print('wrote', a.png)
    if a.joint:
        os.makedirs(os.path.dirname(os.path.abspath(a.joint)), exist_ok=True)
        joint(a.joint, t, tri(short_tube(g)), g, a.name)
        print('wrote', a.joint)
    if isl or nb != 1 or not t.is_watertight or wall > 0.01 or zhi > g['have'] + 1e-6:
        sys.exit('CHECKS FAILED: the piece must be one watertight body, nothing starting in the air, clear of the tube wall')


if __name__ == '__main__':
    main()
