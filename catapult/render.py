## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''Previews: cocked with a mini candy cane in the spoon, and at the stop, from the side and three-quarter.'''
import os
import argparse
import numpy as np
import pyvista as pv
import catapult as C

pv.OFF_SCREEN = True
COL = {'base': '#d9a55b', 'arm': '#8a5a2b', 'wheel': '#262626', 'axle': '#9a9a9a',
       'pivot': '#9a9a9a', 'cap': '#e07b24'}


def pvm(m):
    mesh = m.to_mesh()
    v    = np.asarray(mesh.vert_properties)[:, :3]
    f    = np.asarray(mesh.tri_verts)
    return pv.PolyData(v, np.c_[np.full(len(f), 3), f].ravel())


def candy_cane(stick=48.0, hook_r=8.0, r=3.0):
    '''Mini candy cane lying flat (stick along -x from the origin, hook curling toward +y) as a striped tube.'''
    xs  = np.linspace(0, -stick, 40)
    pts = [(x, 0, 0) for x in xs]
    for t in np.linspace(0, np.pi, 30)[1:]:
        pts.append((-stick - hook_r * np.sin(t), hook_r - hook_r * np.cos(t), 0))
    line = pv.Spline(np.array(pts), 300)
    tube = line.tube(radius=r, n_sides=24)
    arc  = np.cumsum(np.r_[0, np.linalg.norm(np.diff(line.points, axis=0), axis=1)])
    ## stripes: arc length plus a twist around the tube
    idx  = np.array([np.argmin(np.linalg.norm(line.points - q, axis=1)) for q in tube.points])
    tube['stripe'] = ((arc[idx] + 2 * (tube.points[:, 1] + tube.points[:, 2])) // 6 % 2).astype(float)
    return tube


def cane_at(p, phi):
    '''Cane lying in the bowl, its stick toward the pivot, moved with the arm.'''
    cane = candy_cane()
    cane.translate((-p['spoon_s'] + 28, -4.0, p['arm_hh'] + p['spoon_rim'] - p['bowl_d'] + 3.2), inplace=True)
    cane.rotate_y(phi, point=(0, 0, 0), inplace=True)
    cane.translate((p['pivot_x'], 0, p['pivot_z']), inplace=True)
    return cane


def band_path(p, phi, notch, r_band=1.0):
    '''Rubber band loop, as fitted: one end pushed under the anchor bar from front to back, both ends
    brought up and hooked together over the tail notch. The band runs down to the bar's front-bottom
    corner, under the bar to the back, up behind it and over its top back to the tail. Returns the closed
    centerline in the base frame.'''
    a    = np.radians(phi)
    pv_  = np.array([p['pivot_x'], p['pivot_z']])
    lz   = p['arm_hh'] - p['notch_d'] + r_band
    nx   = pv_ + np.array([notch * np.cos(a) + lz * np.sin(a), -notch * np.sin(a) + lz * np.cos(a)])
    yt   = p['tail_w'] / 2 + r_band
    h    = p['anchor_sz'] / 2
    xf   = p['anchor_x'] + h + r_band
    xr   = p['anchor_x'] - h - r_band
    zb   = p['anchor_z0'] - r_band
    zt   = p['anchor_z0'] + p['anchor_sz'] + r_band
    pts  = [(nx[0], yt, nx[1]),
            (xf, 1.5, zb), (xr, 0.5, zb), (xr, -0.5, zt),
            (nx[0], -yt, nx[1]),
            (nx[0], yt, nx[1])]
    return np.array(pts)


def band_scene(d, phi, notch, cam, size=(1400, 1000)):
    '''Cutaway of the band: everything nearer the viewer than the inside face of the near tower is
    cut off, so the anchor bar, the tail and the band show solid. Parts are labeled.'''
    p    = d['par']
    keep = C.M.cube((400, 200, 300)).translate((-200, -p['tower_gap'] / 2 + 0.1, -50))
    pl   = pv.Plotter(off_screen=True, window_size=size)
    pl.set_background('white')
    for k, m in C.assembly(d, phi).items():
        cut = m ^ keep
        if not cut.is_empty():
            pl.add_mesh(pvm(cut), color=COL[k.rstrip('0123456789')], specular=0.3)
    loop = pv.MultipleLines(band_path(p, phi, notch)).tube(radius=1.0, n_sides=16)
    pl.add_mesh(loop, color='#ff3b8b', smooth_shading=True)
    bp   = band_path(p, phi, notch)
    lab  = {'anchor bar: band goes under it, front to back': (p['anchor_x'] - 8, -12, p['anchor_z0'] - 6),
            'both ends of the band over one tail notch': bp[0] + np.array([4, -12, 8]),
            'pivot': (p['pivot_x'], -12, p['pivot_z'] + 12)}
    pl.add_point_labels(np.array(list(lab.values()), float), list(lab.keys()), font_size=24,
                        point_size=1, shape_opacity=0.85, always_visible=True)
    pl.enable_lightkit()
    pl.camera_position = cam
    return pl


def scene(d, phi, cam, cane=True, size=(1400, 1000)):
    p  = d['par']
    pl = pv.Plotter(off_screen=True, window_size=size)
    pl.set_background('white')
    for k, m in C.assembly(d, phi).items():
        pl.add_mesh(pvm(m), color=COL[k.rstrip('0123456789')], specular=0.3, smooth_shading=False)
    name = C.name_plate(p)
    if not name.is_empty():
        side = -1 if p['name_side'] < 0 else 1
        pl.add_mesh(pvm(name.translate((0, 0.03 * side, 0))), color='#c0392b', specular=0.3)
    if cane:
        pl.add_mesh(cane_at(p, phi), scalars='stripe', cmap=['#f5f5f5', '#d01f2a'], show_scalar_bar=False, smooth_shading=True)
    ground = pv.Plane(center=(0, 0, p['axle_z'] - p['wheel_r'] - 0.1), direction=(0, 0, 1), i_size=500, j_size=400)
    pl.add_mesh(ground, color='#eef3f8')
    pl.enable_lightkit()
    pl.camera_position = cam
    return pl


def main(out):
    os.makedirs(out, exist_ok=True)
    d    = C.build()
    rest = d['rest_deg']
    stop = d['par']['stop_deg']
    views = {'side': [(0, -420, 60), (-5, 0, 55), (0, 0, 1)],
             'three_quarter': [(-260, -300, 220), (-5, 0, 45), (0, 0, 1)],
             'name_side': [(120, -300, 120), (-5, 0, 30), (0, 0, 1)]}
    for name, cam in views.items():
        scene(d, rest, cam).screenshot(os.path.join(out, 'cocked_%s.png' % name))
        scene(d, stop, cam, cane=False).screenshot(os.path.join(out, 'stop_%s.png' % name))
    p    = d['par']
    for name, cam in {'band_side': [(36, -200, 30), (36, 0, 24), (0, 0, 1)],
                      'band_three_quarter': [(120, -150, 110), (34, 0, 20), (0, 0, 1)]}.items():
        band_scene(d, stop, p['notch_x'][1], cam).screenshot(os.path.join(out, '%s.png' % name))
    print('renders in', out)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(C.HERE, 'out', 'renders'))
    main(ap.parse_args().out)
