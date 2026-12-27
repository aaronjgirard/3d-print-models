## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''Epicycles from post to post: z = 46.4 e^{it} + 60 e^{-7it/3} - 14 e^{-11it/3}, t from 0 to 3 pi.

The track leaves the inlet post's axis straight for LEAD mm, through the wall, and one arc brings it onto the
curve JOIN mm along it (formula_trio.lead_in); the inlet floor is the trough of drain.inlet, pointing the same way,
and over the channel the inlet post is open all the way up, through its plug, whose gap faces that way too. The
track comes into the outlet post the same way, straight, and that post is open all the way up as well. The inlet
post is its top TALL levels only: it goes on a stack of tubes, with GAP mm of room round them.'''
import numpy as np
from manifold3d import Manifold, OpType
import json
import formula_trio as c, formula_check as check, stairs
import entry, blunt
from parts import PLUG_LEN, SHOULDER, SOCKET
from formula_trio import cyl, union, ev, sweep, sec, PITCH, POST_ID, POST_OD

A, B, C, K, N = 46.4, 60.0, -14.0, -11, 3   # N: level of the inlet, in tubes
P = -7                                    # second wheel turns P/3 times as fast
BRIDGE  = 14.2                            # [mm] inlet floor over the top of its socket, as on the eight, whirl, loop and trefoil_l: room for a 45 deg cone under the floor
HI, LO = (N - 1) * PITCH + SOCKET + BRIDGE, 17.2   # inlet and outlet sills
PILLARS = False                           # built-in pillars and bed frame; off: slicer trees only
STAIRS  = True                            # keel underside in flat landings, one tree tip each (stairs.py)
LEAD, JOIN = 16.0, 40.0                   # [mm] straight start from the inlet post's axis; where its arc touches the curve
RISE    = 10.0                            # [mm] rise of the inlet floor to the back, as on the whirl and the eight
TALL    = 1                               # [tubes] the inlet post itself: the top TALL of the N levels, on a stack of N - TALL tubes
GAP     = 0.5                             # [mm] room round the tubes stacked under the inlet post, as round the eight's short tower
ROUND   = 0.9                             # [mm] radius on the ends of each post's C, where its slot cuts wall, shoulder and plug
R = A + B + C                             # posts at (+R, 0) in and (-R, 0) out

def xy(n=20000):
    t = np.linspace(0, 3 * np.pi, n)
    z = A * np.exp(1j * t) + B * np.exp(1j * P * t / 3) + C * np.exp(1j * K * t / 3)
    return np.c_[z.real, z.imag]

def stations():
    p = xy()
    arc = None
    if LEAD > 0:
        p, *arc = c.lead_in(p, LEAD, JOIN)
        ## into the outlet post the same way: straight through its wall
        p = c.lead_in(p[::-1], LEAD, JOIN)[0][::-1]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    q = np.arange(0, s[-1], 1.0)
    p = np.c_[np.interp(q, s, p[:, 0]), np.interp(q, s, p[:, 1])]
    d = np.gradient(p, axis=0); d /= np.linalg.norm(d, axis=1)[:, None]
    a, b = POST_ID / 2, q[-1] - POST_ID / 2
    z = HI + (LO - HI) * np.clip((q - a) / (b - a), 0, 1)
    d1 = np.gradient(p, axis=0)
    return dict(p=np.c_[p, z], n=np.c_[-d[:, 1], d[:, 0], 0 * z], s=q,
                rad=c.sweep.bend(d1, np.gradient(d1, axis=0)),
                slope=np.degrees(np.arctan((HI - LO) / (b - a))), L=b - a, arc=arc)

def slots():
    '''Each post's slot: x of the post, from 1 mm under the slot's bottom (formula_trio.slot_open) to over the plug's top.'''
    up = c.tr['r_in'] * (1 + np.cos(np.radians(c.tr['open'])))
    zb = lambda z, top: min(z + up, top - SHOULDER - c.tr['lap']) - 1.0
    return [(R, zb(HI, N * PITCH), N * PITCH + PLUG_LEN + 0.2), (-R, zb(LO, PITCH), PITCH + PLUG_LEN + 0.2)]

