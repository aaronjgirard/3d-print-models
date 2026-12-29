## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
pictures of the planter: painted-look views with googly eyes, a cut through
the pot with the insert standing on its ribs, close-ups of the tongue, a
dimensioned drawing and a paint-by-number guide.

usage: python render.py [--config config.json] [--out out/renders]
'''
import argparse
import os

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, Polygon
import pyvista as pv
import manifold3d as m3
from manifold3d import Manifold as mfd

import planter as pl

pv.OFF_SCREEN = True

col = {
    'silk'   : '#e9b824',       # placeholder silk color
    'mouth'  : '#5a1a12',       # painted mouth
    'teeth'  : '#f6f3ea',       # painted teeth
    'tongue' : '#e8506a',       # painted tongue
    'white'  : '#fafafa',       # googly eye body
    'black'  : '#101010',       # googly eye pupil
    'insert' : '#b5653c',       # the flower planter
    'water'  : '#4aa3df',       # pooled water
}


def pvm(solid):
    '''
    Manifold to a pyvista mesh.
    '''
    mesh = solid.to_mesh()
    vert = np.asarray(mesh.vert_properties)[:, :3]
    tris = np.asarray(mesh.tri_verts)
    return pv.PolyData(vert, np.c_[np.full(len(tris), 3), tris].ravel())


def eye_ellipse(par, num):
    '''
    Center, width and height of an eye pad as seen from the front.
    '''
    rad = pl.r_out(par, par['eye_z'][num])
    phi = par['eye_u'][num] / rad
    return (rad * np.sin(phi), par['eye_z'][num]), par['eye_dia'][num] * np.cos(phi), par['eye_dia'][num]


def paint_layers(par):
    '''
    Thin skins on the faces that get painted, and the googly eyes.

    Returns:
        list: (manifold, color) pairs.
    '''
    f2d    = pl.face_2d(par)
    skin   = 0.06
    mouth  = f2d['mouth'].extrude(skin).translate((0, 0, par['mouth_raise']))
    teeth  = f2d['teeth'].extrude(skin).translate((0, 0, par['teeth_raise']))
    out    = [(pl.wrap(par, mouth), col['mouth']), (pl.wrap(par, teeth), col['teeth']),
              (pl.wrap(par, pl.tongue_relief(par, f2d, lift=skin), refine=0.3), col['tongue'])]
    ## the pupils hang at different places, as on loose googly eyes
    look   = ((0.25, -0.20), (-0.15, -0.30))
    for num in range(len(par['eye_u'])):
        rad   = par['eye_dia'][num] / 2
        frame = pl.eye_frame(par, num)
        white = mfd.cylinder(2.6, rad, rad - 1.2, 96).translate((0, 0, par['eye_proud']))
        pupil = mfd.cylinder(0.3, 0.55 * rad, 0.55 * rad, 64).translate(
            (look[num % 2][0] * rad, look[num % 2][1] * rad, par['eye_proud'] + 2.6))
        out  += [(white.transform(frame), col['white']), (pupil.transform(frame), col['black'])]
    return out


def scene(par, parts, paint=True, size=(1400, 1300)):
    '''
    Plotter holding the planter in silk color, with the painted faces and eyes when paint is set.
    '''
    plt3 = pv.Plotter(off_screen=True, window_size=size)
    plt3.set_background('white')
    for solid in [parts['body']] + parts['legs']:
        plt3.add_mesh(pvm(solid), color=col['silk'], specular=0.6, specular_power=25)
    if paint:
        for solid, color in paint_layers(par):
            plt3.add_mesh(pvm(solid), color=color, specular=0.3)
    plt3.enable_lightkit()
    return plt3


def insert_solid(par):
    '''
    The flower planter as a thin-walled cup standing on the ribs.
    '''
    r0, r1, hgt = par['insert_dia_bot'] / 2, par['insert_dia_top'] / 2, par['insert_hgt']
    cup = mfd.cylinder(hgt, r0, r1, 128) - mfd.cylinder(hgt, r0 - 1.0, r1 - 1.0, 128).translate((0, 0, 1.0))
    return cup.translate((0, 0, par['z_seat']))


def shoot(plt3, cam, path):
    plt3.camera_position = cam
    plt3.screenshot(path)
    plt3.close()
    print('wrote', path)


def views(par, parts, out):
    '''
    Front, three-quarter, back and top views.
    '''
    mid = par['hgt'] / 2
    shoot(scene(par, parts), [(0, -430, mid + 40), (0, -15, mid - 8), (0, 0, 1)], f'{out}/front.png')
    shoot(scene(par, parts), [(190, -370, mid + 110), (0, -15, mid - 12), (0, 0, 1)], f'{out}/front_quarter.png')
    shoot(scene(par, parts), [(-110, 400, mid + 90), (0, 0, mid - 8), (0, 0, 1)], f'{out}/back.png')
    shoot(scene(par, parts), [(0, -150, par['hgt'] + 330), (0, -12, 20), (0, 0, 1)], f'{out}/top.png')


def cut_view(par, parts, out):
    '''
    The pot cut on the plane x = 0, seen from +x, with the insert on its ribs and water in the pool.
    '''
    half  = mfd.cube((400, 400, 400)).translate((-400, -200, -10))
    plt3  = pv.Plotter(off_screen=True, window_size=(1400, 1300))
    plt3.set_background('white')
    for solid in [parts['body']] + parts['legs']:
        plt3.add_mesh(pvm(solid ^ half), color=col['silk'], specular=0.4, smooth_shading=True,
                      split_sharp_edges=True, feature_angle=35)
    plt3.add_mesh(pvm(insert_solid(par) ^ half), color=col['insert'], opacity=0.9)
    pool  = pl.revolve(par, pl.cavity_profile(par, top=par['z_seat'] - 3.0)) - pl.ribs(par)
    plt3.add_mesh(pvm(pool ^ half), color=col['water'], opacity=0.55)
    plt3.enable_lightkit()
    shoot(plt3, [(400, -150, par['hgt'] / 2 + 190), (0, -12, par['hgt'] / 2 - 12), (0, 0, 1)], f'{out}/cut.png')


def tongue_closeup(par, parts, out):
    '''
    Close views of the mouth and tongue: painted from the front, and unpainted from the side
    under a low light, so the shape of the surface shows.
    '''
    p0, dirn, s0, s1 = pl.face_2d(par)['axis']
    mid  = p0 + dirn * (s0 + s1) / 2
    rad  = pl.r_out(par, mid[1])
    aim  = (rad * np.sin(mid[0] / rad), -rad * np.cos(mid[0] / rad), mid[1])
    plt3 = pv.Plotter(off_screen=True, window_size=(2400, 1100), shape=(1, 3), border=False)
    cams = (('painted, from the front', True, (aim[0] + 10, aim[1] - 120, aim[2] + 20)),
            ('as printed, from the side', False, (aim[0] + 115, aim[1] - 55, aim[2] + 5)),
            ('as printed, from below', False, (aim[0] - 40, aim[1] - 95, aim[2] - 70)))
    for i, (title, paint, eye) in enumerate(cams):
        plt3.subplot(0, i)
        plt3.set_background('white')
        plt3.add_mesh(pvm(parts['body']), color=col['silk'], specular=0.5, specular_power=20)
        if paint:
            for solid, color in paint_layers(par):
                plt3.add_mesh(pvm(solid), color=color, specular=0.35, specular_power=15)
        plt3.add_text(title, font_size=15, color='black', position='upper_edge')
        plt3.enable_lightkit()
        plt3.camera_position = [eye, aim, (0, 0, 1)]
    plt3.screenshot(f'{out}/tongue_closeup.png')
    plt3.close()
    print('wrote', f'{out}/tongue_closeup.png')


## ---------------- dimensioned drawing ----------------
def dim_h(ax, x0, x1, y, text, above=True, color='k'):
    ax.annotate('', (x0, y), (x1, y), arrowprops=dict(arrowstyle='<->', color=color, lw=0.9))
    ax.text((x0 + x1) / 2, y + (1.2 if above else -1.2), text, ha='center', va='bottom' if above else 'top',
            fontsize=9, color=color)


def dim_v(ax, x, y0, y1, text, left=True, color='k'):
    ax.annotate('', (x, y0), (x, y1), arrowprops=dict(arrowstyle='<->', color=color, lw=0.9))
    ax.text(x + (-1.2 if left else 1.2), (y0 + y1) / 2, text, ha='right' if left else 'left', va='center',
            fontsize=9, color=color, rotation=90)


def note(ax, xy, xytext, text):
    ax.annotate(text, xy, xytext, fontsize=9, arrowprops=dict(arrowstyle='-', color='0.3', lw=0.7), va='center')


def section_panel(ax, par):
    '''
    Section through the pot axis with the insert, ribs and pool.
    '''
    hgt, zs = par['hgt'], par['z_seat']
    outer   = pl.outer_profile(par)
    cavity  = pl.cavity_profile(par, top=hgt)
    rib = np.array([(par['rib_rin'], par['floor']), (pl.r_in(par, par['floor'] + 4), par['floor']),
                    (par['r_seat'], zs), (par['rib_rin'], zs)])
    wall = np.r_[outer[:-1], cavity[:-1][::-1]]
    for sgn in (-1, 1):
        ax.add_patch(Polygon(np.c_[sgn * rib[:, 0], rib[:, 1]], closed=True, fc='#f3dfa0', ec='0.45', lw=0.6, zorder=1))
        ax.add_patch(Polygon(np.c_[sgn * wall[:, 0], wall[:, 1]], closed=True, fc=col['silk'], ec='k', lw=0.8, zorder=3))
    lvl = zs - 3.0
    ax.add_patch(Polygon([(-pl.r_in(par, lvl), lvl), (pl.r_in(par, lvl), lvl), (pl.r_in(par, 4) - 1.5, par['floor']),
                          (-pl.r_in(par, 4) + 1.5, par['floor'])], closed=True, fc=col['water'], ec='none',
                         alpha=0.45, zorder=2))
    r0, r1 = par['insert_dia_bot'] / 2, par['insert_dia_top'] / 2
    ax.plot([-r1, -r0, r0, r1], [zs + par['insert_hgt'], zs, zs, zs + par['insert_hgt']], '--', color=col['insert'], lw=1.6)
    ax.text(0, zs + 0.55 * par['insert_hgt'], 'flower planter\n%.0f bottom, %.0f top,\n%.0f tall (dashed)' % (
        2 * r0, 2 * r1, par['insert_hgt']), ha='center', va='center', fontsize=9, color=col['insert'])
    ax.text(0, par['floor'] + 4.2, 'pool %.0f mL' % pl.pool_volume(par), ha='center', va='center', fontsize=8.5,
            color='#0d3f63', zorder=4)

    ro = pl.r_out(par, hgt)
    dim_h(ax, -ro, ro, hgt + 13, 'outside at the rim %.1f' % (2 * ro))
    dim_h(ax, -pl.r_in(par, hgt), pl.r_in(par, hgt), hgt + 4, 'inside at the rim %.1f' % (2 * pl.r_in(par, hgt)))
    dim_h(ax, -par['r_seat'], par['r_seat'], zs + 9, 'inside at the seat %.1f' % (2 * par['r_seat']))
    dim_h(ax, -par['r_bot'], par['r_bot'], -5, 'flat bottom %.1f' % (2 * par['r_bot']), above=False)
    dim_v(ax, -ro - 9, 0, hgt, 'height %.2f' % hgt)
    dim_v(ax, ro + 6, par['floor'], zs, 'pool %.0f' % par['pool_hgt'], left=False)
    dim_v(ax, ro + 16, zs, hgt, 'insert seat to rim %.0f' % (hgt - zs), left=False)
    note(ax, (pl.r_in(par, 40) + par['wall'] / 2, 40), (ro + 22, 40), 'wall %.1f' % par['wall'])
    note(ax, (-20, par['floor'] / 2), (-ro - 30, -14), 'floor %.2f, solid' % par['floor'])
    note(ax, (-0.6 * par['r_seat'], zs - 3), (-ro - 34, zs + 6), '%d ribs, %.0f wide\n(behind the cut)' % (par['rib_num'], par['rib_wid']))
    ax.set_title('section through the pot', fontsize=11)
    ax.set_xlim(-ro - 38, ro + 34)
    ax.set_ylim(-22, hgt + 24)
    ax.set_aspect('equal')
    ax.axis('off')


def front_panel(ax, par):
    '''
    Front view: silhouette, face parts projected onto the plane of the picture, arm centerlines.
    '''
    hgt = par['hgt']

    def proj(pts):
        rad = pl.r_out(par, pts[:, 1])
        return np.c_[rad * np.sin(pts[:, 0] / rad), pts[:, 1]]

    outer = pl.outer_profile(par)[1:-1]
    ax.add_patch(Polygon(np.r_[np.c_[-outer[:, 0], outer[:, 1]], outer[::-1]], closed=True, fc=col['silk'], ec='k',
                         lw=0.8, alpha=0.55))
    f2d = pl.face_2d(par)
    for key, color in (('mouth', col['mouth']), ('teeth', col['teeth']), ('tongue', col['tongue'])):
        for poly in f2d[key].to_polygons():
            ax.add_patch(Polygon(proj(np.asarray(poly)), closed=True, fc=color, ec='k', lw=0.6))
    p0, dirn, s0, s1 = f2d['axis']
    line = proj(np.array([p0 + dirn * (s0 + 0.2 * (s1 - s0)), p0 + dirn * (s0 + 0.75 * (s1 - s0))]))
    ax.plot(line[:, 0], line[:, 1], color='#a02040', lw=1.6, solid_capstyle='round')
    eyes = [eye_ellipse(par, num) for num in range(len(par['eye_u']))]
    for ctr, wid, tall in eyes:
        ax.add_patch(Ellipse(ctr, wid, tall, fc='white', ec='k', lw=0.9))
    for sx in (-1, 1):
        _, pts = pl.arm(par, sx)
        line   = pts[:, [0, 2]]
        tang   = np.gradient(line, axis=0)
        nrm    = np.c_[-tang[:, 1], tang[:, 0]] / np.linalg.norm(tang, axis=1)[:, None]
        rads   = np.linspace(par['arm_rad0'], par['arm_rad1'], len(line))[:, None]
        ax.add_patch(Polygon(np.r_[line + nrm * rads, (line - nrm * rads)[::-1]], closed=True, fc='#c9982a',
                             ec='k', lw=0.6, zorder=0 if abs(line[0, 0]) < 1 else 1))

    (c0, w0, t0), (c1, w1, t1) = eyes[0], eyes[-1]
    top = max(c0[1] + t0 / 2, c1[1] + t1 / 2)
    dim_h(ax, c0[0] - w0 / 2, c0[0] + w0 / 2, top + 3, 'flat pad %.0f' % par['eye_dia'][0])
    dim_h(ax, c1[0] - w1 / 2, c1[0] + w1 / 2, top + 3, 'flat pad %.0f' % par['eye_dia'][-1])
    dim_v(ax, -pl.r_out(par, hgt) - 24, 0, c0[1], 'eye center at %.0f' % c0[1])
    dim_v(ax, -pl.r_out(par, hgt) - 12, 0, c1[1], 'eye center at %.0f' % c1[1])
    mbox = f2d['mouth'].bounds()
    note(ax, (mbox[2] - 6, mbox[3] - 9), (pl.r_out(par, hgt) + 10, mbox[3] - 4),
         'mouth %.0f wide, %.1f proud, turned %.0f deg;\nteeth %.1f proud' % (
             par['mouth_wid'], par['mouth_raise'], par['face_tilt'], par['teeth_raise']))
    tbox = f2d['tongue'].bounds()
    note(ax, (tbox[2] - 3, tbox[1] + 7), (pl.r_out(par, hgt) + 10, tbox[1] + 2),
         'tongue %.0f wide, rounded,\nup to %.1f proud, down to %.0f' % (par['tongue_wid'], par['tongue_edge'] + par['tongue_thk'], tbox[1]))
    note(ax, (c1[0] + w1 / 2 - 2, c1[1] - 4), (pl.r_out(par, hgt) + 10, c1[1] + 4),
         'eye pads flat,\n%.1f to %.1f proud' % (par['eye_proud'], par['eye_proud'] + pl.eye_sag(par, 0)))
    _, pts = pl.arm(par, 1)
    note(ax, (pts[12, 0], pts[12, 2]), (pl.r_out(par, hgt) + 14, 14),
         'arms %.1f thick at the\nshoulder, %.1f at the wrist' % (2 * par['arm_rad0'], 2 * par['arm_rad1']))
    ax.set_title('front view (the back is plain)', fontsize=11)
    ax.set_xlim(-pl.r_out(par, hgt) - 34, pl.r_out(par, hgt) + 64)
    ax.set_ylim(-22, hgt + 24)
    ax.set_aspect('equal')
    ax.axis('off')


def paint_guide(par, out):
    '''
    Paint by number: the face in outline with a number in every area, the finished colors, and
    a key with the mix for each number.
    '''
    key = [('1', 'mouth', '#5a2416', 'red + green, about 4 : 1 (dark brown)'),
           ('2', 'teeth', col['teeth'], 'white, two thin coats'),
           ('3', 'tongue', '#ee7d92', 'white + red, about 3 or 4 : 1, with a touch of orange;\nover a white undercoat'),
           ('4', 'groove in the tongue', '#c2486a', 'the tongue mix with a little more red, fine brush'),
           ('5', 'eye pads', '#ffffff', 'no paint: glue a 20 mm googly eye on each'),
           ('0', 'everything else', col['silk'], 'no paint: leave the silk')]
    tint = {row[0]: row[2] for row in key}
    f2d  = pl.face_2d(par)
    hgt  = par['hgt']

    def proj(pts):
        rad = pl.r_out(par, pts[:, 1])
        return np.c_[rad * np.sin(pts[:, 0] / rad), pts[:, 1]]

    p0, dirn, s0, s1 = f2d['axis']
    groove = proj(np.array([p0 + dirn * (s0 + frac * (s1 - s0)) for frac in np.linspace(0.22, 0.72, 12)]))
    eyes   = [eye_ellipse(par, num) for num in range(len(par['eye_u']))]
    outer  = pl.outer_profile(par)[1:-1]
    pot    = np.r_[np.c_[-outer[:, 0], outer[:, 1]], outer[::-1]]
    mbox   = f2d['mouth'].bounds()
    tbox   = f2d['teeth'].bounds()
    side   = par['tongue_side']
    ## where each number goes: mouth and teeth on the side away from the tongue
    ## the mouth's number: under the teeth, in the mouth's own frame, then turned with the face
    frac   = -side * 0.40
    y_top  = par['mouth_top'] - par['mouth_sag'] * (1 - frac ** 2) - par['teeth_hgt']
    y_bot  = par['mouth_top'] - par['mouth_dep'] * np.sqrt(1 - frac ** 2)
    pivot  = np.array([0.0, par['mouth_top'] - par['mouth_dep'] / 2])
    turn   = np.radians(par['face_tilt'])
    rot    = np.array([[np.cos(turn), -np.sin(turn)], [np.sin(turn), np.cos(turn)]])
    spot   = pivot + rot @ (np.array([frac * par['mouth_wid'] / 2, (y_top + y_bot) / 2]) - pivot)
    marks  = {'1': spot,
              '3': p0 + dirn * (s0 + 0.86 * (s1 - s0)),
              '0': np.array([-side * 0.30 * par['mouth_wid'], mbox[1] - 9.0])}
    ## a point inside the teeth, toward the side away from the tongue
    tooth  = np.asarray(max(f2d['teeth'].to_polygons(), key=len))
    near   = tooth[np.abs(tooth[:, 0] + side * 0.30 * par['mouth_wid']) < 1.5]
    tooth  = np.array([near[:, 0].mean(), (near[:, 1].min() + near[:, 1].max()) / 2])

    fig = plt.figure(figsize=(15, 9.9))
    axs = [fig.add_axes([0.02, 0.29, 0.47, 0.65]), fig.add_axes([0.51, 0.29, 0.47, 0.65])]
    for ax, filled in zip(axs, (False, True)):
        ax.add_patch(Polygon(pot, closed=True, fc=col['silk'] if filled else 'white', ec='k', lw=1.2))
        for name, num in (('mouth', '1'), ('teeth', '2'), ('tongue', '3')):
            for poly in f2d[name].to_polygons():
                ax.add_patch(Polygon(proj(np.asarray(poly)), closed=True, fc=tint[num] if filled else 'white', ec='k', lw=1.2))
        ax.plot(groove[:, 0], groove[:, 1], color=tint['4'] if filled else 'k', lw=3.0 if filled else 1.2,
                solid_capstyle='round')
        for i, (ctr, wid, tall) in enumerate(eyes):
            ax.add_patch(Ellipse(ctr, wid, tall, fc='white', ec='k', lw=1.2))
            if filled:
                off = ((2.4, -2.0), (-1.5, -3.0))[i % 2]
                ax.add_patch(Ellipse((ctr[0] + off[0], ctr[1] + off[1]), 10.5, 11, fc='#101010', ec='none'))
            else:
                ax.text(ctr[0], ctr[1], '5', ha='center', va='center', fontsize=17, weight='bold')
        if not filled:
            for num, pos in marks.items():
                xy = proj(pos[None, :])[0]
                ax.text(xy[0], xy[1], num, ha='center', va='center', fontsize=17, weight='bold',
                        color='0.45' if num == '0' else 'k')
            xy = proj(tooth[None, :])[0]
            ax.annotate('2', xy, (xy[0] - side * 16, xy[1] - 1), fontsize=17, weight='bold', ha='center', va='center',
                        arrowprops=dict(arrowstyle='-', color='k', lw=0.9))
            tip = groove[3]
            ax.annotate('4', tip, (tip[0] + side * 19, tip[1] + 5), fontsize=17, weight='bold', va='center', ha='center',
                        arrowprops=dict(arrowstyle='-', color='k', lw=0.9))
        ax.set_title('finished' if filled else 'paint by number', fontsize=13)
        ax.set_xlim(-pl.r_out(par, hgt) - 3, pl.r_out(par, hgt) + 3)
        ax.set_ylim(22, hgt + 3)
        ax.set_aspect('equal')
        ax.axis('off')

    ## key: a swatch, the area and the mix for every number
    ax = fig.add_axes([0.02, 0.01, 0.96, 0.26])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 26)
    ax.axis('off')
    for i, (num, area, color, mix) in enumerate(key):
        x0, y0 = (2, 21.5 - 7.2 * i) if i < 3 else (52, 21.5 - 5.8 * (i - 3))
        ax.add_patch(plt.Rectangle((x0, y0 - 2.2), 4.4, 4.4, fc=color, ec='k', lw=0.9))
        ax.text(x0 + 2.2, y0, num, ha='center', va='center', fontsize=13, weight='bold',
                color='white' if num in ('1', '4') else 'k')
        ax.text(x0 + 5.6, y0, f'{area}: {mix}', ha='left', va='center', fontsize=10.5)
    ax.text(52, 2.6, 'order: scuff 1, 2 and 3 lightly (400 to 600 grit), white on 2 and as the undercoat of 3,\n'
            'then paint 1, 3, 4, each dry before the next; glue the eyes last', ha='left', va='center',
            fontsize=10.5, style='italic')
    fig.suptitle('tongue-out face planter: painting the face', fontsize=14)
    fig.savefig(f'{out}/paint_by_number.png', dpi=130)
    plt.close(fig)
    print('wrote', f'{out}/paint_by_number.png')


def specs(par, out):
    fig, axs = plt.subplots(1, 2, figsize=(15.5, 8.6), gridspec_kw={'width_ratios': [1, 1.15]})
    section_panel(axs[0], par)
    front_panel(axs[1], par)
    fig.suptitle('tongue-out face planter, dimensions in mm', fontsize=13)
    fig.tight_layout()
    fig.savefig(f'{out}/specs.png', dpi=130)
    plt.close(fig)
    print('wrote', f'{out}/specs.png')


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--config', default=None, help='config file (default config.json beside this script)')
    arg.add_argument('--out', default=os.path.join(pl.here, 'out', 'renders'), help='output folder')
    arg = arg.parse_args()
    os.makedirs(arg.out, exist_ok=True)
    par   = pl.load_par(arg.config)
    parts = pl.build(par)
    views(par, parts, arg.out)
    cut_view(par, parts, arg.out)
    tongue_closeup(par, parts, arg.out)
    specs(par, arg.out)
    paint_guide(par, arg.out)


if __name__ == '__main__':
    main()
