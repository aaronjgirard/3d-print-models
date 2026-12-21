#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Lay out each plate of the Santa maze box, write its OrcaSlicer project and
slice it. The parts are placed in rows at the bed centre in their print poses;
a plate with a swap gets a colour change (Orca's tag, so its preview shows the
colours, and a PAUSE) at the configured height. Each slice is checked (the
cli_slice checks, one object per part, the swap at the right layer, no M600,
no supports, a brim only where asked), its time lines are rewritten by
cli_slice/klipper_time.py, and it is saved as out/gcode/santa_PLATE_TIME.gcode.
The STLs of every piece go to out/stl. Nothing is sent to the printer.

The 3MF layout follows ../octopus/build_project.py.

Usage:
    python build_project.py [PLATE ...] [--no-slice] [--open]    # default: every plate
'''
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from xml.sax.saxutils import quoteattr

import numpy as np

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import santa as S
import maze as mzm

skip = ('name', 'from', 'inherits', 'type', 'version', 'setting_id', 'instantiation')


def project_settings(pc, colour):
    '''
    Saved Orca project config with the style presets and the project's overrides laid over it.

    Args:
        pc     (dict): the config's project block
        colour (str) : colour of the filament loaded at the start

    Returns:
        dict: project_settings.config contents
    '''
    prj  = json.load(open(os.path.join(here, pc['base'])))
    diff = [set(x.split(';')) - {''} for x in prj.get('different_settings_to_system', ['', '', ''])]
    ids  = {}
    for f, key, sec in (('process', 'print_settings_id', 0), ('filament', 'filament_settings_id', 1),
                        ('printer', 'printer_settings_id', 2)):
        pre = json.load(open(os.path.join(here, pc['style'], f + '.json')))
        prj.update({k: v for k, v in pre.items() if k not in skip})
        diff[sec] |= set(pre) - set(skip)
        ids[key]   = pre['name']
    for k, v in pc['overrides'].items():
        prj[k]   = [v] if isinstance(prj.get(k), list) else v
        diff[0] |= {k}
    prj.update(ids)
    prj['filament_settings_id'] = [ids['filament_settings_id']]
    prj['filament_colour']      = [colour]
    prj['extruder_colour']      = [colour]
    diff[1] |= {'filament_colour'}
    diff[2] |= {'extruder_colour'}
    ## the command line rebuilds each preset from the system one plus the keys listed here
    prj['different_settings_to_system'] = [';'.join(sorted(d)) for d in diff]
    return prj


def project_settings_multi(pc, colours):
    '''
    Project config with one filament slot per colour (the same filament preset in each), for a
    project whose plates start on different filaments.

    Args:
        pc      (dict): the config's project block
        colours (list): colour of each filament slot

    Returns:
        dict: project_settings.config contents
    '''
    n    = len(colours)
    prj  = project_settings(pc, colours[0])
    fil  = json.load(open(os.path.join(here, pc['style'], 'filament.json')))
    for k, v in fil.items():
        if k not in skip and not k.startswith('compatible') and isinstance(prj.get(k), list) and len(prj[k]) == 1:
            prj[k] = prj[k] * n
    prj['filament_colour']       = list(colours)
    prj['filament_settings_id']  = prj['filament_settings_id'][:1] * n
    prj['flush_volumes_matrix']  = ['0'] * n * n
    prj['flush_volumes_vector']  = ['0'] * 2 * n
    d = prj['different_settings_to_system']
    prj['different_settings_to_system'] = [d[0]] + [d[1]] * n + [d[2]]
    return prj


def swap_lines(name, colour, swap):
    return ['; COLOR_CHANGE,T0,%s' % colour] + [l.format(name=name) for l in swap]


def change_xml(top, name, colour, swap, plates=None, mode='SingleExtruder'):
    '''
    custom_gcode_per_layer.xml: a ColorChange whose extra text is the swap (none if top is None),
    on plate 1, or on each plate of plates: a list of (plate number, top, name, colour)
    '''
    plates = plates or [(1, top, name, colour)]
    out = '<?xml version="1.0" encoding="utf-8"?>\n<custom_gcodes_per_layer>\n'
    for pid, top, name, colour in plates:
        lay = '' if top is None else ('<layer top_z="%.2f" type="0" extruder="1" color=%s extra=%s gcode=""/>\n'
                                      % (top, quoteattr(colour), quoteattr('\n'.join(swap_lines(name, colour, swap)))))
        out += '<plate>\n<plate_info id="%d"/>\n%s<mode value="%s"/>\n</plate>\n' % (pid, lay, mode)
    return out + '</custom_gcodes_per_layer>\n'


def layout(meshes, bed, gap):
    '''
    Rows of parts, biggest first, centred on the bed.

    Args:
        meshes (dict) : name -> trimesh in its print pose
        bed    (float): [mm] bed size
        gap    (float): [mm] space between parts

    Returns:
        dict: name -> (x, y) of the part's bounding box centre on the bed
    '''
    names = sorted(meshes, key=lambda n: -np.prod(meshes[n].extents[:2]))
    rows, row, x, depth = [], [], 0.0, 0.0
    for n in names:
        w, d = meshes[n].extents[:2]
        if row and x + w > bed - 2 * gap - 10:
            rows.append((row, depth))
            row, x, depth = [], 0.0, 0.0
        row.append((n, x + w / 2))
        x    += w + gap
        depth = max(depth, d)
    rows.append((row, depth))
    pos, y = {}, 0.0
    for row, depth in rows:
        wide = max(cx + meshes[n].extents[0] / 2 for n, cx in row)
        for n, cx in row:
            pos[n] = [cx - wide / 2, y + depth / 2]
        y += depth + gap
    total = y - gap
    for n in pos:
        pos[n][1] -= total / 2
        pos[n] = (pos[n][0] + bed / 2, pos[n][1] + bed / 2)
    return pos


def plate_origin(k, n, bed):
    '''[mm] where Orca puts plate k (0-based) of n: plates in rows of ceil(sqrt(n)), 1.2 bed sizes apart, rows toward -y'''
    r    = np.sqrt(n)
    cols = int(round(r)) + (1 if r > round(r) else 0)
    return (k % cols) * 1.2 * bed, -(k // cols) * 1.2 * bed


def write_3mf(path, plates, bed, proj, xml):
    '''
    Orca 3MF: one object per part, each at its place on its plate.

    Args:
        path   (str)  : output 3MF
        plates (list) : per plate a dict: name, meshes (name -> trimesh in its print pose),
                        pos (name -> (x, y) on the bed), brims (parts with a 5 mm outer brim),
                        extruder (filament slot of every part on the plate)
        bed    (float): [mm] bed size
        proj   (dict) : project settings
        xml    (str)  : custom_gcode_per_layer.xml contents
    '''
    ns   = ('xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
            'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
            'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p"')
    head = '<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" %s>' % ns
    files, comps, items, objs, rels, plts = {}, [], [], [], [], []
    i = 0
    for k, pl in enumerate(plates):
        ox, oy = plate_origin(k, len(plates), bed)
        insts  = []
        for name in pl['meshes']:
            m     = pl['meshes'][name]
            ext   = m.extents
            verts = m.vertices - m.bounds[0] - ext / 2.0
            vts   = ''.join('<vertex x="%.4f" y="%.4f" z="%.4f"/>' % tuple(v) for v in verts)
            tri   = ''.join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(f) for f in m.faces)
            mid, cid = 2 * i + 1, 2 * i + 2
            i    += 1
            fpath = '/3D/Objects/%s_%d.model' % (name, mid)
            files[fpath[1:]] = (head + '<metadata name="BambuStudio:3mfVersion">1</metadata><resources>'
                                '<object id="%d" p:UUID="%08x-81cb-4c03-9d28-80fed5dfa1dc" type="model"><mesh><vertices>%s</vertices>'
                                '<triangles>%s</triangles></mesh></object></resources><build/></model>' % (mid, mid, vts, tri))
            rels.append('<Relationship Target="%s" Id="rel-%d" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>' % (fpath, mid))
            comps.append('<object id="%d" p:UUID="%08x-61cb-4c03-9d28-80fed5dfa1dc" type="model"><components>'
                         '<component p:path="%s" objectid="%d" p:UUID="%08x-b206-40ff-9872-83e8017abed1" '
                         'transform="1 0 0 0 1 0 0 0 1 0 0 0"/></components></object>' % (cid, cid, fpath, mid, mid))
            x, y = pl['pos'][name]
            items.append('<item objectid="%d" p:UUID="%08x-b1ec-4553-aec9-835e5b724bb4" '
                         'transform="1 0 0 0 1 0 0 0 1 %.6f %.6f %.6f" printable="1"/>' % (cid, cid, x + ox, y + oy, ext[2] / 2.0))
            brim = ('<metadata key="brim_type" value="outer_only"/><metadata key="brim_width" value="5"/>'
                    if name in pl['brims'] else '')
            objs.append('<object id="%d" auto_drop="1"><metadata key="name" value=%s/><metadata key="extruder" value="%d"/>%s'
                        '<part id="1" subtype="normal_part"><metadata key="name" value=%s/>'
                        '<metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>'
                        '<metadata key="source_file" value=%s/><metadata key="source_object_id" value="0"/>'
                        '<metadata key="source_volume_id" value="0"/></part></object>'
                        % (cid, quoteattr(name), pl['extruder'], brim, quoteattr(name), quoteattr(name + '.stl')))
            insts.append('<model_instance><metadata key="object_id" value="%d"/><metadata key="instance_id" value="0"/>'
                         '<metadata key="identify_id" value="%d"/></model_instance>' % (cid, 100 + cid))
        plts.append('<plate><metadata key="plater_id" value="%d"/><metadata key="plater_name" value=%s/>'
                    '<metadata key="locked" value="false"/><metadata key="filament_map_mode" value="Auto For Flush"/>'
                    '<metadata key="filament_maps" value="%s"/><metadata key="filament_volume_maps" value="%s"/>%s</plate>'
                    % (k + 1, quoteattr(pl['name']), ' '.join(['1'] * len(proj['filament_colour'])),
                       ' '.join(['0'] * len(proj['filament_colour'])), ''.join(insts)))
    model = (head + '<metadata name="Application">BambuStudio-02.05.00.00</metadata>'
             '<metadata name="BambuStudio:3mfVersion">1</metadata><metadata name="OrcaSlicer">2.5.0</metadata>'
             '<metadata name="License">Apache-2.0</metadata><metadata name="Title">Santa maze box</metadata>'
             '<metadata name="Designer">Aaron Girard</metadata><resources>%s</resources><build>%s</build></model>'
             % (''.join(comps), ''.join(items)))
    mset  = '<?xml version="1.0" encoding="UTF-8"?>\n<config>%s%s</config>' % (''.join(objs), ''.join(plts))
    ctype = ('<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
             '<Default Extension="config" ContentType="text/xml"/></Types>')
    rel0  = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
             '</Relationships>')
    rel1  = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             + ''.join(rels) + '</Relationships>')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', ctype)
        z.writestr('_rels/.rels', rel0)
        z.writestr('3D/3dmodel.model', model)
        z.writestr('3D/_rels/3dmodel.model.rels', rel1)
        for f, txt in files.items():
            z.writestr(f, txt)
        z.writestr('Metadata/model_settings.config', mset)
        z.writestr('Metadata/project_settings.config', json.dumps(proj, indent=4))
        z.writestr('Metadata/custom_gcode_per_layer.xml', xml)


def slice_plate(orca, project, outdir):
    '''
    Slice plate 1 with the OrcaSlicer command line and save the project with the slice in it.
    Stops on any slicer warning about the model (it only writes those to its log).

    Returns:
        tuple: paths of plate_1.gcode and sliced.3mf
    '''
    os.makedirs(outdir, exist_ok=True)
    out  = [os.path.join(outdir, f) for f in ('plate_1.gcode', 'sliced.3mf')]
    logs = lambda: [os.path.join(outdir, f) for f in os.listdir(outdir) if f.endswith('.log')]
    for f in out + logs():
        if os.path.exists(f):
            os.remove(f)
    r = subprocess.run([orca, '--debug', '3', '--slice', '1', '--export-3mf', 'sliced.3mf', '--outputdir', outdir, project],
                       capture_output=True, text=True, cwd=outdir)
    if r.returncode or not all(os.path.exists(f) for f in out):
        sys.exit('OrcaSlicer failed (exit %d): %s' % (r.returncode, (r.stdout + r.stderr)[-800:]))
    if not logs():
        sys.exit('OrcaSlicer wrote no log, so its warnings could not be read')
    mark = 'slicing warnings:'
    warn = [l.split(mark, 1)[1].strip() for f in logs() for l in open(f, errors='replace') if mark in l]
    for f in logs():
        os.remove(f)
    if warn:
        sys.exit('OrcaSlicer warns:\n  ' + '\n  '.join(warn))
    return out


def check_gcode(path, n_obj, top, want, brims):
    '''
    The cli_slice checks, one object per part, the swap at the right layer (or none),
    no M600, no supports, a brim only if asked.

    Returns:
        int or None: layer the swap comes before; exits on a failed check
    '''
    lines = open(path).read().splitlines()
    errs  = []
    for tag in ('START_PRINT', 'SET_VELOCITY_LIMIT', 'EXCLUDE_OBJECT', 'SET_PRINT_STATS_INFO CURRENT_LAYER'):
        if not any(l.startswith(tag) for l in lines):
            errs.append('missing %s' % tag)
    cmds = [l for l in lines if l.strip() and not l.startswith(';')]
    tail = [l for l in cmds[-8:] if not l.startswith('M73')]
    if tail[-1] != 'END_PRINT':
        errs.append('last command is not END_PRINT: %s' % tail[-1])
    if any(l.startswith('G28') for l in cmds[-8:]):
        errs.append('G28 in the end G-code')
    n = sum(1 for l in lines[:6000] if l.startswith('EXCLUDE_OBJECT_DEFINE'))
    if n != n_obj:
        errs.append('%d objects in the G-code, not %d' % (n, n_obj))
    if any(l.startswith('M600') for l in cmds):
        errs.append('M600 in the G-code')
    for kind in ('Support', 'Support interface'):
        if ';TYPE:%s' % kind in lines:
            errs.append('%s in the G-code' % kind)
    if (';TYPE:Brim' in lines) != bool(brims):
        errs.append('brim in the G-code: %s, wanted: %s' % (';TYPE:Brim' in lines, bool(brims)))
    zt, layer, swaps = None, 0, []
    for i, l in enumerate(lines):
        if l.startswith(';Z:'):
            zt     = float(l[3:])
            layer += 1
        elif l.startswith('; COLOR_CHANGE'):
            swaps.append((zt, layer, lines[i:i + len(want)]))
    if top is None:
        if swaps:
            errs.append('%d colour changes in the G-code, not 0' % len(swaps))
    elif len(swaps) != 1:
        errs.append('%d colour changes in the G-code, not 1' % len(swaps))
    else:
        z, layer, got = swaps[0]
        if z is None or abs(z - top) > 1e-3:
            errs.append('swap in the layer with top z %s, not %.2f' % (z, top))
        if got != want:
            errs.append('swap reads %s, not %s' % (got, want))
    if errs:
        sys.exit('G-code checks failed (%s):\n  ' % path + '\n  '.join(errs))
    return layer if top is not None else None


def klipper_time(pc, path):
    '''rewrite the time lines with cli_slice/klipper_time.py and return the time for the file name'''
    kt = os.path.join(here, pc['style'], '..', 'klipper_time.py')
    r  = subprocess.run([sys.executable, '-I', kt, path, '--write', '--pad', str(pc['pad'])], capture_output=True, text=True)
    if r.returncode:
        sys.exit('klipper_time.py failed: %s' % (r.stdout + r.stderr)[-800:])
    m    = re.search(r'margin (?:(\d+)h )?(\d+)m (\d+)s', r.stdout)
    mins = int(round((int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))) / 60.0))
    return '%dh%02dm' % divmod(mins, 60) if mins >= 60 else '%dm' % mins


def filament_grams(path):
    for l in open(path):
        if l.startswith('; total filament weight [g]') or l.startswith('; filament used [g]'):
            return l.split('=')[1].strip()
    return '?'


def main():
    cfg  = mzm.load_cfg()
    ap   = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('plates', nargs='*', default=list(cfg['plates']))
    ap.add_argument('--no-slice', action='store_true', help='write the STLs and 3MFs only')
    ap.add_argument('--open', action='store_true', help='open each slice in OrcaSlicer')
    ap.add_argument('--all', action='store_true', help='also write out/santa_all_plates.3mf, every plate in one project, and check its slice')
    args = ap.parse_args()
    pc   = cfg['project']
    pcs, pts, maze = S.pieces(cfg)
    out  = os.path.join(here, 'out')
    os.makedirs(os.path.join(out, 'stl'), exist_ok=True)
    for name, m in pcs.items():
        S.to_tm(m).export(os.path.join(out, 'stl', name + '.stl'))
    built = []
    for pl in args.plates:
        spec   = cfg['plates'][pl]
        meshes = {}
        for name in spec['parts']:
            tm = S.to_tm(pcs[name])
            tm.vertices -= tm.bounds[0] * (0, 0, 1)
            meshes[name] = tm
        pos  = layout(meshes, pc['bed'], pc['gap'])
        for name, (x, y) in pos.items():
            e = meshes[name].extents
            if not (x - e[0] / 2 > 2 and x + e[0] / 2 < pc['bed'] - 2 and y - e[1] / 2 > 2 and y + e[1] / 2 < pc['bed'] - 2):
                sys.exit('plate %s: %s does not fit on the bed' % (pl, name))
        sw   = spec.get('swap')
        top  = cfg['layers']['swap_z'] + cfg['layers']['step'] if sw else None
        proj = project_settings(pc, spec['colour'])
        xml  = change_xml(top, sw['name'] if sw else '', sw['colour'] if sw else '', pc['swap_gcode'])
        tmf  = os.path.join(out, 'santa_%s.3mf' % pl)
        write_3mf(tmf, [{'name': pl, 'meshes': meshes, 'pos': pos, 'brims': spec['brim'], 'extruder': 1}], pc['bed'], proj, xml)
        print('wrote', tmf)
        built.append((pl, spec, meshes, pos, top, sw))
        if args.no_slice:
            continue
        sdir       = os.path.join(out, 'slice', pl)
        gcode, sl3 = slice_plate(pc['orca'], tmf, sdir)
        want       = swap_lines(sw['name'], sw['colour'], pc['swap_gcode']) if sw else []
        layer      = check_gcode(gcode, len(meshes), top, want, spec['brim'])
        t          = klipper_time(pc, gcode)
        os.makedirs(os.path.join(out, 'gcode'), exist_ok=True)
        for f in os.listdir(os.path.join(out, 'gcode')):
            if f.startswith('santa_%s_' % pl):
                os.remove(os.path.join(out, 'gcode', f))
        dst = os.path.join(out, 'gcode', 'santa_%s_%s.gcode' % (pl, t))
        shutil.move(gcode, dst)
        shutil.move(sl3, os.path.join(out, 'santa_%s_sliced.3mf' % pl))
        msg = 'plate %-5s %2d parts, %s, %s g, starts %s' % (pl, len(meshes), t, filament_grams(dst), spec['filament'])
        if sw:
            msg += ', PAUSE before layer %d (top z %.2f) for %s' % (layer, top, sw['name'])
        print(msg + ': ' + dst)
        if args.open:
            subprocess.run(['open', '-a', 'OrcaSlicer', dst])
    if args.all:
        all_plates(cfg, built, out, not args.no_slice)


def all_plates(cfg, built, out, check):
    '''
    Every plate in one project, each in the colour of the filament it starts with (one filament slot
    per colour, so Orca's 3D view shows the colours), and the red plate's swap. With check, slice
    every plate and run the G-code checks on each (also: no tool change commands).

    Args:
        cfg   (dict): config
        built (list): (plate, spec, meshes, pos, swap top, swap) per plate, in order
        out   (str) : output folder
        check (bool): slice and check
    '''
    pc    = cfg['project']
    cols  = []
    for pl, spec, meshes, pos, top, sw in built:
        for c in [spec['colour']] + ([sw['colour']] if sw else []):
            if c not in cols:
                cols.append(c)
    plates = [{'name': '%s: %s' % (pl, spec['filament'] + (' then ' + sw['name'] if sw else '')), 'meshes': meshes, 'pos': pos,
               'brims': spec['brim'], 'extruder': cols.index(spec['colour']) + 1} for pl, spec, meshes, pos, top, sw in built]
    swaps  = [(k + 1, top, sw['name'] if sw else '', sw['colour'] if sw else '') for k, (pl, spec, meshes, pos, top, sw) in enumerate(built)]
    proj   = project_settings_multi(pc, cols)
    xml    = change_xml(None, '', '', pc['swap_gcode'], plates=swaps, mode='MultiAsSingle')
    tmf    = os.path.join(out, 'santa_all_plates.3mf')
    write_3mf(tmf, plates, pc['bed'], proj, xml)
    print('wrote', tmf, '(%d plates, filaments %s)' % (len(plates), ' '.join(cols)))
    if not check:
        return
    sdir = os.path.join(out, 'slice', 'all')
    os.makedirs(sdir, exist_ok=True)
    for f in os.listdir(sdir):
        os.remove(os.path.join(sdir, f))
    r = subprocess.run([pc['orca'], '--debug', '3', '--slice', '0', '--outputdir', sdir, tmf], capture_output=True, text=True, cwd=sdir)
    warn = [l.split('slicing warnings:', 1)[1].strip() for f in os.listdir(sdir) if f.endswith('.log')
            for l in open(os.path.join(sdir, f), errors='replace') if 'slicing warnings:' in l]
    if r.returncode or warn:
        sys.exit('OrcaSlicer on the all-plates project: exit %d %s' % (r.returncode, warn or (r.stdout + r.stderr)[-600:]))
    for k, (pl, spec, meshes, pos, top, sw) in enumerate(built, 1):
        g = os.path.join(sdir, 'plate_%d.gcode' % k)
        want = swap_lines(sw['name'], sw['colour'], pc['swap_gcode']) if sw else []
        check_gcode(g, len(meshes), top, want, spec['brim'])
        tcmd = [l for l in open(g) if re.match(r'T\d', l)]
        if tcmd:
            sys.exit('plate %d (%s) has tool change commands: %s' % (k, pl, tcmd[:3]))
        print('all-plates project, plate %d %-5s: sliced and checked (filament slot %d)' % (k, pl, plates[k - 1]['extruder']))


if __name__ == '__main__':
    main()
