#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Whirl ("whirl" in config/project.json): the set's two S ramps, which stack into an X between two towers,
as one piece. The marble whirls once round the first tower, twice round the second and once more round
the first, as it does on the two ramps, on one track with no stop on the way: in at the top of the first
tower, out down through its bottom.

Both towers are levels tubes tall. The first is one post with the inlet floor in its top tube and an open
bore below; the second is a plain tube. Seen from above the line is a belt round pulleys (arcs joined by
straight lines): out of the first tower's bore straight through its wall, a tight turn back (radius
entry.r), round that tower along its wall, across to the second tower, round it turns times along its
wall, and back the same way mirrored in the line of the towers. Where the track runs along a tower it has no
inside wall: the tower stands in the channel, hug from its axis to the line, and is its inside edge.

Round the second tower the second turn runs under the first with nothing built round it: the track there
grips the tube, on a bracket that grows out of the tube's wall under the channel (grip), and the lower turn
is open to the side. How far the lower turn must be under the upper follows from the bracket (pitch). The
track falls at one slope all the way; what that gives in one turn is less than the pitch on a low piece, and
the rest is one short slide behind the second tower, between the two turns (heights).

First tower axis at (0, 0), second at (span, 0), z = 0 at the bottom of both.

Usage:
    python src/whirl.py [--name whirl_l] [--out DIR] [--png] [--draft]
