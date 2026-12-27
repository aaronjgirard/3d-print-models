## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Spacers: short pieces that go between two tubes and add a little height
("spacers" in config/project.json), for stacks that do not come out level.

A size tall enough for a plug of its own is a short tube: the tubes' socket,
45 deg shoulder and split-ring plug (tubes.tube), its rim on the shoulder of
the tube below. A smaller size is a plain ring with the socket bore: the plug
of the tube below goes on through it, and the tube above takes what is left
of that plug.

Usage:
    python src/spacers.py [--sizes s m l xl] [--out tubes] [--png FILE]
'''
import argparse
import os
import sys

import numpy as np
from shapely import affinity

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts import POST_OD, POST_ID, PLUG_ID, PLUG_LEN, SHOULDER
from parts import cyl, export
from tubes import tube
from dual_plug import tri
from plinko2 import islands, flat_under, shots, crop
from plinko_ext import section, fill, dim
from project import load_cfg, piece_dir


def kind(h, par):
    '''
    Which spacer a height can be.

    Args:
        h   (float): [mm] height the spacer adds to a stack
        par (dict): "spacers" block of the config

    Returns:
        str: 'tube' (socket, shoulder and plug of its own) or 'ring'
    '''
    least = PLUG_LEN + SHOULDER + par['clear']      # [mm] shortest body that seats on its rim
    most  = PLUG_LEN - par['grip']                  # [mm] thickest ring that leaves grip of plug
    if h >= least - 1e-9:
        return 'tube'
    if h <= most + 1e-9:
        return 'ring'
    sys.exit(f'{h:g} mm cannot be made: a ring goes up to {most:g} mm, a short tube starts at {least:g} mm')


def ring(h):
    '''
    Plain ring h thick: a slice of a tube, socket bore straight through.
    '''
    return cyl(h, POST_OD / 2) - cyl(h + 0.02, POST_ID / 2, z=-0.01)


def build(h, knd):
    '''
    The spacer, bottom on z = 0 as it prints.
    '''
    return tube(1, h) if knd == 'tube' else ring(h)


def gauge(pitch):
    '''
    A tube whose plug is as thin as the socket bore: anything it overlaps is
    a clash, not the press fit of a plug in a socket.
    '''
    body = cyl(pitch, POST_OD / 2) - cyl(pitch + 0.02, POST_ID / 2, z=-0.01)
    plug = cyl(PLUG_LEN, POST_ID / 2 - 0.01, z=pitch) - cyl(PLUG_LEN + 2, PLUG_ID / 2, z=pitch - 1)
    return body + plug


def seat(m, h, knd, pitch):
    '''
    How the spacer stands on a tube with another tube on top of it.

    Returns:
        tuple: plug length left for the tube above [mm], room between the
               plug below and the spacer's shoulder [mm] (ring: none), and
               the overlap that is not a press fit [mm3]
    '''
    low   = gauge(pitch)
    sp    = m.translate((0.0, 0.0, pitch))
    up    = tube(1, pitch).translate((0.0, 0.0, pitch + h))
    clash = (low ^ sp).volume() + (sp ^ up).volume() * (knd == 'ring')
    if knd == 'ring':
        clash += (low ^ up).volume()
        return PLUG_LEN - h, None, clash
    return PLUG_LEN, h - SHOULDER - PLUG_LEN, clash


def cross(t, z0=0.0):
    '''
    Section of a mesh by the plane through its axis, square to the gap, as a
    shape in (y, z) raised z0.
    '''
    return affinity.translate(section(t, 0.05), 0.0, z0)


def render(png, parts, par):
    '''
    Picture with measurements: each spacer between two tubes, cut square to
    the gaps, all at one scale, and the four as they print.

    Args:
        png   (str): file to write
        parts (list): (size key, height, kind, trimesh) per spacer
        par   (dict): "spacers" block of the config plus "pitch"
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    col  = {'spacer': '#d9822b', 'below': '#aab0b9', 'above': '#dde1e7'}
    P    = par['pitch']
    rp   = POST_OD / 2
    low  = tri(tube(1, P))
    top  = max(h for _, h, _, _ in parts) + PLUG_LEN
    n    = len(parts)
    fig  = plt.figure(figsize=(18, 9))
    for i, (key, h, knd, t) in enumerate(parts):
        ax = fig.add_axes([0.01 + 0.98 * i / n, 0.33, 0.98 / n - 0.01, 0.57])
        fill(ax, cross(low), fc=col['below'], ec='#555b63', lw=0.8)
        fill(ax, cross(low, P + h), fc=col['above'], ec='#555b63', lw=0.8)
        fill(ax, cross(t, P), fc=col['spacer'], ec='#4a2a0c', lw=0.9)
        dim(ax, (-rp, P), (-rp, P + h), 7, f'{h:g}')
        if knd == 'ring':
            dim(ax, (rp, P + h), (rp, P + PLUG_LEN), -7, f'{PLUG_LEN - h:g}')
            note = f'ring: adds {h:g} mm\n{PLUG_LEN - h:g} mm of the plug below is left for the tube above'
        else:
            dim(ax, (rp, P + h), (rp, P + h + PLUG_LEN), -7, f'{PLUG_LEN:g}')
            note = f'short tube: adds {h:g} mm\nits own socket and plug'
        ax.text(0.0, P - 9.0, 'tube below', ha='center', va='center', fontsize=10, color='#333333')
        ax.text(0.0, P + top + 5.0, 'tube above', ha='center', va='center', fontsize=10, color='#333333')
        ax.set_aspect('equal')
        ax.set_xlim(-rp - 15, rp + 15)
        ax.set_ylim(P - 12, P + top + 8)
        ax.set_title(f'{key.upper()}  {note}', fontsize=12)
        ax.set_axis_off()

    ## the four as they print, in a row
    row = []
    for i, (key, h, knd, t) in enumerate(parts):
        r = t.copy()
        r.apply_translation((0.0, 45.0 * i, 0.0))
        row.append((r, col['spacer'], True))
    ax  = fig.add_axes([0.01, 0.01, 0.98, 0.29])
    ax.imshow(crop(shots(row, [((1.0, 0.0, 0.55), (0, 0, 1))], px=(2200, 700))[0]))
    ax.set_axis_off()

    fig.suptitle('spacers: between two tubes, cut square to the gaps [mm], and as they print', fontsize=15)
    fig.savefig(png, dpi=100, facecolor='white')
    plt.close(fig)


