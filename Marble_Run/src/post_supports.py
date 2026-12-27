#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Slicer support control for a two-post piece: a support blocker over each post, so no
support grows inside a post bore, and a support enforcer strip under the keel ridge,
where each layer reaches past the one below and the slicer, which judges faces, sees
nothing to hold. Both go into the piece's Orca project with its placed STL, and the
project is sliced.

Run after src/plate.py has placed the piece:
    python src/post_supports.py --dir liss_pretzel_l/slice --name liss_pretzel_l

Reads <dir>/supports.json and the presets in <dir> ("more" there lists further blockers or
enforcers already in <dir>/stl, made by the piece's own script); writes <dir>/stl/block_post_<i>.stl,
<dir>/stl/enforce_ridge.stl, the project <dir>/<name>.3mf and <dir>/out/plate_1.gcode.
'''
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import zipfile

import numpy as np
import trimesh
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union


def blockers(posts, r):
    '''
    One upright cylinder per post.

    Args:
        posts (list):  dicts with xy (post axis on the bed) and z (bottom, top), mm
        r     (float): [mm] cylinder radius, a little over the post's outer radius

    Returns:
        list: trimesh.Trimesh per post
    '''
    out = []
    for p in posts:
        (x, y), (z0, z1) = p['xy'], p['z']
        c = trimesh.creation.cylinder(radius=r, height=z1 - z0, sections=96)
        out.append(c.apply_translation([x, y, (z0 + z1) / 2]))
    return out


def ridge(t, posts, rg, h):
    '''
    Thin prisms under every part of a layer that reaches more than creep mm past the layer
    below, away from the posts and with nothing of the piece under it (the support must
    stand on the bed).

    Args:
        t     (Trimesh): the placed piece
        posts (list):    dicts with xy; nothing is made within rg['post_r'] of a post axis
        rg    (dict):    creep, grow, post_r, min_area (mm, mm2)
        h     (float):   [mm] layer height

    Returns:
        Trimesh: the enforcer, many small prisms
    '''
    zs    = np.arange(h / 2, t.bounds[1][2], h)
    secs  = t.section_multiplane(plane_origin=[0, 0, 0], plane_normal=[0, 0, 1], heights=zs)
    near  = unary_union([Point(*p['xy']).buffer(rg['post_r']) for p in posts])
    parts = []
    prev  = None
    for z, sc in zip(zs, secs):
        cur = unary_union(list(sc.polygons_full)) if sc is not None else Polygon()
        if prev is not None and not cur.is_empty and z > 1.0:
            out = cur.difference(prev.buffer(rg['creep'])).difference(near)
            reg = out.buffer(rg['grow']).intersection(cur.buffer(0.3))
            for g in getattr(reg, 'geoms', [reg]):
                if g.area < rg['min_area']:
                    continue
                b   = trimesh.creation.extrude_polygon(g.simplify(0.05), 3 * h).apply_translation([0, 0, z - 2 * h])
                v   = b.vertices
                pts = np.r_[v[::max(1, len(v) // 8)], [v.mean(0)]]
                pts[:, 2] = b.bounds[0][2] - 0.3
                ## only where the bed is straight below: no support standing on a lower run
                if not t.ray.intersects_any(pts, np.tile([0, 0, -1.0], (len(pts), 1))).any():
                    parts.append(b)
        prev = cur
    return trimesh.util.concatenate(parts)


def patch(src, dst, name, kinds, lic):
    '''
    Name the object and its parts and set the part types and the project license.

    Args:
        src   (str):  3MF from orca --assemble, parts in the order piece, then kinds
        dst   (str):  patched 3MF
        name  (str):  object name
        kinds (list): (file name, part type, shown name) for parts 2, 3, ...
        lic   (str):  license for the project License field
    '''
    zin  = zipfile.ZipFile(src)
    zout = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
    for it in zin.infolist():
        d = zin.read(it.filename)
        if it.filename == 'Metadata/model_settings.config':
            s = d.decode().replace('value="Assembly"', f'value="{name}"', 1)
            for i, (f, kind, show) in enumerate(kinds, 2):
                a = f'<part id="{i}" subtype="normal_part">\n      <metadata key="name" value="{f}"/>'
                assert a in s, a
                s = s.replace(a, f'<part id="{i}" subtype="{kind}">\n      <metadata key="name" value="{show}"/>', 1)
            d = s.encode()
        elif it.filename == '3D/3dmodel.model':
            d = d.decode().replace('<metadata name="License"></metadata>', f'<metadata name="License">{lic}</metadata>', 1).encode()
        zout.writestr(it, d)
    zout.close()


def orca(exe, args):
    r = subprocess.run([exe] + args, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dir' , required=True)                                   # slice folder: presets, supports.json, stl/
    ap.add_argument('--name', required=True)                                   # piece name: stl/<name>_0.stl, <name>.3mf
    ap.add_argument('--orca', default='/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer')
    a   = ap.parse_args()
    cfg = json.load(open(os.path.join(a.dir, 'supports.json')))
    sd  = os.path.join(a.dir, 'stl')
    t   = trimesh.load(os.path.join(sd, f'{a.name}_0.stl'))
    pr  = json.load(open(os.path.join(a.dir, 'process.json')))
    sets = ['--load-settings', f"{a.dir}/printer.json;{a.dir}/process.json", '--load-filaments', f'{a.dir}/filament.json']

    files, kinds = [], []
    for i, b in enumerate(blockers(cfg['posts'], cfg['r']), 1):
        f = f'block_post_{i}.stl'
        b.export(os.path.join(sd, f)); files.append(f); kinds.append((f, 'support_blocker', f'support blocker, post {i}'))
    ## more parts already in the stl folder, made by the piece's own script: file, kind, name
    for f in cfg.get('more', []):
        files.append(f['file']); kinds.append((f['file'], f['kind'], f['name']))
    e = ridge(t, cfg['posts'], cfg['ridge'], float(pr['layer_height']))
    ## no ridge to hold: no enforcer (Orca will not load an empty STL)
    if len(e.faces):
        e.export(os.path.join(sd, 'enforce_ridge.stl')); files.append('enforce_ridge.stl')
        kinds.append(('enforce_ridge.stl', 'support_enforcer', 'support enforcer, keel ridge'))
    elif os.path.exists(os.path.join(sd, 'enforce_ridge.stl')):
        os.remove(os.path.join(sd, 'enforce_ridge.stl'))

    with tempfile.TemporaryDirectory() as tmp:
        orca(a.orca, ['--assemble', '--arrange', '0', '--outputdir', tmp, '--export-3mf', 'assembled.3mf'] + sets
             + [os.path.join(sd, f'{a.name}_0.stl')] + [os.path.join(sd, f) for f in files])
        patch(os.path.join(tmp, 'assembled.3mf'), os.path.join(a.dir, f'{a.name}.3mf'), a.name, kinds, cfg['license'])
    out = os.path.join(a.dir, 'out')
    shutil.rmtree(out, ignore_errors=True)
    orca(a.orca, ['--slice', '0', '--outputdir', out] + sets + [os.path.join(a.dir, f'{a.name}.3mf')])
    g = open(os.path.join(out, 'plate_1.gcode')).read().splitlines()
    print(f'enforcer: {len(e.split(only_watertight=False)) if len(e.faces) else 0} prisms; blockers: {len(cfg["posts"])}')
    for key in ('; total filament used [g]', '; estimated printing time (normal mode)', '; total layers count'):
        print(next((l for l in g if l.startswith(key)), key + ' ?'))
    print(next((l.split()[2] for l in g if l.startswith('EXCLUDE_OBJECT_DEFINE')), 'no EXCLUDE_OBJECT_DEFINE'))


if __name__ == '__main__':
    main()