def pillars(st, step=58.0):
    '''Feet under the track only where nothing runs below: 18 mm clear in plan of lower runs and posts.'''
    p = st['p']; s = st['s']
    ok = []
    for i in range(0, len(p), 2):
        low = p[p[:, 2] < p[i, 2] - 8]
        clear = len(low) == 0 or np.linalg.norm(low[:, :2] - p[i, :2], axis=1).min() > 18.0
        if clear and min(np.hypot(p[i, 0] - x, p[i, 1]) for x in (R, -R)) > 22 and p[i, 2] > 16:
            ok.append(i)
    got, last = [], 0.0
    while True:
        ahead = [i for i in ok if s[i] > last + 25]
        if not ahead:
            break
        near = [i for i in ahead if s[i] <= last + step]
        i = near[-1] if near else ahead[0]
        got.append(i); last = s[i]
    return got

def build():
    st = stations()
    ## the inlet post is its top TALL levels only and goes on a stack of tubes; the outlet post stands on the bed
    z_in = (N - TALL) * PITCH
    posts = [(R, 0.0, z_in, TALL), (-R, 0.0, 0.0, 1)]
    ## each post's plug gap faces the track: the way the marble leaves the inlet post, the way it comes to the outlet post
    hd = c.heading(st)
    ho = st['p'][-5, :2] - st['p'][-1, :2]
    ho = float(np.degrees(np.arctan2(ho[1], ho[0])))
    body = union([c.post(*posts[0], turn=hd if LEAD > 0 else 0.0), c.post(*posts[1], turn=ho if LEAD > 0 else 0.0)])
    n = len(st['p']) - 1
    bores = union([cyl(lv * PITCH + 9, POST_ID / 2, x, y, z0 - 0.01) for x, y, z0, lv in posts])
    ## where a run passes close over a lower one, as on the pretzel and trefoil_l (sweep.tunnels): the lower
    ## channel under a round arch just under the upper tube, the upper keel cut to it and the space under it filled
    kc, fill, gaps = sweep.tunnels(st, c.tr, n + 1, [bores])
    if STAIRS:
        ## landings only outside the post walls
        out_ = np.all([np.hypot(st['p'][:, 0] - x, st['p'][:, 1] - y) > POST_OD / 2 + 2.0 for x, y, z0, lv in posts], axis=0)
        ia, ib = int(np.argmax(out_)), int(len(out_) - 1 - np.argmax(out_[::-1]))
        steps = stairs.landings(st, ia, ib, stairs.free(st))
        keel = ev(stairs.keel(sweep, sec['keel'], st, steps, 0, n, 40))
        st['tips'] = stairs.tips(st, steps)
    else:
        keel = ev(sweep.sweep(sec['keel'], st, 0, n, 40))
        st['tips'] = []
    if kc:
        keel = ev(keel - union(kc + [bores]))
    tube = ev(sweep.sweep(sec['wall'], st, 0, n, 40) + keel)
    if fill is not None:
        tube = ev(tube + fill)
    air = ev(sweep.sweep(sec['air'], st, 0, n, 40))
    ## the channel's 45 deg point is cut only through the post walls, as in knot.py: along the track the open
    ## wall leaves the channel clear, and cut there it would open an upper run's floor at a close crossing
    walls = union([cyl(lv * PITCH + 30, POST_OD / 2 + 1.0, x, y, z0 - 1) for x, y, z0, lv in posts])
    air_post = ev(air ^ walls)
    a = ev(body - air); b = ev(ev(tube - air_post) - bores)
    out = ev(a + b)
    feet = pillars(st) if PILLARS else []
    if feet:
        legs = []
        for i in feet:
            x, y, z = st['p'][i]
            legs.append(cyl(z - 4.5, 5.0, x, y, 0.0, r2=3.0))
        ## a low frame ties every foot and both posts together on the bed
        nodes = [(R, 0.0), (-R, 0.0)] + [tuple(st['p'][i, :2]) for i in feet]
        tree, rest = [0], list(range(1, len(nodes)))
        while rest:
            d, i, j = min((np.hypot(nodes[i][0] - nodes[j][0], nodes[i][1] - nodes[j][1]), i, j) for i in tree for j in rest)
            a, b = np.array(nodes[i]), np.array(nodes[j])
            legs.append(Manifold.batch_hull([cyl(2.4, 2.5, *a), cyl(2.4, 2.5, *b)]))
            tree.append(j); rest.remove(j)
        frame = ev(ev(union(legs)) - bores)
        frame = ev(frame - air)
        out = ev(out + frame)
    out = ev(out + (c.floor_trough(R, 0.0, HI, hd, RISE, (N - 1) * PITCH) if LEAD > 0 else c.floor_cone(R, 0.0, HI, hd)))
    if LEAD > 0:
        ## under the inlet floor a 45 deg cone over the socket, not a flat ceiling: nothing to bridge inside the post
        out = ev(out - c.socket_cone(R, 0.0, (N - 1) * PITCH))
        ## over the channel both posts are open all the way up: one slot through wall, shoulder and plug
        out = ev(out - c.slot_open(R, 0.0, HI, N * PITCH, hd) - c.slot_open(-R, 0.0, LO, PITCH, ho))
        ## no sharp corners: a straight slot leaves the two ends of the C as 45 deg wedges; rounded from just under the slot up
        for x, z0, z1 in slots():
            out = ev(blunt.plan_round(out, (x, 0.0), POST_OD / 2 + 0.5, z0, z1, ROUND))
    if z_in > 0:
        ## room for the tubes stacked under the inlet post: a lower run passes them at a touch
        out = ev(out - cyl(z_in + 1.0, POST_OD / 2 + GAP, R, 0.0, -1.0))
    ## drop zero-volume slivers left where keel pieces meet face to face
    out = Manifold.compose([q for q in out.decompose() if q.volume() > 1.0])
    st['gaps'] = gaps                         # floor heights apart at the tunnels
    return out, st, feet