def main():
    cfg = load_cfg()
    par = dict(cfg['spacers'], pitch=cfg['tube_pitch'])
    ap  = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--sizes', nargs='+', default=list(par['sizes']))          # size keys to build
    ap.add_argument('--out'  , default=None)                                   # printable STLs, default the piece folder in the config
    ap.add_argument('--png'  , default=None)                                   # picture, e.g. pieces/tubes/preview/spacers.png
    a = ap.parse_args()
    parts = []
    for key in a.sizes:
        h    = par['sizes'][key]
        knd  = kind(h, par)
        name = f'spacer_{key}'
        m    = build(h, knd)
        t    = export(m, os.path.join(a.out or piece_dir(name, cfg), name + '.stl'))
        left, room, clash = seat(m, h, knd, par['pitch'])
        how  = f'{left:g} of plug left for the tube above' if knd == 'ring' else f'{room:g} under its shoulder'
        print(f'{name:10s} {knd:4s} adds {h:6.2f}, {how}; {t.extents[2]:.2f} tall, watertight {t.is_watertight}, '
              f'bodies {len(t.split(only_watertight=False))}, islands {len(islands(t))}, '
              f'flatter than 45 deg underneath {flat_under(t):.1f} mm2, clash {clash:.2f} mm3')
        parts.append((key, h, knd, t))
    if a.png:
        os.makedirs(os.path.dirname(os.path.abspath(a.png)), exist_ok=True)
        render(a.png, parts, par)
        print('wrote', a.png)


if __name__ == '__main__':
    main()