'''
import argparse
import copy
import os
import sys

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh, CrossSection, FillRule
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts import cyl, union, add_plug, POST_OD, POST_ID, PLUG_LEN, PLUG_SLOT_R, SOCKET, SHOULDER
from rounds import slot_cutter
from sweep import sections, sweep, loft, collar, arc
from drain import inlet, export
from project import load_cfg, piece_dir, prev_dir
import blunt
import entry

R_POST, R_BORE = POST_OD / 2, POST_ID / 2


def belt(pul, p0, p1, ds):
    '''
    Line round a row of circles, as a belt round pulleys: an arc on each and a straight line from each to the
    next, touching both.

    Args:
        pul (list):    the circles in the order met: (x, y, radius, turn, whole turns more), turn +1 to the
                       left, -1 to the right
        p0  (ndarray): where the line comes onto the first circle
        p1  (ndarray): where it leaves the last
        ds  (float):   [mm] spacing of the points

    Returns:
        tuple: (points (m, 2), deg turned on each circle, (first, last) point index of each arc)
    '''
    c   = np.array([q[:2] for q in pul], float)
    r   = np.array([q[2] for q in pul], float)
    sg  = np.array([q[3] for q in pul], float)
    ent, ext = [np.asarray(p0, float)], []
    for a in range(len(pul) - 1):
        d  = c[a + 1] - c[a]
        u  = d / np.linalg.norm(d)
        ## a line that touches both: along its normal nv the centres are the signed radii apart
        k  = (sg[a + 1] * r[a + 1] - sg[a] * r[a]) / np.linalg.norm(d)
        if abs(k) > 1:
            raise ValueError(f'circles {a} and {a + 1} of the line overlap: centres {np.linalg.norm(d):.2f} apart')
        nv = k * u + np.sqrt(1 - k * k) * np.array((-u[1], u[0]))
        ext.append(c[a] - sg[a] * r[a] * nv)
        ent.append(c[a + 1] - sg[a + 1] * r[a + 1] * nv)
    ext.append(np.asarray(p1, float))
    xy, wrap, span, m = [], [], [], 0
    for a in range(len(pul)):
        a0 = np.arctan2(*(ent[a] - c[a])[::-1])
        a1 = np.arctan2(*(ext[a] - c[a])[::-1])
        sw = ((a1 - a0) * sg[a]) % (2 * np.pi) + 2 * np.pi * pul[a][4]
        th = a0 + sg[a] * np.linspace(0, sw, int(sw * r[a] / ds) + 2)
        xy.append((c[a] + r[a] * np.c_[np.cos(th), np.sin(th)])[:-1])
        wrap.append(float(np.degrees(sw)))
        span.append((m, m + len(xy[-1])))
        m += len(xy[-1])
        if a < len(pul) - 1:
            run = ent[a + 1] - ext[a]
            xy.append((ext[a] + np.linspace(0, 1, int(np.linalg.norm(run) / ds) + 2)[:, None] * run)[:-1])
            m += len(xy[-1])
    xy.append(ext[-1][None])
    return np.vstack(xy), wrap, span


def stations(wh, span, step, ds=0.05):
    '''
    Points of the centreline step mm apart, from the first tower's axis out and back to it.

    Args:
        wh   (dict):  "whirl" block of the config: hug, turns, entry (lead, heading, r)
        span (float): [mm] first tower axis to second
        step (float): [mm] spacing of the stations
        ds   (float): [mm] spacing the line is drawn at

    Returns:
        dict: xy, tg, nrm (unit vectors along and across), s, rad (tightest turn), wrap (deg on each circle),
              arcs ((first, last) s on each circle), helix (that of the second tower's circle), turns in all
    '''
    en  = wh['entry']
    h0  = np.radians(en['heading'])
    hd  = np.array((np.cos(h0), np.sin(h0)))
    ## out of the bore straight through the wall, then a right turn of radius entry r
    p0  = en['lead'] * hd
    ce  = p0 + en['r'] * np.array((hd[1], -hd[0]))
    out = [(*ce, en['r'], -1, 0), (0.0, 0.0, wh['hug'], -1, 0), (span, 0.0, wh['hug'], 1, wh['turns'] - 1)]
    pul = out + [(x, -y, r, t, 0) for x, y, r, t, _ in out[-2::-1]]
    xy, wrap, rng = belt(pul, p0, p0 * (1, -1), ds)
    lead = np.linspace(0, 1, int(en['lead'] / ds) + 2)[:-1, None] * p0
    xy  = np.vstack([lead, xy, (lead * (1, -1))[::-1]])
    ln  = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    s   = np.arange(0, ln[-1], step)
    p   = np.c_[np.interp(s, ln, xy[:, 0]), np.interp(s, ln, xy[:, 1])]
    d1  = np.gradient(p, s, axis=0)
    tg  = d1 / np.linalg.norm(d1, axis=1)[:, None]
    arcs = [tuple(float(ln[len(lead) + k]) for k in (a, b - 1)) for a, b in rng]
    return dict(xy=p, tg=tg, nrm=np.c_[-tg[:, 1], tg[:, 0]], s=s, rad=min(q[2] for q in pul), wrap=wrap, arcs=arcs, helix=arcs[2],
                turns=sum(wrap) / 360.0)


def heights(st, wh, pitch, ia, ib, z_in, z_out):
    '''
    Floor height at each station: one slope from the first tower's upper bore to its lower one, and one short
    slide. The second turn round the second tower has to run pitch mm under the first; what the slope gives
    in one turn falls short of that when the piece is low, and the slide makes up the rest: a smooth step slide
    mm long in the middle of that tower's circle, the stretch that has no track over or under it.

    Args:
        st     (dict):  stations with s, helix
        wh     (dict):  "whirl" block of the config: hug, slide
        pitch  (float): [mm] floor to floor where the second turn runs under the first
        ia, ib (int):   stations at the bore wall of the first tower, way out and way back
        z_in   (float): [mm] floor at ia
        z_out  (float): [mm] floor at ib

    Returns:
        tuple: (z (n,), slope [deg], height of the slide [mm], steepest of the slide [deg])
    '''
    s      = st['s']
    turn   = 2 * np.pi * wh['hug']
    tot    = s[ib] - s[ia]
    drop   = z_in - z_out
    g      = (drop - pitch) / (tot - turn)
    step   = pitch - g * turn
    if step <= 0:
        g, step = drop / tot, 0.0
    u      = np.clip((s - 0.5 * sum(st['helix'])) / wh['slide'] + 0.5, 0, 1)
    z      = z_in - g * (s - s[ia]) - step * u * u * (3 - 2 * u)
    return z, float(np.degrees(np.arctan(g))), float(step), float(np.degrees(np.arctan(g + 1.5 * step / wh['slide'])))


def under(pts, un):
    '''
    Where a later stretch of the track runs under an earlier one, close.

    Args:
        pts (dict): stations with p (n, 3) floor points, s
        un  (dict): "under" block: off, apart, most, core

    Returns:
        dict: lower (first, last station), upper (first, last), core (first, last lower station with the upper
              run straight above), gap (least, most floor to floor), off (most apart seen from above)
    '''
    p, s   = pts['p'], pts['s']
    tree   = cKDTree(p[:, :2])
    up     = np.full(len(s), -1)
    for j, near in enumerate(tree.query_ball_point(p[:, :2], un['off'])):
        ## the nearest station seen from above among those well before this one and not far above it
        c = [i for i in near if s[j] - s[i] > un['apart'] and p[i, 2] - p[j, 2] < un['most']]
        if c:
            up[j] = c[int(np.argmin(np.linalg.norm(p[c, :2] - p[j, :2], axis=1)))]
    low    = np.flatnonzero(up >= 0)
    if not len(low):
        return dict(lower=None)
    if np.any(np.diff(low) > 1):
        raise ValueError('the track runs under itself in more than one stretch')
    off    = np.linalg.norm(p[up[low], :2] - p[low, :2], axis=1)
    core   = low[off < un['core']]
    gap    = p[up[low], 2] - p[low, 2]
    return dict(lower=(int(low[0]), int(low[-1])), upper=(int(up[low].min()), int(up[low].max())), core=(int(core[0]), int(core[-1])),
                gap=(round(float(gap.min()), 2), round(float(gap.max()), 2)), off=round(float(off.max()), 1))


def shallow(poly, st, i0, i1, c, r0, f):
    '''
    sweep.loft with all of the cross section that is further than r0 from the point c brought in toward that
    distance, by the factor each station has: a keel that runs out into the tube along the track.

    Args:
        poly   (list):    contours (lateral, height above the floor), counterclockwise
        st     (dict):    p (n, 3) floor points and n (n, 3) unit vectors across the track
        i0, i1 (int):     first and last station
        c      (tuple):   (lateral, height) of the tube's axis
        r0     (float):   [mm] distance from c the section is brought in to
        f      (ndarray): (i1 - i0 + 1,) factor at each station, 1 for the section as it is

    Returns:
        Manifold
    '''
    mesh = Manifold.extrude(CrossSection(poly, FillRule.Positive), float(i1 - i0), i1 - i0).to_mesh()
    q    = np.array(mesh.vert_properties)[:, :3]
    k    = np.rint(q[:, 2]).astype(int)
    d    = q[:, :2] - c
    r    = np.linalg.norm(d, axis=1)
    d    = d * (np.where(r > r0, r0 + (r - r0) * np.asarray(f)[k], r) / np.maximum(r, 1e-9))[:, None]
    v    = st['p'][i0 + k] + (c[0] + d[:, :1]) * st['n'][i0 + k] + np.c_[0 * d, c[1] + d[:, 1]]
    return Manifold(Mesh(vert_properties=np.array(v, np.float32), tri_verts=np.array(mesh.tri_verts, np.uint32)))


def grip_section(tr, gp, hug):
    '''
    Cross section of the bracket a track that runs along a tower grips it with: all that is under the tube
    from the tower's wall out to the line that leaves the wall leaning angle deg and touches the tube's far
    side, closed inside the tube's wall and inset mm inside the tower's.

    Args:
        tr  (dict):  "track" block of the config: r_in, wall
        gp  (dict):  "grip" block: angle, inset
        hug (float): [mm] tower axis to the line of the track

    Returns:
        tuple: ((m, 2) contour, (toward the tower, height over the floor), counterclockwise; index of its first
                point on the tube)
    '''
    ri, ro = tr['r_in'], tr['r_in'] + tr['wall']
    rm     = ri + tr['wall'] / 2
    th     = np.radians(gp['angle'])
    ua, ha = -ro * np.sin(th), ri - ro * np.cos(th)
    uw     = hug - R_POST + gp['inset']
    head   = [(ua, ha), (uw, ha - (uw - ua) / np.tan(th))]
    ## the tube from the tower round under to its far side; where the tower stands inside the tube, from the tower's wall
    if uw >= rm:
        head.append((uw, ri))
    a      = np.radians(np.linspace(90.0 if uw >= rm else np.degrees(np.arcsin(uw / rm)), -gp['angle'], 30))
    return np.vstack([head, np.c_[rm * np.sin(a), ri - rm * np.cos(a)]]), len(head)


def grip_pitch(tr, gp, rb):
    '''
    Floor to floor where one turn runs under another that grips the tower: the underside of the upper turn's
    bracket clear mm from a marble of radius rb at rest in the middle of the lower channel.
    '''
    ri, ro = tr['r_in'], tr['r_in'] + tr['wall']
    th     = np.radians(gp['angle'])
    m      = 1 / np.tan(th)
    return float(rb + m * ro * np.sin(th) - (ri - ro * np.cos(th)) + (rb + gp['clear']) * np.hypot(1.0, m))


def grip(pts, tr, gp, k0, k1, centre, hug, runs):
    '''
    The bracket under the track from station k0 to k1, where it runs along a tower: the grip section swept along
    it. At each end, where the track leaves the tower, the bracket runs out as a cone about the point of the
    wall there, leaning as the bracket does, flat on top at the height the bracket meets the tube's far side and
    round at its rim, kept to what is under the straight track or between it and the tower: a web that ends
    round, with no end face.

    Args:
        pts    (dict):  stations with p, n
        tr     (dict):  "track" block of the config: r_in, wall, chunk
        gp     (dict):  "grip" block: angle, inset, cap, rim, run
        k0, k1 (int):   first and last station along the tower
        centre (tuple): (x, y) of the tower's axis
        hug    (float): [mm] tower axis to the line of the track
        runs   (tuple): stations of straight track before k0 and after k1; the bracket runs out under them, gp run
                        stations at most

    Returns:
        Manifold
    '''
    p, nv  = pts['p'], pts['n']
    ri     = tr['r_in']
    sec, ka = grip_section(tr, gp, hug)
    uw     = float(sec[1, 0])
    ## the tower is to the left of the track (+ across) or to its right
    km     = (k0 + k1) // 2
    sd     = float(np.sign((np.asarray(centre) - p[km, :2]) @ nv[km, :2]))
    turn   = lambda q: q * (sd, 1.0) if sd > 0 else (q * (sd, 1.0))[::-1]
    body   = sweep([turn(sec)], pts, k0, k1, tr['chunk'])
    ## the cone, as (distance from the point of the wall, height over the floor): up the leaning line, round the
    ## rim (radius rim), back along the flat top
    (ua, ha), hb = sec[0], float(sec[1, 1])
    th     = np.radians(gp['angle'])
    e1     = -np.array((np.sin(th), np.cos(th)))
    e2     = np.array((-1.0, 0.0))
    half   = 0.5 * np.arccos(e1 @ e2)
    kk     = np.array((uw - ua, ha))
    cc     = kk + (e1 + e2) / np.linalg.norm(e1 + e2) * gp['rim'] / np.sin(half)
    a0     = np.arctan2(*(kk + e1 * gp['rim'] / np.tan(half) - cc)[::-1])
    a      = np.linspace(a0, np.pi / 2, 16)
    cone   = Manifold.revolve(CrossSection([np.vstack([(0.0, hb), cc + gp['rim'] * np.c_[np.cos(a), np.sin(a)], (0.0, ha)])], FillRule.Positive), gp['cap'])
    ## what may be filled: under the tube, from its far side in to just short of the tower's axis, as far as the
    ## track is straight
    room   = turn(np.vstack([sec[0], (ua, -80.0), (hug - 0.5, -80.0), (hug - 0.5, ri), (min(uw, float(sec[ka, 0])), ri), sec[ka:]]))
    n      = len(p) - 1
    ends   = []
    for k, sg, straight in ((k0, -1, runs[0]), (k1, 1, runs[1])):
        a, b = sorted((k - 2 * sg, k + sg * min(straight, gp['run'])))
        cap  = cone.translate(tuple(p[k] + sd * uw * nv[k])) ^ sweep([room], pts, max(a, 0), min(b, n), tr['chunk'])
        ends.append(max(cap.decompose(), key=lambda q: q.volume()))
    return body + ends[0] + ends[1]


def fillet(p, pts, i0, i1, sec, tr, tries):
    '''
    sweep.collar, meshed at the configured spacing or, where that mesh does not close (marching cubes can
    leave two sheets touching), at the next of tries; specks dropped.

    Returns:
        tuple: (Manifold or None, mesh spacing used [mm])
    '''
    for h in [tr['collar']['mesh']] + list(tries):
        t2 = copy.deepcopy(tr)
        t2['collar']['mesh'] = h
        q  = collar(p, pts, i0, i1, sec, R_POST, t2)
        if str(q.status()).endswith('NoError') and not q.is_empty():
            return max(q.decompose(), key=lambda c: c.volume()), h
    return None, 0.0


def build(cfg, span, draft=False):
    '''
    The whole piece: the first tower with the inlet floor in its top tube, the track with its keel, the
    second tower, and the bracket the two turns round it grip it with.

    Args:
        cfg   (dict):  project config
        span  (float): [mm] first tower axis to second
        draft (bool):  leave out the fillets at the first tower

    Returns:
        tuple: (Manifold, marbles for the picture, dict of numbers worth reporting)
    '''
    wh, H  = cfg['whirl'], cfg['tube_pitch']
    tr     = copy.deepcopy(cfg['refit']['track'])
    tr['collar']['r'] = wh['collar']['r']
    ri, ro = tr['r_in'], tr['r_in'] + tr['wall']
    top    = wh['levels'] * H
    sec    = sections(tr)
    st     = stations(wh, span, tr['step'])
    xy, s, n = st['xy'], st['s'], len(st['s'])
    da     = np.linalg.norm(xy, axis=1)
    ia     = int(np.argmax(da > R_BORE))
    ib     = n - 1 - int(np.argmax(da[::-1] > R_BORE))
    body, icut, floor, z_w = inlet(wh['inlet'], H, top - H, ri)
    pitch  = grip_pitch(tr, wh['grip'], cfg['marble'] / 2)
    z, slope, step, steep = heights(st, wh, pitch, ia, ib, z_w, wh['z_out'])
    pts    = dict(p=np.c_[xy, z], n=np.c_[st['nrm'], 0 * z], s=s)
    i0     = int(np.argmax(da > R_BORE - 3.0))
    i1     = n - 1 - int(np.argmax(da[::-1] > R_BORE + tr['lap']))
    tube   = sweep(sec['wall'], pts, i0, i1, tr['chunk'])
    bores  = cyl(400, R_BORE, 0, 0, -50) + cyl(400, R_BORE, span, 0, -50)
    ## along both towers the track grips the tube and has no keel: nothing can stand under a turn that has another
    ## under it. The run that comes in to the second tower passes over the second turn: there its keel is shallower,
    ## clear of that turn's rim, and runs on into the bracket
    at     = lambda q: int(np.argmin(np.abs(s - q)))
    arcs   = [(at(a), at(b)) for a, b in st['arcs']]
    (h1a, h1b), (k0, k1), (h3a, h3b) = arcs[1], arcs[2], arcs[3]
    gp     = wh['grip']
    kl     = gp['keel']
    dt     = np.linalg.norm(xy - (span, 0.0), axis=1) - wh['hug']
    ## shallow from where the run is kl at mm outside the turn below, and it gets there evenly over kl over mm of
    ## track: slower than the track falls, so the keel's underside goes down all the way and nothing starts in the air
    kb     = k0 - int(np.argmax(dt[k0::-1] > kl['at']))
    ka     = kb - int(round(kl['over'] / tr['step']))
    f      = kl['low'] + (1 - kl['low']) * np.clip((s[kb] - s[ka:k0 + 3]) / kl['over'], 0, 1)
    ## each keel runs out into the tube over kl fade stations under the bracket it meets, so none ends in a face
    nf     = kl['fade']
    ramp   = lambda m: (lambda u: u * u * (3 - 2 * u))(np.linspace(0.0, 1.0, m + 1))
    def run(i0, i1, f_in=None, f_out=None, mid=None):
        g = np.ones(i1 - i0 + 1) if mid is None else np.asarray(mid, float)
        j0, j1 = i0, i1
        if f_in is not None:
            g, j0 = np.r_[f_in * ramp(nf)[:-1], g], i0 - nf
        if f_out is not None:
            g, j1 = np.r_[g, f_out * ramp(nf)[::-1][1:]], i1 + nf
        return shallow(sec['keel'], pts, j0, j1, (0.0, ri), ro - tr['lap'], g)
    keel   = (run(ia, h1a, f_out=1.0) + run(h1b, ka, f_in=1.0) + run(ka, k0, f_out=kl['low'], mid=f[:k0 - ka + 1])
              + run(k1, h3a, f_in=1.0, f_out=1.0) + run(h3b, ib, f_in=1.0))
    sk     = under(pts, wh['under'])
    ## the brackets run out under the straight track either side of each stretch, as far as it is straight
    lead   = lambda i, j: max(abs(arcs[j][0 if j > i else 1] - arcs[i][1 if j > i else 0]) - 1, 2)
    hold   = (grip(pts, tr, gp, h1a, h1b, (0.0, 0.0), wh['hug'], (lead(1, 0), lead(1, 2)))
              + grip(pts, tr, gp, k0, k1, (span, 0.0), wh['hug'], (lead(2, 1), lead(2, 3)))
              + grip(pts, tr, gp, h3a, h3b, (0.0, 0.0), wh['hug'], (lead(3, 2), lead(3, 4))))
    ## first tower: the inlet tube on top, turned to the heading of the line where it leaves the bore; below it an
    ## open bore that the way back runs into
    hd     = float(np.degrees(np.arctan2(*st['tg'][ia][::-1])))
    body, icut, floor = (q.rotate((0, 0, hd)) for q in (body, icut, floor))
    low    = cyl(top - H, R_POST, 0, 0, 0)
    far    = cyl(top, R_POST, span, 0, 0)
    ## the channel runs clean through the first tower's wall twice, under a 45 deg point; over the upper window
    ## nothing is above, so one straight slot as wide as the channel goes up through wall, shoulder and plug
    ring_  = cyl(400, R_POST + tr['skin'] + tr['lap'], 0, 0, -50) - cyl(402, R_BORE - tr['lap'], 0, 0, -51)
    nr     = np.flatnonzero(da < R_POST + 4)
    na, nb = nr[nr < n // 2], nr[nr > n // 2]
    air    = (loft(sec['air'], pts, na[0], na[-1]) + loft(sec['air'], pts, nb[0], nb[-1])) ^ ring_
    ang    = np.radians(tr['open'])
    z_sl   = min(z_w + ri * (1 + np.cos(ang)), top - SHOULDER - tr['lap'])
    slot   = slot_cutter(0, R_POST + 1, 0, z_sl, top + PLUG_LEN, 2 * ri * np.sin(ang), PLUG_SLOT_R).rotate((0, 0, hd))
    way    = sweep(sec['way'], pts, 0, n - 1, tr['chunk']) + bores
    used, fil = [], []
    if not draft:
        ## a round fillet where the track runs into the first tower, above and below (sweep.collar), the marble's way kept clear
        reach  = R_POST + tr['collar']['r'] + wh['collar']['run']
        m_a    = int(np.argmax(da > reach))
        m_b    = n - 1 - int(np.argmax(da[::-1] > reach))
        fil    = [fillet(dict(xy=(0.0, 0.0), z0=top - H, z1=top), pts, 0, m_a, sec, tr, wh['collar']['mesh']),
                  fillet(dict(xy=(0.0, 0.0), z0=0.0, z1=H), pts, m_b, n - 1, sec, tr, wh['collar']['mesh'])]
        used   = [h for q, h in fil]
        fil    = [q for q, h in fil if q is not None]
    m      = body + low + far + tube + (keel - bores) + hold
    if fil:
        m  = m + (union(fil) - way)
    m      = m - icut - cyl(top - H + 2, R_BORE, 0, 0, -1) - cyl(top + 2, R_BORE, span, 0, -1) - air
    ## the lower bore ends in a 45 deg cone under the inlet floor, so its ceiling needs no support
    m      = m + floor - cyl(SOCKET + 0.01, R_BORE, 0, 0, top - H - 0.01) - cyl(R_BORE, R_BORE, 0, 0, top - H + SOCKET, r2=0.0)
    pc     = type('pc', (), {'late': []})()
    add_plug(pc, 0, 0, top)
    add_plug(pc, span, 0, top)
    ## the first tower's plug gap turned into the slot, so the plug is one C
    m      = m + pc.late[0].rotate((0, 0, hd)) + pc.late[1]
    m      = m - slot - cyl(top - SHOULDER + 0.01, R_BORE, span, 0, -1)
    part   = sorted(m.decompose(), key=lambda q: -q.volume())
    m      = part[0]
    ## no sharp corners at the slot: the two ends of the first tower's C rounded as seen from above (blunt.py)
    m, shp = blunt.slot_ends(m, (0.0, 0.0), z_sl, top)
    ## room for the marble: a ball rolled along the floor must touch nothing
    rm     = cfg['marble'] / 2
    t      = np.linspace(0, 2 * np.pi, 25)[:-1]
    ball   = sweep([np.c_[(rm + 0.4) * np.cos(t), rm + 0.6 + (rm + 0.4) * np.sin(t)]], pts, ia + 3, ib - 3, tr['chunk'])
    hit    = m ^ ball
    mk     = [trimesh.creation.icosphere(subdivisions=3, radius=rm).apply_translation((*xy[i], z[i] + rm + 0.3))
              for i in np.linspace(ia + 25, ib - 25, wh['marbles']).astype(int)]
    db     = np.linalg.norm(xy - (span, 0), axis=1)
    ## how far round the first tower the track goes, from where it is clear of the wall to where it leaves for the second
    k1     = np.flatnonzero((da > R_POST) & (s <= st['arcs'][1][1]))
    about  = float(np.degrees(abs(np.ptp(np.unwrap(np.arctan2(xy[k1, 1], xy[k1, 0]))))))
    info   = dict(length=round(float(s[ib] - s[ia]), 1), drop=round(float(z[ia] - z[ib]), 1), slope=round(slope, 2), slide=round(step, 1), slide_deg=round(steep, 1),
                  radius=st['rad'], turns=round(st['turns'], 2), wraps=[round(w) for w in st['wrap']], round_first=round(about), round_second=round(st['wrap'][2]), pitch=round(pitch, 2), under=sk,
                  marble_to_tube=round(float(db.min() - R_POST - rm), 2), fillets=used, specks=len(part) - 1,
                  ball_hits_mm3=round(float(hit.volume()), 2), ball_hits_at=[[round(float(q), 1) for q in c.bounding_box()[:3]] for c in hit.decompose()][:6],
                  sharp_mm3=shp, z=[round(float(z[ia]), 1), round(float(z[ib]), 1)])
    ## the way out of the first tower, from its axis (entry.py): the track beside the inlet floor's line, and what a
    ## marble rolled down the middle of that floor and out through the wall touches
    info.update(entry.check(m, xy, st['tg'], z_w, wh['inlet']['rise'], float(np.radians(slope)), rm))
    return m, mk, info


def render(png, t, mk, info, cfg, span):
    '''
    Picture of the piece with marbles on the track: the whole, from above, the first tower, and the second
    tower from outside with its two turns.
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from plinko2 import shots, crop
    ms   = [(t, '#f08a24', False), (trimesh.util.concatenate(mk), '#2c6fbb', False)]
    up   = (0, 0, 1)
    zw   = float(np.mean(info['z'])) + info['pitch'] / 2
    view = [(((0.5, -1.5, 1.0), up), f"blue: marbles; both towers {cfg['whirl']['levels']} tubes tall, on whatever is below"),
            (((0, 0, 1), (0, 1, 0)), 'from above'),
            (((-1.2, -0.9, 0.7), up), 'from the first tower: out at the top, once round, and back in at the bottom'),
            (((1.0, -0.4, 0.5), up, (span, 0.0, zw - 4.0), 58.0), 'the second tower from outside: the track grips the tube, the second turn under the first')]
    fig  = plt.figure(figsize=(17, 12.5), facecolor='white')
    for k, (cam, ttl) in enumerate(view):
        ax = fig.add_subplot(2, 2, k + 1)
        ax.imshow(crop(shots(ms, [cam])[0]))
        ax.axis('off')
        ax.set_title(ttl, fontsize=12)
    fig.suptitle(f'whirl_l: the two S ramps as one piece, once, twice and once round two towers {span} apart', fontsize=14, weight='bold')
    fig.text(0.5, 0.012, f"one track, {info['length']:.0f} mm: {info['round_first']} deg round the first tower, {info['round_second']} round the second, "
             f"{info['round_first']} round the first; {info['slope']:.1f} deg all the way, and a slide of {info['slide']:.0f} mm behind the second tower; "
             f"tightest turn {info['radius']:.0f} mm", ha='center', fontsize=11)
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    fig.savefig(png, dpi=100)
    plt.close(fig)


def main():
    cfg  = load_cfg()
    span = cfg['spans']['long']['fit']
    ap   = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--name' , default='whirl_l')
    ap.add_argument('--out'  , default=None)                                  # default the piece's folder
    ap.add_argument('--png'  , action='store_true')                           # picture in the preview folder
    ap.add_argument('--draft', action='store_true')                           # no fillets at the first tower
    a    = ap.parse_args()
    m, mk, info = build(cfg, span, a.draft)
    out  = a.out or piece_dir(a.name, cfg)
    os.makedirs(out, exist_ok=True)
    t    = export(m, os.path.join(out, a.name + '.stl'))
    print(f"{a.name}: watertight {t.is_watertight}, bodies {len(t.split(only_watertight=False))}, "
          f"extents {np.round(t.extents, 1).tolist()}, {t.volume / 1000:.1f} cm3")
    print(info)
    from plinko2 import islands, flat_under
    isl  = islands(t)
    print(f'  flatter than 45 deg underneath: {flat_under(t):.0f} mm2; islands: {len(isl)}', [tuple(round(float(q), 1) for q in i) for i in isl[:8]])
    if a.png:
        prev = a.out or prev_dir(a.name, cfg)
        os.makedirs(prev, exist_ok=True)
        png  = os.path.join(prev, a.name + '.png')
        render(png, t, mk, info, cfg, span)
        print('wrote', png)


if __name__ == '__main__':
    main()
