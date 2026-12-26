#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
The key of KL Worx's Snowman Maze Box as a fat plus, and its socket in the four parts it goes
into: the hat bottom (the key is glued in and the hat is its handle), the head (the key plugs
into it when the hat is on), the neck screw and the small screw (the key turns them).

The plus is as wide as the neck screw allows (its tips end 2 mm from the thread root) and as
fat as the head allows, where the front arm passes between the two eye holes. In each of the
designer's four parts the cross hole is filled and the socket cut; nothing else changes.
Everything is read from the designer's 3MF and the sizes are in plus_key.json; the script
holds no mesh of the designer's.

Writes (all local, git-ignored, since they are built from the designer's parts) to
out/plus_key: own/ with the key, a spare key and the four parts in their own coordinates,
which plate.py puts on its plates; stl/ with the same in their print pose; and parts.json
with the sizes and the check results. It stops if a check fails.

Usage: python -I plus_key.py [--config plus_key.json] [--out out/plus_key]
'''
import argparse
import json
import os
import re
import sys
import zipfile

import manifold3d as m3
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
import shapely
import trimesh
from shapely.geometry import Polygon

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import plate
import easy_maze as em


## ---------------------------------------------------------------- reading the designer's parts
def load_part(zin, oid):
    '''
    Read one part of the designer's project in its own coordinates.

    Args:
        zin (ZipFile): the designer's 3mf
        oid (str): model_settings object id

    Returns:
        tuple: the part (Manifold), 3x3 matrix of its print pose (row vectors: p @ rot)
    '''
    main  = plate.read_text(zin, '3D/3dmodel.model')
    fname = re.search(r'<object id="%s"[^>]*>\s*<components>\s*<component p:path="/3D/Objects/([^"]+)"' % oid, main).group(1)
    vert, tri = plate.read_mesh(plate.read_text(zin, '3D/Objects/' + fname))
    item  = re.search(r'<item objectid="%s"[^\n]*transform="([^"]+)"' % oid, main).group(1).split()
    rot   = np.array(item[:9], dtype=float).reshape(3, 3)
    assert np.linalg.det(rot) > 0.99, 'the print pose mirrors the part'
    return em.to_manifold(vert, tri), rot


## ---------------------------------------------------------------- shapes
def outline(cfg, grow=0.0):
    '''
    The key's section as a ring of points: a plus with rounded tip corners and filleted inner
    corners. The arcs keep their centers when the section is moved out or in, so every ring has
    the same number of points in the same order and two rings can be joined into a solid.

    Args:
        cfg  (dict): plus_key.json
        grow (float): [mm] every face moved out by this much (negative: in)

    Returns:
        ndarray: points (n, 2), anticlockwise
    '''
    k      = cfg['key']
    half   = k['wide'] / 2
    thin   = k['thick'] / 2
    corner = k['corner'] + grow
    fillet = k['fillet'] - grow
    assert corner > 0 and fillet > 0 and k['corner'] < thin, f'no room for the corner arcs at grow {grow:g}'
    angs   = lambda a0, a1: np.radians(np.linspace(a0, a1, cfg['check']['segs'] // 8 + 1))
    arc    = lambda cen, rad, a0, a1: cen[0] + 1j * cen[1] + rad * np.exp(1j * angs(a0, a1))
    ## one arm, pointing to +x: its two tip corners, then the fillet to the next arm
    arm    = np.concatenate([arc((half - k['corner'], k['corner'] - thin), corner, -90.0, 0.0),
                             arc((half - k['corner'], thin - k['corner']), corner, 0.0, 90.0),
                             arc((thin + k['fillet'], thin + k['fillet']), fillet, 270.0, 180.0)])
    full   = np.concatenate([arm * 1j ** quad for quad in range(4)])
    return np.c_[full.real, full.imag]


def section(cfg, grow=0.0):
    '''
    The key's section as a polygon, for any offset.

    Args:
        cfg  (dict): plus_key.json
        grow (float): [mm] every face moved out by this much (negative: in)

    Returns:
        shapely Polygon
    '''
    return Polygon(outline(cfg)).buffer(grow, resolution=cfg['check']['segs'] // 4)


def loft(rings):
    '''
    The solid through a stack of rings that have the same number of points.

    Args:
        rings (list): (points (n, 2) anticlockwise, height [mm]) from the bottom up

    Returns:
        Manifold
    '''
    npts = len(rings[0][0])
    vert = np.vstack([np.c_[ring, np.full(npts, z)] for ring, z in rings])
    idx  = np.arange(npts)
    nxt  = np.roll(idx, -1)
    tri  = [m3.triangulate([rings[0][0]])[:, ::-1], m3.triangulate([rings[-1][0]]) + (len(rings) - 1) * npts]
    for num in range(len(rings) - 1):
        lo, hi = num * npts, (num + 1) * npts
        tri   += [np.c_[lo + idx, lo + nxt, hi + nxt], np.c_[lo + idx, hi + nxt, hi + idx]]
    return em.to_manifold(vert, np.vstack(tri))


def prism(shape, z0, z1):
    '''
    An outline extruded between two heights.

    Args:
        shape (shapely Polygon): the outline
        z0    (float): [mm] bottom
        z1    (float): [mm] top

    Returns:
        Manifold
    '''
    sect = m3.CrossSection([np.asarray(shape.exterior.coords)[:-1]], m3.FillRule.NonZero)
    return m3.Manifold.extrude(sect, z1 - z0).translate((0.0, 0.0, z0))


def key_tall(cfg):
    '''
    Length of the key: the part glued into the hat bottom plus the part that shows.

    Args:
        cfg (dict): plus_key.json

    Returns:
        float: [mm]
    '''
    return cfg['parts']['hat_bottom']['depth'] + cfg['key']['exposed']


def key_solid(cfg, grow=0.0):
    '''
    The key, standing on z = 0, both ends chamfered.

    Args:
        cfg  (dict): plus_key.json
        grow (float): [mm] every side face moved out by this much (negative for the smaller key)

    Returns:
        Manifold
    '''
    cham = cfg['key']['chamfer']
    tall = key_tall(cfg)
    return loft([(outline(cfg, grow - cham), 0.0), (outline(cfg, grow), cham), (outline(cfg, grow), tall - cham), (outline(cfg, grow - cham), tall)])


def socket(cfg, spec, zlo, zhi):
    '''
    The cutter of a part's socket: the key's section grown by the fit's clearance, flared at
    the mouth.

    Args:
        cfg  (dict): plus_key.json
        spec (dict): the part's entry in cfg['parts']
        zlo  (float): [mm] bottom of the part
        zhi  (float): [mm] top of the part

    Returns:
        tuple: cutter (Manifold), face height [mm], floor height [mm], +1 or -1 (direction into the part)
    '''
    grow  = cfg['clear'][spec['fit']]
    flare = cfg['clear']['flare']
    into  = -1.0 if spec['face'] == 'top' else 1.0
    face  = zhi if spec['face'] == 'top' else zlo
    floor = face + into * spec['depth']
    ## straight from the floor, flared over the last stretch, and on past the face
    rings = [(outline(cfg, grow), floor), (outline(cfg, grow), face + into * flare), (outline(cfg, grow + flare), face), (outline(cfg, grow + flare), face - into)]
    return loft(rings if into < 0 else rings[::-1]), face, floor, into


def remake(orig, cfg, spec):
    '''
    Fill a part's cross hole and cut the new socket.

    Args:
        orig (Manifold): the designer's part, in its own coordinates
        cfg  (dict): plus_key.json
        spec (dict): the part's entry in cfg['parts']

    Returns:
        dict: new (Manifold), cut (Manifold), face, floor, into
    '''
    bbox = orig.bounding_box()
    zlo, zhi = bbox[2], bbox[5]
    cut, face, floor, into = socket(cfg, spec, zlo, zhi)
    ## plug over the designer's cross, from its floor to the face and no further than the part
    deep = min(spec['cross_depth'] + cfg['cross']['extra'], zhi - zlo)
    z0   = min(face, face + into * deep)
    plug = m3.Manifold.cylinder(deep, cfg['cross']['radius'], cfg['cross']['radius'], cfg['check']['segs']).translate((0.0, 0.0, z0))
    new  = (orig + plug) - cut
    if spec['window']:
        ## keep the designer's cross as a window through the socket's floor, where it goes right through
        foot = prism(section(cfg, cfg['clear'][spec['fit']]), zlo - 1.0, zhi + 1.0)
        new  = new - ((plug - orig) ^ foot)
    return {'new': new, 'cut': cut, 'face': face, 'floor': floor, 'into': into}


## ---------------------------------------------------------------- checks
def extent(man):
    '''
    Largest radius and height range of a solid's vertices.

    Args:
        man (Manifold): the solid

    Returns:
        tuple: radius [mm], lowest z [mm], highest z [mm] (zeros when empty)
    '''
    if man.is_empty():
        return 0.0, 0.0, 0.0
    vert = em.from_manifold(man)[0]
    return float(np.hypot(vert[:, 0], vert[:, 1]).max()), float(vert[:, 2].min()), float(vert[:, 2].max())


def side_wall(made, cfg, spec, tol=0.05):
    '''
    Thinnest solid beside the socket: the largest listed thickness for which a shell of that
    thickness round the socket's sides is all solid.

    Args:
        made (dict): output of remake
        cfg  (dict): plus_key.json
        spec (dict): the part's entry in cfg['parts']
        tol  (float): [mm3] missing volume allowed

    Returns:
        float: [mm] wall, 0 when even the thinnest listed is not there
    '''
    grow  = cfg['clear'][spec['fit']]
    ends  = sorted((made['floor'] - made['into'] * 0.05, made['face'] + made['into'] * (cfg['clear']['flare'] + 0.05)))
    inner = prism(section(cfg, grow), ends[0] - 1.0, ends[1] + 1.0)
    best  = 0.0
    for wall in cfg['check']['walls']:
        shell = prism(section(cfg, grow + wall), ends[0], ends[1]) - inner
        if (shell - made['new']).volume() > tol:
            break
        best = wall
    return best


def floor_wall(made, cfg, spec, tol=0.05):
    '''
    Solid behind the socket's floor: the largest listed thickness that is all solid.

    Args:
        made (dict): output of remake
        cfg  (dict): plus_key.json
        spec (dict): the part's entry in cfg['parts']
        tol  (float): [mm3] missing volume allowed

    Returns:
        float: [mm] thickness, 0 when even the thinnest listed is not there
    '''
    best = 0.0
    for thick in cfg['check']['floors']:
        ends = sorted((made['floor'] + made['into'] * 0.01, made['floor'] + made['into'] * thick))
        if (prism(section(cfg, cfg['clear'][spec['fit']]), ends[0], ends[1]) - made['new']).volume() > tol:
            break
        best = thick
    return best


def play(made, key, cfg, step=0.1):
    '''
    How far the key turns in a socket before it touches.

    Args:
        made (dict): output of remake
        key  (Manifold): the key, standing on z = 0
        cfg  (dict): plus_key.json
        step (float): [deg] angle step

    Returns:
        tuple: volume the key shares with the part when straight [mm3], free turn each way [deg]
    '''
    lift = made['floor'] + 0.02 if made['into'] < 0 else made['floor'] - 0.02 - key_tall(cfg)
    hit  = lambda ang: (made['new'] ^ key.rotate((0.0, 0.0, ang)).translate((0.0, 0.0, lift))).volume()
    free = 0.0
    for ang in np.arange(step, cfg['check']['max_play'] + step, step):
        if hit(ang) > 1e-3 or hit(-ang) > 1e-3:
            break
        free = ang
    return hit(0.0), float(free)


def air_islands(man, rot, step):
    '''
    Regions of a layer that touch nothing in the layer below, with the part in its print pose.

    Args:
        man  (Manifold): the part, in its own coordinates
        rot  (ndarray): 3x3 matrix of the print pose (row vectors)
        step (float): [mm] slice step

    Returns:
        list: print heights [mm] where an island starts in the air
    '''
    pose = man.transform(np.c_[rot.T, np.zeros(3)])
    bbox = pose.bounding_box()
    bad, prev = [], None
    for z in np.arange(bbox[2] + step / 2, bbox[5], step):
        sect = pose.slice(z)
        if prev is not None:
            bad += [round(float(z - bbox[2]), 2) for isl in sect.decompose() if (isl ^ prev).area() < 1e-6]
        prev = sect
    return bad


def twist(shape, step, tau):
    '''
    Torque a solid section carries when its peak shear stress reaches tau (Prandtl's stress
    function on a grid).

    Args:
        shape (shapely Polygon): the section
        step  (float): [mm] grid step
        tau   (float): [MPa] allowed shear stress

    Returns:
        float: [N m] torque
    '''
    x0, y0, x1, y1 = shape.bounds
    gx, gy = np.meshgrid(np.arange(x0 - step, x1 + 2 * step, step), np.arange(y0 - step, y1 + 2 * step, step))
    mask = shapely.contains_xy(shape, gx, gy)
    idx  = -np.ones(mask.shape, dtype=int)
    idx[mask] = np.arange(mask.sum())
    cell = idx[mask]
    rows, cols, vals = [cell], [cell], [np.full(cell.size, 4.0)]
    for sy, sx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        nbr  = np.roll(idx, (-sy, -sx), axis=(0, 1))[mask]
        keep = nbr >= 0
        rows.append(cell[keep])
        cols.append(nbr[keep])
        vals.append(np.full(keep.sum(), -1.0))
    lap  = sp.csc_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(cell.size, cell.size))
    phi  = np.zeros(mask.shape)
    phi[mask] = spl.spsolve(lap, np.full(cell.size, 2.0 * step ** 2))
    dy, dx = np.gradient(phi, step)
    return float(2.0 * phi.sum() * step ** 2 / np.hypot(dx, dy).max() * tau / 1000.0)


## ---------------------------------------------------------------- writing
def pose_mesh(man, rot):
    '''
    A part as it lies on the bed: print pose, bottom at z = 0, centered in x and y.

    Args:
        man (Manifold): the part, in its own coordinates
        rot (ndarray): 3x3 matrix of the print pose (row vectors)

    Returns:
        Trimesh
    '''
    vert, tri = em.from_manifold(man)
    vert      = vert @ rot
    vert[:, :2] -= 0.5 * (vert[:, :2].min(0) + vert[:, :2].max(0))
    vert[:, 2]  -= vert[:, 2].min()
    return trimesh.Trimesh(vert, tri, process=False)


## ---------------------------------------------------------------- main
def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--config', default=os.path.join(here, 'plus_key.json'),                 help='sizes of the key and its sockets')
    parser.add_argument('--src',    default=os.path.join(here, 'snowman_puzzle_makerworld.3mf'), help="the designer's 3mf")
    parser.add_argument('--out',    default=os.path.join(here, 'out', 'plus_key'),               help='output folder (git-ignored)')
    args = parser.parse_args()
    with open(args.config) as fid:
        cfg = json.load(fid)
    chk   = cfg['check']
    fails = []

    def check(ok, msg):
        print(('  ok    ' if ok else '  FAIL  ') + msg)
        if not ok:
            fails.append(msg)

    for sub in ('stl', 'own'):
        os.makedirs(os.path.join(args.out, sub), exist_ok=True)
    info  = {'key': dict(cfg['key'], tall=key_tall(cfg)), 'parts': {}}
    ## twist strength of the key's section
    info['twist'] = {'torque': round(twist(section(cfg), 0.05, chk['tau']), 2), 'tau': chk['tau']}
    print(f'the key twists off near {info["twist"]["torque"]:.1f} N m, at {chk["tau"]:g} MPa between layers')
    keys  = {'key': key_solid(cfg), 'key_small': key_solid(cfg, -cfg['key']['small'])}
    poses = {name: (man, np.eye(3)) for name, man in keys.items()}

    with zipfile.ZipFile(args.src) as zin:
        for name, spec in cfg['parts'].items():
            print(name)
            orig, rot = load_part(zin, spec['id'])
            made      = remake(orig, cfg, spec)
            new       = made['new']
            poses[name] = (new, rot)
            check(new.status() == m3.Error.NoError and len(new.decompose()) == 1, f'one closed solid ({new.num_tri()} triangles)')
            ## everything that changed stays near the axis: the threads and the outside are the designer's
            rad_a, lo_a, hi_a = extent(new - orig)
            rad_r, lo_r, hi_r = extent(orig - new)
            check(max(rad_a, rad_r) < chk['max_radius'], f'changed only within r {max(rad_a, rad_r):.2f} of the axis (thread root 12.06): '
                  f'added {(new - orig).volume():.0f} mm3, removed {(orig - new).volume():.0f} mm3')
            wall  = side_wall(made, cfg, spec)
            check(wall >= chk['min_wall'], f'solid beside the socket: at least {wall:g} mm')
            floor = None if spec['window'] else floor_wall(made, cfg, spec)
            if floor is not None:
                check(floor >= 1.0, f'solid behind the socket floor: at least {floor:g} mm')
            for kname, key in keys.items():
                vol, free = play(made, key, cfg)
                check(vol < 1e-3 and 0.0 < free < chk['max_play'], f'{kname} goes in clear and turns {free:.1f} deg each way before it bears')
            new_air, ref_air = air_islands(new, rot, chk['air_step']), air_islands(orig, rot, chk['air_step'])
            check(len(new_air) <= len(ref_air), f'layers that start in the air in the print pose: {len(new_air)} (the designer\'s part: {len(ref_air)})')
            info['parts'][name] = {'depth': spec['depth'], 'fit': spec['fit'], 'wall': wall, 'floor': floor, 'face': made['face'], 'floor_z': made['floor'],
                                   'into': made['into'], 'air': new_air}
            vert, tri = em.from_manifold(new)
            trimesh.Trimesh(vert, tri, process=False).export(os.path.join(args.out, 'own', name + '.ply'))

    ## the key against the stack: it must not bottom in the head before the hat is down
    print('stack')
    k, s = cfg['key'], cfg['stack']
    check(k['exposed'] + 0.3 <= cfg['parts']['head']['depth'], f'hat down on the head: {k["exposed"]:g} mm of key in a {cfg["parts"]["head"]["depth"]:g} mm socket')
    check(k['exposed'] > cfg['parts']['neck_screw']['depth'], f'in the neck screw the key goes {cfg["parts"]["neck_screw"]["depth"]:g} mm in, hat {k["exposed"] - cfg["parts"]["neck_screw"]["depth"]:g} mm above it')
    reach = s['body_rim'] - k['exposed']
    stop  = s['thread_start'] + s['small_thick'] - cfg['parts']['small_screw']['depth']
    check(reach <= stop, f'small screw at the end of the thread: key tip reaches {reach:.1f} mm above the body bottom, the socket floor is at {stop:.1f}')
    for name, key in keys.items():
        check(key.status() == m3.Error.NoError and len(key.decompose()) == 1, f'{name}: one closed solid, {key.volume():.0f} mm3')

    ## stl files in the print pose
    for name, (man, rot) in poses.items():
        mesh = pose_mesh(man, rot)
        assert mesh.is_watertight and mesh.is_volume, name + ' is not a closed mesh'
        mesh.export(os.path.join(args.out, 'stl', name + '.stl'))
        size = mesh.bounds[1] - mesh.bounds[0]
        info['parts'].setdefault(name, {})['size'] = [round(float(v), 2) for v in size]
        print(f'wrote stl/{name}.stl  {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} mm')
        if name in keys:
            trimesh.Trimesh(*em.from_manifold(man), process=False).export(os.path.join(args.out, 'own', name + '.ply'))

    info['checks_failed'] = fails
    with open(os.path.join(args.out, 'parts.json'), 'w') as fid:
        json.dump(info, fid, indent=1)
    print('wrote', os.path.join(args.out, 'parts.json'))
    if fails:
        raise SystemExit(f'{len(fails)} check(s) failed')
    print('all checks pass')


if __name__ == '__main__':
    main()
