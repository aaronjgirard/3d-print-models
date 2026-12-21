## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Signed distance helpers for building printable solids on a grid (trimmed from
../octopus/sdf.py): primitives (negative inside), smooth unions, a fill that
makes an underside printable, marching-cubes meshing and mesh simplification. Points are (n, 3) arrays in mm.
'''
import numpy as np
import manifold3d
import trimesh
from scipy import ndimage
from skimage import measure


def smin(a, b, k):
    '''
    Smooth union of two distance fields.

    Args:
        a   (ndarray): first field
        b   (ndarray): second field
        k   (float)  : [mm] blend width

    Returns:
        ndarray: blended field
    '''
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b + (a - b) * h - k * h * (1.0 - h)


def smax(a, b, k):
    '''
    Smooth intersection of two distance fields.

    Args:
        a   (ndarray): first field
        b   (ndarray): second field
        k   (float)  : [mm] blend width

    Returns:
        ndarray: blended field
    '''
    return -smin(-a, -b, k)


def sphere(p, c, r):
    '''
    Sphere.

    Args:
        p   (ndarray): points
        c   (tuple)  : [mm] centre
        r   (float)  : [mm] radius

    Returns:
        ndarray: distance
    '''
    return np.linalg.norm(p - np.asarray(c), axis=1) - r


def ellipsoid(p, c, rad):
    '''
    Ellipsoid (first-order distance, exact on the surface).

    Args:
        p   (ndarray): points
        c   (tuple)  : [mm] centre
        rad (ndarray): [mm] semi-axes, (3,) or (n, 3)

    Returns:
        ndarray: distance
    '''
    q  = p - np.asarray(c)
    k0 = np.linalg.norm(q / rad, axis=1)
    k1 = np.linalg.norm(q / (rad * rad), axis=1)
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)


def cyl_z(p, c, r, z0, z1):
    '''
    Vertical cylinder.

    Args:
        p   (ndarray): points
        c   (tuple)  : [mm] axis x, y
        r   (float)  : [mm] radius
        z0  (float)  : [mm] bottom
        z1  (float)  : [mm] top

    Returns:
        ndarray: distance
    '''
    dr = np.hypot(p[:, 0] - c[0], p[:, 1] - c[1]) - r
    dz = np.maximum(z0 - p[:, 2], p[:, 2] - z1)
    return np.minimum(np.maximum(dr, dz), 0.0) + np.hypot(np.maximum(dr, 0.0), np.maximum(dz, 0.0))


def rbox(p, c, half, rad):
    '''
    Box with rounded edges.

    Args:
        p    (ndarray): points
        c    (tuple)  : [mm] centre
        half (tuple)  : [mm] half sizes
        rad  (float)  : [mm] edge radius

    Returns:
        ndarray: distance
    '''
    q = np.abs(p - np.asarray(c)) - (np.asarray(half) - rad)
    return np.linalg.norm(np.maximum(q, 0.0), axis=1) + np.minimum(q.max(axis=1), 0.0) - rad


def round_cone(p, a, b, ra, rb):
    '''
    Cone with spherical ends (the hull of two spheres).

    Args:
        p   (ndarray): points
        a   (tuple)  : [mm] centre of the first sphere
        b   (tuple)  : [mm] centre of the second sphere
        ra  (float)  : [mm] first radius
        rb  (float)  : [mm] second radius

    Returns:
        ndarray: distance
    '''
    a, b = np.asarray(a, float), np.asarray(b, float)
    ba   = b - a
    l2   = ba @ ba
    rr   = ra - rb
    a2   = l2 - rr * rr
    il2  = 1.0 / l2
    pa   = p - a
    y    = pa @ ba
    z    = y - l2
    v    = pa * l2 - np.outer(y, ba)
    x2   = np.einsum('ij,ij->i', v, v)
    y2   = y * y * l2
    z2   = z * z * l2
    k    = np.sign(rr) * rr * rr * x2
    d1   = np.sqrt(x2 + z2) * il2 - rb
    d2   = np.sqrt(x2 + y2) * il2 - ra
    d3   = (np.sqrt(x2 * a2 * il2) + y * rr) * il2 - ra
    return np.where(np.sign(z) * a2 * z2 > k, d1, np.where(np.sign(y) * a2 * y2 < k, d2, d3))


def underfill(fn, lo, hi, step, angle, cells=3):
    '''
    Fill in beneath a solid until nothing overhangs by more than an angle:
    from the top down, each layer keeps what the layer above needs under it
    (the layer above shrunk by a disc). The fill of a ball is a teardrop.

    Args:
        fn    (callable): points to distance
        lo    (tuple)   : [mm] lower corner
        hi    (tuple)   : [mm] upper corner
        step  (float)   : [mm] grid spacing in x and y
        angle (float)   : [deg] overhang from vertical of the fill
        cells (int)     : radius of the disc in grid cells (sets the layer spacing)

    Returns:
        callable: points to the distance of the filled solid
    '''
    dz   = cells * step / np.tan(np.radians(angle))
    ax   = [np.arange(lo[0], hi[0] + step, step), np.arange(lo[1], hi[1] + step, step), np.arange(lo[2], hi[2] + dz, dz)]
    pts  = np.stack(np.meshgrid(*ax, indexing='ij'), -1).reshape(-1, 3)
    vol  = fn(pts).reshape([len(a) for a in ax])
    i, j = np.mgrid[-cells:cells + 1, -cells:cells + 1]
    disc = i * i + j * j <= cells * cells
    for k in range(vol.shape[2] - 2, -1, -1):
        vol[:, :, k] = np.minimum(vol[:, :, k], ndimage.maximum_filter(vol[:, :, k + 1], footprint=disc, mode='nearest'))
    org  = np.array([a[0] for a in ax])
    inv  = 1.0 / np.array([step, step, dz])
    return lambda p: ndimage.map_coordinates(vol, ((p - org) * inv).T, order=1, mode='nearest')


def mesh_sdf(fn, lo, hi, step, chunk=1500000):
    '''
    Sample a distance function on a grid and mesh its zero surface.

    Args:
        fn    (callable): points to distance
        lo    (tuple)   : [mm] lower corner
        hi    (tuple)   : [mm] upper corner
        step  (float)   : [mm] grid spacing
        chunk (int)     : points per evaluation

    Returns:
        trimesh.Trimesh: closed surface, normals outward
    '''
    ax  = [np.arange(l + 0.5 * step, h + step, step) for l, h in zip(lo, hi)]
    ny  = len(ax[1])
    nz  = len(ax[2])
    vol = np.empty((len(ax[0]), ny, nz), np.float32)
    yy, zz = np.meshgrid(ax[1], ax[2], indexing='ij')
    nx  = max(1, chunk // (ny * nz))
    for i in range(0, len(ax[0]), nx):
        xs  = ax[0][i:i + nx]
        pts = np.empty((len(xs), ny, nz, 3))
        pts[..., 0] = xs[:, None, None]
        pts[..., 1] = yy
        pts[..., 2] = zz
        vol[i:i + nx] = fn(pts.reshape(-1, 3)).reshape(len(xs), ny, nz)
    if min(vol[0].min(), vol[-1].min(), vol[:, 0].min(), vol[:, -1].min(), vol[:, :, -1].min()) < 0:
        raise ValueError('the solid reaches the edge of the grid')
    v, f, _, _ = measure.marching_cubes(vol, 0.0, spacing=(step, step, step))
    v  += np.array([a[0] for a in ax])
    m   = trimesh.Trimesh(v, f, process=False)
    ## loose crumbs (a few triangles cut off by a hole or a groove) are dropped
    body = m.split(only_watertight=False)
    if len(body) > 1:
        body = sorted(body, key=lambda b: len(b.faces))
        if sum(abs(b.volume) for b in body[:-1]) > 0.5:
            raise ValueError('the solid is in %d separate parts' % len(body))
        m = trimesh.Trimesh(body[-1].vertices, body[-1].faces, process=False)
    if m.volume < 0:
        m.invert()
    return m


def simplify(m, tol):
    '''
    Reduce the triangle count within a tolerance, keeping the mesh closed.

    Args:
        m   (trimesh.Trimesh): closed mesh
        tol (float)          : [mm] largest surface change

    Returns:
        trimesh.Trimesh: simplified mesh
    '''
    mm = manifold3d.Manifold(manifold3d.Mesh(vert_properties=np.asarray(m.vertices, np.float32),
                                             tri_verts=np.asarray(m.faces, np.uint32)))
    if mm.status() != manifold3d.Error.NoError:
        raise ValueError('mesh is not a closed manifold: %s' % mm.status())
    out = mm.simplify(tol).to_mesh()
    return trimesh.Trimesh(np.asarray(out.vert_properties)[:, :3], np.asarray(out.tri_verts), process=False)
