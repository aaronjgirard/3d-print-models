## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Track of an imported piece made from a formula ("refit.track" in config/project.json).

The posts of the source piece are kept. Its track is replaced by one channel of
constant round section swept along a smooth line from one post axis to the other,

    along  = span * t + sum_k a_k * sin(2 pi k t)
    across =            sum_k b_k * sin(2 pi k t),       t from 0 to 1,

falling at one slope from the sill of the first post to the sill of the second.
The line has no corner anywhere, and a half turn about its middle point maps it
onto itself. Where it passes the tower over or under a post the channel stays
clear of the tower and is tied to the post by a round strut that runs smoothly
into both. Under the whole track
runs a 45 deg keel, so slicer support has only its ridge to hold and not the
round underside; where the track passes over itself the keel of the upper run
rests on the two lips of the lower one, and over the lower channel the space under
the upper run is filled down to a 45 deg pointed arch, a tunnel with no flat
underside, so nothing there needs support.

The coefficients are found once from the floor line of the source stretched to
the new span, and kept in the config:

    python src/sweep.py --fit liss_pretzel [--span long]

Used by src/refit.py.
'''
import argparse
import os
import sys

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh, CrossSection, FillRule, OpType
from scipy import ndimage
from scipy.optimize import least_squares
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts import cyl, union, PLUG_LEN, PLUG_SLOT_R
from project import load_cfg, out_dirs
from rounds import slot_cutter
from trim import smooth


def line(tk, span, t):
    '''
    Centreline of the track in the frame of the two posts.

    Args:
        tk   (dict):    "track" of the piece: along and across, the sine coefficients
        span (float):   distance between the post axes
        t    (ndarray): parameter, 0 at the first axis and 1 at the second

    Returns:
        tuple: (n, 2) points (along, across), and their first and second derivatives in t
    '''
    k  = 2 * np.pi * np.arange(1, len(tk['along']) + 1)
    sn = np.sin(np.outer(t, k))
    cs = np.cos(np.outer(t, k))
    c  = np.c_[tk['along'], tk['across']]
    p  = sn @ c + np.c_[span * t, 0 * t]
    d1 = (cs * k) @ c + (span, 0)
    d2 = -(sn * k ** 2) @ c
    return p, d1, d2


def bend(d1, d2):
    '''
    Radius of the turn at each point of a line, from its two derivatives.
    '''
    return (d1 ** 2).sum(axis=1) ** 1.5 / np.maximum(np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]), 1e-9)


def stations(tk, span, step, fine=40001):
    '''
    Points of the centreline one step apart in length.

    Returns:
        dict: xy (n, 2) points, nrm (n, 2) unit vectors across the track, s (n,) length from the
              first axis, rad (n,) radius of the turn
    '''
    t  = np.linspace(0, 1, fine)
    p  = line(tk, span, t)[0]
    ln = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    s  = np.arange(0, ln[-1], step)
    tt = np.interp(s, ln, t)
    p, d1, d2 = line(tk, span, tt)
    tg = d1 / np.linalg.norm(d1, axis=1)[:, None]
    return dict(xy=p, nrm=np.c_[-tg[:, 1], tg[:, 0]], s=s, rad=bend(d1, d2))


def arc(r, a0, a1, zc, da=3.0):
    '''
    Points of a circle about (0, zc): angle from straight down, positive to the +lateral side.
    '''
    a = np.radians(np.linspace(a0, a1, max(int(np.ceil(abs(a1 - a0) / da)), 2) + 1))
    return np.c_[r * np.sin(a), zc - r * np.cos(a)]


def sections(tr):
    '''
    Cross sections used for the sweeps, as (lateral, height above the floor) contours.

    Args:
        tr (dict): "track" block of the config: r_in, wall, open (half angle of the opening
                   from straight up, deg)

    Returns:
        dict: wall (the channel wall), air (the channel itself under a 45 deg point), roof (that
              point alone, from the lips up), keel (the 45 deg point under the tube), way (the channel
              with room over it for the marble, under a 45 deg point), rod (the tube as a solid rod and all that is
              straight above its opening)
    '''
    ri, w = tr['r_in'], tr['wall']
    ro, rm = ri + w, ri + w / 2
    b    = 180.0 - tr['open']
    er   = np.array((np.sin(np.radians(b)), -np.cos(np.radians(b))))
    ep   = np.array((np.cos(np.radians(b)), np.sin(np.radians(b))))
    th   = np.radians(np.linspace(0, 180, 9))[1:-1, None]
    lip  = (0, ri) + rm * er + w / 2 * (np.cos(th) * er + np.sin(th) * ep)
    wall = np.vstack([arc(ro, -b, b, ri), lip, arc(ri, b, -b, ri), (lip * (-1, 1))[::-1]])
    x    = ri * np.sin(np.radians(b))
    ## over the channel the space ends in a 45 deg point, so what a post wall keeps above it grows out from the wall
    hl   = ri - ri * np.cos(np.radians(b))
    air  = np.vstack([arc(ri, -b, b, ri), (0, hl + x)])
    roof = np.array([(-x, hl), (x, hl), (0, hl + x)])
    ## under the tube, the two 45 deg lines that touch it, closed inside the wall so keel and tube overlap
    q    = ro / np.sqrt(2)
    keel = np.array([(-q, ri - q), (0, ri - ro * np.sqrt(2)), (q, ri - q), (0, ri - rm)])
    ## what an upper run is cut by where it passes over this one: the channel, room mm more, then the 45 deg point
    way  = np.vstack([arc(ri, -b, b, ri), (x, hl + tr['room']), (0, hl + tr['room'] + x), (-x, hl + tr['room'])])
    ## the tube as a solid rod, with everything straight above its opening: nothing of a tie may be there
    rod  = np.vstack([arc(ro - tr['lap'], -b, b, ri), (x, hl + 60.0), (-x, hl + 60.0)])
    return dict(wall=[wall], air=[air], roof=[roof], keel=[keel], way=[way], rod=[rod])


def arch(tr, apex):
    '''
    What an upper keel is cut by where it passes over this run: the channel under a 45 deg pointed arch with its
    apex at apex mm over the floor, the arch faces running down into the channel until they meet its wall.

    Args:
        tr   (dict):  "track" block of the config: r_in
        apex (float): [mm] height of the point over the floor, at or under the upper tube's outer bottom

    Returns:
        list: one (lateral, height above the floor) contour
    '''
    ri = tr['r_in']
    ## the 45 deg line z = apex - s meets the circle s^2 + (z - ri)^2 = ri^2
    c  = apex - ri
    s1 = (c + np.sqrt(2 * ri ** 2 - c ** 2)) / 2
    a1 = float(np.degrees(np.arctan2(s1, ri - (apex - s1))))
    return [np.vstack([arc(ri, -a1, a1, ri), (0, apex)])]


def crossings(st, tr, near=1.5, apart=50.0):
    '''
    Floor heights apart where the track passes over itself.

    Args:
        st    (dict):  stations with p (n, 3) floor points and s (n,) length
        tr    (dict):  "track" block of the config
        near  (float): [mm] plan distance under which two stations are over each other
        apart (float): [mm] least length between them along the track

    Returns:
        list: (floor heights apart, x, y) at each place, mm
    '''
    p, s = st['p'], st['s']
    d    = np.linalg.norm(p[:, None, :2] - p[None, :, :2], axis=2)
    i, j = np.nonzero((d < near) & (s[None, :] - s[:, None] > apart))
    dz   = np.abs(p[i, 2] - p[j, 2])
    out  = []
    for q in np.unique(np.round(p[i, :2] / 20.0), axis=0):
        k = np.all(np.round(p[i, :2] / 20.0) == q, axis=1)
        m = np.argmin(dz[k])
        out.append((float(dz[k][m]), *(float(c) for c in p[i[k][m], :2])))
    return out


def loft(poly, st, i0, i1):
    '''
    Solid swept by a cross section along stations i0 to i1.

    Args:
        poly (list):  contours (lateral, height above the floor), counterclockwise
        st   (dict):  p (n, 3) floor points and n (n, 3) unit vectors across the track
        i0   (int):   first station
        i1   (int):   last station

    Returns:
        Manifold: the swept solid, flat at both ends
    '''
    i0, i1 = max(i0, 0), min(i1, len(st['p']) - 1)
    mesh = Manifold.extrude(CrossSection(poly, FillRule.Positive), float(i1 - i0), i1 - i0).to_mesh()
    q    = np.array(mesh.vert_properties)[:, :3]
    j    = i0 + np.rint(q[:, 2]).astype(int)
    v    = st['p'][j] + q[:, :1] * st['n'][j] + np.c_[0 * q[:, :2], q[:, 1]]
    return Manifold(Mesh(vert_properties=np.array(v, np.float32), tri_verts=np.array(mesh.tri_verts, np.uint32)))


def sweep(poly, st, i0, i1, chunk):
    '''
    The same over a long run, in overlapping lengths joined afterwards, so the track may
    pass through itself.
    '''
    return Manifold.batch_boolean([loft(poly, st, a, min(a + chunk + 2, i1)) for a in range(i0, i1, chunk)], OpType.Add)


def kept(m, posts, r_post, tr):
    '''
    The posts of the source alone, each cut to its own levels, with its floor and sill
    moved by its lift, at its new place.

    Args:
        m      (Manifold): source piece at its own span, heights scaled
        posts  (list):     post dicts: src (source axis), xy (new axis), z0, z1, cut, and lift with lift_z
        r_post (float):    outer radius of the source posts
        tr     (dict):     "track" block of the config

    Returns:
        Manifold: the posts
    '''
    out = []
    for p in posts:
        lo   = p['z0'] if 'below' in p['cut'] else -50.0
        hi   = p['z1'] if 'above' in p['cut'] else 250.0
        mesh = (m ^ cyl(hi - lo, r_post + tr['skin'], *p['src'], lo)).refine_to_length(tr['fine']).to_mesh()
        v    = np.array(mesh.vert_properties)[:, :3].astype(float)
        if p.get('lift', 0.0):
            a, b, c, e = p['lift_z']
            z = v[:, 2] - p['z0']
            v[:, 2] += p['lift'] * smooth((z - a) / (b - a)) * (1 - smooth((z - c) / (e - c)))
        v[:, :2] += np.array(p['xy']) - np.array(p['src'])
        out.append(Manifold(Mesh(vert_properties=np.array(v, np.float32), tri_verts=np.array(mesh.tri_verts, np.uint32))))
    return union(out)


def sill(tm, xy, z_from):
    '''
    Height of the first surface under z_from at a point in plan.
    '''
    loc = tm.ray.intersects_location(np.array([[xy[0], xy[1], z_from]]), np.array([[0.0, 0.0, -1.0]]), multiple_hits=False)[0]
    if not len(loc):
        raise ValueError('no sill found under the track at a post')
    return float(loc[0, 2])


def blend(p, st, sec, r_post, tr):
    '''
    Tie between a post and the run that passes the tower over or under it: a strut of
    oval section from the post wall to the wall of the tube, on the side that faces
    the post, run together with both into one soft shape (a smooth minimum of the
    three distances). Only what lies outside the tube is kept.

    Args:
        p      (dict):  post: xy, z0, z1, cut, far (stations of the run that passes it)
        st     (dict):  stations of the track
        sec    (dict):  cross sections from sections()
        r_post (float): outer radius of the post
        tr     (dict):  "track" block of the config

    Returns:
        tuple: (Manifold, to be cut by the channel spaces and the towers; direction of the tie from the
               post axis in deg; height of the floor there), or None when the post has all its levels
    '''
    if not p['cut']:
        return None
    side = p['cut'][0]
    tie  = tr['tie']
    ri   = tr['r_in']
    ro   = ri + tr['wall']
    c    = np.array(p['xy'])
    j    = p['far'][np.argmin(np.linalg.norm(st['p'][p['far'], :2] - c, axis=1))]
    run  = np.arange(max(j - tie['reach'], 0), min(j + tie['reach'], len(st['p']) - 1) + 1)
    q    = st['p'][run] + (0, 0, ri)
    out  = np.r_[(st['p'][j, :2] - c) / np.linalg.norm(st['p'][j, :2] - c), 0]
    tan  = np.array((-out[1], out[0], 0))
    zc   = p['z0'] if side == 'below' else p['z1']
    lo, hi = (zc, zc + 200.0) if side == 'below' else (zc - 200.0, zc)
    sg   = 1 if side == 'below' else -1
    ## from just inside the post wall, near the end of the kept half, to the middle of the tube wall facing it
    at   = np.radians(tie['at'][0 if side == 'below' else 1])
    a    = np.r_[c, zc + sg * tie['rise']] + (r_post - tie['embed']) * out
    b    = st['p'][j] + (0, 0, ri) + (ri + tr['wall'] / 2) * (-np.sin(at) * out - np.cos(at) * np.array((0, 0, 1.0)))
    k    = tie['soft']
    seg  = q[1:] - q[:-1]
    sl   = (seg ** 2).sum(axis=1)
    ab   = b - a

    def near(x, y, z):
        ## inside is positive: the soft union of tube, post and strut, tube and post taken lap smaller
        v  = np.array((x, y, z))
        t  = np.clip(((v - q[:-1]) * seg).sum(axis=1) / sl, 0, 1)
        dt = np.sqrt((((v - q[:-1]) - t[:, None] * seg) ** 2).sum(axis=1).min()) - ro + 2 * tr['lap']
        dp = max(np.hypot(x - c[0], y - c[1]) - r_post + tr['lap'], lo - z, z - hi)
        w  = v - a - np.clip((v - a) @ ab / (ab @ ab), 0, 1) * ab
        w  = w - (1 - 1 / tie['wide']) * (w @ tan) * tan
        ds = np.linalg.norm(w) - tie['r']
        return float(k * np.log(np.exp(-dt / k) + np.exp(-dp / k) + np.exp(-ds / k)))

    pad  = tie['r'] * tie['wide'] + 2 * k
    box  = np.r_[np.minimum(a, b) - pad, np.maximum(a, b) + pad]
    g    = Manifold.level_set(near, [float(w) for w in box], tie['mesh']) - loft(sec['rod'], st, run[0], run[-1])
    return g, float(np.degrees(np.arctan2(out[1], out[0]))), float(st['p'][j, 2])


def track(m, piece, posts, pa, u, span, rf):
    '''
    Posts of the source with the swept track between them.

    Args:
        m     (Manifold): source piece at its own span, heights scaled
        piece (dict):     its entry in the "refit" block, with "track"
        posts (list):     post dicts at the new span: xy, src, z0, z1, cut, lift, lift_z
        pa    (ndarray):  first post axis (x, y)
        u     (ndarray):  unit vector from the first post to the second
        span  (float):    new distance between the post axes
        rf    (dict):     "refit" block of the config

    Returns:
        tuple: (Manifold, dict: length, drop, slope deg, tightest radius, clearance to the towers, feet (post
               axis, side, direction deg, height) of the ties, roof (Manifold to cut from the piece once its
               connectors are on))
    '''
    tr, cl = rf['track'], rf['clear']
    r_post = rf['src_od'] / 2
    bore   = rf['src_socket'] / 2
    v      = np.array((-u[1], u[0]))
    sec    = sections(tr)
    st     = stations(piece['track'], span, tr['step'])
    xy     = pa + st['xy'][:, :1] * u + st['xy'][:, 1:] * v
    post   = kept(m, posts, r_post, tr)
    tm     = trimesh.Trimesh(np.array(post.to_mesh().vert_properties)[:, :3], np.array(post.to_mesh().tri_verts), process=False)
    ## one slope from sill to sill, each sill read just inside its post wall
    ends   = []
    for p, order in zip(posts, (1, -1)):
        d = np.linalg.norm(xy - np.array(p['xy']), axis=1)[::order]
        i = np.arange(len(d))[::order][np.argmax(d > r_post - tr['inset']) - 1]
        ends.append((st['s'][i], sill(tm, xy[i], p['z0'] + p['lift_z'][2] + p.get('lift', 0.0))))
    (sa, za), (sb, zb) = ends
    ia, ib = (int(np.argmin(np.abs(st['s'] - q))) for q in (sa, sb))
    z      = za + (zb - za) * (st['s'] - sa) / (sb - sa)
    nrm    = st['nrm'][:, :1] * u + st['nrm'][:, 1:] * v
    st     = dict(p=np.c_[xy, z], n=np.c_[nrm, 0 * z], s=st['s'], rad=st['rad'])
    n      = len(z)
    tube   = sweep(sec['wall'], st, 0, n - 1, tr['chunk'])
    ## spaces kept clear: every channel with room for the marble, the post bores, the towers
    keep   = [sweep(sec['way'], st, 0, n - 1, tr['chunk'])]
    for p in posts:
        c    = np.array(p['xy'])
        keep.append(cyl(300.0, bore, c[0], c[1], -50.0))
        if p['cut']:
            z0, z1 = (-50.0, p['z0']) if p['cut'][0] == 'below' else (p['z1'], 250.0)
            keep.append(cyl(z1 - z0, cl['r'], c[0], c[1], z0))
    ## over a lower run the keel is cut only up to a 45 deg arch under the upper tube, so nothing flat spans the channel
    touch  = [c for c in crossings(st, tr) if c[0] < 2 * tr['r_in'] + 2 * tr['wall'] + tr['room'] + 7.0]
    gaps   = [c[0] for c in touch]
    apex   = min(gaps) - tr['wall'] - tr['skin'] if gaps else None
    kcut   = union([sweep(arch(tr, apex), st, 0, n - 1, tr['chunk'])] + keep[1:]) if gaps else union(keep)
    ## and under the upper run the space down to that arch is filled, as wide as its keel at the top and narrowing
    ## to a point at taper deg (its point lower than the arch at the channel walls): a pointed tunnel,
    ## only where the runs touch
    fill   = None
    if gaps:
        ri, q = tr['r_in'], (tr['r_in'] + tr['wall']) / np.sqrt(2)
        band  = [np.array([(-q, -tr['lap']), (0, -tr['lap'] - q * np.tan(np.radians(tr['taper']))), (q, -tr['lap'])])]
        over  = [np.array([(-ri, apex - ri), (0, apex), (ri, apex - ri), (ri, min(gaps) + 20.0), (-ri, min(gaps) + 20.0)])]
        fill  = (sweep(band, st, 0, n - 1, tr['chunk']) ^ sweep(over, st, 0, n - 1, tr['chunk'])
                 ^ union([cyl(300.0, tr['tunnel'], c[1], c[2], -50.0) for c in touch])) - union(keep[1:])
    keep   = union(keep)
    add, cut, feet, roof = [], [], [], []
    for p, far in zip(posts, (st['s'] > st['s'][-1] / 2, st['s'] < st['s'][-1] / 2)):
        c    = np.array(p['xy'])
        tube = tube - cyl(300.0, bore + tr['lap'], c[0], c[1], -50.0)
        ## the channel runs clean through the post wall
        near = np.flatnonzero(np.linalg.norm(xy - c, axis=1) < r_post + 4)
        cut.append(loft(sec['air'], st, near[0], near[-1]) ^ (cyl(300.0, r_post + tr['skin'] + tr['lap'], c[0], c[1], -50.0) - cyl(302.0, bore - tr['lap'], c[0], c[1], -51.0)))
        if not p['slot_depth'] and 'above' not in p['cut']:
            ## the opening runs to the top: one straight slot as wide as the channel, up through wall, shoulder and plug
            j = near[np.argmin(np.abs(np.linalg.norm(xy[near] - c, axis=1) - r_post))]
            a = np.radians(tr['open'])
            roof.append(slot_cutter(0, r_post + 1, 0, z[j] + tr['r_in'] * (1 + np.cos(a)), p['z1'] + PLUG_LEN, 2 * tr['r_in'] * np.sin(a), PLUG_SLOT_R)
                        .rotate((0, 0, float(np.degrees(np.arctan2(*(xy[j] - c)[::-1]))))).translate((c[0], c[1], 0)))
        else:
            ## the wall goes on above the opening: its 45 deg point is kept through whatever is put on the post afterwards
            roof.append(loft(sec['roof'], st, near[0], near[-1]) ^ cyl(300.0, r_post + tr['skin'] + tr['lap'], c[0], c[1], -50.0))
        p['far'] = np.flatnonzero(far)
        g    = blend(p, st, sec, r_post, tr)
        if g is not None:
            add.append(g[0] - keep)
            feet.append((c, p['cut'][0], g[1], g[2] + tr['r_in']))
    out    = post + tube + union(add) + (sweep(sec['keel'], st, ia, ib, tr['chunk']) - kcut) + (fill if fill is not None else Manifold()) - union(cut)
    far    = [np.linalg.norm(xy[p['far']] - np.array(p['xy']), axis=1).min() - tr['r_in'] - tr['wall'] for p in posts]
    return out, dict(length=round(float(sb - sa), 1), drop=round(float(za - zb), 2), slope=round(float(np.degrees(np.arctan((za - zb) / (sb - sa)))), 2),
                     radius=round(float(st['rad'].min()), 1), clear=[round(float(q), 2) for q in far], gaps=[round(q, 2) for q in gaps],
                     feet=feet, roof=union(roof))


def floor_line(tm, ends, tc):
    '''
    Floor line of a channel between two posts: the cheapest path over the surface that
    faces up, where a step costs its length times 1 + tilt * (1 - nz), so the path
    keeps to the bottom of the channel.

    Args:
        tm   (trimesh.Trimesh): piece
        ends (list): for the start and the end, (xy, z_lo, z_hi): the floor point nearest xy in that height range
        tc   (dict): "trace" in the "track" block of the config

    Returns:
        ndarray: (n, 4) x, y, z and length in plan along the line, one point per mm
    '''
    up   = tm.face_normals[:, 2] > tc['normal']
    fl   = trimesh.Trimesh(*trimesh.remesh.subdivide_to_size(tm.vertices, tm.faces[up], tc['edge']))
    p    = np.array(fl.vertices)
    nz   = np.array(fl.vertex_normals)[:, 2]
    pr   = cKDTree(p).query_pairs(tc['link'], output_type='ndarray')
    w    = np.linalg.norm(p[pr[:, 0]] - p[pr[:, 1]], axis=1) * (1 + tc['tilt'] * (1 - nz[pr].mean(axis=1)))
    g    = coo_matrix((np.r_[w, w], (np.r_[pr[:, 0], pr[:, 1]], np.r_[pr[:, 1], pr[:, 0]])), shape=(len(p), len(p))).tocsr()
    idx  = []
    for xy, z_lo, z_hi in ends:
        d = np.where((p[:, 2] > z_lo) & (p[:, 2] < z_hi) & (nz > 0.95), np.hypot(*(p[:, :2] - xy).T), np.inf)
        idx.append(int(np.argmin(d)))
    dist, pred = dijkstra(g, indices=idx[0], return_predecessors=True)
    if not np.isfinite(dist[idx[1]]):
        raise ValueError('no floor found from one post to the other')
    k    = [idx[1]]
    while k[-1] != idx[0]:
        k.append(pred[k[-1]])
    q    = p[k[::-1]]
    ## one point per mm, the zigzag of the path smoothed out
    s    = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q[:, :2], axis=0), axis=1))]
    q    = np.array([np.interp(np.arange(0, s[-1], 1.0), s, q[:, j]) for j in range(3)]).T
    q    = ndimage.gaussian_filter1d(q, tc['smooth'], axis=0, mode='nearest')
    return np.c_[q, np.r_[0, np.cumsum(np.linalg.norm(np.diff(q[:, :2], axis=0), axis=1))]]


def sills(posts, rigid, tc):
    '''
    Where to look for the two ends of a floor line: just outside each post, in the
    direction of its slot, within the heights of the post less end mm at each end.
    '''
    return [(np.array(p['xy']) + rigid * np.array((np.cos(np.radians(p['slot'])), np.sin(np.radians(p['slot'])))),
             p['z0'] + tc['end'], p['z1'] - tc['end']) for p in posts]


def fit(src, span, dist, rf):
    '''
    Coefficients of the line that follows the floor line of the source, stretched to
    the new span as the other refits are, while turning no tighter than fit.radius
    and keeping the channel fit.gap clear of the radius kept free about each tower.

    Args:
        src  (ndarray): (n, 2) floor line of the source in the frame of its posts
        span (float):   new distance between the post axes
        dist (float):   distance between them in the source
        rf   (dict):    "refit" block of the config

    Returns:
        dict: along and across, rounded to 0.01 mm
    '''
    from refit import span_map
    tr   = rf['track']
    ft   = tr['fit']
    k    = ft['terms']
    tgt  = np.c_[span_map(src[:, 0], rf['rigid'], dist - rf['rigid'], span - dist, rf['blend']), src[:, 1]]
    ## run on to the two post axes, where the line starts and ends
    tgt  = np.vstack([np.linspace((0, 0), tgt[0], 18)[:-1], tgt, np.linspace(tgt[-1], (span, 0), 18)[1:]])
    ln   = np.r_[0, np.cumsum(np.linalg.norm(np.diff(tgt, axis=0), axis=1))]
    t    = ln / ln[-1]
    tt   = np.linspace(0, 1, 2001)
    mid  = (tt > ft['ends']) & (tt < 1 - ft['ends'])
    near = tr['r_in'] + tr['wall'] + rf['clear']['r'] + ft['gap']

    def miss(c, w):
        tk  = dict(along=c[:k], across=c[k:])
        q, d1, d2 = line(tk, span, tt)
        da  = np.hypot(q[mid, 0], q[mid, 1])
        db  = np.hypot(q[mid, 0] - span, q[mid, 1])
        return np.r_[(line(tk, span, t)[0] - tgt).ravel(), w * np.clip(ft['radius'] - bend(d1, d2), 0, None),
                     w * np.clip(near - da, 0, None), w * np.clip(near - db, 0, None)]

    c = least_squares(miss, np.zeros(2 * k), args=(0.0,)).x
    c = least_squares(miss, c, args=(ft['weight'],)).x
    return dict(along=[round(float(q), 2) for q in c[:k]], across=[round(float(q), 2) for q in c[k:]])


def main():
    from refit import load_body, warp, to_tm
    cfg  = load_cfg()
    rf   = cfg['refit']
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fit' , required=True)                                  # imported piece to find the coefficients for
    ap.add_argument('--span', default='long', choices=[k for k in cfg['spans'] if not k.startswith('_')])
    ap.add_argument('--src' , default=out_dirs(cfg)['marbleworks'])           # imported STLs
    a = ap.parse_args()
    pc   = rf['pieces'][a.fit]
    span = cfg['spans'][a.span][pc.get('span', 'centre')]
    P    = cfg['tube_pitch']
    pa, pb = (np.array(p['xy'], float) for p in pc['posts'])
    dist = np.linalg.norm(pb - pa)
    u    = (pb - pa) / dist
    tm   = to_tm(warp(load_body(os.path.join(a.src, a.fit + '.stl')), pa, pb, dist, P / rf['src_pitch'], rf['rigid'], rf['blend']))
    ends = [dict(p, xy=q, z0=p['levels'][0] * P, z1=p['levels'][1] * P) for p, q in zip(pc['posts'], (pa, pb))]
    ln   = floor_line(tm, sills(ends, rf['rigid'], rf['track']['trace']), rf['track']['trace'])
    tk   = fit(np.c_[(ln[:, :2] - pa) @ u, (ln[:, :2] - pa) @ (-u[1], u[0])], span, dist, rf)
    st   = stations(tk, span, rf['track']['step'])
    print(f'"track": {{"along": {tk["along"]}, "across": {tk["across"]}}}')
    print(f'length axis to axis {st["s"][-1]:.1f} mm, tightest turn {st["rad"].min():.1f} mm, across {st["xy"][:, 1].min():.1f} to {st["xy"][:, 1].max():.1f} mm')


if __name__ == '__main__':
    main()
