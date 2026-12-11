## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Candy cane catapult: a four-wheeled cart with two towers, a throwing arm with an oval spoon, and a
rubber band on the arm's tail. Parameters are in config.json.

Base frame: x forward (throw direction), y left, z up, deck bottom at z = 0. Arm frame (also its print
pose): pivot at the origin, spoon toward -x, tail toward +x, arm bottom at z = -arm_hh. The arm angle phi
is measured from horizontal, positive with the spoon up.
'''
import os
import sys
import json
import numpy as np
import manifold3d as m3
from manifold3d import Manifold as M, CrossSection as CS

m3.set_circular_segments(96)
HERE = os.path.dirname(os.path.abspath(__file__))


def load_par(path=os.path.join(HERE, 'config.json')):
    with open(path) as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith('_')}


## 2D helpers: sections are drawn in the (x, z) plane and extruded along y
def prism_y(cs, y0, y1):
    '''Extrude a section drawn in (x, z) along y from y0 to y1.'''
    return cs.extrude(y1 - y0).rotate((90, 0, 0)).translate((0, y1, 0))


def teardrop(r, cx=0.0, cz=0.0):
    '''Circle with a 45 degree point on top, for horizontal holes printed without support.'''
    tip = CS([[(-r / np.sqrt(2), r / np.sqrt(2)), (0.0, r * np.sqrt(2)), (r / np.sqrt(2), r / np.sqrt(2))]])
    return (CS.circle(r) + tip).translate((cx, cz))


def rod_section(r, flip=False):
    '''Rod section: circle with a flat at -r/sqrt(2), so a rod printed lying on the flat has no overhang
    past 45 degrees. flip puts the flat on top (for holes in parts that turn over at assembly).'''
    zf  = r / np.sqrt(2)
    cut = CS.square((4 * r, 2 * r)).translate((-2 * r, -zf))
    sec = CS.circle(r) ^ cut
    return sec.mirror((0, 1)) if flip else sec


def diamond(half, cx, cz):
    return CS([[(cx - half, cz), (cx, cz - half), (cx + half, cz), (cx, cz + half)]])


def ellipse(a, b):
    return CS.circle(1.0).scale((a, b))


## derived positions
def stop_bar_center(p):
    '''Center of the diamond stop bar: touching the arm's upper face at stop_deg, stop_s from the pivot.'''
    phi = np.radians(p['stop_deg'])
    out = p['arm_hh'] + p['stop_side'] / 2 + p['stop_clr']
    x   = p['pivot_x'] - p['stop_s'] * np.cos(phi) + out * np.sin(phi)
    z   = p['pivot_z'] + p['stop_s'] * np.sin(phi) + out * np.cos(phi)
    return x, z


def wheel_inner_y(p):
    return p['base_w'] / 2 + p['boss_t'] + p['wheel_gap']


def axle_len(p):
    return 2 * (wheel_inner_y(p) + p['wheel_t']) - 0.6


def pivot_len(p):
    return 2 * (p['tower_gap'] / 2 + p['tower_t'] + p['cap_gap'] + p['cap_t']) - 0.6


## parts
def name_plate(p):
    '''Raised name on the outside of one side wall (name_side -1: the right side, seen from behind),
    reading left to right from outside, centered at (name_x, name_z). Empty if name_text is empty.'''
    if not p.get('name_text'):
        return M()
    sys.path.insert(0, os.path.normpath(os.path.join(HERE, p['name_lib'])))
    import text2d as T
    font  = os.path.normpath(os.path.join(HERE, p['name_font']))
    cs, _ = T.text_cs(font, p['name_text'], cap_height=p['name_cap'])
    side  = p['name_side']
    cs    = T.centered(cs if side < 0 else cs.mirror((1, 0)), p['name_x'], p['name_z'])
    hw    = p['base_w'] / 2
    y0, y1 = (-hw - p['name_raise'], -hw + 0.5) if side < 0 else (hw - 0.5, hw + p['name_raise'])
    return prism_y(cs, y0, y1)


