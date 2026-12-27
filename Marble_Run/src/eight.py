#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Figure of eight ("eight" in config/project.json): a piece of its own, first built for the set's two S
ramps, which stack into an X between two towers (their replacement is whirl.py). The marble goes in at the top of the first tower, out round the second tower
and back, and leaves down through the bottom of the first tower, on one track with no stop on the way.

Both towers are two tubes tall (with eight.short on, or --short, the second is one tube tall, the track
round it moved out so the tube stacked on it fits, and joined to it by a fillet below its top). The first is one post with the inlet floor between its two halves; the
second is a plain tube that the track runs round, its wall the inside wall of the channel there.

The line, seen from above, is a belt round pulleys: an arc on each circle and a straight line from each to
the next. It leaves the first tower's axis straight for "lead" mm, through the wall, so the inlet floor, its
slot and the track are one line there, and then touches a circle of radius r1 that stands on the line of the
towers. One circle of radius r2 is about the second tower, and between them the way out bends round four more ("wave"): it dips toward the line of the
towers, humps away from it, crosses it, and does the same again on the other side, so the marble is turned
left and right all the way. The way back is the way out mirrored in the line of the towers, and the two
cross once, in the middle, and the way back comes into the first tower straight as well. Without "wave"
the line is the two circles and the two straight lines that touch both. The channel is the "refit.track" one (round, always upright, with its keel), falling at one
slope from the upper bore of the first tower to its lower bore. Where the way back passes under the way
out the keel is cut to a round tunnel and the space under the upper run is filled down to it, as on the
trefoil (sweep.tunnels).

First tower axis at (0, 0), second at (span, 0), z = 0 at the bottom of both.

Usage:
    python src/eight.py [--name eight_l] [--out DIR] [--png] [--short] [--test]
    python src/eight.py --short --name eight_short_l --test    # also pieces/figure_eight/test/eight_short_l_entry.stl, the entry alone for a test print
