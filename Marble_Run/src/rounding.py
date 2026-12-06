## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Round the convex edges of a solid inside a box: a morphological opening (erode, then
dilate, by r) on a voxel grid, and what it takes away is cut from the solid. Edges keep
their place to within a voxel, flat faces are untouched, and nothing thinner than 2 r
may be in the box (it would be opened away).
'''
import numpy as np
from manifold3d import Manifold, Mesh, OpType
from scipy import ndimage
from skimage.draw import polygon as fill_polygon
from skimage.measure import marching_cubes


def occupancy(m, lo, vox, shape):
    '''
    Voxels inside the solid, one slice of the solid per layer of voxels.

    Args:
        m     (Manifold): the solid
        lo    (ndarray):  lower corner of the grid [mm]
        vox   (float):    voxel size [mm]
        shape (tuple):    voxels along x, y, z

    Returns:
        ndarray: bool (nx, ny, nz)
    '''
    occ = np.zeros(shape, bool)
    for k in range(shape[2]):
        for p in m.slice(lo[2] + (k + 0.5) * vox).to_polygons():
            p  = np.asarray(p)
            rr, cc = fill_polygon((p[:, 0] - lo[0]) / vox - 0.5, (p[:, 1] - lo[1]) / vox - 0.5, shape[:2])
            ## outlines and holes alternate: even-odd
            occ[rr, cc, k] ^= True
    return occ


def round_edges(m, lo, hi, r=0.8, vox=0.2):
    '''
    The solid with its convex edges inside the box lo..hi rounded to about r.

    Args:
        m   (Manifold): the solid
        lo  (tuple):    lower corner of the box [mm]
        hi  (tuple):    upper corner of the box [mm]
        r   (float):    rounding radius [mm]
        vox (float):    voxel size [mm]

    Returns:
        tuple: (Manifold, volume taken away [mm3])
    '''
    pad   = r + 4 * vox
    glo   = np.array(lo, float) - pad
    ghi   = np.array(hi, float) + pad
    shape = tuple(np.ceil((ghi - glo) / vox).astype(int))
    occ   = occupancy(m, glo, vox, shape)
    rv    = r / vox
    ## opening: what lies deeper than r inside, grown back out by r
    core  = ndimage.distance_transform_edt(occ) > rv
    keep  = ndimage.distance_transform_edt(~core) <= rv
    gone  = occ & ~keep
    ## only inside the box; the grid edges act as outside and would be eaten
    inner = np.zeros(shape, bool)
    a     = np.floor((np.array(lo) - glo) / vox).astype(int)
    b     = np.ceil((np.array(hi) - glo) / vox).astype(int)
    inner[a[0]:b[0], a[1]:b[1], a[2]:b[2]] = True
    gone &= inner
    if not gone.any():
        return m, 0.0
    ## a little past the surface, so the cut leaves no skin
    f      = ndimage.gaussian_filter(ndimage.binary_dilation(gone).astype(float), 0.7)
    f      = np.pad(f, 2)
    v, t, _, _ = marching_cubes(f, 0.35)
    v      = (v - 2 + 0.5) * vox + glo
    cut    = Manifold(Mesh(vert_properties=np.array(v, np.float32), tri_verts=np.array(t[:, ::-1], np.uint32)))
    if cut.volume() < 0 or not str(cut.status()).endswith('NoError'):
        cut = Manifold(Mesh(vert_properties=np.array(v, np.float32), tri_verts=np.array(t, np.uint32)))
    ## the cut can leave specks of no size where it grazes the surface: drop them
    out = Manifold.batch_boolean([c for c in (m - cut).decompose() if c.volume() > 1.0], OpType.Add)
    return out, float(gone.sum() * vox ** 3)
