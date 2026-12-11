## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Fit coupon for the catapult pins: a short rod, a block with four horizontal teardrop holes (the loose
fits of the towers, base and arm, clearances fit_loose), and four collars with D holes (the press fits
of the wheels and caps, clearances fit_press). Notches count the clearance: 1 notch = the first value.
'''
import numpy as np
from manifold3d import Manifold as M
import catapult as C


def notches(n, x0, y0, z0, pitch=2.5, axis='y', depth=1.0):
    '''n small V grooves cut into a top edge, starting at x0 (along x) or around a rim.'''
    cut = M.cube((1.0, 30.0, 1.0), center=True).rotate((0, 45, 0))
    return M.batch_boolean([cut.translate((x0 + k * pitch, y0, z0)) for k in range(n)], C.m3.OpType.Add)


def block(p):
    n     = len(p['fit_loose'])
    pitch = 14.0
    w     = n * pitch
    t     = p['tower_t']
    h     = 15.0
    zc    = 7.0
    body  = M.cube((w, t, h))
    for k, clr in enumerate(p['fit_loose']):
        xc    = pitch / 2 + k * pitch
        body -= C.prism_y(C.teardrop(p['rod_r'] + clr, xc, zc), -1, t + 1)
        body -= notches(k + 1, xc - k * 1.25, t / 2, h)
    return body


def collar(p, clr, k):
    r, t  = p['cap_r'], p['cap_t']
    body  = M.cylinder(t, r)
    body -= C.rod_section(p['rod_r'] + clr, flip=True).extrude(t + 2).translate((0, 0, -1))
    for j in range(k + 1):
        a     = np.radians(90 + 25 * j)
        body -= M.cube((1.2, 1.2, t + 2), center=True).rotate((0, 0, 45)).translate(
            (r * np.cos(a), r * np.sin(a), t / 2))
    return body


def build(p):
    out = {'fit_block': block(p), 'fit_rod': C.rod(p, p['fit_rod_len']).rotate((0, 0, 90))}
    for k, clr in enumerate(p['fit_press']):
        out['fit_collar_%d' % (k + 1)] = collar(p, clr, k)
    return out