def base(p):
    xc   = (p['base_x0'] + p['base_x1']) / 2
    ln   = p['base_x1'] - p['base_x0']
    r    = p['base_r']
    hw   = p['base_w'] / 2
    outer = CS.square((ln - 2 * r, p['base_w'] - 2 * r), center=True).offset(r, m3.JoinType.Round).translate((xc, 0))
    inner = outer.offset(-p['wall_t'], m3.JoinType.Round)
    deck  = outer.extrude(p['deck_t'])
    walls = (outer - inner).extrude(p['wall_h'])
    ## lower the front wall between the side walls
    fcut  = M.cube((p['wall_t'] + 2, p['base_w'] - 2 * p['wall_t'], p['wall_h'])).translate(
        (p['base_x1'] - p['wall_t'] - 1, -hw + p['wall_t'], p['front_h']))
    body  = deck + walls - fcut

    ## wheel axle bosses and holes
    hole_r = p['rod_r'] + p['hole_clr']
    for ax in p['axle_x']:
        bs    = teardrop(p['boss_r'], ax, p['axle_z'])
        body += prism_y(bs, hw - 0.5, hw + p['boss_t']) + prism_y(bs, -hw - p['boss_t'], -hw + 0.5)

    ## towers
    sx, sz  = stop_bar_center(p)
    s_half  = p['stop_side'] / np.sqrt(2)
    t_sec   = CS.batch_hull([
        CS.circle(p['tower_pad']).translate((p['pivot_x'], p['pivot_z'])),
        CS.circle(s_half + 3.0).translate((sx, sz)),
        CS.square((p['tower_x1'] - p['tower_x0'], p['deck_t'])).translate((p['tower_x0'], 0))])
    g       = p['tower_gap'] / 2
    t       = p['tower_t']
    towers  = prism_y(t_sec, g, g + t) + prism_y(t_sec, -g - t, -g)
    stop    = prism_y(diamond(s_half, sx, sz), -g - 0.5, g + 0.5)
    anchor  = M.cube((p['anchor_sz'], 2 * g + 1, p['anchor_sz'])).translate(
        (p['anchor_x'] - p['anchor_sz'] / 2, -g - 0.5, p['anchor_z0']))
    body   += towers + stop + anchor + name_plate(p)
    body   -= prism_y(teardrop(hole_r, p['pivot_x'], p['pivot_z']), -g - t - 5, g + t + 5)
    ## axle holes last: the front axle also runs through the tower feet
    for ax in p['axle_x']:
        body -= prism_y(teardrop(hole_r, ax, p['axle_z']), -hw - 5, hw + 5)
    return body


def arm(p):
    hh, s  = p['arm_hh'], p['spoon_s']
    bar    = M.cube((s, p['arm_w'], 2 * hh)).translate((-s, -p['arm_w'] / 2, -hh))
    hub    = prism_y(CS.circle(p['hub_ar']), -p['hub_w'] / 2, p['hub_w'] / 2)
    hub   ^= M.cube((4 * p['hub_ar'], 2 * p['hub_w'], 4 * p['hub_ar'])).translate(
        (-2 * p['hub_ar'], -p['hub_w'], -hh))
    tw     = p['tail_w']
    tx     = p['tail_len'] - tw / 2
    tail   = M.cube((tx, tw, 2 * hh)).translate((0, -tw / 2, -hh)) + \
             M.cylinder(2 * hh, tw / 2).translate((tx, 0, -hh))

    ## spoon: 45 degree flank from the bottom ellipse, then straight sides to the rim
    z_top  = hh + p['spoon_rim']
    z_mid  = -hh + (p['spoon_a'] - p['spoon_a0'])
    spoon  = M.batch_hull([
        ellipse(p['spoon_a0'], p['spoon_b0']).extrude(0.01).translate((0, 0, -hh)),
        ellipse(p['spoon_a'], p['spoon_b']).extrude(z_top - z_mid).translate((0, 0, z_mid))]).translate((-s, 0, 0))
    bowl   = M.sphere(1.0, 128).scale((p['bowl_a'], p['bowl_b'], p['bowl_d'])).translate((-s, 0, z_top))

    body   = bar + hub + tail + spoon - bowl
    for nx in p['notch_x']:
        zc    = hh + p['notch_r'] - p['notch_d']
        body -= prism_y(CS.circle(p['notch_r']).translate((nx, zc)), -tw, tw)
    body  -= prism_y(teardrop(p['rod_r'] + p['hole_clr']), -p['hub_w'], p['hub_w'])
    return body


def rod(p, length, flip=False):
    '''Rod along y centered at y = 0, flat side down (assembly pose).'''
    return prism_y(rod_section(p['rod_r'], flip), -length / 2, length / 2)


