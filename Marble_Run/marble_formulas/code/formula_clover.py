## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''Two tubes tall: z = 76.4 e^{it} + 14 e^{-5it/3} + 2 e^{11it/3}, t from 0 to 3 pi. Built by formula_butterfly.'''
import numpy as np
import formula_butterfly as b, formula_check as check, formula_trio as c

b.A, b.B, b.C, b.P, b.K, b.N = 76.4, 14.0, 2.0, -5, 11, 2
b.HI = (b.N - 1) * b.PITCH + b.SOCKET + b.BRIDGE
b.TALL = b.N                              # the Clover's inlet post stands on the bed
b.R = b.A + b.B + b.C

if __name__ == '__main__':
    m, st, feet = b.build()
    t = c.mesh(m); t.export('marble_clover.stl')
    __import__('json').dump(st['tips'], open('marble_clover_landings.json', 'w'))
    v = t.vertices[:, :2]
    rot = lambda a: v @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    a = min(np.radians(np.arange(0, 180, 0.5)), key=lambda a: max(np.ptp(rot(a), axis=0)))
    print('track %.0f mm, slope %.2f deg' % (st['L'], st['slope']))
    print('watertight', t.is_watertight, 'bodies', len(m.decompose()), 'bed %.0f x %.0f at %.1f deg' % (*np.ptp(rot(a), axis=0), np.degrees(a)), 'height %.1f' % t.extents[2], 'cm3 %.1f' % (t.volume / 1000))
    print('ball hits', check.check(m, [st])[0][:10], 'inlet floor', check.check(m, [st])[1])
    print('inlet window', [round((m ^ check.ball.translate(tuple(st['p'][i] + (0, 0, 10.0)))).volume(), 1) for i in range(10, 26, 2)])
    ## the way out of the inlet post, from its axis, and corners sharper than 0.5 mm left at the two posts' slots
    ## (the repo's src/entry.py and src/blunt.py), as formula_butterfly prints them
    q = st['p'][:, :2]; tg = np.gradient(q, axis=0); tg /= np.linalg.norm(tg, axis=1)[:, None]
    print('lead', b.LEAD, 'arc radius %.1f turning %.1f deg, on the curve from %.0f mm along it' % (*st['arc'], b.JOIN) if st['arc'] else 'none')
    print('entry', b.entry.check(m, q, tg, b.HI, b.RISE, np.radians(st['slope']), 7.25, axis=(b.R, 0.0)) if b.LEAD > 0 else 'not checked: no lead')
    print('sharp at the slots, mm3', [round(b.blunt.sharp(m, (x, 0.0), b.POST_OD / 2 + 0.5, z0, z1), 2) for x, z0, z1 in b.slots()] if b.LEAD > 0 else 'no slots')
    s = st['s']; at = np.r_[0, s[feet], s[-1]]
    print('pillars', len(feet), 'gaps between supports', np.diff(at).round().astype(int).tolist())
    L = [len(g['line']) - 1 for g in st['tips']]
    print('landings', len(L), 'length min %d, median %d, max %d mm' % (min(L), np.median(L), max(L)) if L else '')