if __name__ == '__main__':
    m, st, feet = build()
    t = c.mesh(m); t.export('marble_butterfly.stl')
    json.dump(st['tips'], open('marble_butterfly_landings.json', 'w'))
    v = t.vertices[:, :2]
    rot = lambda a: v @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    a = min(np.radians(np.arange(0, 180, 0.5)), key=lambda a: max(np.ptp(rot(a), axis=0)))
    print('track %.0f mm, slope %.2f deg' % (st['L'], st['slope']))
    print('watertight', t.is_watertight, 'bodies', len(m.decompose()), 'bed %.0f x %.0f at %.1f deg' % (*np.ptp(rot(a), axis=0), np.degrees(a)), 'height %.1f' % t.extents[2], 'cm3 %.1f' % (t.volume / 1000))
    print('ball hits', check.check(m, [st])[0][:10], 'inlet floor', check.check(m, [st])[1])
    ## the way out of the inlet post, from its axis (the repo's src/entry.py)
    q = st['p'][:, :2]; tg = np.gradient(q, axis=0); tg /= np.linalg.norm(tg, axis=1)[:, None]
    print('lead', LEAD, 'arc radius %.1f turning %.1f deg, on the curve from %.0f mm along it' % (*st['arc'], JOIN) if st['arc'] else 'none')
    print('entry', entry.check(m, q, tg, HI, RISE, np.radians(st['slope']), 7.25, axis=(R, 0.0)) if LEAD > 0 else 'not checked: no lead')
    ## corners sharper than 0.5 mm left on the two posts' slots, seen from above (the repo's src/blunt.py)
    print('sharp at the slots, mm3', [round(blunt.sharp(m, (x, 0.0), POST_OD / 2 + 0.5, z0, z1), 2) for x, z0, z1 in slots()] if LEAD > 0 else 'no slots')
    print('tunnels', len(st['gaps']), 'floors apart', [round(g, 1) for g in st['gaps']])
    s = st['s']; at = np.r_[0, s[feet], s[-1]]
    print('pillars', len(feet), 'gaps between supports', np.diff(at).round().astype(int).tolist(), 'heights', (st['p'][feet, 2] - 4.5).round().astype(int).tolist())
    L = [len(g['line']) - 1 for g in st['tips']]
    print('landings', len(L), 'length min %d, median %d, max %d mm' % (min(L), np.median(L), max(L)) if L else '')
