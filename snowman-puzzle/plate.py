#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Build one plate of KL Worx's Snowman Maze Box for the SV06 ACE and slice it with the
OrcaSlicer 2.5.0 command line.

The plate 3MF is the designer's file cut down to the objects of one plate: their meshes,
their per-object settings and the body's layer height range (0.2 mm up to 95.4 mm, 0.16 mm
on the neck thread). The Bambu project settings and pictures are left out so every setting
comes from the presets in slice/. The body gets 0.65 mm (three layers) added under its bottom
disc and a name engraved into that new material, so the designer's 2 mm bore floor stays
whole; the text is cut with manifold3d and mirrored, so it reads correctly from below. The
bore is widened 0.25 mm per side from its floor to the neck thread (the guide pin stays),
because this printer prints holes small and the maze tube has 0.2 mm per side by design.

OrcaSlicer 2.5.0 treats a 3MF without printer settings as laid out on a 200 mm bed and
moves its objects by (real bed center minus 100, 100). Objects are therefore written at
their wanted position minus that shift, and the slice is refused unless the G-code
EXCLUDE_OBJECT centers match the wanted ones.

The key and the four parts it goes into (hat bottom, head, neck screw, small screw) are not
the designer's meshes: they come from plus_key.py (out/plus_key/own), a fat plus key and its
socket. Run it first. The key, both screws and the hat bottom print solid and the head has 3
walls. The key has a plate of its own (--small-key for the spare, 0.1 mm smaller per side), away
from the scarf's supports. The designer's painted support enforcers are not carried over to the
head.

