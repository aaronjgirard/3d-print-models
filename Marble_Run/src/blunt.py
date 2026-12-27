## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
No sharp corners where a slot or window cuts a post: a straight slot through a round wall leaves the wall's two
ends as wedges, 45 deg and sharper, and so does a channel that runs into a bore.

plan_round() takes the piece inside an upright cylinder and, section by section, opens it as seen from above:
every corner that sticks out is rounded to radius rho, and what is thinner than 2 rho, the tip of a wedge, is
taken off. Walls of 2 rho and more and everything that curves in are left as they are. The piece inside the cylinder
is made again as a stack of slabs: dz thick, finer than a printed layer, where the section changes with height,
and one slab for as long as it stays the same.

sharp() is the check: the volume plan_round() would still take off, 0 when nothing sharp is left.

slot_ends() is the two together for a post with a slot or a window open to its top: the post from just under
the slot's bottom to over its plug's top, rounded to connector.slot_end_r, and what is still sharp there.

Usage, in a piece's build, once the slot is cut and the plug is on:
    m, info['sharp_mm3'] = blunt.slot_ends(m, (x, y), z_slot, z_top)
'''
import numpy as np
from manifold3d import Manifold, CrossSection, JoinType, OpType

from parts import CON, POST_OD, PLUG_LEN


def plan_round(m, axis, r, z0, z1, rho=0.8, dz=0.1, seg=128, arc=64, lap=0.02, same=1e-3, nest=0.004):
    '''
    The piece with its corners rounded as seen from above, inside the upright cylinder of radius r about axis
    from z0 to z1.

    Args:
        m    (Manifold): the piece
        axis (tuple):    [mm] axis of the cylinder, x and y
        r    (float):    [mm] radius of the cylinder
        z0   (float):    [mm] bottom of the cylinder
        z1   (float):    [mm] top of the cylinder
        rho  (float):    [mm] radius given to corners that stick out
        dz   (float):    [mm] height of one section
        seg  (int):      segments of the cylinder
        arc  (int):      segments of a full round corner
        lap  (float):    [mm] how far each slab reaches into the one below it and into the piece round the cylinder
        same (float):    [mm2] sections that differ by less than this are one slab
        nest (float):    [mm] a slab is this much smaller all round, and every other one twice that

    Returns:
        Manifold: the piece, rounded inside the cylinder and unchanged outside it
    '''
    x, y = float(axis[0]), float(axis[1])
    n    = int(round((z1 - z0) / dz))
    dz   = (z1 - z0) / n
    reg  = Manifold.extrude(CrossSection.circle(r, seg).translate((x, y)), z1 - z0).translate((0, 0, z0))
    ## the slabs reach lap into each other and into the piece outside the cylinder, so all of it is one body; a rounded
    ## section is never bigger than the section it is made of, so the lap adds nothing
    disc = CrossSection.circle(r + lap, seg).translate((x, y))
    ## the sections are taken of a wider part of the piece, so a corner is rounded with what is beyond the cylinder
    wide = m ^ Manifold.cylinder(z1 - z0 + 2.0, r + 4 * rho + 2.0, -1.0, seg).translate((x, y, z0 - 1.0))
    runs, run = [], None
    for k in range(n):
        cs = wide.slice(z0 + (k + 0.5) * dz)
        cs = cs.offset(-rho, JoinType.Round, 2.0, arc).offset(rho, JoinType.Round, 2.0, arc) ^ disc
        ## where the section stays the same with height it is one slab
        if run is not None and (cs - run[0]).area() + (run[0] - cs).area() < same:
            run[2] = k
            continue
        run = [cs, k, k]
        runs.append(run)
    ## the top slab reaches up into the piece only where the piece goes on above the cylinder
    above = not (wide.slice(z1 + lap) ^ disc).is_empty()
    slab  = []
    for i, (cs, k0, k1) in enumerate(runs):
        ## smaller by nest, and every other slab by twice that: no wall of a slab lies in a face of the piece or in
        ## the wall of the slab under it, where the two would not join cleanly
        cs = cs.offset(-nest * (1 + i % 2), JoinType.Miter, 2.0, arc).simplify(nest / 4)
        up = lap if above and i == len(runs) - 1 else 0.0
        if not cs.is_empty():
            slab.append(Manifold.extrude(cs, (k1 - k0 + 1) * dz + lap + up).translate((0, 0, z0 + k0 * dz - lap)))
    return (m - reg) + Manifold.batch_boolean(slab, OpType.Add) if slab else m - reg


def sharp(m, axis, r, z0, z1, rho=0.5, dz=0.2, seg=128):
    '''
    How much of the piece inside the upright cylinder is a corner sharper than radius rho as seen from above: what
    plan_round(rho) would still take off. For the build's report: 0 when nothing sharp is left there.

    Args:
        m    (Manifold): the piece
        axis (tuple):    [mm] axis of the cylinder, x and y
        r    (float):    [mm] radius of the cylinder
        z0   (float):    [mm] bottom of the cylinder
        z1   (float):    [mm] top of the cylinder
        rho  (float):    [mm] corner radius asked for
        dz   (float):    [mm] distance between the sections taken

    Returns:
        float: [mm3] in corners sharper than rho
    '''
    x, y = float(axis[0]), float(axis[1])
    disc = CrossSection.circle(r, seg).translate((x, y))
    wide = m ^ Manifold.cylinder(z1 - z0 + 2.0, r + 4 * rho + 2.0, -1.0, seg).translate((x, y, z0 - 1.0))
    vol  = 0.0
    for zk in np.arange(z0 + dz / 2, z1, dz):
        cs  = wide.slice(float(zk))
        op  = cs.offset(-rho, JoinType.Round, 2.0, seg).offset(rho, JoinType.Round, 2.0, seg)
        vol += ((cs ^ disc).area() - (op ^ disc).area()) * dz
    return float(vol)


def slot_ends(m, axis, z_sl, top, rho=None, r_post=POST_OD / 2, pad=0.5, under=1.0, over=0.2):
    '''
    The two ends of a post's C at a straight slot or a window open to the top, rounded, and what is still sharp
    there: plan_round() and sharp() about the post's axis, from under mm below the slot's bottom to over mm above
    the plug's top.

    Args:
        m      (Manifold): the piece, slot cut and plug on
        axis   (tuple):    [mm] the post's axis, x and y
        z_sl   (float):    [mm] bottom of the slot
        top    (float):    [mm] top of the post, where its plug starts
        rho    (float):    [mm] radius of the rounded ends, default connector.slot_end_r
        r_post (float):    [mm] outer radius of the post
        pad    (float):    [mm] how far outside the post the cylinder reaches

    Returns:
        tuple: (Manifold, [mm3] in corners sharper than 0.5 mm left at the slot)
    '''
    rho  = CON['slot_end_r'] if rho is None else rho
    r, z0, z1 = r_post + pad, z_sl - under, top + PLUG_LEN + over
    m    = plan_round(m, axis, r, z0, z1, rho)
    return m, round(sharp(m, axis, r, z0, z1), 2)