'''
import argparse
import copy
import os
import sys

import numpy as np
import trimesh
from manifold3d import Manifold

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts import cyl, union, add_plug, POST_OD, POST_ID, PLUG_LEN, PLUG_SLOT_R, SOCKET, SHOULDER
from rounds import slot_cutter
from sweep import sections, sweep, loft, tunnels, collar
from drain import inlet, export
import blunt
import entry
from project import load_cfg, piece_dir, prev_dir

R_POST, R_BORE = POST_OD / 2, POST_ID / 2


def chain(pul, ds, p0=(0.0, 0.0), p1=(0.0, 0.0)):
    '''
    Line round a row of circles, as a belt round pulleys: an arc on each and a straight line from each to the
    next, touching both. It starts at p0, which the first circle goes through, and ends at p1, on the last.

    Args:
        pul (list):  the circles in the order met: (x, y, radius, turn), turn +1 to the left, -1 to the right
        ds  (float): [mm] spacing of the points
        p0  (tuple): [mm] where the line starts, on the first circle
        p1  (tuple): [mm] where it ends, on the last

    Returns:
        tuple: (points (m, 2), deg turned on each circle)
    '''
    c   = np.array([q[:2] for q in pul], float)
    r   = np.array([q[2] for q in pul], float)
    sg  = np.array([q[3] for q in pul], float)
    ent, ext = [np.array(p0, float)], []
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
    ext.append(np.array(p1, float))
    xy, wrap = [], []
    for a in range(len(pul)):
        a0 = np.arctan2(*(ent[a] - c[a])[::-1])
        a1 = np.arctan2(*(ext[a] - c[a])[::-1])
        sw = ((a1 - a0) * sg[a]) % (2 * np.pi)
        th = a0 + sg[a] * np.linspace(0, sw, int(sw * r[a] / ds) + 2)
        xy.append((c[a] + r[a] * np.c_[np.cos(th), np.sin(th)])[:-1])
        wrap.append(float(np.degrees(sw)))
        if a < len(pul) - 1:
            run = ent[a + 1] - ext[a]
            xy.append((ext[a] + np.linspace(0, 1, int(np.linalg.norm(run) / ds) + 2)[:, None] * run)[:-1])
    xy.append(ext[-1][None])
    return np.vstack(xy), wrap


def start(e8):
    '''
    The straight start of the line: lead mm from the first tower's axis, through its wall, to where it touches
    the first circle, radius r1, which stands on the line of the towers.

    Args:
        e8 (dict): "eight" block of the config: r1, lead

    Returns:
        tuple: (x of that circle's centre [mm], the point (2,) where the straight start ends)
    '''
    r1, ld = e8['r1'], e8['lead']
    c1     = float(np.hypot(r1, ld))
    return c1, ld * np.array((ld, r1)) / c1


def wave(e8, span):
    '''
    The four circles the way out bends round between the two towers' own: a dip toward the line of the towers
    and a hump away from it before the crossing, and the same turned half round after it.

    Args:
        e8   (dict):  "eight" block of the config: r1, r2, lead, wave (r, top, dip, cross, off)
        span (float): [mm] first tower axis to second

    Returns:
        list: (x, y, radius, turn) of each, in the order met; empty without a "wave" block
    '''
    wv  = e8.get('wave')
    if not wv:
        return []
    r1, r2, r = e8['r1'], e8['r2'], wv['r']
    ph  = np.radians(90.0 - 0.5 * wv['cross'])                               # heading under the line of the towers at the crossing
    ya  = wv['dip'] + r
    ## the dip circles as near their towers as the towers' own circles let them, off mm more
    x1  = start(e8)[0] + np.sqrt((r1 + r) ** 2 - ya ** 2) + wv['off']
    x2  = span - np.sqrt((r2 + r) ** 2 - ya ** 2) - wv['off']
    mid = np.array((0.5 * (x1 + x2), 0.0))
    ## the hump circle touches the straight line through the crossing, its far side at top
    yb  = wv['top'] - r
    l   = (yb + r * np.cos(ph)) / np.sin(ph)
    pb  = mid - l * np.array((np.cos(ph), -np.sin(ph))) - r * np.array((np.sin(ph), np.cos(ph)))
    pc  = 2 * mid - pb
    return [(x1, ya, r, 1), (*pb, r, -1), (*pc, r, 1), (x2, -ya, r, -1)]


def stations(e8, span, step, ds=0.05):
    '''
    Points of the centreline step mm apart: xy, unit vectors along (tg) and across (nrm), length s, the
    tightest turn radius rad, the number of bends and the turns made in all.
    '''
    r1, r2 = e8['r1'], e8['r2']
    c1, p0 = start(e8)
    ## out over the top of the first circle, across, round the second tower; the way back is the mirror of that
    out    = [(c1, 0.0, r1, -1)] + wave(e8, span) + [(span, 0.0, r2, 1)]
    pul    = out + [(x, -y, r, t) for x, y, r, t in out[-2::-1]]
    xy, wrap = chain(pul, ds, p0, p0 * (1, -1))
    ## straight out of the first tower to the first circle, and straight back into it
    if e8['lead'] > 0:
        lead = np.linspace(0, 1, int(e8['lead'] / ds) + 2)[:-1, None] * p0
        xy   = np.vstack([lead, xy, (lead * (1, -1))[::-1]])
    ln     = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    s      = np.arange(0, ln[-1], step)
    p      = np.c_[np.interp(s, ln, xy[:, 0]), np.interp(s, ln, xy[:, 1])]
    d1     = np.gradient(p, s, axis=0)
    tg     = d1 / np.linalg.norm(d1, axis=1)[:, None]
    return dict(xy=p, tg=tg, nrm=np.c_[-tg[:, 1], tg[:, 0]], s=s, rad=min(q[2] for q in pul), bends=len(pul),
                turns=sum(wrap) / 360.0)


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


def build(cfg, span):
    '''
    The whole piece: the first tower with the inlet floor between its halves, the track with its keel, the
    second tower.

    Returns:
        tuple: (Manifold, marbles for the picture, dict of numbers worth reporting)
    '''
    e8, tr, H = cfg['eight'], cfg['refit']['track'], cfg['tube_pitch']
    sh     = e8.get('short', {'on': False})
    ## the second tower one tube tall: the line round it moved out to sh r2, so the tube stacked on it clears the track
    if sh['on']:
        e8 = dict(e8, r2=sh['r2'])
    h2     = H if sh['on'] else 2 * H
    ri, ro = tr['r_in'], tr['r_in'] + tr['wall']
    sec    = sections(tr)
    st     = stations(e8, span, tr['step'])
    xy, s, n = st['xy'], st['s'], len(st['s'])
    da     = np.linalg.norm(xy, axis=1)
    ia     = int(np.argmax(da > R_BORE))
    ib     = n - 1 - int(np.argmax(da[::-1] > R_BORE))
    body, icut, floor, z_w = inlet(e8['inlet'], H, H, ri)
    z      = z_w + (e8['z_out'] - z_w) * (s - s[ia]) / (s[ib] - s[ia])
    pts    = dict(p=np.c_[xy, z], n=np.c_[st['nrm'], 0 * z], s=s)
    i0     = int(np.argmax(da > R_BORE - 3.0))
    i1     = n - 1 - int(np.argmax(da[::-1] > R_BORE + tr['lap']))
    tube   = sweep(sec['wall'], pts, i0, i1, tr['chunk'])
    keel   = sweep(sec['keel'], pts, ia, ib, tr['chunk'])
    bores  = cyl(400, R_BORE, 0, 0, -50) + cyl(400, R_BORE, span, 0, -50)
    ## where the way back passes under the way out: a round tunnel and a fill, as on the trefoil
    kc, fill, gaps = tunnels(pts, tr, n, [bores])
    ## first tower: the inlet half on top, turned to the heading of the line where it leaves the bore; the lower
    ## half an open bore that the way back runs into
    hd     = float(np.degrees(np.arctan2(*st['tg'][ia][::-1])))
    body, icut, floor = (q.rotate((0, 0, hd)) for q in (body, icut, floor))
    low    = cyl(H, R_POST, 0, 0, 0)
    far    = cyl(h2, R_POST, span, 0, 0)
    ## the channel runs clean through the first tower's wall twice, under a 45 deg point; over the upper window
    ## nothing is above, so one straight slot as wide as the channel goes up through wall, shoulder and plug
    ring   = cyl(400, R_POST + tr['skin'] + tr['lap'], 0, 0, -50) - cyl(402, R_BORE - tr['lap'], 0, 0, -51)
    nr     = np.flatnonzero(da < R_POST + 4)
    na, nb = nr[nr < n // 2], nr[nr > n // 2]
    air    = (loft(sec['air'], pts, na[0], na[-1]) + loft(sec['air'], pts, nb[0], nb[-1])) ^ ring
    ang    = np.radians(tr['open'])
    z_sl   = min(z_w + ri * (1 + np.cos(ang)), 2 * H - SHOULDER - tr['lap'])
    slot   = slot_cutter(0, R_POST + 1, 0, z_sl, 2 * H + PLUG_LEN, 2 * ri * np.sin(ang), PLUG_SLOT_R).rotate((0, 0, hd))
    ## a round fillet where the track runs into the first tower, above and below (sweep.collar), the marble's way kept clear
    way    = sweep(sec['way'], pts, 0, n - 1, tr['chunk']) + bores
    reach  = R_POST + tr['collar']['r'] + e8['collar']['run']
    m_a    = int(np.argmax(da > reach))
    m_b    = n - 1 - int(np.argmax(da[::-1] > reach))
    fil    = [fillet(dict(xy=(0.0, 0.0), z0=H, z1=2 * H), pts, 0, m_a, sec, tr, e8['collar']['mesh']),
              fillet(dict(xy=(0.0, 0.0), z0=0.0, z1=H), pts, m_b, n - 1, sec, tr, e8['collar']['mesh'])]
    db     = np.linalg.norm(xy - (span, 0), axis=1)
    sleeve = Manifold()
    if sh['on']:
        ## the track round the short tower runs above its top: a sleeve gap mm outside the stacked tube, from a
        ## collar on the tower top up to the middle of the track's inner wall, under it all the way round
        k2     = np.flatnonzero(db < R_POST + ro + 3.0)
        kc2    = int(np.argmin(db))
        sg     = 1.0 if np.linalg.norm(xy[kc2] + st['nrm'][kc2] - (span, 0)) < db[kc2] else -1.0
        r0, r1 = R_POST + sh['gap'], R_POST + sh['gap'] + sh['sleeve']
        a0, a1 = sh['r2'] - r1, sh['r2'] - r0
        sl     = np.array([(a0, -40.0), (a1, -40.0), (a1, ri), (a0, ri)]) * (sg, 1.0)
        sl     = sl if sg > 0 else sl[::-1]
        zc     = H - sh['collar']
        lip    = r1 - R_POST + 0.5                                             # [mm] height of the 45 deg cone under the collar
        sleeve = (sweep([sl], pts, int(k2.min()), int(k2.max()), tr['chunk']) ^ cyl(200, r1 + 1, span, 0, zc)) \
                 + cyl(sh['collar'], r1, span, 0, zc) + cyl(lip, R_POST - 0.5, span, 0, zc - lip, r2=r1)
    used   = [h for q, h in fil]
    fil    = [q for q, h in fil if q is not None]
    m      = body + low + far + tube + (keel - union(kc + [bores])) + (fill if fill is not None else Manifold()) + sleeve
    if fil:
        m  = m + (union(fil) - way)
    m      = m - icut - cyl(H + 2, R_BORE, 0, 0, -1) - cyl(h2 + 2, R_BORE, span, 0, -1) - air
    if sh['on']:
        m  = m - cyl(400, R_POST + sh['gap'], span, 0, H)
    ## the lower bore ends in a 45 deg cone under the inlet floor, so its ceiling needs no support
    m      = m + floor - cyl(SOCKET + 0.01, R_BORE, 0, 0, H - 0.01) - cyl(R_BORE, R_BORE, 0, 0, H + SOCKET, r2=0.0)
    pc     = type('pc', (), {'late': []})()
    add_plug(pc, 0, 0, 2 * H)
    add_plug(pc, span, 0, h2)
    ## the first tower's plug gap turned into the slot, so the plug is one C
    m      = m + pc.late[0].rotate((0, 0, hd)) + pc.late[1]
    m      = m - slot - cyl(h2 - SHOULDER + 0.01, R_BORE, span, 0, -1)
    part   = sorted(m.decompose(), key=lambda q: -q.volume())
    m      = part[0]
    ## no sharp corners at the slot: the two ends of the first tower's C rounded as seen from above (blunt.py)
    m, shp = blunt.slot_ends(m, (0.0, 0.0), z_sl, 2 * H)
    ## room for the marble: a ball rolled along the floor must touch nothing
    rm     = cfg['marble'] / 2
    t      = np.linspace(0, 2 * np.pi, 25)[:-1]
    ball   = sweep([np.c_[(rm + 0.4) * np.cos(t), rm + 0.6 + (rm + 0.4) * np.sin(t)]], pts, ia + 3, ib - 3, tr['chunk'])
    mk     = [trimesh.creation.icosphere(subdivisions=3, radius=rm).apply_translation((*xy[i], z[i] + rm + 0.3))
              for i in np.linspace(ia + 25, ib - 25, e8['marbles']).astype(int)]
    ## the crossing: where the way out, which starts on the +y side, first comes to the line of the towers
    ic     = ia + int(np.argmax(xy[ia:, 1] <= 0))
    jc     = n // 2 + int(np.argmin(np.linalg.norm(xy[n // 2:] - xy[ic], axis=1)))
    hx     = 2 * abs(np.degrees(np.arctan2(*st['tg'][ic][::-1]))) % 180
    slope  = float(np.arctan((z[ia] - z[ib]) / (s[ib] - s[ia])))
    info   = dict(short=sh['on'], length=round(float(s[ib] - s[ia]), 1), drop=round(float(z[ia] - z[ib]), 1),
                  slope=round(float(np.degrees(np.arctan((z[ia] - z[ib]) / (s[ib] - s[ia])))), 2), radius=st['rad'],
                  bends=st['bends'], turns=round(st['turns'], 2), cross_deg=round(float(min(hx, 180 - hx)), 1), over=round(float(z[ic] - z[jc]), 1), gaps=[round(float(g), 1) for g in gaps],
                  wall_at_tower=round(float(db.min() - ri - R_POST), 2), fillets=used, specks=len(part) - 1,
                  ball_hits_mm3=round(float((m ^ ball).volume()), 2), sharp_mm3=shp, z=[round(float(z[ia]), 1), round(float(z[ib]), 1)])
    ## the way out of the first tower, from its axis (entry.py): the track beside the inlet floor's line, and what a
    ## marble rolled down the middle of that floor and out through the wall touches
    info.update(entry.check(m, xy, st['tg'], z_w, e8['inlet']['rise'], slope, rm))
    return m, mk, info


def render(png, t, mk, info, cfg, span):
    '''
    Picture of the piece with marbles on the track: four views.
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from plinko2 import shots, crop
    ms   = [(t, '#f08a24', False), (trimesh.util.concatenate(mk), '#2c6fbb', False)]
    up   = (0, 0, 1)
    tall = 'first tower two tubes tall, second one tube tall' if info['short'] else 'both towers two tubes tall'
    view = [(((0.5, -1.5, 1.0), up), f'blue: marbles; {tall}, on whatever is below'),
            (((0, 0, 1), (0, 1, 0)), 'from above'),
            (((0, -1, 0.1), up), 'from the front'),
            (((-1.2, -0.9, 0.7), up), 'from the first tower: in at the top, out at the bottom')]
    fig  = plt.figure(figsize=(17, 11.5), facecolor='white')
    for k, (cam, ttl) in enumerate(view):
        ax = fig.add_subplot(2, 2, k + 1)
        ax.imshow(crop(shots(ms, [cam])[0]))
        ax.axis('off')
        ax.set_title(ttl, fontsize=12)
    fig.suptitle(f'{info["name"]}: a wavy figure of eight between two towers {span} apart', fontsize=14, weight='bold')
    fig.text(0.5, 0.012, f"one track, {info['length']:.0f} mm at {info['slope']:.1f} deg: {info['bends']} bends, left and right in turn, {info['turns']:.1f} turns in all; "
             f"tightest turn {info['radius']:.1f} mm; the way out crosses {info['over']:.0f} mm over the way back", ha='center', fontsize=11)
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    fig.savefig(png, dpi=100)
    plt.close(fig)


def main():
    cfg  = load_cfg()
    span = cfg['spans']['long']['fit']
    ap   = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--name', default='eight_l')
    ap.add_argument('--out' , default=None)                                   # default the piece's folder
    ap.add_argument('--png' , action='store_true')                            # picture in the preview folder
    ap.add_argument('--short', action='store_true')                           # second tower one tube tall (eight.short)
    ap.add_argument('--test' , action='store_true')                           # also the entry alone, for a short test print
    a    = ap.parse_args()
    cfg['eight']['short']['on'] = cfg['eight']['short']['on'] or a.short
    m, mk, info = build(cfg, span)
    info['name'] = a.name
    out  = a.out or piece_dir(a.name, cfg)
    os.makedirs(out, exist_ok=True)
    t    = export(m, os.path.join(out, a.name + '.stl'))
    print(f"{a.name}: watertight {t.is_watertight}, bodies {len(t.split(only_watertight=False))}, "
          f"extents {np.round(t.extents, 1).tolist()}, {t.volume / 1000:.1f} cm3")
    print(info)
    from plinko2 import islands, flat_under
    isl  = islands(t)
    print(f'  flatter than 45 deg underneath: {flat_under(t):.0f} mm2; islands: {len(isl)}', [tuple(round(float(q), 1) for q in i) for i in isl[:8]])
    if a.test:
        ## the entry alone: the upper half of the first tower and the track within test r of its axis, on its socket
        H    = cfg['tube_pitch']
        tdir = os.path.join(out, 'test')
        os.makedirs(tdir, exist_ok=True)
        tt   = export((m ^ cyl(H + 60.0, cfg['eight']['test']['r'], 0, 0, H)).translate((0, 0, -H)), os.path.join(tdir, a.name + '_entry.stl'))
        print(f"{a.name}_entry: watertight {tt.is_watertight}, bodies {len(tt.split(only_watertight=False))}, extents {np.round(tt.extents, 1).tolist()}, {tt.volume / 1000:.1f} cm3")
    if a.png:
        prev = prev_dir(a.name, cfg)
        os.makedirs(prev, exist_ok=True)
        png  = os.path.join(prev, a.name + '.png')
        render(png, t, mk, info, cfg, span)
        print('wrote', png)


if __name__ == '__main__':
    main()
