## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Take a level off a post of an imported piece ("refit.clear" in config/project.json).

Where a source post is taller than the levels wanted, the unwanted half is cut
away so another tube or post can stand there. A track fused to that half used
the post wall as its own, so three things are done for each freed half:

  - the track is moved radially off the tower axis (push), full over the freed
    half and fading out toward the kept half and with distance;
  - everything inside the cut radius is removed over the freed half;
  - the track wall is closed again with a pad on the keep-out cylinder, over the
    footprint the track had on the post, and the pad runs on as a curtain to the
    kept half, where a 45 deg bracket ties it to the post.

Used by src/refit.py.
'''
import numpy as np
from manifold3d import Manifold, Mesh, CrossSection, FillRule, OpType
from scipy import ndimage
from shapely.geometry import box as sbox
from shapely.ops import unary_union


def smooth(t):
    '''
    Smoothstep of t clipped to 0..1.
    '''
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def footprint(tm, c, side, z_cut, z_far, r_post, cl):
    '''
    Where a track is fused to the freed half of a post: the cells of the cylinder
    just outside the post wall that lie in the piece, with enclosed gaps (the
    track's channel touching the post) filled in.

    Args:
        tm     (trimesh.Trimesh): piece at its new span and heights, before the push
        c      (ndarray): post axis (x, y)
        side   (str):     'below' or 'above', the freed side of z_cut
        z_cut  (float):   height where the kept half ends
        z_far  (float):   far end of the freed half
        r_post (float):   outer radius of the source post
        cl     (dict):    "clear" block of the config

    Returns:
        dict: side, c, z_cut, th0 (centre direction, deg), th (deg about th0), zs, mask (len(zs), len(th)),
              edge (footprint height nearest z_cut), or None when nothing is fused there
    '''
    rho      = r_post + 2 * cl['seam']
    lo, hi   = (z_far, z_cut) if side == 'below' else (z_cut, z_far)
    far      = np.linalg.norm(np.abs(tm.bounds[:, :2] - c).max(axis=0)) + 10.0

    def probe(th, zs):
        ## inside the piece where a ray from outside it, aimed at the axis, has crossed the surface an odd number of times
        d   = np.c_[np.cos(np.radians(th.ravel())), np.sin(np.radians(th.ravel())), np.zeros(th.size)]
        o   = np.c_[c[0] + far * d[:, 0], c[1] + far * d[:, 1], zs.ravel()]
        loc, ir, _ = tm.ray.intersects_location(o, -d, multiple_hits=True)
        n   = np.zeros(th.size, int)
        np.add.at(n, ir[np.linalg.norm(loc - o[ir], axis=1) < far - rho], 1)
        return ndimage.median_filter((n % 2 == 1).reshape(th.shape).astype(np.uint8), size=3, mode='nearest') > 0

    ## coarse pass all the way round to find the fused patch, then a fine pass over it
    gz, gt   = np.meshgrid(np.arange(lo + 0.5, hi, 1.0), np.arange(0.0, 360.0, 3.0), indexing='ij')
    hit      = probe(gt, gz)
    if not hit.any():
        return None
    th0      = np.degrees(np.angle(np.exp(1j * np.radians(gt[hit])).mean()))
    dth      = (gt[hit] - th0 + 180) % 360 - 180
    dt, dz   = cl['grid']
    th       = np.arange(dth.min() - 6, dth.max() + 6 + 1e-9, dt)
    zs       = np.arange(max(gz[hit].min() - 3, lo + dz / 2), min(gz[hit].max() + 3, hi), dz)
    gz, gt   = np.meshgrid(zs, th, indexing='ij')
    mask     = ndimage.binary_fill_holes(probe(gt + th0, gz))
    zz       = gz[mask]
    return dict(side=side, c=np.asarray(c, float), z_cut=z_cut, th0=th0, th=th, zs=zs, mask=mask,
                edge=zz.max() if side == 'below' else zz.min())


def ramp(f, cl):
    '''
    Length over which the push fades out toward the kept half: the gap between the
    footprint and the kept half, held between ramp[0] and ramp[1].
    '''
    return float(np.clip(abs(f['z_cut'] - f['edge']), *cl['ramp']))


def push(v, frees, cl):
    '''
    Move vertices radially off the axis of each freed half.

    Args:
        v     (ndarray): (n, 3) vertices at the new span and heights
        frees (list):    footprints from footprint()
        cl    (dict):    "clear" block of the config

    Returns:
        ndarray: the moved vertices
    '''
    v = np.array(v, float)
    for f in frees:
        d  = v[:, :2] - f['c']
        r  = np.hypot(d[:, 0], d[:, 1])
        sg = 1.0 if f['side'] == 'below' else -1.0
        wz = smooth(sg * (f['z_cut'] - v[:, 2]) / ramp(f, cl))
        wr = 1 - smooth((r - cl['r_full']) / (cl['r_zero'] - cl['r_full']))
        v[:, :2] += d / np.maximum(r, 1e-9)[:, None] * (cl['push'] * wz * wr)[:, None]
    return v


def push_off(m, frees, cl):
    '''
    Piece with its tracks moved off the freed halves. It is split at each cut height
    first, so no face spans one and the kept halves stay exactly as they are.

    Args:
        m     (Manifold): piece at its new span and heights
        frees (list):     footprints from footprint()
        cl    (dict):     "clear" block of the config

    Returns:
        Manifold: the piece with the push applied
    '''
    parts = [m]
    for z in sorted({f['z_cut'] for f in frees}):
        parts = [q for p in parts for q in p.split_by_plane((0.0, 0.0, 1.0), z) if not q.is_empty()]
    out = []
    for p in parts:
        mesh = p.to_mesh()
        v    = push(np.array(mesh.vert_properties)[:, :3], frees, cl)
        out.append(Manifold(Mesh(vert_properties=np.array(v, np.float32), tri_verts=np.array(mesh.tri_verts, np.uint32))))
    return Manifold.batch_boolean(out, OpType.Add)


def cutter(f, r_post, cl, z_far):
    '''
    Cylinder that clears the freed half: the post, pushed out with the track, and a seam more.
    '''
    rc     = r_post + cl['push'] + cl['seam']
    z0, z1 = (z_far, f['z_cut']) if f['side'] == 'below' else (f['z_cut'], z_far)
    return Manifold.cylinder(z1 - z0, rc, rc, 96).translate((f['c'][0], f['c'][1], z0))


def wrap(poly, c, th0, r0, r1, rref, step=0.6):
    '''
    Polygon in unrolled cylinder coordinates (arc length at rref, height) made into a
    shell between radii r0 and r1 about the axis c.

    Returns:
        Manifold: the shell
    '''
    parts = []
    for g in getattr(poly, 'geoms', [poly]):
        cs   = CrossSection([np.asarray(g.exterior.coords)[:-1]] + [np.asarray(h.coords)[:-1] for h in g.interiors], FillRule.EvenOdd)
        mesh = Manifold.extrude(cs, r1 - r0).refine_to_length(step).to_mesh()
        p    = np.array(mesh.vert_properties)[:, :3]
        th   = np.radians(th0) + p[:, 0] / rref
        r    = r0 + p[:, 2]
        q    = np.c_[c[0] + r * np.cos(th), c[1] + r * np.sin(th), p[:, 1]]
        parts.append(Manifold(Mesh(vert_properties=np.array(q, np.float32), tri_verts=np.array(mesh.tri_verts, np.uint32))))
    return Manifold.batch_boolean(parts, OpType.Add) if len(parts) > 1 else parts[0]


def pad(f, r_post, cl):
    '''
    Wall that closes the track over its footprint on a freed half, on the keep-out
    cylinder, with a curtain from the footprint to the kept half and a 45 deg
    bracket onto the kept post.

    Args:
        f      (dict):  footprint from footprint()
        r_post (float): outer radius of the source post
        cl     (dict):  "clear" block of the config

    Returns:
        Manifold: pad, curtain and bracket, to be added after the cut
    '''
    r0   = cl['r']
    r1   = r_post + cl['push'] + 2 * cl['seam']
    rref = (r0 + r1) / 2
    th, zs, mask = f['th'], f['zs'], f['mask'].copy()
    dt, dz = cl['grid']
    ## curtain: every column of the footprint runs on to the kept half
    cols = mask.any(axis=0)
    if f['side'] == 'below':
        top  = np.where(cols, len(zs) - 1 - np.argmax(mask[::-1], axis=0), 0)
        mask |= (np.arange(len(zs))[:, None] >= top[None, :]) & cols[None, :]
        z_end = (zs[-1] + dz / 2, f['z_cut'])
    else:
        bot  = np.where(cols, np.argmax(mask, axis=0), 0)
        mask |= (np.arange(len(zs))[:, None] <= bot[None, :]) & cols[None, :]
        z_end = (f['z_cut'], zs[0] - dz / 2)
    k    = np.radians(dt) * rref
    s    = np.radians(th) * rref
    sc   = s[cols]
    ## below a kept half the wall's lower edge is free: built in radial steps, each starting as much
    ## higher as it lies behind the track side, so the edge climbs at 45 deg from the track
    n    = int(np.ceil((r1 - r0) / cl['step'])) if f['side'] == 'below' else 1
    dr   = (r1 - r0) / n
    wall = []
    for i in range(n):
        up   = int(round((n - i) * dr / dz)) if f['side'] == 'below' else 0
        lay  = mask & np.r_[np.zeros((up, mask.shape[1]), bool), mask[:mask.shape[0] - up]]
        recs = []
        for q, row in enumerate(lay):
            j = np.flatnonzero(np.diff(np.r_[0, row.astype(int), 0]))
            recs += [sbox(s[a] - k / 2, zs[q] - dz / 2, s[b - 1] + k / 2, zs[q] + dz / 2) for a, b in zip(j[::2], j[1::2])]
        if z_end[1] - z_end[0] > 1e-6:
            recs.append(sbox(sc.min() - k / 2, z_end[0], sc.max() + k / 2, z_end[1]))
        poly = unary_union(recs).buffer(0.3, join_style=1).buffer(-0.3, join_style=1).simplify(0.03)
        wall.append(wrap(poly, f['c'], f['th0'], r0 + i * dr, r0 + (i + 1) * dr + (0.02 if i < n - 1 else 0.0), rref))
    wall = Manifold.batch_boolean(wall, OpType.Add) if n > 1 else wall[0]
    ## bracket on the kept post: flat against the curtain, 45 deg away from it
    ri   = r_post - cl['embed']
    h    = r1 - ri
    zc   = f['z_cut']
    tri  = [(ri, zc), (r1, zc), (ri, zc + h)] if f['side'] == 'below' else [(ri, zc - h), (r1, zc), (ri, zc)]
    a0   = np.degrees(sc.min() / rref)
    a1   = np.degrees(sc.max() / rref)
    brk  = Manifold.revolve(CrossSection([np.array(tri)], FillRule.EvenOdd), 360, a1 - a0).rotate((0, 0, f['th0'] + a0)).translate((f['c'][0], f['c'][1], 0))
    return wall + brk
