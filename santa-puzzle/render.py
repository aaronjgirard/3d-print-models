#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Pictures of the Santa maze box for the README and the assembly guide: Santa
closed, the parts laid out, cutaways of the mechanisms and one picture per
assembly step. Off-screen pyvista renders of the real meshes.

Usage:
    python render.py [--only NAME ...]     # out/renders/*.png
'''
import argparse
import os
import sys

import numpy as np
import pyvista as pv

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import santa as S
import maze as mzm

pv.OFF_SCREEN = True


def pvm(m):
    '''manifold to pyvista'''
    mesh = m.to_mesh()
    v    = np.asarray(mesh.vert_properties)[:, :3]
    f    = np.asarray(mesh.tri_verts)
    return pv.PolyData(v, np.c_[np.full(len(f), 3), f].ravel())


def split_hem(m, z, top_colour, low_colour):
    '''a part printed in two filaments: below z one colour, above it the other'''
    lo = m.trim_by_plane((0, 0, -1), -z)
    hi = m.trim_by_plane((0, 0, 1), z)
    return [(lo, low_colour), (hi, top_colour)]


def scene(pts, cfg, names=None, moves=None, alpha=None, hide=()):
    '''
    Coloured pieces of the closed Santa, optionally moved.

    Args:
        pts   (dict) : santa.parts output
        cfg   (dict) : config
        names (list) : parts to show (default all)
        moves (dict) : name -> (dx, dy, dz, rot_z [deg]) applied to the part
        alpha (dict) : name -> opacity
        hide  (tuple): parts left out

    Returns:
        list: (pyvista mesh, colour, opacity)
    '''
    cream, red = '#efe6d2', '#c8102e'
    sw = cfg['layers']['swap_z']
    out = []
    for name, p in pts.items():
        if (names is not None and name not in names) or name in hide:
            continue
        m = p['m']
        if moves and name in moves:
            dx, dy, dz, rz = moves[name]
            m = m.rotate((0, 0, rz)).translate((dx, dy, dz))
        op = (alpha or {}).get(name, 1.0)
        if name == 'body':
            for piece, col in split_hem(m, sw + (moves or {}).get(name, (0, 0, 0, 0))[2], red, cream):
                out.append((pvm(piece), col, op))
        elif name == 'hat':
            z0 = cfg['body']['height'] + cfg['head']['seat_z'] + (moves or {}).get(name, (0, 0, 0, 0))[2]
            for piece, col in split_hem(m, z0 + sw, red, cream):
                out.append((pvm(piece), col, op))
        else:
            out.append((pvm(m), p['colour'], op))
    return out


def shot(items, path, view='front', size=(900, 1200), zoom=1.0, focus=None, elev=12.0, azim=-28.0, parallel=False):
    '''
    Render pieces to a png.

    Args:
        items (list) : (mesh, colour, opacity)
        path  (str)  : png to write
        view  (str)  : 'front' or 'free' (elevation and azimuth from the front)
        size  (tuple): pixels
        zoom  (float): camera zoom
        focus (tuple): point to look at (default: centre of the pieces)
        elev  (float): [deg] camera elevation
        azim  (float): [deg] camera azimuth from the front, positive to Santa's left
        parallel (bool): parallel projection
    '''
    pl = pv.Plotter(off_screen=True, window_size=size)
    pl.set_background('white')
    for mesh, col, op in items:
        pl.add_mesh(mesh, color=col, opacity=op, smooth_shading=True, specular=0.25, specular_power=12,
                    split_sharp_edges=True, feature_angle=35)
    b  = np.array([m.bounds for m, _, _ in items])
    lo = np.array([b[:, 0].min(), b[:, 2].min(), b[:, 4].min()])
    hi = np.array([b[:, 1].max(), b[:, 3].max(), b[:, 5].max()])
    c  = (lo + hi) / 2 if focus is None else np.asarray(focus, float)
    d  = 3.2 * np.linalg.norm(hi - lo)
    e, a = np.radians(elev), np.radians(azim)
    pos = c + d * np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])
    pl.camera_position = [tuple(pos), tuple(c), (0, 0, 1)]
    if parallel:
        pl.enable_parallel_projection()
    pl.camera.zoom(zoom)
    pl.enable_anti_aliasing('ssaa')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pl.screenshot(path)
    pl.close()
    trim(path)
    print('wrote', path)


def trim(path, pad=24):
    '''crop a white-background png to its content plus a margin'''
    from PIL import Image, ImageChops
    im  = Image.open(path).convert('RGB')
    box = ImageChops.difference(im, Image.new('RGB', im.size, 'white')).getbbox()
    if box:
        x0, y0, x1, y1 = box
        im.crop((max(x0 - pad, 0), max(y0 - pad, 0), min(x1 + pad, im.width), min(y1 + pad, im.height))).save(path)


def money(cfg, n=66.0):
    '''a rolled note in the tube (assembly frame, Santa closed): a green cylinder from the cap up'''
    t = cfg['tube']
    z = t['z0'] + cfg['thread']['len'] + 0.3
    return S.cyl(t['cavity_r'] - 0.8, z, z + n)


def steps(pts, cfg, maze, out):
    '''one picture per assembly and opening step'''
    hz  = cfg['body']['height']
    zb  = S.belt_z(cfg)
    b   = cfg['boss']
    fig = lambda n: os.path.join(out, n + '.png')
    green = '#4f8f3a'
    face_parts = ['head', 'face', 'eye_l', 'eye_r', 'nose']
    ## 1 face: eyes and nose out in front, the face plate a little out
    mv = {'face': (0, -10, 0, 0), 'eye_l': (0, -18, 0, 0), 'eye_r': (0, -18, 0, 0), 'nose': (0, -26, 0, 0)}
    shot(scene(pts, cfg, face_parts, mv), fig('step1_face'), zoom=1.7, elev=10, azim=-62, size=(900, 800), focus=(0, -16, hz + 24))
    ## 2 body: belt up above the shoulders, buttons, boots and mittens out
    body_parts = ['body', 'belt', 'button1', 'button2', 'button3', 'boot_l', 'boot_r', 'mitten_l', 'mitten_r']
    mv = {'belt': (0, 0, 62, 0), 'button1': (0, -12, 0, 0), 'button2': (0, -12, 0, 0), 'button3': (0, -12, 0, 0),
          'boot_l': (0, -14, -4, 0), 'boot_r': (0, -14, -4, 0), 'mitten_l': (8, -10, 0, 0), 'mitten_r': (-8, -10, 0, 0)}
    shot(scene(pts, cfg, body_parts, mv), fig('step2_body'), zoom=1.45, elev=14, azim=-30, size=(900, 1100))
    ## 3 head onto the tube's boss
    mv = {'head': (0, 0, 30, 0), 'face': (0, 0, 30, 0), 'eye_l': (0, 0, 30, 0), 'eye_r': (0, 0, 30, 0), 'nose': (0, 0, 30, 0)}
    shot(scene(pts, cfg, ['tube'] + face_parts, mv), fig('step3_head_on_tube'), zoom=1.5, elev=18, azim=-150, size=(800, 1100))
    ## 4 money in, cap below with the key
    it = scene(pts, cfg, ['tube'], alpha={'tube': 0.35})
    it.append((pvm(money(cfg)), green, 1.0))
    it += scene(pts, cfg, ['cap'], {'cap': (0, 0, -22, 0)})
    key = S.key(cfg).rotate((90, 0, 0)).rotate((0, 0, 90)).translate((0, 0, cfg['tube']['z0'] - 46))
    it.append((pvm(key), pts['key']['colour'], 1.0))
    shot(it, fig('step4_money'), zoom=1.5, elev=10, azim=-30, size=(700, 1200))
    ## 5 tube going into the body (body see-through), halfway through the maze
    path = maze.path()
    k    = len(path) // 2
    th, z = mzm.cell_ang(cfg, path[k][1]), mzm.cell_z(cfg, path[k][0])
    rz   = cfg['body']['pin_ang'] - th
    dz   = cfg['body']['pin_z'] - cfg['tube']['z0'] - z
    head_tube = ['tube', 'head', 'face', 'eye_l', 'eye_r', 'nose']
    mv   = {n: (0, 0, dz, rz) for n in head_tube}
    it   = scene(pts, cfg, ['body'], alpha={'body': 0.22}) + scene(pts, cfg, head_tube, mv)
    shot(it, fig('step5_maze_in'), zoom=1.35, elev=12, azim=-25, size=(800, 1200))
    ## 6 buckle going in through the belt
    closed = ['body', 'belt', 'button1', 'button2', 'button3', 'boot_l', 'boot_r', 'mitten_l', 'mitten_r'] + head_tube
    it = scene(pts, cfg, closed) + scene(pts, cfg, ['buckle'], {'buckle': (0, -26, 0, 0)})
    shot(it, fig('step6_buckle'), zoom=2.8, elev=10, azim=-40, size=(900, 800), focus=(0, -30, zb))
    ## 7 key into the slot on the head
    it = scene(pts, cfg, ['head', 'face', 'eye_l', 'eye_r', 'nose']) + scene(pts, cfg, ['key'], {'key': (0, 0, 26, 0)})
    shot(it, fig('step7_key'), zoom=1.9, elev=30, azim=-35, size=(800, 900), focus=(0, 0, hz + 40))
    ## 8 hat on and locked, then the pin down the tip, then the pom-pom
    up = 34
    mv = {'hat': (0, 0, up, b['lock_turn']), 'gravity_pin': (0, 0, up + 46, b['lock_turn']), 'pompom': (0, 0, up + 30, b['lock_turn'])}
    it = scene(pts, cfg, ['head', 'face', 'eye_l', 'eye_r', 'nose', 'key', 'hat', 'gravity_pin', 'pompom'], mv, hide=('key',))
    shot(it, fig('step8_hat'), zoom=1.45, elev=14, azim=-30, size=(800, 1200))
    ## cutaway of the hat lock: the pin down in its hole when Santa stands, back in the hat when he is upside down
    cut = S.box(-60, 0, -60, 60, -10, 400)
    lock = ['head', 'hat', 'gravity_pin', 'pompom', 'key']
    it = []
    for n in lock:
        p = pts[n]['m'] ^ cut
        if not p.is_empty():
            it.append((pvm(p), pts[n]['colour'] if n != 'gravity_pin' else '#2060d0', 1.0))
    shot(it, fig('lock_cutaway'), zoom=2.2, elev=0, azim=90, size=(900, 900), focus=(0, 0, hz + 50), parallel=True)
    ## opening 1: upside down, the hat turned and coming off, the key falling out
    tr = 9.0
    mv = {'hat': (0, 0, 30, b['lock_turn']), 'pompom': (0, 0, 30, b['lock_turn']),
          'gravity_pin': (0, 0, 30 + tr, b['lock_turn']), 'key': (0, 0, 14, 0)}
    it = scene(pts, cfg, closed + ['buckle', 'hat', 'pompom', 'gravity_pin', 'key'], mv)
    for mesh, _, _ in it:
        mesh.rotate_x(180, point=(0, 0, 0), inplace=True)
        mesh.translate((0, 0, 260), inplace=True)
    shot(it, fig('open1_upside_down'), zoom=1.6, elev=10, azim=-30, size=(800, 1200), focus=(0, 0, 260 - hz - 30))
    ## opening 2: key in the buckle, turned, pulling it out
    k2 = S.key(cfg).translate((0, 0, -cfg['key']['t'] / 2)).rotate((0, 0, 180))
    tip = k2.bounding_box()[4]
    y_out = cfg['buckle']['seat_y'] - cfg['buckle']['face_t']
    k2 = k2.translate((0, y_out - tip + cfg['buckle']['face_t'] + 0.6 + cfg['key']['bar_h'], 0)).rotate((0, 90, 0)).translate((0, -14, zb))
    it = scene(pts, cfg, closed) + scene(pts, cfg, ['buckle'], {'buckle': (0, -14, 0, 0)})
    it.append((pvm(k2), pts['key']['colour'], 1.0))
    shot(it, fig('open2_buckle'), zoom=2.6, elev=10, azim=-40, size=(900, 800), focus=(0, -34, zb))
    ## opening 3: the head on its way out (the last row)
    th, z = mzm.cell_ang(cfg, path[-1][1]), mzm.cell_z(cfg, path[-1][0]) - 4
    mv = {n: (0, 0, cfg['body']['pin_z'] - cfg['tube']['z0'] - z, cfg['body']['pin_ang'] - th) for n in head_tube}
    it = scene(pts, cfg, ['body', 'belt', 'button1', 'button2', 'button3', 'boot_l', 'boot_r', 'mitten_l', 'mitten_r'] ) + scene(pts, cfg, head_tube, mv)
    shot(it, fig('open3_head_out'), zoom=1.2, elev=12, azim=-30, size=(800, 1300))
    ## opening 4: cap off, the money out
    it = scene(pts, cfg, ['tube'] + face_parts)
    it.append((pvm(money(cfg).translate((0, 0, -60))), green, 1.0))
    it += scene(pts, cfg, ['cap'], {'cap': (14, 0, -30, 0)})
    shot(it, fig('open4_money'), zoom=1.3, elev=10, azim=-30, size=(800, 1200))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--only', nargs='*', default=None)
    parser.add_argument('--out', default=os.path.join(here, 'out', 'renders'))
    args = parser.parse_args()
    cfg  = mzm.load_cfg()
    pts, maze = S.parts(cfg)
    want = lambda n: args.only is None or n in args.only
    if want('closed'):
        shot(scene(pts, cfg), os.path.join(args.out, 'closed.png'), zoom=1.9)
        shot(scene(pts, cfg), os.path.join(args.out, 'closed_side.png'), zoom=1.9, azim=-70)
        shot(scene(pts, cfg), os.path.join(args.out, 'closed_back.png'), zoom=1.9, azim=160)
    if want('steps'):
        steps(pts, cfg, maze, args.out)


if __name__ == '__main__':
    main()