def wheel(p):
    '''Wheel in print pose: axis z, inner face on the bed, hub recess on top.'''
    r, t  = p['wheel_r'], p['wheel_t']
    body  = M.cylinder(t, r)
    ## tread: shallow axial grooves around the rim
    for k in range(p['tread_n']):
        a     = 2 * np.pi * k / p['tread_n']
        body -= M.cylinder(t + 2, p['tread_d'] * 1.6).translate(
            ((r + p['tread_d'] * 0.6) * np.cos(a), (r + p['tread_d'] * 0.6) * np.sin(a), -1))
    ring  = M.cylinder(p['hub_depth'] + 1, p['hub_r']) - M.cylinder(p['hub_depth'] + 2, p['rod_r'] + 2.5).translate((0, 0, -0.5))
    body -= ring.translate((0, 0, t - p['hub_depth']))
    hole  = rod_section(p['rod_r'] + p['press_clr'], flip=True).extrude(t + 2).translate((0, 0, -1))
    return body - hole


def cap(p):
    '''Pivot rod end cap in print pose: axis z, inner face on the bed, outer edge chamfered.'''
    r, t  = p['cap_r'], p['cap_t']
    body  = M.cylinder(t - 1, r) + M.cylinder(1, r, r - 1).translate((0, 0, t - 1))
    hole  = rod_section(p['rod_r'] + p['press_clr'], flip=True).extrude(t + 2).translate((0, 0, -1))
    return body - hole


## assembly
def arm_at(p, a, phi):
    return a.rotate((0, phi, 0)).translate((p['pivot_x'], 0, p['pivot_z']))


def wheel_at(p, w, x, left):
    '''Print-pose wheel or cap moved onto its axle; left wheels face +y.'''
    m = w.rotate((-90, 0, 0))
    return m if left else m.mirror((0, 1, 0))


def place_wheels(p, w):
    out = []
    yi  = wheel_inner_y(p)
    for ax in p['axle_x']:
        out.append(wheel_at(p, w, ax, True).translate((ax, yi, p['axle_z'])))
        out.append(wheel_at(p, w, ax, False).translate((ax, -yi, p['axle_z'])))
    return out


def place_caps(p, c):
    yi = p['tower_gap'] / 2 + p['tower_t'] + p['cap_gap']
    return [wheel_at(p, c, 0, True).translate((p['pivot_x'], yi, p['pivot_z'])),
            wheel_at(p, c, 0, False).translate((p['pivot_x'], -yi, p['pivot_z']))]


def rest_angle(p, b, a, lo=-40.0, hi=0.0, tol=0.01):
    '''Lowest arm angle: where the arm first touches the base going down (the rear wall).'''
    def hits(phi):
        return (arm_at(p, a, phi) ^ b).volume() > 1e-4
    assert not hits(hi), 'arm hits the base at %.1f deg' % hi
    while hi - lo > tol:
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if hits(mid) else (lo, mid)
    return hi


def build(p=None):
    p   = p or load_par()
    b   = base(p)
    a   = arm(p)
    w   = wheel(p)
    c   = cap(p)
    d   = {'par': p, 'base': b, 'arm': a, 'wheel': w, 'cap': c,
           'axle': rod(p, axle_len(p)), 'pivot': rod(p, pivot_len(p))}
    d['rest_deg'] = rest_angle(p, b, a)
    return d


def assembly(d, phi):
    p     = d['par']
    parts = {'base': d['base'], 'arm': arm_at(p, d['arm'], phi),
             'pivot': d['pivot'].translate((p['pivot_x'], 0, p['pivot_z']))}
    for k, ax in enumerate(p['axle_x']):
        parts['axle%d' % k] = d['axle'].translate((ax, 0, p['axle_z']))
    for k, m in enumerate(place_wheels(p, d['wheel'])):
        parts['wheel%d' % k] = m
    for k, m in enumerate(place_caps(p, d['cap'])):
        parts['cap%d' % k] = m
    return parts


if __name__ == '__main__':
    d = build()
    p = d['par']
    print('rest angle %.2f deg, stop %.1f deg, swing %.1f deg' % (d['rest_deg'], p['stop_deg'], p['stop_deg'] - d['rest_deg']))
    for k in ('base', 'arm', 'wheel', 'cap', 'axle', 'pivot'):
        bb = d[k].bounding_box()
        print('%-6s genus %d  vol %7.1f cm3  size %s' % (k, d[k].genus(), d[k].volume() / 1000,
              np.round(np.array(bb[3:]) - np.array(bb[:3]), 1).tolist()))
