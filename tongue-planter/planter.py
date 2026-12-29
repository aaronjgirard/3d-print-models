## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
tongue-out face planter: a cachepot sized from the flower planter that stands
inside it (the insert), with arms, print-in-place hinged legs, a zany face (a
tilted open grin with teeth, the tongue hanging out at one side) and two flat
pads for glued-on googly eyes. the insert stands on
ribs over a pool for drained water. the back is plain (the seam goes there).

coordinates: mm, pot axis at x = y = 0, bed at z = 0, front of the pot toward
-y (the viewer in orca's front view), +x to the viewer's right. print
orientation is the model orientation.
'''
import argparse
import json
import os
import time

import numpy as np
import matplotlib.path as mpath
import manifold3d as m3
from scipy import interpolate, ndimage
from manifold3d import Manifold as mfd, CrossSection as xsec

m3.set_circular_segments(96)

here = os.path.dirname(os.path.abspath(__file__))


def load_par(path=None):
    '''
    Read the config file and add the derived values.

    Args:
        path    (str): config file, default config.json beside this script

    Returns:
        dict: parameters, config values plus derived ones.
    '''
    par = json.load(open(path or os.path.join(here, 'config.json')))
    par.pop('_note', None)

    ## pot: the cavity follows the insert with insert_clear all round
    par['taper']  = (par['insert_dia_top'] - par['insert_dia_bot']) / 2 / par['insert_hgt']
    par['z_seat'] = par['floor'] + par['pool_hgt']
    par['hgt']    = par['z_seat'] + par['insert_hgt'] + par['rim_over']
    par['r_seat'] = par['insert_dia_bot'] / 2 + par['insert_clear']
    par['r_base'] = par['r_seat'] + par['wall'] - par['taper'] * par['z_seat']

    ## flat bottom face: where the 45 degree chamfer of the bottom round meets the bed
    slant         = np.sqrt(1 + par['taper'] ** 2)
    par['r_fil']  = par['r_base'] + par['taper'] * par['fillet'] - par['fillet'] * slant
    par['r_bot']  = par['r_fil'] + par['fillet'] * (np.sqrt(2) - 1)

    ## leg hinges
    par['za']     = par['leg_hgt'] / 2
    par['rc']     = par['knuckle_rad'] + par['knuckle_clear']
    par['out0']   = par['mid_half'] + par['side_gap']
    par['hip_y']  = -(par['r_bot'] + par['rc'] + 0.6)

    ## hip bracket: long enough that its outer bottom corner ends inside the pot
    x_out           = par['leg_x'] + par['leg_wid'] / 2
    par['hip_back'] = -np.sqrt(par['r_bot'] ** 2 - x_out ** 2) - par['hip_y'] + par['hip_embed']
    return par


def r_out(par, z):
    '''
    Outer radius of the pot wall at height z (the taper line, without the bottom round).
    '''
    return par['r_base'] + par['taper'] * z


def r_in(par, z):
    '''
    Inner radius of the pot wall at height z.
    '''
    return r_out(par, z) - par['wall']


## ---------------- pot ----------------
def outer_profile(par):
    '''
    (r, z) polygon of the solid pot without its cavity, counterclockwise.
    '''
    fil    = par['fillet']
    a_wall = -np.arctan(par['taper'])
    pts    = [(0.0, 0.0), (par['r_bot'], 0.0)]
    for ang in np.linspace(-np.pi / 4, a_wall, 24):
        pts.append((par['r_fil'] + fil * np.cos(ang), fil + fil * np.sin(ang)))
    pts.append((r_out(par, par['hgt']), par['hgt']))
    pts.append((0.0, par['hgt']))
    return np.array(pts)


def cavity_profile(par, top=None):
    '''
    (r, z) polygon of the inside of the pot, from the floor up to top (default: past the rim).
    '''
    top = par['hgt'] + 2 if top is None else top
    fil = par['in_fillet']
    zc  = par['floor'] + fil
    rc  = r_in(par, zc) - fil
    pts = [(0.0, par['floor'])]
    for ang in np.linspace(-np.pi / 2, 0, 16):
        pts.append((rc + fil * np.cos(ang), zc + fil * np.sin(ang)))
    pts.append((r_in(par, top), top))
    pts.append((0.0, top))
    return np.array(pts)


def revolve(par, profile):
    return mfd.revolve(xsec([profile]), par['seg'])


def ribs(par):
    '''
    Radial ribs on the floor that the insert stands on; the pool is the space between them.
    '''
    out = []
    for i in range(par['rib_num']):
        bar = xsec.square((par['r_seat'] + 5 - par['rib_rin'], par['rib_wid'])).translate(
            (par['rib_rin'], -par['rib_wid'] / 2))
        bar = bar.extrude(par['z_seat'] - par['floor'] + 0.5).translate((0, 0, par['floor'] - 0.5))
        out.append(bar.rotate((0, 0, 45 + 360 * i / par['rib_num'])))
    ## the bars run into the wall and floor; keep only what is inside the pot's outline
    return mfd.batch_boolean(out, m3.OpType.Add) ^ revolve(par, outer_profile(par))


def pool_volume(par):
    '''
    Water the pot holds below the insert [mL].
    '''
    pool = revolve(par, cavity_profile(par, top=par['z_seat'])) - ribs(par)
    return pool.volume() / 1000


## ---------------- face ----------------
def round_corners(shp, rad):
    '''
    Round the convex corners of a 2D shape by rad.
    '''
    return shp.offset(-rad, m3.JoinType.Round).offset(rad, m3.JoinType.Round)


def stadium(p0, p1, rad):
    return xsec.batch_hull([xsec.circle(rad, 96).translate(tuple(p0)), xsec.circle(rad, 96).translate(tuple(p1))])


def face_2d(par):
    '''
    2D face parts in (u, v): u = arc length to the viewer's right, v = height. a wide open grin
    with a row of upper teeth and the tongue hanging out at tongue_x from the middle, the whole
    mouth turned by face_tilt (counterclockwise as seen from the front: the head leans to the
    viewer's left).

    Returns:
        dict: 'mouth', 'teeth' and 'tongue' cross sections, and 'axis' = (root point, direction,
        start and end of the tongue along that direction).
    '''
    half  = par['tongue_wid'] / 2
    side  = par['tongue_side']
    turn  = par['face_tilt']                                        # [deg] counterclockwise as seen
    pivot = np.array([0.0, par['mouth_top'] - par['mouth_dep'] / 2])
    rot   = np.array([[np.cos(np.radians(turn)), -np.sin(np.radians(turn))],
                      [np.sin(np.radians(turn)), np.cos(np.radians(turn))]])

    def tilted(shp):
        return shp.translate(tuple(-pivot)).rotate(turn).translate(tuple(pivot))

    t     = np.linspace(-1, 1, 121)
    x     = par['mouth_wid'] / 2 * t
    top   = par['mouth_top'] - par['mouth_sag'] * (1 - t ** 2)
    bot   = par['mouth_top'] - par['mouth_dep'] * np.sqrt(1 - t ** 2)
    mouth = round_corners(xsec([np.r_[np.c_[x, bot], np.c_[x, top][::-1][1:-1]]]), 1.2)
    ## teeth: the band under the mouth's upper edge, with a gap left to the mouth's outline
    teeth = round_corners(mouth.offset(-par['teeth_gap'], m3.JoinType.Round)
                          - mouth.translate((0, -par['teeth_hgt'])), 0.8)

    tilt  = np.radians(par['tongue_tilt'])
    dirn  = rot @ np.array([side * np.sin(tilt), -np.cos(tilt)])
    p0    = pivot + rot @ (np.array([side * par['tongue_x'], par['tongue_z']]) - pivot)
    p1    = p0 + dirn * par['tongue_len']
    ## tongue outline: narrower at the root, widest past the middle, round tip
    rads   = np.array([0.84, 1.0, 0.90]) * half
    ctrs   = [p0, p0 + dirn * 0.6 * par['tongue_len'], p1]
    tongue = xsec.batch_hull([xsec.circle(r, 96).translate(tuple(c)) for r, c in zip(rads, ctrs)])
    return {'mouth': tilted(mouth), 'teeth': tilted(teeth), 'tongue': tongue,
            'axis': (p0, dirn, -rads[0], par['tongue_len'] + rads[2])}


def smooth_step(x, x0, x1):
    q = np.clip((x - x0) / (x1 - x0), 0, 1)
    return q * q * (3 - 2 * q)


def tongue_field(par, f2d, step=0.1):
    '''
    Height of the tongue's surface over the wall on a grid in (u, v): a rounded body, thickest past
    its middle and thinner toward the tip, smooth, with a soft groove down the middle. going up the
    wall the height never grows faster than 45 degrees, so the tongue prints without support.

    Returns:
        tuple: (u values, v values, height array indexed [v, u]).
    '''
    poly             = np.asarray(max(f2d['tongue'].to_polygons(), key=len))
    p0, dirn, s0, s1 = f2d['axis']
    us    = np.arange(poly[:, 0].min() - 1.0, poly[:, 0].max() + 1.0 + step, step)
    vs    = np.arange(poly[:, 1].min() - 1.0, poly[:, 1].max() + 1.0 + step, step)
    uu, vv = np.meshgrid(us, vs)
    mask  = mpath.Path(poly).contains_points(np.c_[uu.ravel(), vv.ravel()]).reshape(uu.shape)
    dist  = ndimage.distance_transform_edt(mask)                     # [cells] to the outline, inside
    near  = ndimage.distance_transform_edt(~mask, return_distances=False, return_indices=True)
    along = (uu - p0[0]) * dirn[0] + (vv - p0[1]) * dirn[1]
    cross = (uu - p0[0]) * dirn[1] - (vv - p0[1]) * dirn[0]
    x     = (along - s0) / (s1 - s0)                               # 0 at the root end, 1 at the tip

    ## body: quarter-round edges of radius tongue_round, flatter on top
    q      = np.clip(dist * step / par['tongue_round'], 0, 1)
    pillow = np.sqrt(1 - (1 - q) ** 2)
    rise   = np.sin(np.pi / 2 * np.clip(x / 0.6, 0, 1)) ** 2
    fall   = np.sin(np.pi / 2 * np.clip((x - 0.6) / 0.4, 0, 1)) ** 2
    thick  = par['tongue_thk_root'] + (par['tongue_thk'] - par['tongue_thk_root']) * rise \
        - (par['tongue_thk'] - par['tongue_thk_tip']) * fall
    groove = par['groove_dep'] * np.exp(-(cross / par['groove_wid']) ** 2) * smooth_step(x, 0.10, 0.35) \
        * (1 - smooth_step(x, 0.50, 0.80))
    raw    = par['tongue_edge'] + (thick - groove) * pillow

    ## 45 degree limit going up the wall; outside the outline the surface is just inside the wall
    low    = -0.3
    hgt    = np.where(mask, raw, low)
    for i in range(1, len(vs)):
        hgt[i] = np.where(mask[i], np.minimum(hgt[i], hgt[i - 1] + step), low)

    ## carry the edge values outward, so points on the outline read the inside value; a light blur
    ## takes the grid's stair steps out of the sloped underside
    hgt    = ndimage.gaussian_filter(hgt[near[0], near[1]], 1.5)
    return us, vs, hgt


def tongue_relief(par, f2d, lift=0.0):
    '''
    Solid in (u, v, w) for the tongue: the outline as a prism whose top follows tongue_field.

    Args:
        par     (dict):  parameters
        f2d     (dict):  from face_2d
        lift    (float): [mm] raise the surface by this much (for a paint layer in the pictures)
    '''
    us, vs, hgt = tongue_field(par, f2d)
    field = interpolate.RegularGridInterpolator((vs, us), hgt, bounds_error=False, fill_value=None)
    prism = f2d['tongue'].extrude(1.0).refine_to_length(par['tongue_mesh'])

    def shape(pts):
        top = field(np.c_[pts[:, 1], pts[:, 0]]) + lift
        return np.c_[pts[:, 0], pts[:, 1], -par['embed'] + pts[:, 2] * (top + par['embed'])]
    return prism.warp_batch(shape)


def sweep_down(shp, dist, step=0.1):
    '''
    Union of a 2D shape with itself moved down by up to dist (its shadow under a 45 degree light).
    '''
    ## dist = 0 goes through the same union as the others, so every slab's upper edge has the same vertices
    num = max(int(np.ceil(dist / step)), 1)
    return xsec.batch_boolean([shp.translate((0, -dist * i / num)) for i in range(num + 1)], m3.OpType.Add)


def raised_flat(par, shp, hgt, nstep=8):
    '''
    Solid in (u, v, w) for a shape standing hgt proud of the wall (w = outward offset), embedded
    par['embed'] into it. its underside slopes back to the wall at 45 degrees, so it prints
    without support.
    '''
    ## the first slab runs from inside the wall to the first step, so no face of it lies on the wall surface
    step  = hgt / nstep
    slabs = [sweep_down(shp, hgt).extrude(par['embed'] + step).translate((0, 0, -par['embed']))]
    for i in range(1, nstep):
        slabs.append(sweep_down(shp, hgt - step * (i + 1)).extrude(step + 0.005).translate((0, 0, step * i - 0.005)))
    return mfd.batch_boolean(slabs, m3.OpType.Add)


def wrap(par, solid, side=+1, refine=0.6):
    '''
    Put a solid given in (u, v, w) on the outside of the pot. side=+1: front (centered on -y,
    u toward +x); side=-1: back (centered on +y, u toward -x, as read from behind).
    '''
    def warp(pts):
        u, v, w = pts[:, 0], pts[:, 1], pts[:, 2]
        rad     = r_out(par, v) + w
        phi     = u / r_out(par, v)
        return np.c_[side * rad * np.sin(phi), -side * rad * np.cos(phi), v]
    return solid.refine_to_length(refine).warp_batch(warp)


def eye_frame(par, num):
    '''
    3 x 4 transform from the frame of eye num (x to the viewer's right, y up along the wall,
    z out of the wall, origin on the wall at the eye center) to the model.
    '''
    rad = r_out(par, par['eye_z'][num])
    phi = par['eye_u'][num] / rad
    alp = np.arctan(par['taper'])
    e_u = np.array([np.cos(phi), np.sin(phi), 0.0])
    e_v = np.array([np.sin(phi) * np.sin(alp), -np.cos(phi) * np.sin(alp), np.cos(alp)])
    nrm = np.array([np.sin(phi) * np.cos(alp), -np.cos(phi) * np.cos(alp), -np.sin(alp)])
    ctr = np.array([rad * np.sin(phi), -rad * np.cos(phi), par['eye_z'][num]])
    return np.c_[e_u, e_v, nrm, ctr]


def eye_sag(par, num):
    '''
    How far the round wall falls away from the flat pad of eye num at the pad's left and right edges.
    '''
    rad = r_out(par, par['eye_z'][num])
    return rad - np.sqrt(rad ** 2 - (par['eye_dia'][num] / 2) ** 2)


def eye_pad(par, num):
    '''
    Flat round pad for a googly eye: eye_proud above the wall on its vertical center line, its
    underside sloping back to the wall at 45 degrees.
    '''
    rad  = par['eye_dia'][num] / 2
    drop = par['eye_proud'] + eye_sag(par, num) + 0.5
    back = drop + 1.0
    disc = mfd.cylinder(back + par['eye_proud'], rad, rad, 128).translate((0, 0, -back))
    return mfd.batch_hull([disc, disc.translate((0, -drop, -drop))]).transform(eye_frame(par, num))


def face(par):
    '''
    Face solids to add to the pot.
    '''
    f2d    = face_2d(par)
    mouth  = wrap(par, raised_flat(par, f2d['mouth'], par['mouth_raise']))
    teeth  = wrap(par, raised_flat(par, f2d['teeth'], par['teeth_raise']))
    tongue = wrap(par, tongue_relief(par, f2d), refine=0.3)
    return {'mouth': mouth, 'teeth': teeth, 'tongue': tongue,
            'eyes': [eye_pad(par, num) for num in range(len(par['eye_u']))]}


## ---------------- arms and hands ----------------
def cyl_pt(phi, rad, z, sx):
    return np.array([sx * rad * np.sin(phi), -rad * np.cos(phi), z])


def arm(par, sx):
    '''
    Arm as a chain of sphere hulls from the shoulder on the wall down to the wrist near the bed.

    Returns:
        tuple: (manifold, centerline points).
    '''
    phi0, phi1 = np.radians(par['shoulder_phi']), np.radians(par['wrist_phi'])
    p0   = cyl_pt(phi0, r_out(par, par['shoulder_z']) - 1.5, par['shoulder_z'], sx)
    p3   = cyl_pt(phi1, r_out(par, 0) + par['wrist_out'], par['wrist_z'], sx)
    out0 = np.array([sx * np.sin(phi0), -np.cos(phi0), 0.0])
    p1   = p0 + out0 * 9.0 + np.array([0, 0, -9.0])
    p2   = p3 + np.array([0, 0, 13.0]) - (p3 - p0) * np.array([1, 1, 0]) * 0.12
    t    = np.linspace(0, 1, 28)[:, None]
    pts  = (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3
    rads = par['arm_rad0'] + (par['arm_rad1'] - par['arm_rad0']) * t[:, 0]
    balls = [mfd.sphere(r, 40).translate(tuple(p)) for p, r in zip(pts, rads)]
    hulls = [mfd.batch_hull([a, b]) for a, b in zip(balls[:-1], balls[1:])]
    return mfd.batch_boolean(hulls, m3.OpType.Add), pts


def hand_2d():
    '''
    Cartoon hand lying flat, pointing along +x, palm centered at the origin.
    '''
    parts = [xsec.circle(6.2, 64).scale((1.0, 0.92))]
    for ang, lng in ((-38, 7.0), (-13, 8.4), (13, 8.4), (38, 7.0)):
        dirn = np.array([np.cos(np.radians(ang)), np.sin(np.radians(ang))])
        parts.append(xsec.batch_hull([xsec.circle(1.75, 32).translate(tuple(dirn * 3.0)),
                                      xsec.circle(1.60, 32).translate(tuple(dirn * (5.2 + lng)))]))
    dirn = np.array([np.cos(np.radians(92)), np.sin(np.radians(92))])
    parts.append(xsec.batch_hull([xsec.circle(1.90, 32).translate(tuple(dirn * 3.0)),
                                  xsec.circle(1.75, 32).translate(tuple(dirn * 9.5 + np.array([1.6, 0])))]))
    return xsec.batch_boolean(parts, m3.OpType.Add)


def rounded_slab(shp, thk, rad=1.2, steps=5):
    '''
    Extrude a 2D shape to thickness thk with its top edge rounded by about rad (stacked insets).
    '''
    out = [shp.extrude(thk - rad)]
    for i in range(1, steps + 1):
        z0    = thk - rad + rad * (i - 1) / steps
        z1    = thk - rad + rad * i / steps
        inset = rad - np.sqrt(max(rad * rad - (rad * i / steps) ** 2, 0))
        ring  = shp.offset(-inset, m3.JoinType.Round)
        if not ring.is_empty():
            out.append(ring.extrude(z1 - z0 + 0.01).translate((0, 0, z0)))
    return mfd.batch_boolean(out, m3.OpType.Add)


def hand(par, sx, arm_pts):
    '''
    Hand flat on the bed at the end of an arm, thumb pointing in toward the pot.
    '''
    wrist = arm_pts[-1]
    tang  = arm_pts[-1] - arm_pts[-6]
    dirn  = tang[:2] / np.linalg.norm(tang[:2])
    shp   = hand_2d().scale((par['hand_scale'], par['hand_scale']))
    if sx > 0:
        shp = shp.mirror((0, 1))
    shp = shp.rotate(np.degrees(np.arctan2(dirn[1], dirn[0]))).translate(
        (wrist[0] + dirn[0] * 3.5 * par['hand_scale'], wrist[1] + dirn[1] * 3.5 * par['hand_scale']))
    return rounded_slab(shp, par['hand_thk'], 1.3)


## ---------------- legs (print-in-place hinges) ----------------
## profiles are drawn in (s, z): s along the leg away from the pot, hinge axes at z = za
def _poly(pts):
    return xsec([np.array(pts, float)])


def child_clear(par, s_ax):
    '''
    (s, z) region a child's outer bands must stay out of around the axis at s_ax.
    '''
    za, rc = par['za'], par['rc']
    top    = par['leg_hgt'] + 1
    tan    = (s_ax + rc * np.cos(np.pi / 4), za + rc * np.sin(np.pi / 4))
    roof   = _poly([(s_ax, za), tan, (tan[0] - (top - tan[1]), top), (s_ax - 1, top)])
    notch  = _poly([(s_ax - 30, -1), (s_ax + za + 1, -1), (s_ax, za), (s_ax - 30, za)])
    behind = _poly([(s_ax - 30, -1), (s_ax, -1), (s_ax, top), (s_ax - 30, top)])
    return xsec.circle(rc, 96).translate((s_ax, za)) + roof + notch + behind


def parent_clear(par, s_ax):
    za, rc = par['za'], par['rc']
    top    = par['leg_hgt'] + 1
    tan    = (s_ax - rc * np.cos(np.pi / 4), za + rc * np.sin(np.pi / 4))
    roof   = _poly([(s_ax, za), (s_ax + 1, top), (tan[0] + (top - tan[1]), top), tan])
    notch  = _poly([(s_ax - za - 1, -1), (s_ax + 30, -1), (s_ax + 30, za), (s_ax, za)])
    ahead  = _poly([(s_ax, -1), (s_ax + 30, -1), (s_ax + 30, top), (s_ax, top)])
    return xsec.circle(rc, 96).translate((s_ax, za)) + roof + notch + ahead


def v_child(par, s_ax):
    za = par['za']
    return _poly([(s_ax - 30, -1), (s_ax + za + 1, -1), (s_ax, za), (s_ax - 30, za)])


def v_parent(par, s_ax):
    za = par['za']
    return _poly([(s_ax - za - 1, -1), (s_ax + 30, -1), (s_ax + 30, za), (s_ax, za)])


def knuckle(par, s_ax):
    return xsec.circle(par['knuckle_rad'], 96).translate((s_ax, par['za']))


def band(profile, a0, a1):
    '''
    Extrude an (s, z) profile across a in [a0, a1] and map (s, z, a) to local (a, s, z).
    '''
    solid = profile.extrude(a1 - a0).translate((0, 0, a0))
    return solid.transform(np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0]], float))


def bands(par, mid, gap, outer):
    half, mh, out0 = par['leg_wid'] / 2, par['mid_half'], par['out0']
    parts = []
    if mid is not None:
        parts.append(band(mid, -mh, mh))
    if gap is not None:
        parts += [band(gap, mh, out0), band(gap, -out0, -mh)]
    if outer is not None:
        parts += [band(outer, out0, half), band(outer, -half, -out0)]
    return mfd.batch_boolean([p for p in parts if not p.is_empty()], m3.OpType.Add)


def cone_x(par, x_base, x_tip, r_base, r_tip, s_ax):
    '''
    Truncated cone along local a (x), its axis at (s = s_ax, z = za).
    '''
    cone = mfd.cylinder(abs(x_tip - x_base), r_base, r_tip, 64)
    turn = 90 if x_tip > x_base else -90
    return cone.rotate((0, turn, 0)).translate((x_base, s_ax, par['za']))


def pins(par, s_ax):
    out0, rad, lng = par['out0'], par['cone_rad'], par['cone_len']
    return (cone_x(par, out0, out0 - lng, rad, rad - lng, s_ax) +
            cone_x(par, -out0, -out0 + lng, rad, rad - lng, s_ax))


def sockets(par, s_ax):
    out0, mh = par['out0'], par['mid_half']
    grow     = par['cone_clear'] * np.sqrt(2)            # radial offset of a 45 degree cone at normal clearance
    floor    = out0 - par['cone_len'] - par['cone_tip_clear']
    r_face   = par['cone_rad'] - (out0 - mh) + grow + 0.05
    r_floor  = par['cone_rad'] - (out0 - floor) + grow
    over     = 0.3
    return (cone_x(par, mh + over, floor, r_face + over, r_floor, s_ax) +
            cone_x(par, -mh - over, -floor, r_face + over, r_floor, s_ax))


def body_rect(par, s0, s1):
    return _poly([(s0, 0), (s1, 0), (s1, par['leg_hgt']), (s0, par['leg_hgt'])])


def link(par, s_a, s_b):
    '''
    Link with a middle knuckle at s_a (child of the part before it) and outer knuckles at s_b.
    '''
    body  = body_rect(par, s_a, s_b)
    mid   = knuckle(par, s_a) + (body - v_child(par, s_a) - parent_clear(par, s_b))
    gap   = body - child_clear(par, s_a) - parent_clear(par, s_b)
    outer = (body - child_clear(par, s_a) - v_parent(par, s_b)) + knuckle(par, s_b)
    return bands(par, mid, gap, outer) + pins(par, s_b) - sockets(par, s_a)


def last_link(par, s_a):
    fw, fh, ft = par['foot_wid'], par['foot_hgt'], par['foot_thk']
    s1   = s_a + par['link3_len']
    body = body_rect(par, s_a, s1 + 0.5)
    mid  = knuckle(par, s_a) + (body - v_child(par, s_a))
    rest = body - child_clear(par, s_a)
    part = bands(par, mid, rest, rest) - sockets(par, s_a)
    foot = xsec.circle(fw / 2, 96).translate((0, fh - fw / 2)) + \
        _poly([(-fw / 2, 0), (fw / 2, 0), (fw / 2, fh - fw / 2), (-fw / 2, fh - fw / 2)])
    return part + rounded_slab(foot, ft, 1.5).rotate((90, 0, 0)).translate((0, s1 + ft, 0))


def hip_bracket(par):
    body  = body_rect(par, -par['hip_back'], 0.0)
    mid   = body - parent_clear(par, 0.0)
    outer = (body - v_parent(par, 0.0)) + knuckle(par, 0.0)
    return bands(par, mid, mid, outer) + pins(par, 0.0)


def to_global(par, local, x_leg):
    '''
    Local (a, s, z), s pointing away from the pot, to the model: s runs toward -y from the hip axis.
    '''
    return local.rotate((0, 0, 180)).translate((x_leg, par['hip_y'], 0))


def leg_links(par):
    '''
    The three links of one leg in local coordinates.
    '''
    pitch = par['pitch']
    return [link(par, 0.0, pitch), link(par, pitch, 2 * pitch), last_link(par, 2 * pitch)]


def leg_parts(par):
    return [to_global(par, lnk, x_leg) for x_leg in (-par['leg_x'], par['leg_x']) for lnk in leg_links(par)]


def leg_test(par):
    '''
    Fit test: one leg on its hip bracket, the bracket standing alone as a block.

    Returns:
        list: [bracket, link, link, last link] in local coordinates.
    '''
    return [hip_bracket(par)] + leg_links(par)


## ---------------- assembly ----------------
def build(par):
    '''
    Build the planter.

    Args:
        par     (dict): parameters from load_par

    Returns:
        dict: 'body' (pot, face, arms, hands, hip brackets, ribs), 'legs' (six links), 'face'.
    '''
    outer  = revolve(par, outer_profile(par))
    cavity = revolve(par, cavity_profile(par))
    fce    = face(par)
    arms   = []
    for sx in (-1, 1):
        tube, pts = arm(par, sx)
        arms += [tube, hand(par, sx, pts)]
    hips = [to_global(par, hip_bracket(par), x_leg) for x_leg in (-par['leg_x'], par['leg_x'])]
    body = mfd.batch_boolean([outer, fce['mouth'], fce['teeth'], fce['tongue']] + fce['eyes'] + arms + hips,
                             m3.OpType.Add)
    body = body - cavity + ribs(par)
    body = body ^ mfd.cube((400, 400, 400)).translate((-200, -200, 0))
    ## collapse the zero-area triangles left where the stacked slabs of the face meet
    body = body.simplify(0.001)
    return {'body': body, 'legs': leg_parts(par), 'face': fce}


def report(par, parts):
    '''
    Print the main dimensions and the state of each solid.
    '''
    body = parts['body']
    print('pot: %.1f tall, OD %.1f at the rim, %.1f at the base line, flat bottom %.1f across' % (
        par['hgt'], 2 * r_out(par, par['hgt']), 2 * par['r_base'], 2 * par['r_bot']))
    print('inside: %.1f across at the seat (z = %.2f), %.1f at the rim, %.1f deep; pool %.0f mL' % (
        2 * par['r_seat'], par['z_seat'], 2 * r_in(par, par['hgt']), par['hgt'] - par['floor'], pool_volume(par)))
    for num in range(len(par['eye_u'])):
        print('eye pad %d: %.1f across, %.1f from the middle, %.1f up, wall falls away %.2f at its sides' % (
            num, par['eye_dia'][num], par['eye_u'][num], par['eye_z'][num], eye_sag(par, num)))
    print('hip bracket %.1f long' % par['hip_back'])
    print('body', body.status(), 'genus', body.genus(), 'parts', len(body.decompose()),
          'vol cm3 %.1f' % (body.volume() / 1000), 'bbox', np.round(body.bounding_box(), 2))
    for i, leg in enumerate(parts['legs']):
        print('leg part', i, leg.status(), 'genus', leg.genus(), 'vol cm3 %.2f' % (leg.volume() / 1000))


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--config', default=None, help='config file (default config.json beside this script)')
    arg = arg.parse_args()
    t0  = time.time()
    par = load_par(arg.config)
    report(par, build(par))
    print('%.1f s' % (time.time() - t0))


if __name__ == '__main__':
    main()