The other plates keep the designer's layout, centered on the bed. The hat bottom gets a
colour change (Orca's tag plus M117 and PAUSE) where the designer's black brim turns to the
white band. The threaded screws get no brim; the maze tube and inside tube (tall and thin) get
an outer brim. The maze plate is the maze tube alone with its mesh swapped for the easier one
from easy_maze.py (--tube); it stops on any OrcaSlicer warning.

Writes <out>/<name>_<time>.gcode (time from the Klipper planner) and <out>/<name>.3mf (the
Orca project, which carries the sliced plate). Nothing is sent to the printer.

Usage: python plate.py [--plate white|body|black|green|red|key|hat|orange|maze] [--small-key] [--text MIHAI] [--support none|designer] [--tube out/snowman_maze_tube_easy1.ply] [--no-slice]
'''
import argparse
import json
import os
import re
import shutil
import subprocess
import zipfile

import numpy as np

here = os.path.dirname(os.path.abspath(__file__))

## plates of the designer's project: the objects on them (model_settings ids), either with
## where each goes on the 220 mm bed (x, y of its bounding box center) or as a list that keeps
## the designer's layout centered on the bed; the brim type; and an optional colour change
plates = {
    'white':  {'objects': {'2': (72.0, 110.0), '34': (150.0, 110.0)}, 'name': 'snowman_white_body_head',            'brim': 'outer_only'},
    'body':   {'objects': {'2': (110.0, 110.0)},                      'name': 'snowman_white_body',                 'brim': 'outer_only'},
    'black':  {'objects': ['4', '8', '12', '14', '20', '24', '28'],   'name': 'snowman_black_hat_top_buttons_face', 'brim': 'auto_brim'},
    'green':  {'objects': ['6', '10', '22', '32'],                    'name': 'snowman_green_maze_screws',          'brim': 'auto_brim'},
    'red':    {'objects': {'18': (110.0, 110.0)},                     'name': 'snowman_red_scarf',                  'brim': 'auto_brim',
               'support': 'snug'},
    'key':    {'objects': {'30': (110.0, 110.0)},                     'name': 'snowman_key',                        'brim': 'auto_brim'},
    'hat':    {'objects': ['26'],                                     'name': 'snowman_hat_bottom_black_white',     'brim': 'auto_brim',
               'change': {'top_z': 3.77, 'colour': '#F2E8D0', 'load': 'Cream White'}},
    'orange': {'objects': ['16'],                                     'name': 'snowman_orange_nose',                'brim': 'auto_brim'},
    'maze':   {'objects': {'6': (110.0, 110.0)},                      'name': 'snowman_orange_maze_tube',           'brim': 'auto_brim',
               'tube': True, 'strict': True},
}
## hat change: the black brim is solid to 3.0 mm and the designer turns white at the layer
## ending 3.72 (0.2 + 0.16 n); with 0.25 + 0.16 n layers that is the layer ending 3.77
bodyid    = '2'
tubeid    = '6'            # maze tube: the maze plate swaps its mesh for the easier one
no_brim   = ('22', '32')   # neck screw and small screw: threaded to the bed, a brim would sit on the thread
tall_brim = ('6', '10')    # maze tube (94 mm on 23.6) and inside tube (56 on 15.4): orca's auto brim gives none
ring_brim = ('18',)        # scarf: stands on a 4 mm wide ring and orca's auto brim gives none; it came loose at z 4 (2026-12-20)
## the designer's 0.2 mm layer ranges, by model_settings object id: top of the range [mm], 0.16
## above, where the threads are (body: neck thread; head, printed upside down: neck socket).
## layer_config_ranges.xml numbers objects by their order in the file (1, 2, ...), not by id
range_tops = {'2': 95.4, '34': 18.0}
## parts built by plus_key.py: those that print solid (their sockets carry the key's torque),
## and wall loops where the presets' 2 are not wanted
solid_parts = ('key', 'key_small', 'neck_screw', 'small_screw', 'hat_bottom')
part_walls  = {'head': 3}
## body bore, measured from the bottom of the designer's body: radius, floor, start of the neck
## thread, and the guide pin (x, y, z box) that stays when the bore is widened
bore      = {'r': 12.02, 'z0': 2.0, 'z1': 95.9, 'pin': ((10.3, 13.0), (-1.3, 1.3), (91.5, 94.3))}

## orca overrides of the presets, from the designer's profile (0.16 mm, 2 walls, 15% infill);
## seam at the back, away from the face, which points to -y on both objects
overrides = [
    '--layer-height', '0.16',
    '--seam-position', 'back',
    '--curr-bed-type', 'High Temp Plate',
    '--arrange', '0',
]
## supports: none by default. every surface the designer's settings support is a hole or slot
## ceiling 2.6 to 3.7 mm wide (12.3 mm for the mouth) that bridges, and the trees ended inside the
## button, eye, nose and mouth holes. 'designer' restores tree(auto) at 25 deg on the build plate
## only plus the painted enforcers on the head (slim trees: organic refuses the layer range)
support_sets = {
    'none':     ['--enable-support=0'],
    'designer': ['--enable-support=1', '--support-threshold-angle', '25', '--support-style', 'tree_slim',
                 '--support-on-build-plate-only=1'],
    ## scarf: its rim flares out 3 mm between z 2 and 4 (outer wall steps up to 0.85 mm per 0.16 mm layer)
    ## and the print came loose there (2026-12-20). orca's trees make nothing for it at any angle; normal
    ## supports at 40 deg do, once orca's small-overhang filter is off (the flare is a 25 mm strip)
    'snug':     ['--enable-support=1', '--support-type', 'normal(auto)', '--support-style', 'snug',
                 '--support-threshold-angle', '40', '--support-on-build-plate-only=1', '--support-remove-small-overhang=0'],
}
report_keys = (
    '; estimated printing time (normal mode)',
    '; total filament used [g]',
    '; total layers count',
)


def read_text(zin, part):
    '''
    Read a text part of a 3MF zip with Unix line endings (the designer's files use CRLF).

    Args:
        zin  (ZipFile): the open 3MF
        part (str): path of the part inside the zip

    Returns:
        str: text of the part
    '''
    return zin.read(part).decode('utf-8').replace('\r\n', '\n')


def read_mesh(text):
    '''
    Read the vertices and triangles of a 3MF model file.

    Args:
        text (str): model file text

    Returns:
        tuple: vertices (n, 3) float array, triangles (m, 3) int array
    '''
    vert = np.array(re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"', text), dtype=float)
    tri  = np.array(re.findall(r'<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)"', text), dtype=int)
    return vert, tri


def write_mesh(text, vert, tri):
    '''
    Replace the vertices and triangles of a 3MF model file (no triangle attributes).

    Args:
        text (str): model file text
        vert (ndarray): vertices (n, 3)
        tri  (ndarray): triangles (m, 3)

    Returns:
        str: the model file text with the new mesh
    '''
    vtxt = ''.join(f'     <vertex x="{x:.7g}" y="{y:.7g}" z="{z:.7g}"/>\n' for x, y, z in vert)
    ttxt = ''.join(f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>\n' for a, b, c in tri)
    text = re.sub(r'(<vertices>\n).*?(\s*</vertices>)', lambda m: m.group(1) + vtxt.rstrip('\n') + m.group(2), text, count=1, flags=re.S)
    text = re.sub(r'(<triangles>\n).*?(\s*</triangles>)', lambda m: m.group(1) + ttxt.rstrip('\n') + m.group(2), text, count=1, flags=re.S)
    return text


def text_polygons(txt, font, cap):
    '''
    Outline polygons of a word, centered on the origin, reading left to right (+x, +y up).

    Args:
        txt  (str): the word
        font (str): path of a ttf file
        cap  (float): [mm] height of the letters (top of the highest to bottom of the lowest)

    Returns:
        list: closed rings (k, 2) of the letters, holes included (even-odd fill)
    '''
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    path  = TextPath((0, 0), txt, size=1000, prop=FontProperties(fname=font))
    rings = [p for p in path.to_polygons(closed_only=True) if len(p) > 2]
    pts   = np.vstack(rings)
    scl   = cap / (pts[:, 1].max() - pts[:, 1].min())
    xmid  = 0.5 * (pts[:, 0].max() + pts[:, 0].min())
    ymid  = 0.5 * (pts[:, 1].max() + pts[:, 1].min())
    return [np.c_[(r[:, 0] - xmid) * scl, (r[:, 1] - ymid) * scl] for r in rings]


def modify_body(vert, tri, rings, depth, base, grow):
    '''
    Change the body mesh: add layers under the bottom, widen the bore around the guide pin,
    and cut a text into the new bottom, mirrored so it reads from below.

    Args:
        vert  (ndarray): vertices (n, 3) of the designer's body
        tri   (ndarray): triangles (m, 3)
        rings (list): letter outlines from text_polygons, or None
        depth (float): [mm] depth of the text cut into the bottom face
        base  (float): [mm] material added under the bottom disc (the text goes into it)
        grow  (float): [mm] bore radius increase from its floor to the neck thread

    Returns:
        tuple: new vertices, new triangles, volume change [mm3]
    '''
    import manifold3d as m3
    zmin = vert[:, 2].min()
    mesh = m3.Mesh(vert_properties=vert.astype(np.float32), tri_verts=tri.astype(np.uint32))
    mesh.merge()
    body = m3.Manifold(mesh)
    assert body.status() == m3.Error.NoError, f'body is not a closed solid: {body.status()}'
    vol0 = body.volume()
    if grow > 0:
        ## the pin and the wall behind it stay; everything else in the bore moves out by grow
        (px, py, pz) = bore['pin']
        keep = m3.Manifold.cube((px[1] - px[0], py[1] - py[0], pz[1] - pz[0])).translate((px[0], py[0], zmin + pz[0]))
        cyl  = m3.Manifold.cylinder(bore['z1'] - bore['z0'], bore['r'] + grow, -1.0, 360).translate((0.0, 0.0, zmin + bore['z0']))
        body = body - (cyl - keep)
    if base > 0:
        ## the bottom disc extruded down by base
        disc = body.slice(zmin + 0.01)
        body = body + m3.Manifold.extrude(disc, base + 0.01).translate((0.0, 0.0, zmin - base))
    if rings is not None:
        ## mirrored in x: seen from below (-z) the x axis runs the other way
        mirr = [np.c_[-r[:, 0], r[:, 1]] for r in rings]
        sect = m3.CrossSection(mirr, m3.FillRule.EvenOdd)
        body = body - m3.Manifold.extrude(sect, depth + 0.2).translate((0.0, 0.0, zmin - base - 0.2))
    assert body.status() == m3.Error.NoError
    res = body.to_mesh()
    return res.vert_properties[:, :3].astype(float), res.tri_verts.astype(int), body.volume() - vol0


def key_parts(config, folder, small=False):
    '''
    The meshes plus_key.py built, by the designer's object id they replace.

    Args:
        config (str): plus_key.json
        folder (str): folder with the meshes (ply, each in its part's own coordinates)
        small  (bool): take the spare key, a little smaller, for the key

    Returns:
        dict: object id -> (part name, path of its mesh)
    '''
    with open(config) as fid:
        cfg = json.load(fid)
    names = {cfg['key']['id']: 'key_small' if small else 'key', **{spec['id']: name for name, spec in cfg['parts'].items()}}
    return {oid: (name, os.path.join(folder, name + '.ply')) for oid, name in names.items()}


def bbox_center(vert, rot):
    '''
    Center of the xy bounding box of a mesh after a build-item rotation.

    Args:
        vert (ndarray): vertices (n, 3)
        rot  (ndarray): 3x3 rotation matrix of the build item

    Returns:
        ndarray: (x, y) center
    '''
    p = vert @ rot.T
    return 0.5 * (p[:, :2].max(0) + p[:, :2].min(0))


def build_plate(src, dst, spec, rings, depth, base, grow, bed, shift, paint, rinfill='adaptivecubic', swaps=None, tube=None):
    '''
    Write the plate 3MF from the designer's 3MF.

    Args:
        src   (str): the designer's 3MF
        dst   (str): the plate 3MF to write
        spec  (dict): plate entry of the table at the top
        rings (list): text outlines for the body bottom, or None
        depth (float): [mm] engraving depth
        base  (float): [mm] material added under the body (raises the body and its layer range)
        grow  (float): [mm] bore radius increase
        bed   (tuple): [mm] bed center (x, y)
        shift (tuple): [mm] shift orca applies to a 3MF without printer settings
        paint (bool): keep the designer's painted support enforcers
        rinfill (str): sparse infill pattern in the 0.2 mm ranges (the designer's adaptivecubic)
        swaps (dict): object id -> (part name, mesh path) of the parts built by plus_key.py (see key_parts)
        tube  (str): mesh (ply, in the maze tube's own coordinates) that replaces the maze tube's, or None

    Returns:
        dict: wanted bounding box centers on the bed, by object id
    '''
    from xml.sax.saxutils import quoteattr
    zin  = zipfile.ZipFile(src)
    main = read_text(zin, '3D/3dmodel.model')
    sets = read_text(zin, 'Metadata/model_settings.config')
    objs = list(spec['objects'])
    body = bodyid in objs
    ## each container object refers to one mesh object in its own model file
    comp = {m.group(1): (m.group(3), m.group(2)) for m in re.finditer(
        r'<object id="(\d+)"[^>]*>\s*<components>\s*<component p:path="/3D/Objects/([^"]+)" objectid="(\d+)"', main)}

    ## mesh files, with the body changes
    files = {}
    for oid in objs:
        fname = comp[oid][1]
        files[fname] = read_text(zin, '3D/Objects/' + fname)
        if not paint:
            files[fname] = re.sub(r' paint_supports="[^"]*"', '', files[fname])
    if body and (rings is not None or base > 0 or grow > 0):
        fname = comp[bodyid][1]
        vert, tri = read_mesh(files[fname])
        vert, tri, vol = modify_body(vert, tri, rings, depth, base, grow)
        files[fname] = write_mesh(files[fname], vert, tri)
        print(f'body: {base:g} mm added under it, bore radius +{grow:g} mm, text {depth:g} mm deep; volume change {vol:+.1f} mm3')
    base = base if body else 0.0
    if tube is not None and tubeid in objs:
        import trimesh
        new = trimesh.load(tube, process=False)
        assert new.is_watertight and new.is_volume, f'{tube} is not a closed solid'
        fname = comp[tubeid][1]
        files[fname] = write_mesh(files[fname], new.vertices, new.faces)
        print(f'maze tube: mesh from {os.path.basename(tube)} ({len(new.faces)} triangles, {new.volume:.0f} mm3)')
    ## the key and the parts with its socket: the mesh plus_key.py built, standing where the designer's stood
    swaps = {oid: part for oid, part in (swaps or {}).items() if oid in objs}
    for oid, (name, path) in swaps.items():
        import trimesh
        assert os.path.exists(path), f'{path} is missing: run plus_key.py first'
        new   = trimesh.load(path, process=False)
        assert new.is_watertight and new.is_volume, f'{path} is not a closed solid'
        fname = comp[oid][1]
        ## along the print direction (third column of the item's row-vector matrix) the new mesh's bottom goes where the designer's was
        updir = np.array(re.search(r'transform="([^"]+)"', re.search(r'<item objectid="%s"[^\n]*' % oid, main).group(0)).group(1).split()[:9], dtype=float).reshape(3, 3)[:, 2]
        vert  = np.asarray(new.vertices) + ((read_mesh(files[fname])[0] @ updir).min() - (np.asarray(new.vertices) @ updir).min()) * updir
        files[fname] = write_mesh(files[fname], vert, new.faces)
        print(f'{name}: mesh from {os.path.basename(path)} ({len(new.faces)} triangles, {new.volume:.0f} mm3)')

    ## where each object goes: given, or the designer's layout centered on the bed
    head   = re.sub(r'(name="Application">BambuStudio-)[\d.]+', r'\g<1>02.05.00.66', main[:main.index('<resources>')])
    blocks = {m.group(1): m.group(0) for m in re.finditer(r'  <object id="(\d+)".*?\n  </object>\n', main, re.S)}
    items  = {m.group(1): m.group(0) for m in re.finditer(r'  <item objectid="(\d+)"[^\n]*/>\n', main)}
    trs, lo, hi = {}, {}, {}
    for oid in objs:
        tr  = re.search(r'transform="([^"]+)"', items[oid]).group(1).split()
        ## 3mf transforms are row-vector: p' = p * M + t; the nine numbers are M by rows
        p   = read_mesh(files[comp[oid][1]])[0] @ np.array(tr[:9], dtype=float).reshape(3, 3)
        trs[oid] = tr
        lo[oid]  = p[:, :2].min(0)
        hi[oid]  = p[:, :2].max(0)
    if isinstance(spec['objects'], dict):
        want = {o: np.array(spec['objects'][o]) for o in objs}
    else:
        wlo  = np.min([lo[o] + np.array(trs[o][9:11], dtype=float) for o in objs], 0)
        whi  = np.max([hi[o] + np.array(trs[o][9:11], dtype=float) for o in objs], 0)
        mid  = 0.5 * (wlo + whi)
        want = {o: 0.5 * (lo[o] + hi[o]) + np.array(trs[o][9:11], dtype=float) - mid + np.array(bed) for o in objs}
        print(f'plate footprint {whi[0] - wlo[0]:.1f} x {whi[1] - wlo[1]:.1f} mm')
        assert (whi - wlo).max() < 200.0, 'the plate does not fit on the 220 mm bed with a brim'
    out_itm = ''
    for oid in objs:
        tr     = trs[oid]
        cen    = 0.5 * (lo[oid] + hi[oid])
        tr[9]  = f'{want[oid][0] - shift[0] - cen[0]:.6f}'
        tr[10] = f'{want[oid][1] - shift[1] - cen[1]:.6f}'
        if oid == bodyid:
            tr[11] = f'{float(tr[11]) + base:.6f}'
        out_itm += re.sub(r'transform="[^"]+"', 'transform="' + ' '.join(tr) + '"', items[oid])
    btag = re.search(r'<build[^>]*>', main).group(0)
    new_main = head + '<resources>\n' + ''.join(blocks[o] for o in objs) + ' </resources>\n ' + btag + '\n' + out_itm + ' </build>\n</model>\n'

    ## model_settings: the object blocks and one plate; one filament, so extruder 1
    sblocks = {m.group(1): m.group(0) for m in re.finditer(r'  <object id="(\d+)">.*?\n  </object>\n', sets, re.S)}
    sobj = ''
    for oid in objs:
        b = re.sub(r'(<metadata key="extruder" value=")\d+', r'\g<1>1', sblocks[oid])
        ## no brim: the engraved A leaves a solid island inside its void that a brim would wrap,
        ## and the screws are threaded down to the bed
        btype = 'no_brim' if (oid == bodyid and rings is not None) or oid in no_brim else ('outer_only' if oid in tall_brim else ('outer_and_inner' if oid in ring_brim else None))
        if btype:
            b = re.sub(r'\s*<metadata key="brim_type" value="[^"]*"/>', '', b)
            b = b.replace('<metadata key="extruder"', f'<metadata key="brim_type" value="{btype}"/>\n    <metadata key="extruder"', 1)
        ## the parts from plus_key.py: solid, or with their own wall loops
        part  = swaps.get(oid, ('',))[0]
        extra = ([('sparse_infill_density', '100%')] if part in solid_parts else []) + ([('wall_loops', str(part_walls[part]))] if part in part_walls else [])
        for key, value in extra:
            b = re.sub(r'\s*<metadata key="%s" value="[^"]*"/>' % key, '', b)
            b = b.replace('<metadata key="extruder"', f'<metadata key="{key}" value="{value}"/>\n    <metadata key="extruder"', 1)
        sobj += b
    inst  = ''.join(f'    <model_instance>\n      <metadata key="object_id" value="{o}"/>\n      <metadata key="instance_id" value="0"/>\n    </model_instance>\n' for o in objs)
    plate = '  <plate>\n    <metadata key="plater_id" value="1"/>\n    <metadata key="plater_name" value=""/>\n' + inst + '  </plate>\n'
    new_sets = '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n' + sobj + plate + '</config>\n'

    ## the designer's 0.2 mm layer ranges (the body's raised by the added base)
    ranges = ''
    for idx, oid in enumerate(objs, start=1):
        if oid in range_tops:
            top = range_tops[oid] + (base if oid == bodyid else 0.0)
            ranges += (f' <object id="{idx}">\n  <range min_z="0" max_z="{top:g}">\n'
                       '   <option opt_key="layer_height">0.2</option>\n'
                       f'   <option opt_key="sparse_infill_pattern">{rinfill}</option>\n'
                       '  </range>\n </object>\n')
    ranges = '<?xml version="1.0" encoding="utf-8"?>\n<objects>\n' + ranges + '</objects>\n'

    ## colour change: orca's tag (the preview shows the new colour) plus the pause G-code
    change = spec.get('change')
    if change:
        extra  = '\n'.join(['; COLOR_CHANGE,T0,' + change['colour'], 'M117 Load ' + change['load'], 'PAUSE'])
        change = ('<?xml version="1.0" encoding="utf-8"?>\n<custom_gcodes_per_layer>\n<plate>\n<plate_info id="1"/>\n'
                  f'<layer top_z="{change["top_z"]:.2f}" type="0" extruder="1" color={quoteattr(change["colour"])} extra={quoteattr(extra)} gcode=""/>\n'
                  '<mode value="SingleExtruder"/>\n</plate>\n</custom_gcodes_per_layer>\n')

    rels = ''.join(f' <Relationship Target="/3D/Objects/{comp[o][1]}" Id="rel-{i + 1}" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n' for i, o in enumerate(objs))
    rels = '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n' + rels + '</Relationships>\n'

    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zout:
        zout.writestr('[Content_Types].xml', zin.read('[Content_Types].xml'))
        zout.writestr('_rels/.rels', zin.read('_rels/.rels'))
        zout.writestr('3D/3dmodel.model', new_main)
        zout.writestr('3D/_rels/3dmodel.model.rels', rels)
        for fname, txt in files.items():
            zout.writestr('3D/Objects/' + fname, txt)
        zout.writestr('Metadata/model_settings.config', new_sets)
        zout.writestr('Metadata/layer_config_ranges.xml', ranges)
        if change:
            zout.writestr('Metadata/custom_gcode_per_layer.xml', change)
    return want


def slice_plate(orca, plate, presets, out, name, extra):
    '''
    Slice the plate 3MF and export the Orca project next to the G-code.

    Args:
        orca    (str): OrcaSlicer binary
        plate   (str): the plate 3MF
        presets (str): folder with machine.json, process.json and filament.json
        out     (str): output folder
        name    (str): base name of the G-code and project files
        extra   (list): orca flags added after the overrides (the support set)

    Returns:
        tuple: path of the G-code, OrcaSlicer's slicing warnings (it only writes them to its log)
    '''
    work = os.path.join(out, 'orca_work')
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    cmd = [orca, '--slice', '0', '--debug', '3', '--outputdir', work,
           '--load-settings', f'{presets}/machine.json;{presets}/process.json',
           '--load-filaments', f'{presets}/filament.json'] + overrides + extra + ['--export-3mf', name + '.3mf', plate]
    run = subprocess.run(cmd, capture_output=True, text=True, cwd=work)
    if run.stdout or run.stderr:
        print((run.stdout + run.stderr)[-2500:])
    if run.returncode != 0:
        log = os.path.join(work, '00000.log')
        print(open(log).read() if os.path.exists(log) else 'no log')
        raise SystemExit('orcaslicer failed')
    gcode = os.path.join(out, name + '.gcode')
    shutil.move(os.path.join(work, 'plate_1.gcode'), gcode)
    shutil.move(os.path.join(work, name + '.3mf'), os.path.join(out, name + '.3mf'))
    logs = [os.path.join(work, f) for f in os.listdir(work) if f.endswith('.log')]
    warn = [l.split('slicing warnings:', 1)[1].strip() for f in logs for l in open(f, errors='replace') if 'slicing warnings:' in l]
    shutil.rmtree(work)
    return gcode, (warn if logs else None)


def report(gcode, want):
    '''
    Print time, filament and layers from the G-code and check each object's center.

    Args:
        gcode (str): path of the G-code
        want  (dict): wanted (x, y) of each object center on the bed, by object id
    '''
    with open(gcode) as fid:
        lines = fid.read().splitlines()
    for key in report_keys:
        print(next(line for line in lines if line.startswith(key)))
    defs = [l for l in lines if l.startswith('EXCLUDE_OBJECT_DEFINE')]
    assert len(defs) == len(want), f'{len(defs)} objects in the G-code, {len(want)} wanted'
    cens = np.array([[float(c) for c in re.search(r'CENTER=(-?[\d.]+),(-?[\d.]+)', d).groups()] for d in defs])
    for oid, w in want.items():
        k = int(np.argmin(np.hypot(*(cens - w).T)))
        err = np.hypot(*(cens[k] - w))
        print(f'{defs[k].split()[1]}: center {cens[k][0]:g}, {cens[k][1]:g} (wanted {w[0]:.2f}, {w[1]:.2f})')
        assert err < 0.6, f'object {oid} is {err:.2f} mm from where it should be'
    pause = sum(1 for l in lines if l.strip() == 'PAUSE')
    print(f'PAUSE lines: {pause}')
    nsup = sum(1 for l in lines if l.startswith(';TYPE:Support'))
    print(f'support sections: {nsup}')


def default_tube():
    '''
    The maze tube easy_maze.py writes at its default depth.
    '''
    import sys
    sys.path.insert(0, here)   # also under python -I
    import easy_maze
    return os.path.join(here, 'out', f'snowman_maze_tube_easy{easy_maze.par["depth"]}.ply')


def main():
    parser = argparse.ArgumentParser(description='build one plate of the snowman maze box and slice it')
    parser.add_argument('--src',     default=os.path.join(here, 'snowman_puzzle_makerworld.3mf'), help="the designer's 3mf")
    parser.add_argument('--orca',    default='/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer', help='orcaslicer binary')
    parser.add_argument('--presets', default=os.path.join(here, 'slice'),                         help='folder with the preset json files')
    parser.add_argument('--out',     default=os.path.join(here, 'out'),                           help='output folder')
    parser.add_argument('--plate',   default='white', choices=list(plates),                        help='which plate')
    parser.add_argument('--text',    default='MIHAI',                                             help='engraved on the body bottom, empty for none')
    parser.add_argument('--font',    default='/System/Library/Fonts/Supplemental/Arial Bold.ttf', help='ttf of the engraved text')
    parser.add_argument('--cap',     default=11.0, type=float,                                    help='[mm] capital letter height')
    parser.add_argument('--depth',   default=0.65, type=float,                                    help='[mm] engraving depth (3 layers of 0.25, 0.2, 0.2)')
    parser.add_argument('--base',    default=0.65, type=float,                                    help='[mm] added under the body, so the text leaves the 2 mm bore floor whole')
    parser.add_argument('--bore-grow', default=0.25, type=float,                                  help='[mm] bore radius increase (this printer prints holes small)')
    parser.add_argument('--bed-cen', default=(110.0, 110.0), type=float, nargs=2,                 help='[mm] bed center x y')
    parser.add_argument('--ref-cen', default=(100.0, 100.0), type=float, nargs=2,                 help='[mm] bed center orca assumes for a 3mf without printer settings')
    parser.add_argument('--support', default=None, choices=sorted(support_sets),                   help='supports: none, the designer\'s trees and painted enforcers, or snug normal supports (default: the plate\'s, else none)')
    parser.add_argument('--ktime',   default=os.path.join(here, '..', 'cli_slice', 'klipper_time.py'), help='klipper planner time script (rewrites M73, pads for obico)')
    parser.add_argument('--pad',     default=0.5, type=float,                                     help='[%%] obico progress padding, 0 for none')
    parser.add_argument('--range-infill', default='adaptivecubic',                                 help='infill in the 0.2 mm ranges: the designer\'s adaptivecubic crosses itself in each layer; gyroid does not')
    parser.add_argument('--travel-accel', default=None, type=float,                              help='[mm/s2] travel acceleration (preset 10000)')
    parser.add_argument('--lift-travel', action='store_true',                                     help='retract and lift on travels inside infill too (the preset skips them, so the nozzle crosses infill at 600 mm/s)')
    parser.add_argument('--key-config', default=os.path.join(here, 'plus_key.json'),              help='config of plus_key.py: which objects its parts replace')
    parser.add_argument('--key-parts', default=os.path.join(here, 'out', 'plus_key', 'own'),      help='folder with the meshes plus_key.py built')
    parser.add_argument('--small-key', action='store_true',                                       help='the spare key, 0.1 mm smaller per side, for a printer that prints holes small')
    parser.add_argument('--tube',    default=None,                                                help='maze tube mesh for the maze plate (default: the one easy_maze.py builds at its depth)')
    parser.add_argument('--no-slice', action='store_true',                                        help='write the plate 3mf and stop')
    args = parser.parse_args()

    spec  = plates[args.plate]
    args.support = args.support or spec.get('support', 'none')
    rings = text_polygons(args.text, args.font, args.cap) if args.text else None
    shift = (args.bed_cen[0] - args.ref_cen[0], args.bed_cen[1] - args.ref_cen[1])
    plate = os.path.join(here, 'plate', spec['name'] + '_plate.3mf')
    want  = build_plate(args.src, plate, spec, rings, args.depth, args.base, args.bore_grow, args.bed_cen, shift, args.support != 'none', args.range_infill, key_parts(args.key_config, args.key_parts, args.small_key),
                        (args.tube or default_tube()) if spec.get('tube') else None)
    print('wrote', plate)
    if args.no_slice:
        return
    os.makedirs(args.out, exist_ok=True)
    gcode, warn = slice_plate(args.orca, plate, args.presets, args.out, spec['name'], ['--brim-type', spec['brim']] + support_sets[args.support]
                                + (['--travel-acceleration', f'{args.travel_accel:g}'] if args.travel_accel else [])
                                + (['--reduce-infill-retraction=0'] if args.lift_travel else []))
    print('wrote', gcode)
    print('OrcaSlicer warnings: ' + ('no log to read' if warn is None else ('; '.join(warn) if warn else 'none')))
    if spec.get('strict') and warn != []:
        raise SystemExit('stopped: OrcaSlicer warned about the model (or wrote no log)')
    report(gcode, want)
    ## orca runs 1.0 to 1.4x low on klipper: replace its time lines with the planner estimate
    subprocess.run(['python3', '-I', args.ktime, gcode, '--write', '--pad', f'{args.pad:g}'], check=True)
    ## name the G-code with the planner time, as on the printer
    est = next(l for l in open(gcode) if l.startswith('; estimated printing time (normal mode)'))
    hms = dict((u, int(n)) for n, u in re.findall(r'(\d+)([dhms])', est.split('=')[1]))
    mins = round((hms.get('d', 0) * 86400 + hms.get('h', 0) * 3600 + hms.get('m', 0) * 60 + hms.get('s', 0)) / 60)
    timed = gcode[:-6] + f'_HyperPLA_0.16mm_{mins // 60}h{mins % 60:02d}m.gcode'
    os.replace(gcode, timed)
    print('wrote', timed)


if __name__ == '__main__':
    main()
