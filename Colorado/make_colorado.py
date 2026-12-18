## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Build a 3D-printable relief of Colorado: the state outline (37 to 41 N,
102 02' 48" to 109 02' 48" W) in a Lambert conformal conic projection, so the
north and south lines curve as on a map, printed width_mm across its widest
edge (the south line). Top surface z = base_mm + vexag * (h - h_ref_m) / s,
with s the horizontal scale [m per mm], over a flat bottom at z = 0, or with
z_mode sqrt a square-root curve that meets that surface at h_ref_m and
h_match_m (see elev_to_z). The name is recessed into the south wall, bent to
follow its curve.

Colour bands are filament swaps at set elevations: the script reports each
band's height, the layer that starts it and its share of the map, and with
--render writes preview images coloured that way.

Usage:
    python make_colorado.py [--config config.json] [--vexag 10] [--zmode sqrt]
        [--sqrt-zero 1000] [--name NAME] [--out-dir DIR] [--render]
'''
import argparse
import json
import os

import manifold3d as m3d
import numpy as np
import pygmt
import xarray as xr
from matplotlib.font_manager import FontProperties
from matplotlib.path import Path
from matplotlib.textpath import TextPath
from pyproj import Transformer
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import gaussian_filter, map_coordinates

ARCSEC_M = 30.87      # [m] one arc-second of latitude


def load_config(path):
    '''
    Read the json config; relative paths are taken from the config's folder.

    Args:
        path (str): path to config.json

    Returns:
        dict: configuration
    '''
    with open(path) as fh:
        cfg = json.load(fh)
    base = os.path.dirname(os.path.abspath(path))
    for k in ['cache_dir', 'out_dir']:
        cfg[k] = os.path.normpath(os.path.join(base, cfg[k]))
    return cfg


def outline_lonlat(b, n):
    '''
    State outline, counter-clockwise from the SW corner, each edge densified.

    Args:
        b (dict): west, east, south, north [deg]
        n (int) : points per edge

    Returns:
        tuple: lon, lat arrays [deg] (closing point not repeated)
    '''
    t   = np.linspace(0, 1, n, endpoint=False)
    w, e, s, nn = b['west'], b['east'], b['south'], b['north']
    lon = np.concatenate([w + t * (e - w), np.full(n, e), e - t * (e - w), np.full(n, w)])
    lat = np.concatenate([np.full(n, s), s + t * (nn - s), np.full(n, nn), nn - t * (nn - s)])
    return lon, lat


def make_frame(cfg):
    '''
    Map frame: projected metres to model millimetres, centred on the outline's
    bounding box and scaled so its width is width_mm.

    Returns:
        dict: fwd and inv transformers, centre xc yc [m], scale s [m/mm],
              outline [mm] (ccw) and its south edge [mm] (west to east)
    '''
    fwd       = Transformer.from_crs('EPSG:4326', cfg['crs'], always_xy=True)
    inv       = Transformer.from_crs(cfg['crs'], 'EPSG:4326', always_xy=True)
    lon, lat  = outline_lonlat(cfg['bounds'], cfg['edge_pts'])
    ee, nn    = fwd.transform(lon, lat)
    xc        = (ee.max() + ee.min()) / 2
    yc        = (nn.max() + nn.min()) / 2
    s         = (ee.max() - ee.min()) / cfg['width_mm']
    out       = np.column_stack([(ee - xc) / s, (nn - yc) / s])
    n         = cfg['edge_pts']
    south     = np.vstack([out[:n], out[n:n + 1]])
    return {'fwd': fwd, 'inv': inv, 'xc': xc, 'yc': yc, 's': s, 'outline': out, 'south': south}


def load_dem(cfg):
    '''
    pygmt remote elevation grid over the state plus pad_deg, cached as netCDF.

    Returns:
        xarray.DataArray: elevation [m] on lat, lon
    '''
    b    = cfg['bounds']
    d    = cfg['dem']
    pad  = d['pad_deg']
    reg  = [round(b['west'] - pad, 2), round(b['east'] + pad, 2),
            round(b['south'] - pad, 2), round(b['north'] + pad, 2)]
    path = os.path.join(cfg['cache_dir'], '%s_%s_%s.nc' % (d['source'], d['res'], '_'.join('%g' % v for v in reg)))
    if os.path.exists(path):
        return xr.load_dataarray(path)
    print('fetch %s %s over %s' % (d['source'], d['res'], reg))
    da = pygmt.datasets.load_earth_relief(resolution=d['res'], region=reg, data_source=d['source']).load()
    os.makedirs(cfg['cache_dir'], exist_ok=True)
    da.to_netcdf(path)
    return da


def sample_dem(da, lon, lat, node_m):
    '''
    Bilinear sample of the DEM, first smoothed to about the node spacing.

    Args:
        da     (DataArray): elevation [m] on lat, lon
        lon    (ndarray)  : query longitudes [deg]
        lat    (ndarray)  : query latitudes [deg]
        node_m (float)    : node spacing on the ground [m]

    Returns:
        ndarray: elevation [m], shape of lon
    '''
    la, lo = da['lat'].values, da['lon'].values
    v      = np.asarray(da.values, dtype=np.float64)
    if la[0] > la[-1]:
        la, v = la[::-1], v[::-1]
    sigma  = 0.5 * node_m / (abs(la[1] - la[0]) * 3600 * ARCSEC_M)
    if sigma > 0.3:
        v = gaussian_filter(v, sigma)
    i = (np.ravel(lat) - la[0]) / (la[1] - la[0])
    j = (np.ravel(lon) - lo[0]) / (lo[1] - lo[0])
    return map_coordinates(v, [i, j], order=1, mode='nearest').reshape(np.shape(lon))


def heightfield_solid(z, xs, ys):
    '''
    Closed solid with top surface z[iy, ix] over nodes (xs, ys), vertical
    sides and a flat bottom at z = 0.

    Args:
        z  (ndarray): top heights [mm], rows along +y
        xs (ndarray): node x [mm]
        ys (ndarray): node y [mm]

    Returns:
        manifold3d.Manifold: the solid
    '''
    ny, nx = z.shape
    xx, yy = np.meshgrid(xs, ys)
    top    = np.column_stack([xx.ravel(), yy.ravel(), z.ravel()])
    vid    = np.arange(ny * nx).reshape(ny, nx)

    ## top surface, two ccw triangles per cell
    a, b = vid[:-1, :-1].ravel(), vid[:-1, 1:].ravel()
    c, d = vid[1:, 1:].ravel(),   vid[1:, :-1].ravel()
    tris = [np.column_stack([a, b, c]), np.column_stack([a, c, d])]

    ## perimeter loop (ccw from above), duplicated at z = 0 for the walls
    loop   = np.concatenate([vid[0, :], vid[1:, -1], vid[-1, -2::-1], vid[-2:0:-1, 0]])
    nb     = len(loop)
    bot    = top[loop].copy()
    bot[:, 2] = 0.0
    bid    = ny * nx + np.arange(nb)
    p, q   = loop, np.roll(loop, -1)
    pb, qb = bid, np.roll(bid, -1)
    tris  += [np.column_stack([p, pb, qb]), np.column_stack([p, qb, q])]

    ## bottom as a fan from its centre, facing down
    cid   = ny * nx + nb
    tris += [np.column_stack([np.full(nb, cid), qb, pb])]

    cen  = [[(xs[0] + xs[-1]) / 2, (ys[0] + ys[-1]) / 2, 0.0]]
    vert = np.vstack([top, bot, cen]).astype(np.float32)
    tri  = np.vstack(tris).astype(np.uint32)
    sol  = m3d.Manifold(m3d.Mesh(vert_properties=vert, tri_verts=tri))
    if sol.status() != m3d.Error.NoError:
        raise ValueError('heightfield is not manifold: %s' % sol.status())
    return sol


def text_solid(text, font, cap, depth):
    '''
    Text as a solid in local coordinates: x along the reading direction, y up,
    z out of the wall; centred on x and on the cap height, z from -depth to +1.

    Args:
        text  (str)  : text to cut
        font  (str)  : font file
        cap   (float): cap height [mm]
        depth (float): recess depth [mm]

    Returns:
        tuple: Manifold, text width [mm]
    '''
    prop  = FontProperties(fname=font)
    ref   = TextPath((0, 0), 'O', size=10, prop=prop).get_extents()
    scl   = cap / ref.height
    path  = TextPath((0, 0), text, size=10 * scl, prop=prop)
    ext   = path.get_extents()
    rings = [p - [ext.x0 + ext.width / 2, ext.y0 + ext.height / 2] for p in path.to_polygons()]
    sec   = m3d.CrossSection(rings, fillrule=m3d.FillRule.EvenOdd)
    return sec.extrude(depth + 1.0).translate([0, 0, -depth]), ext.width


def south_wall_text(tcfg, south):
    '''
    Text solid placed on the south wall, centred on x = 0 and bent so every
    point keeps the same depth behind the curved wall.

    Args:
        tcfg  (dict)   : text settings
        south (ndarray): south edge [mm], west to east

    Returns:
        tuple: Manifold, text width [mm]
    '''
    txt, width = text_solid(tcfg['text'], tcfg['font'], tcfg['cap_mm'], tcfg['depth_mm'])
    y0         = np.interp(0.0, south[:, 0], south[:, 1])

    ## local x -> +x (east), local y -> +z (up), local z -> -y (out of the south wall)
    mat = np.array([[1.0, 0.0,  0.0, 0.0],
                    [0.0, 0.0, -1.0, y0],
                    [0.0, 1.0,  0.0, tcfg['zc_mm']]])
    txt = txt.transform(mat)

    def bend(v):
        v = np.array(v, dtype=np.float64)
        v[:, 1] += np.interp(v[:, 0], south[:, 0], south[:, 1]) - y0
        return v
    return txt.warp_batch(bend), width


def elev_to_z(cfg, s, h):
    '''
    Print height of elevation h.

    linear: z = base + vexag * (h - h_ref) / s
    sqrt  : z = base + L * (sqrt(h - h0) - sqrt(h_ref - h0)) / (sqrt(h_m - h0) - sqrt(h_ref - h0)),
            L = vexag * (h_m - h_ref) / s, so the curve meets the linear surface at h_ref
            and at h_m = h_match_m; h0 = sqrt_zero_m is where the root is taken from
            (0: sea level, h_ref: the base level, which stretches low ground most).

    Args:
        cfg (dict)         : configuration
        s   (float)        : horizontal scale [m per mm]
        h   (float/ndarray): elevation [m]

    Returns:
        float/ndarray: z [mm]
    '''
    h    = np.asarray(h, dtype=np.float64)
    base = cfg['base_mm']
    href = cfg['h_ref_m']
    if cfg.get('z_mode', 'linear') == 'linear':
        return base + cfg['vexag'] * (h - href) / s
    h0   = cfg.get('sqrt_zero_m', 0.0)
    hm   = cfg.get('h_match_m', 4401.0)
    lin  = cfg['vexag'] * (hm - href) / s
    r0   = np.sqrt(href - h0)
    return base + lin * (np.sqrt(np.maximum(h - h0, 0.0)) - r0) / (np.sqrt(hm - h0) - r0)


def apply_overrides(cfg, args):
    '''
    Copy command-line overrides into the config (attributes left at None are
    ignored, and missing ones are skipped).

    Args:
        cfg  (dict)     : configuration, changed in place
        args (Namespace): parsed arguments
    '''
    keys = {'vexag': 'vexag', 'zmode': 'z_mode', 'sqrt_zero': 'sqrt_zero_m',
            'name': 'name', 'out_dir': 'out_dir'}
    for a, k in keys.items():
        v = getattr(args, a, None)
        if v is not None:
            cfg[k] = os.path.abspath(v) if k == 'out_dir' else v


def band_table(cfg, s):
    '''
    Height of each colour band's lower edge, snapped to the nearest layer
    boundary, and the 1-based layer that starts it.

    Args:
        cfg (dict) : configuration
        s   (float): horizontal scale [m per mm]

    Returns:
        list: dicts with name, elev_m, z_mm (exact), z_cut (snapped), layer
    '''
    first, step = cfg['layers']['first_mm'], cfg['layers']['step_mm']
    rows        = []
    for name, h in cfg['bands']:
        if h <= 0:
            rows.append({'name': name, 'elev_m': h, 'z_mm': 0.0, 'z_cut': 0.0, 'layer': 1})
            continue
        z     = float(elev_to_z(cfg, s, h))
        nb    = max(int(round((z - first) / step)), 0)
        rows.append({'name': name, 'elev_m': h, 'z_mm': z, 'z_cut': first + step * nb, 'layer': nb + 2})
    return rows


def write_stl(solid, path):
    '''
    Write a manifold3d solid as binary STL [mm].
    '''
    mesh = solid.to_mesh()
    v    = np.asarray(mesh.vert_properties)[:, :3]
    p    = v[np.asarray(mesh.tri_verts)]
    nrm  = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-30
    rec  = np.zeros(len(p), dtype=[('n', '<f4', 3), ('p', '<f4', (3, 3)), ('a', '<u2')])
    rec['n'], rec['p'] = nrm, p
    with open(path, 'wb') as fh:
        fh.write(b'make_colorado'.ljust(80, b' '))
        fh.write(np.uint32(len(rec)).tobytes())
        fh.write(rec.tobytes())


def render(solid, bands, colors, path_stem):
    '''
    Preview images coloured by band: the model is cut at each band's layer
    boundary, as the filament swaps will colour it. An oblique view from the
    south and a view from straight above.

    Args:
        solid     (Manifold): the model
        bands     (list)    : band_table rows
        colors    (dict)    : band name to hex colour
        path_stem (str)     : output path without extension
    '''
    import pyvista as pv
    pv.OFF_SCREEN = True
    rows  = sorted(bands, key=lambda r: r['z_cut'])
    lo, hi = np.asarray(solid.bounding_box()).reshape(2, 3)
    parts = []
    for r, r1 in zip(rows, rows[1:] + [None]):
        z0   = r['z_cut']
        z1   = hi[2] + 1.0 if r1 is None else r1['z_cut']
        slab = m3d.Manifold.cube([hi[0] - lo[0] + 2, hi[1] - lo[1] + 2, z1 - z0]).translate([lo[0] - 1, lo[1] - 1, z0])
        mesh = (solid ^ slab).to_mesh()
        v    = np.asarray(mesh.vert_properties)[:, :3]
        f    = np.asarray(mesh.tri_verts)
        if len(f):
            parts.append((pv.PolyData(v, np.hstack([np.full((len(f), 1), 3), f]).ravel()), colors[r['name']]))
    cen   = np.array([0.0, 0.0, hi[2] / 3])
    for tag, pos, up in [('oblique', cen + [25, -210, 150], (0, 0, 1)),
                         ('top',     cen + [0, 0, 330],     (0, 1, 0))]:
        p = pv.Plotter(off_screen=True, window_size=(1800, 1300))
        p.set_background('white')
        for poly, col in parts:
            p.add_mesh(poly, color=col, smooth_shading=False, ambient=0.3, diffuse=0.8, specular=0.1)
        p.remove_all_lights()
        p.add_light(pv.Light(position=tuple(cen + [-150, 120, 140]), focal_point=tuple(cen),
                             light_type='scene light', intensity=1.0))
        p.add_light(pv.Light(light_type='headlight', intensity=0.35))
        p.camera.position    = tuple(pos)
        p.camera.focal_point = tuple(cen)
        p.camera.up          = up
        p.screenshot('%s_%s.png' % (path_stem, tag))
        p.close()


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap   = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--config', default=os.path.join(here, 'config.json'))
    ap.add_argument('--vexag'    , type=float, default=None, help='override the config vertical exaggeration')
    ap.add_argument('--zmode'    , choices=['linear', 'sqrt'], default=None, help='override the config z_mode')
    ap.add_argument('--sqrt-zero', type=float, default=None, help='elevation [m] the square root is taken from')
    ap.add_argument('--name'     , default=None, help='override the output name')
    ap.add_argument('--out-dir'  , default=None, help='override the output folder')
    ap.add_argument('--render'   , action='store_true', help='also write preview PNGs')
    args = ap.parse_args()
    cfg  = load_config(args.config)
    apply_overrides(cfg, args)

    frm   = make_frame(cfg)
    s     = frm['s']
    out   = frm['outline']
    st    = cfg['step_mm']

    ## nodes over the outline's box plus one step
    xs    = np.arange(np.floor(out[:, 0].min() / st) - 1, np.ceil(out[:, 0].max() / st) + 2) * st
    ys    = np.arange(np.floor(out[:, 1].min() / st) - 1, np.ceil(out[:, 1].max() / st) + 2) * st
    xx, yy = np.meshgrid(xs, ys)
    lon, lat = frm['inv'].transform(frm['xc'] + xx * s, frm['yc'] + yy * s)
    elev  = sample_dem(load_dem(cfg), lon, lat, st * s)
    z     = np.maximum(elev_to_z(cfg, s, elev), 0.5)

    ## relief cut to the state outline
    hf    = heightfield_solid(z, xs, ys)
    prism = m3d.CrossSection([out]).extrude(z.max() + 10.0).translate([0, 0, -1.0])
    model = hf ^ prism

    ## name in the south wall, and the wall top along it
    txt, width = south_wall_text(cfg['text'], frm['south'])
    model      = model - txt
    zfun       = RegularGridInterpolator((ys, xs), z)
    sw         = frm['south'][np.abs(frm['south'][:, 0]) <= width / 2]
    wall_low   = zfun(sw[:, ::-1]).min()
    t_top      = cfg['text']['zc_mm'] + cfg['text']['cap_mm'] / 2

    os.makedirs(cfg['out_dir'], exist_ok=True)
    stl = os.path.join(cfg['out_dir'], cfg['name'] + '.stl')
    write_stl(model, stl)

    ## report
    inside = Path(out).contains_points(np.column_stack([xx.ravel(), yy.ravel()])).reshape(xx.shape)
    ein    = elev[inside]
    bands  = band_table(cfg, s)
    ext    = out.max(axis=0) - out.min(axis=0)
    mode   = cfg.get('z_mode', 'linear')
    if mode == 'sqrt':
        mode = 'sqrt from %g m, meets VE %gx at %g and %g m' % (cfg.get('sqrt_zero_m', 0.0), cfg['vexag'],
                                                              cfg['h_ref_m'], cfg.get('h_match_m', 4401.0))
    else:
        mode = 'linear VE %gx' % cfg['vexag']
    hl     = np.array([1100.0, 1500.0, 2000.0, 2500.0, 3000.0, 3500.0, 4000.0])
    loc_ve = (elev_to_z(cfg, s, hl + 1.0) - elev_to_z(cfg, s, hl - 1.0)) / 2.0 * s
    print('scale          : 1 mm = %.1f m (1:%s), %s' % (s, format(int(round(s * 1000)), ','), mode))
    print('local VE       : ' + ', '.join('%.0f m %.1fx' % (h, v) for h, v in zip(hl, loc_ve)))
    print('footprint      : %.1f x %.1f mm, nodes %d x %d at %.2f mm (%.0f m)'
          % (ext[0], ext[1], len(xs), len(ys), st, st * s))
    print('elevation      : %.0f to %.0f m inside the state (nodes)' % (ein.min(), ein.max()))
    print('height         : %.2f to %.2f mm (base %.1f mm at %.0f m)'
          % (z[inside].min(), z[inside].max(), cfg['base_mm'], cfg['h_ref_m']))
    print('text           : "%s" width %.1f mm, z %.1f to %.1f mm; lowest wall top along it %.2f mm (margin %.2f mm)'
          % (cfg['text']['text'], width, t_top - cfg['text']['cap_mm'], t_top, wall_low, wall_low - t_top))
    print('volume         : %.1f cm3, %d triangles, genus %d' % (model.volume() / 1e3, model.num_tri(), model.genus()))
    hs = [r['elev_m'] for r in bands] + [np.inf]
    for r, h1 in zip(bands, hs[1:]):
        frac = np.mean((ein >= r['elev_m']) & (ein < h1)) * 100
        print('band %-7s from %5.0f m: z %6.2f mm, cut at %6.2f mm, starts layer %3d, %5.1f%% of the map'
              % (r['name'], r['elev_m'], r['z_mm'], r['z_cut'], r['layer'], frac))
    print('wrote          : %s' % stl)
    if args.render:
        render(model, bands, cfg['colors'], os.path.join(cfg['out_dir'], cfg['name']))
        print('rendered       : %s_oblique.png, %s_top.png' % (cfg['name'], cfg['name']))


if __name__ == '__main__':
    main()
