#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Draw the maze of KL Worx's Snowman Maze Box unrolled, with the way out.

The maze tube's outer surface is sampled and mapped in angle and height: grooves (the guide
pin's track) are cells whose outer radius is below a threshold. The pin is shrunk to a box
and the grooves eroded by it, so the solver moves the pin's center. The rest position comes
from the body: when button 2 sits in the tube's oval pocket, the pin is where the pocket is
plus the pin's offset from the button hole. A breadth-first search from there to the tube's
open bottom end gives the path out, which is drawn without a seam: the map runs a little
more than once around the tube, so the path is never cut at an edge.

Seen from outside with the cap at the top. Turning the tube anticlockwise as seen from
above moves the (fixed) pin left on the map; pulling the tube out moves it down.

Usage: python maze_map.py [--src snowman_puzzle_makerworld.3mf] [--out out/snowman_maze_map.png]
'''
import argparse
import os
import re
import sys
import zipfile
from collections import deque

import numpy as np
import trimesh
from scipy import ndimage as nd

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)   # plate.py, also under python -I
import plate

## model_settings ids of the two parts and the grid of the unrolled map
parts = {'tube': '6', 'body': '2'}
par = {
    'dth'     : 0.5,         # [deg] map cell in angle
    'dz'      : 0.1,         # [mm] map cell in height
    'ngrid'   : 12_000_000,  # surface samples on the tube
    'rgroove' : 10.9,        # [mm] outer radius below which a cell is groove (floor 10.0, ridge 11.82)
    'pin_th'  : 5.0,         # [deg] half width of the solver's pin (grooves are 15 deg at mid wall)
    'pin_z'   : 1.2,         # [mm] half height of the solver's pin (grooves are 3.6 mm)
    'rhole'   : 9.75,        # [mm] below this is button 2's pocket (floor 9.5, groove floor 10.0)
    'pad'     : 12.0,        # [deg] map margin beyond the path's ends
}


def part_mesh(zin, oid):
    '''
    Read one part's mesh in its own coordinates.

    Args:
        zin (ZipFile): the designer's 3mf
        oid (str): model_settings object id

    Returns:
        Trimesh: the part
    '''
    main  = plate.read_text(zin, '3D/3dmodel.model')
    fname = re.search(r'<object id="%s"[^>]*>\s*<components>\s*<component p:path="/3D/Objects/([^"]+)"' % oid, main).group(1)
    vert, tri = plate.read_mesh(plate.read_text(zin, '3D/Objects/' + fname))
    return trimesh.Trimesh(vert, tri, process=False)


def radius_map(mesh, rmin, dth, dz, n, take, seed=1):
    '''
    Map the outermost (or innermost) radius of a part's surface over angle and height.

    Args:
        mesh (Trimesh): part with its axis on z
        rmin (tuple): [mm] radius window of the faces to sample (lo, hi)
        dth  (float): [deg] cell in angle
        dz   (float): [mm] cell in height
        n    (int): number of surface samples
        take (str): 'max' or 'min' radius per cell
        seed (int): sampling seed

    Returns:
        tuple: radius map (nz, nth), z of the bottom row [mm]
    '''
    cen  = mesh.triangles_center
    rc   = np.hypot(cen[:, 0], cen[:, 1])
    sub  = trimesh.Trimesh(mesh.vertices, mesh.faces[(rc > rmin[0]) & (rc < rmin[1])], process=False)
    pts  = trimesh.sample.sample_surface(sub, n, seed=seed)[0]
    rad  = np.hypot(pts[:, 0], pts[:, 1])
    ang  = np.degrees(np.arctan2(pts[:, 1], pts[:, 0])) % 360
    z0   = mesh.bounds[0, 2]
    nth  = int(round(360 / dth))
    nz   = int(np.ceil((mesh.bounds[1, 2] - z0) / dz))
    ith  = (ang / dth).astype(int) % nth
    iz   = np.clip(((pts[:, 2] - z0) / dz).astype(int), 0, nz - 1)
    if take == 'max':
        rmap = np.zeros((nz, nth)); np.maximum.at(rmap, (iz, ith), rad)
        rmap = nd.maximum_filter(rmap, size=3, mode=('nearest', 'wrap'))
    else:
        rmap = np.full((nz, nth), 99.0); np.minimum.at(rmap, (iz, ith), rad)
        rmap = nd.minimum_filter(rmap, size=3, mode=('nearest', 'wrap'))
    return rmap, z0


def blob_center(mask, dth, dz, z0):
    '''
    Center (angle, height) of the largest blob of a map mask, angle wrapping at 360.

    Args:
        mask (ndarray): boolean map (nz, nth)
        dth  (float): [deg] cell in angle
        dz   (float): [mm] cell in height
        z0   (float): [mm] z of the bottom row

    Returns:
        tuple: angle [deg], height [mm]
    '''
    lab, n = nd.label(mask, structure=np.ones((3, 3)))
    ## join blobs split by the 0/360 edge
    for a, b in zip(lab[:, 0], lab[:, -1]):
        if a and b and a != b:
            lab[lab == b] = a
    big    = np.bincount(lab.ravel())[1:].argmax() + 1
    iz, it = np.where(lab == big)
    ang    = np.radians(it * dth + dth / 2)
    th     = np.degrees(np.arctan2(np.sin(ang).mean(), np.cos(ang).mean())) % 360
    return th, z0 + (iz.mean() + 0.5) * dz


def rest_point(zin, tube_rmap, tz0):
    '''
    Where the pin is on the tube when button 2 locks it: the pocket plus the pin's offset from
    the button hole in the body.

    Args:
        zin       (ZipFile): the designer's 3mf
        tube_rmap (ndarray): tube outer radius map
        tz0       (float): [mm] z of the tube map's bottom row

    Returns:
        tuple: rest (angle [deg], height [mm]) and pocket center (angle, height), in the tube's coordinates
    '''
    body       = part_mesh(zin, parts['body'])
    bmap, bz0  = radius_map(body, (9.0, 16.0), 1.0, 0.2, 6_000_000, 'min', seed=3)
    zc         = bz0 + (np.arange(bmap.shape[0]) + 0.5) * 0.2
    inb        = ((zc > bz0 + 2.8) & (zc < bz0 + 95.0))[:, None]   # bore, above its floor, below the neck thread
    pin_th,  pin_z  = blob_center((bmap < 11.5) & inb, 1.0, 0.2, bz0)
    hole_th, hole_z = blob_center((bmap > 12.6) & inb, 1.0, 0.2, bz0)
    pk_th,   pk_z   = blob_center(tube_rmap < par['rhole'], par['dth'], par['dz'], tz0)
    print(f'body: pin at {pin_th:.0f} deg, z {pin_z - bz0:.1f}; button hole at {hole_th:.0f} deg, z {hole_z - bz0:.1f}; tube pocket at {pk_th:.0f} deg, z {pk_z:.1f}')
    return ((pk_th + pin_th - hole_th) % 360, pk_z + pin_z - hole_z), (pk_th, pk_z)


def solve(groove, start, dth, dz, z0):
    '''
    Shortest path of the pin's center from a start cell to the tube's open bottom end.

    Args:
        groove (ndarray): boolean groove map (nz, nth)
        start  (tuple): angle [deg], height [mm] near which the pin starts
        dth    (float): [deg] cell in angle
        dz     (float): [mm] cell in height
        z0     (float): [mm] z of the bottom row

    Returns:
        ndarray: (n, 2) path, unwrapped angle [deg] and height [mm] (both in the tube's coordinates)
    '''
    nz, nth = groove.shape
    ht, hz  = int(round(par['pin_th'] / dth)), int(round(par['pin_z'] / dz))
    pad     = np.concatenate([groove[:, -ht:], groove, groove[:, :ht]], 1)
    pad     = np.concatenate([np.ones((hz, pad.shape[1]), bool), pad], 0)   # open below the bottom end
    free    = nd.binary_erosion(pad, structure=np.ones((2 * hz + 1, 2 * ht + 1)), border_value=0)[hz:, ht:-ht]
    ## start at the free cell nearest the rest point
    fz, ft  = np.where(free)
    dang    = (ft * dth - start[0] + 180) % 360 - 180
    k       = np.argmin((dang / dth) ** 2 + ((z0 + fz * dz - start[1]) / dz) ** 2)
    s       = (fz[k], ft[k])
    prev    = {s: None}
    queue   = deque([s])
    while queue:
        a, b = queue.popleft()
        if a == 0:
            break
        for da, db in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c, d = a + da, (b + db) % nth
            if 0 <= c < nz and free[c, d] and (c, d) not in prev:
                prev[(c, d)] = (a, b)
                queue.append((c, d))
    path = [(a, b)]
    while prev[path[-1]] is not None:
        path.append(prev[path[-1]])
    path = np.array(path[::-1], float)
    th   = np.degrees(np.unwrap(np.radians(path[:, 1] * dth)))
    return np.c_[th, z0 + (path[:, 0] + 0.5) * dz]


def moves(path, jog=(2.0, 1.0)):
    '''
    Straight moves of a path, without the small jogs where the pin's center steps across a
    groove corner.

    Args:
        path (ndarray): (n, 2) unwrapped angle [deg], height [mm]
        jog  (tuple): moves under these sizes are dropped ([deg] turns, [mm] pulls)

    Returns:
        list: (kind, size, sign, start index, end index); kind 'turn' or 'pull', sign of the change
    '''
    kind   = np.where(np.diff(path[:, 0]) != 0, 'turn', 'pull')
    cut    = np.r_[0, np.where(kind[1:] != kind[:-1])[0] + 1, len(kind)]
    groups = [(kind[a], a, b) for a, b in zip(cut[:-1], cut[1:])]
    col    = {'turn': 0, 'pull': 1}
    keep   = [g for g in groups if abs(path[g[2], col[g[0]]] - path[g[1], col[g[0]]]) >= jog[col[g[0]]]]
    out    = []
    for k, a, b in keep:
        if out and out[-1][0] == k:
            a = out.pop()[1]
        out.append((k, a, b))
    return [(k, abs(path[b, col[k]] - path[a, col[k]]), np.sign(path[b, col[k]] - path[a, col[k]]), a, b) for k, a, b in out]


def draw(rmap, z0, path, steps, pocket, out, rout=11.82, bare=False, colours=None):
    '''
    Draw the unrolled maze, a little more than once around, with the path out.

    Args:
        rmap    (ndarray): tube outer radius map (nz, nth)
        z0      (float): [mm] z of the bottom row
        path    (ndarray): (n, 2) path from solve(), unwrapped angle [deg], height [mm]
        steps   (list): moves from moves()
        pocket  (tuple): button 2 pocket center, angle [deg] and height [mm]
        out     (str): png to write
        rout    (float): [mm] ridge radius, for true proportions
        bare    (bool): leave out the title and the list of moves (for a page that has them)
        colours (list): tube colours from the groove floor to the ridge (default: green)
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import patheffects
    from matplotlib.colors import LinearSegmentedColormap

    dth    = 360 / rmap.shape[1]
    th0    = path[0, 0]
    px, py = path[:, 0] - th0, path[:, 1] - z0       # [deg] from the rest line, [mm] from the open end
    lo, hi = px.min() - par['pad'], px.max() + par['pad']
    th     = np.arange(lo, hi, dth)
    img    = rmap[:, np.round((th + th0) / dth).astype(int) % rmap.shape[1]]
    hz     = rmap.shape[0] * par['dz']

    cmap = LinearSegmentedColormap.from_list('tube', colours or ['#0f2a17', '#1d5a2e', '#3c9a52', '#6cc27c'])
    fig, ax = plt.subplots(figsize=(11, 10))
    ax.imshow(np.clip(img, 10.0, rout), origin='lower', cmap=cmap, extent=[lo, hi, 0, hz], interpolation='bilinear')
    ## button 2 pocket: the flat recess (floor 9.5, edges reach the 10.0 groove floor) near its center
    zc   = z0 + (np.arange(img.shape[0]) + 0.5) * par['dz']
    dang = ((th + th0) - pocket[0] + 180) % 360 - 180
    near = (np.abs(zc - pocket[1])[:, None] < 6.0) & (np.abs(dang)[None, :] < 25.0)
    pk   = np.ma.masked_where(~(near & (img < 9.98)), np.ones_like(img))
    ax.imshow(pk, origin='lower', cmap=LinearSegmentedColormap.from_list('p', ['#6b5418', '#6b5418']), extent=[lo, hi, 0, hz], interpolation='nearest')
    ax.text(th[np.abs(dang).argmin()], pocket[1] - z0, 'button 2\npocket', color='w', fontsize=9, fontweight='bold', ha='center', va='center', zorder=4)
    ax.set_aspect(180 / (np.pi * rout))

    ## the same line on the tube appears twice, 360 deg apart
    for x in (0, -360, 360):
        if lo < x < hi:
            ax.axvline(x, color='w', ls=':', lw=1.2, alpha=0.8)
    ax.plot(px, py, color='#e8282b', lw=3.2, solid_capstyle='round', zorder=5)
    ax.plot(px[0], py[0], 'o', ms=13, mfc='#ffd400', mec='k', zorder=6)
    ax.annotate('', xy=(px[-1], -3), xytext=(px[-1], py[-1] + 4),
                arrowprops=dict(arrowstyle='-|>', color='#e8282b', lw=3.2, mutation_scale=22), zorder=6)

    ## numbered moves
    lines = []
    for k, (kind, size, sign, i, j) in enumerate(steps, 1):
        m = (i + j) // 2
        ax.text(px[m], py[m], str(k), ha='center', va='center', fontsize=11, fontweight='bold', color='k', zorder=7,
                bbox=dict(boxstyle='circle,pad=0.25', fc='w', ec='#e8282b', lw=1.5))
        if kind == 'turn':
            way = 'anticlockwise' if sign < 0 else 'clockwise'
            lines.append(f'{k}. turn {way} half a turn ({size:.0f}°)')
        else:
            lines.append(f'{k}. pull it out ({size:.0f} mm to the end)' if k == len(steps) else f'{k}. pull out {size:.0f} mm')
    ## a dark outline keeps the labels readable on any tube colour
    halo = [patheffects.withStroke(linewidth=2.5, foreground='k')]
    ax.text(px[0] - 5, py[0], 'start: locked\n(button 2 in)', color='#ffd400', fontsize=10, fontweight='bold', ha='right', va='center', zorder=7, path_effects=halo)
    ax.text(px[-1] - 5, 1.5, 'open end', color='w', fontsize=10, fontweight='bold', ha='right', va='bottom', zorder=7, path_effects=halo)

    ticks = np.arange(np.ceil(lo / 45) * 45, hi, 45)
    ax.set_xticks(ticks, [f'{t % 360:.0f}' for t in ticks])
    ax.set_xlabel('degrees around the tube (0 = the pin at rest; 0 is shown twice, the map runs past one turn)')
    ax.set_ylabel('height from the open end [mm]')
    ax.set_ylim(-4, hz)
    if not bare:
        ax.set_title('Snowman Maze Box: maze tube unrolled, seen from outside, cap at the top\n'
                     'red: the guide pin\'s way out (turns as seen from above)', fontsize=12)
        ax.text(1.02, 0.98, '\n'.join(lines), transform=ax.transAxes, va='top', ha='left', fontsize=11, family='monospace',
                bbox=dict(fc='w', ec='0.6'))
    fig.savefig(out, dpi=200, bbox_inches='tight')
    print('wrote', out)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--src', default=os.path.join(here, 'snowman_puzzle_makerworld.3mf'), help="the designer's 3mf")
    parser.add_argument('--out', default=os.path.join(here, 'out', 'snowman_maze_map.png'),   help='png to write')
    args = parser.parse_args()

    zin        = zipfile.ZipFile(args.src)
    tube       = part_mesh(zin, parts['tube'])
    rmap, z0   = radius_map(tube, (9.0, 99.0), par['dth'], par['dz'], par['ngrid'], 'max', seed=2)
    groove     = rmap < par['rgroove']
    rest, pkt  = rest_point(zin, rmap, z0)
    path       = solve(groove, rest, par['dth'], par['dz'], z0)
    steps      = moves(path)
    for kind, size, sign, i, j in steps:
        print(f'{kind} {size:6.1f} {"deg" if kind == "turn" else "mm"}  {"anticlockwise" if kind == "turn" and sign < 0 else "clockwise" if kind == "turn" else ""}')
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    draw(rmap, z0, path, steps, pkt, args.out)


if __name__ == '__main__':
    main()
