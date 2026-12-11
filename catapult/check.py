## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Checks: every part is one closed solid; nothing overlaps in the assembly at rest, mid-swing and at the
stop; the arm swings from just above its rest angle to the stop without touching the base; the band
path from each tail notch to the anchor bar clears the arm hub.
'''
import sys
import numpy as np
import catapult as C

TOL = 1e-3      # [mm3] overlap counted as contact


def overlaps(parts, allowed=()):
    keys = list(parts)
    bad  = []
    for i, ki in enumerate(keys):
        for kj in keys[i + 1:]:
            v = (parts[ki] ^ parts[kj]).volume()
            if v > TOL and {ki[:4], kj[:4]} not in allowed:
                bad.append((ki, kj, v))
    return bad


def band_clearance(p, phi):
    '''Distance from the pivot to the band line from each notch top to the anchor bar, at angle phi.'''
    a  = np.radians(phi)
    ax = np.array([p['anchor_x'], p['anchor_z0'] + p['anchor_sz'] / 2])
    pv = np.array([p['pivot_x'], p['pivot_z']])
    out = []
    for nx in p['notch_x']:
        lx, lz = nx, p['arm_hh'] - p['notch_d']
        pt     = pv + np.array([lx * np.cos(a) + lz * np.sin(a), -lx * np.sin(a) + lz * np.cos(a)])
        u      = (ax - pt) / np.linalg.norm(ax - pt)
        rel    = pv - pt
        out.append((nx, abs(rel[0] * u[1] - rel[1] * u[0]), np.linalg.norm(ax - pt)))
    return out


def main():
    d   = C.build()
    p   = d['par']
    ok  = True
    for k in ('base', 'arm', 'wheel', 'cap', 'axle', 'pivot'):
        n = len(d[k].decompose())
        print('%-6s pieces %d' % (k, n))
        ok &= n == 1
    rest = d['rest_deg']
    for phi in (rest + 0.2, 0.0, 20.0, p['stop_deg'] - 0.01):
        bad = overlaps(C.assembly(d, phi))
        print('phi %6.2f  overlaps %s' % (phi, bad or 'none'))
        ok &= not bad
    ## sweep: the arm against the base only
    hits = [phi for phi in np.arange(rest + 0.2, p['stop_deg'], 1.0)
            if (C.arm_at(p, d['arm'], phi) ^ d['base']).volume() > TOL]
    print('sweep %.1f to %.1f deg: arm touches base at %s' % (rest + 0.2, p['stop_deg'], hits or 'none'))
    ok &= not hits
    past = (C.arm_at(p, d['arm'], p['stop_deg'] + 1.0) ^ d['base']).volume()
    print('1 deg past the stop: overlap %.2f mm3 (must be > 0, the stop bar works)' % past)
    ok &= past > TOL
    for phi in (rest, p['stop_deg']):
        for nx, dist, ln in band_clearance(p, phi):
            print('band phi %6.2f notch %4.1f: %.1f from pivot (hub %.1f), length %.1f' % (phi, nx, dist, p['hub_ar'], ln))
            ok &= dist > p['hub_ar'] + 0.5
    print('ALL OK' if ok else 'FAILED')
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
