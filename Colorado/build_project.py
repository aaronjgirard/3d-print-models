#!/usr/bin/env python
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Build the Colorado OrcaSlicer project and slice it. The relief STL goes on one
plate with the cli_slice relief settings laid over a saved Orca project
config, and every colour band after the first gets a colour change
(ColorChange, with the band's colour) at its first layer, from the bands in
config.json. Orca shows the colours and the swaps on its layer slider, and
writes the swap command (project.settings.change_filament_gcode) into the
G-code itself, so the G-code is not edited afterwards.

The slice is checked (the cli_slice checks, the object at the bed centre, one
swap per band at the band's first layer and no M600), its time lines are
rewritten by cli_slice/klipper_time.py, and it is saved as
NAME_TAG_TIME.gcode. Nothing is sent to the printer.

The 3MF layout follows oumuamua/build_project.py.

Usage:
    python build_project.py [--config config.json] [--vexag 10] [--zmode sqrt]
        [--sqrt-zero 1000] [--name NAME] [--no-slice] [--open]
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

import trimesh

import make_colorado as mc

skip = ('name', 'from', 'inherits', 'type', 'version', 'setting_id', 'instantiation')


def project_settings(pc, here, color):
    '''
    Saved Orca project config with the style presets and the project's own
    settings laid over it.

    Args:
        pc    (dict): the config's project block
        here  (str) : folder the project paths are relative to
        color (str) : colour of the first band (the filament loaded at the start)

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
    prj.update(ids)
    prj['filament_settings_id'] = [ids['filament_settings_id']]
    prj['filament_colour']      = [color]
    prj['extruder_colour']      = [color]
    diff[1] |= {'filament_colour'}
    diff[2] |= {'extruder_colour'}
    ## the command line rebuilds each preset from the system one plus the keys listed here,
    ## so list every key the style sets
    prj['different_settings_to_system'] = [';'.join(sorted(d)) for d in diff]
    return prj


def swap_lines(name, color, swap):
    '''
    G-code of one swap: Orca's colour change tag (so its preview changes
    colour there), then the config's swap lines.

    Args:
        name  (str) : band name
        color (str) : band colour
        swap  (list): swap G-code lines, {band} replaced by the band name

    Returns:
        list: G-code lines
    '''
    return ['; COLOR_CHANGE,T0,%s' % color] + [l.format(band=name) for l in swap]


def change_xml(bands, colors, layers, swap):
    '''
    custom_gcode_per_layer.xml with a ColorChange (type 0, with the band's
    colour) at the top of each band's first layer, for every band after the
    first. OrcaSlicer 2.5 writes no G-code of its own for a colour change on a
    single-extruder printer (that code is compiled out in GCode.cpp) and
    writes the entry's extra text instead, so the extra holds the swap.

    Args:
        bands  (list): make_colorado.band_table rows
        colors (dict): band name to hex colour
        layers (dict): first_mm and step_mm layer heights
        swap   (list): swap G-code lines

    Returns:
        str: the XML
    '''
    out = '<?xml version="1.0" encoding="utf-8"?>\n<custom_gcodes_per_layer>\n<plate>\n<plate_info id="1"/>\n'
    for r in bands:
        if r['z_cut'] <= 0:
            continue
        top  = r['z_cut'] + layers['step_mm']
        col  = colors[r['name']]
        out += ('<layer top_z="%.2f" type="0" extruder="1" color=%s extra=%s gcode=""/>\n'
                % (top, quoteattr(col), quoteattr('\n'.join(swap_lines(r['name'], col, swap)))))
    return out + '<mode value="SingleExtruder"/>\n</plate>\n</custom_gcodes_per_layer>\n'


def write_3mf(path, mesh, name, bed, proj, xml):
    '''
    One-object, one-plate Orca 3MF with the object at the bed centre.

    Args:
        path (str)            : output 3MF
        mesh (trimesh.Trimesh): the model
        name (str)            : object name
        bed  (float)          : [mm] bed size
        proj (dict)           : project settings
        xml  (str)            : custom_gcode_per_layer.xml contents
    '''
    ns    = ('xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
             'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
             'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p"')
    head  = '<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" %s>' % ns
    ext   = mesh.extents
    verts = mesh.vertices - mesh.bounds[0] - ext / 2.0
    vts   = ''.join('<vertex x="%.5f" y="%.5f" z="%.5f"/>' % tuple(v) for v in verts)
    tri   = ''.join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(f) for f in mesh.faces)
    fpath = '/3D/Objects/%s.stl_2.model' % name
    obj   = (head + '<metadata name="BambuStudio:3mfVersion">1</metadata><resources>'
             '<object id="1" p:UUID="00000001-81cb-4c03-9d28-80fed5dfa1dc" type="model"><mesh><vertices>%s</vertices>'
             '<triangles>%s</triangles></mesh></object></resources><build/></model>' % (vts, tri))
    model = (head + '<metadata name="Application">BambuStudio-02.08.01.55</metadata>'
             '<metadata name="BambuStudio:3mfVersion">1</metadata><metadata name="OrcaSlicer">2.5.0</metadata>'
             '<metadata name="License">Apache-2.0</metadata><resources>'
             '<object id="2" p:UUID="00000002-61cb-4c03-9d28-80fed5dfa1dc" type="model"><components>'
             '<component p:path="%s" objectid="1" p:UUID="00000001-b206-40ff-9872-83e8017abed1" '
             'transform="1 0 0 0 1 0 0 0 1 0 0 0"/></components></object></resources><build>'
             '<item objectid="2" p:UUID="00000002-b1ec-4553-aec9-835e5b724bb4" '
             'transform="1 0 0 0 1 0 0 0 1 %.6f %.6f %.6f" printable="1"/></build></model>'
             % (fpath, bed / 2, bed / 2, ext[2] / 2.0))
    mset  = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>'
             '<object id="2" auto_drop="1"><metadata key="name" value=%s/><metadata key="extruder" value="1"/>'
             '<part id="1" subtype="normal_part"><metadata key="name" value=%s/>'
             '<metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>'
             '<metadata key="source_file" value=%s/><metadata key="source_object_id" value="0"/>'
             '<metadata key="source_volume_id" value="0"/><metadata key="source_offset_x" value="%.6f"/>'
             '<metadata key="source_offset_y" value="%.6f"/><metadata key="source_offset_z" value="%.6f"/>'
             '</part></object>'
             '<plate><metadata key="plater_id" value="1"/><metadata key="plater_name" value=%s/>'
             '<metadata key="locked" value="false"/><metadata key="filament_map_mode" value="Auto For Flush"/>'
             '<metadata key="filament_maps" value="1"/><metadata key="filament_volume_maps" value="0"/>'
             '<model_instance><metadata key="object_id" value="2"/><metadata key="instance_id" value="0"/>'
             '<metadata key="identify_id" value="102"/></model_instance></plate></config>'
             % (quoteattr(name), quoteattr(name), quoteattr(name + '.stl'),
                ext[0] / 2.0, ext[1] / 2.0, ext[2] / 2.0, quoteattr(name)))
    ctype = ('<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
             '<Default Extension="config" ContentType="text/xml"/></Types>')
    rel0  = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
             '</Relationships>')
    rel1  = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Target="%s" Id="rel-2" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
             '</Relationships>' % fpath)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', ctype)
        z.writestr('_rels/.rels', rel0)
        z.writestr('3D/3dmodel.model', model)
        z.writestr('3D/_rels/3dmodel.model.rels', rel1)
        z.writestr(fpath[1:], obj)
        z.writestr('Metadata/model_settings.config', mset)
        z.writestr('Metadata/project_settings.config', json.dumps(proj, indent=4))
        z.writestr('Metadata/custom_gcode_per_layer.xml', xml)


def slice_plate(orca, project, outdir):
    '''
    Slice plate 1 of the project with the OrcaSlicer command line, and save
    the project with the slice in it (opens in Orca's preview, with the
    colour changes on the layer slider).

    Args:
        orca    (str): OrcaSlicer executable
        project (str): project 3MF
        outdir  (str): output folder

    Returns:
        tuple: paths of plate_1.gcode and sliced.3mf
    '''
    os.makedirs(outdir, exist_ok=True)
    out = [os.path.join(outdir, f) for f in ('plate_1.gcode', 'sliced.3mf')]
    for f in out:
        if os.path.exists(f):
            os.remove(f)
    ## --export-3mf takes a name inside --outputdir
    r = subprocess.run([orca, '--slice', '1', '--export-3mf', 'sliced.3mf', '--outputdir', outdir, project],
                       capture_output=True, text=True, cwd=outdir)
    if r.returncode or not all(os.path.exists(f) for f in out):
        sys.exit('OrcaSlicer failed (exit %d): %s' % (r.returncode, (r.stdout + r.stderr)[-800:]))
    return out


def check_gcode(path, bands, colors, layers, bed, swap):
    '''
    The cli_slice checks, the object centre, the relief style's layer lines,
    and one swap per band at the band's first layer.

    Args:
        path   (str)  : G-code file
        bands  (list) : make_colorado.band_table rows
        colors (dict) : band name to hex colour
        layers (dict) : first_mm and step_mm layer heights
        bed    (float): [mm] bed size
        swap   (list) : swap G-code lines

    Returns:
        list: (band name, layer, top z [mm]) per swap; exits on a failed check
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
    ctr = re.search(r'EXCLUDE_OBJECT_DEFINE .*CENTER=([\d.]+),([\d.]+)', '\n'.join(lines[:2000]))
    if not ctr or abs(float(ctr.group(1)) - bed / 2) > 1 or abs(float(ctr.group(2)) - bed / 2) > 1:
        errs.append('object centre %s, not %g,%g' % (ctr.groups() if ctr else None, bed / 2, bed / 2))
    if any(l.startswith('M600') for l in cmds):
        errs.append('M600 in the G-code')

    ## each colour change tag, the height of the layer it starts, and the lines it brings
    zt, swaps = None, []
    for i, l in enumerate(lines):
        if l.startswith(';Z:'):
            zt = float(l[3:])
        elif l.startswith('; COLOR_CHANGE'):
            swaps.append((zt, lines[i:i + 1 + len(swap)]))
    want = [r for r in bands if r['z_cut'] > 0]
    if len(swaps) != len(want):
        errs.append('%d colour changes in the G-code, %d bands' % (len(swaps), len(want)))
    out = []
    for r, (z, got) in zip(want, swaps):
        top = r['z_cut'] + layers['step_mm']
        exp = swap_lines(r['name'], colors[r['name']], swap)
        if z is None or abs(z - top) > 1e-3:
            errs.append('%s swap in the layer with top z %s, not %.2f' % (r['name'], z, top))
        if got != exp:
            errs.append('%s swap reads %s, not %s' % (r['name'], got, exp))
        out.append((r['name'], r['layer'], top))
    if errs:
        sys.exit('G-code checks failed:\n  ' + '\n  '.join(errs))
    return out


def klipper_time(here, pc, path):
    '''
    Rewrite the time lines with cli_slice/klipper_time.py (planner time plus
    margin, progress padding) and return the time for the file name.

    Args:
        here (str) : folder the project paths are relative to
        pc   (dict): the config's project block
        path (str) : G-code file

    Returns:
        str: time with margin, e.g. 2h49m
    '''
    kt  = os.path.join(here, pc['style'], '..', 'klipper_time.py')
    r   = subprocess.run([sys.executable, '-I', kt, path, '--write', '--pad', str(pc['pad'])],
                         capture_output=True, text=True)
    if r.returncode:
        sys.exit('klipper_time.py failed: %s' % (r.stdout + r.stderr)[-800:])
    print(r.stdout.strip())
    m   = re.search(r'margin (?:(\d+)h )?(\d+)m (\d+)s', r.stdout)
    mins = int(round((int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))) / 60.0))
    return '%dh%02dm' % divmod(mins, 60) if mins >= 60 else '%dm' % mins


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap   = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--config'   , default=os.path.join(here, 'config.json'))
    ap.add_argument('--vexag'    , type=float, default=None, help='must match the model build')
    ap.add_argument('--zmode'    , choices=['linear', 'sqrt'], default=None, help='must match the model build')
    ap.add_argument('--sqrt-zero', type=float, default=None, help='must match the model build')
    ap.add_argument('--name'     , default=None, help='must match the model build')
    ap.add_argument('--no-slice' , action='store_true', help='write the 3MF only')
    ap.add_argument('--open'     , action='store_true', help='open the result in OrcaSlicer')
    args = ap.parse_args()
    cfg  = mc.load_config(args.config)
    mc.apply_overrides(cfg, args)
    pc   = cfg['project']
    s    = mc.make_frame(cfg)['s']
    band = mc.band_table(cfg, s)
    cols = cfg['colors']

    ## the project: model, settings, colour changes
    stl  = os.path.join(cfg['out_dir'], cfg['name'] + '.stl')
    mesh = trimesh.load(stl)
    proj = project_settings(pc, here, cols[band[0]['name']])
    tmf  = os.path.join(cfg['out_dir'], cfg['name'] + '.3mf')
    write_3mf(tmf, mesh, cfg['name'], pc['bed'], proj, change_xml(band, cols, cfg['layers'], pc['swap_gcode']))
    for r in band:
        print('band %-7s from %5.0f m: starts layer %3d (bottom z %5.2f mm), %s'
              % (r['name'], r['elev_m'], r['layer'], r['z_cut'], cols[r['name']]))
    print('wrote', tmf)
    if args.no_slice:
        if args.open:
            subprocess.run(['open', '-a', 'OrcaSlicer', tmf])
        return

    ## slice, check, time, name
    sdir       = os.path.join(cfg['out_dir'], pc['slice_dir'])
    gcode, sl3 = slice_plate(pc['orca'], os.path.abspath(tmf), os.path.abspath(sdir))
    for name, n, zt in check_gcode(gcode, band, cols, cfg['layers'], pc['bed'], pc['swap_gcode']):
        print('swap to %-7s before layer %3d (top z %.2f mm): checked' % (name, n, zt))
    t     = klipper_time(here, pc, gcode)
    stem  = os.path.join(cfg['out_dir'], '%s_%s' % (cfg['name'], pc['gcode_tag']))
    shutil.move(gcode, '%s_%s.gcode' % (stem, t))
    shutil.move(sl3, stem + '_sliced.3mf')
    print('wrote %s_%s.gcode (to print)' % (stem, t))
    print('wrote %s_sliced.3mf (to view: Preview, legend menu Filament)' % stem)
    if args.open:
        subprocess.run(['open', '-a', 'OrcaSlicer', stem + '_sliced.3mf'])


if __name__ == '__main__':
    main()
