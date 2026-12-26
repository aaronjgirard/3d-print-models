#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Make the maze of KL Worx's Snowman Maze Box easier: cut every dead end back to a few cells
off the way out, fill the cut cells solid, and engrave a hint on the tube.

The maze tube is read from the designer's 3MF (maze_map.py samples its outer surface into a
radius map). Rows are the groove floors that run around the tube, columns the floors of the
grooves along it, and two cells are joined where the groove runs between their centers. The
way out runs from the straight start groove (where the pin rests when button 2 locks the
tube) to the groove that runs out of the open end. Each cell's distance from the way out comes
from a breadth-first search; every passage to a cell farther than the depth is closed. The
solver still meets every wrong turn of the designer's maze, but each one ends within the depth.

A cut cell is filled up to the ridge radius in the shape of the designer's grooves (a 45 deg V
across a column groove; on a row groove a 45 deg ramp on the open-end side and a square wall
with a small chamfer on the cap side), so a new dead end looks and prints like the designer's.
The groove model is checked against the designer's tube first. The fill is unioned onto the
designer's mesh with manifold3d and stops short of every groove that stays.

A surprise is engraved on the first plain ridge band that comes out of the body (hint_row),
clear of every groove and of button 2's pocket; it only removes material.

Writes (all local, git-ignored, since they show the maze's solution): the new tube mesh, the
before and after maps, and renders. Nothing is sent to the printer; plate.py --plate maze
slices the tube.

Usage: python easy_maze.py [--depth 1] [--no-hint] [--src snowman_puzzle_makerworld.3mf] [--out out]
'''
import argparse
import os
import sys
import zipfile
from collections import deque

import numpy as np
import manifold3d as m3

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)   # plate.py and maze_map.py, also under python -I
import plate
import maze_map as mm

par = {
    'depth'      : 1,       # [cells] longest dead end kept
    'rfloor'     : 10.05,   # [mm] map cells below this are groove floor
    'ramp'       : 1.0,     # [mm/mm] fall in z per mm of radius of a row groove's open-end side wall (45 deg)
    'chamfer'    : 0.4,     # [mm] 45 deg chamfer at the outer edge of a row groove's cap side wall
    'grow'       : 0.10,    # [mm] a fill reaches this far past a cut groove's walls
    'gap'        : 0.03,    # [mm] a fill stops this far from a groove that stays
    'rcore'      : 9.9,     # [mm] fills start at this radius, inside the core
    'segs'       : 1440,    # circular segments of the fill ring
    'glyph_h'    : 4.5,     # [mm] height of a hint symbol
    'glyph_w'    : 1.0,     # [mm] stroke width of a hint symbol
    'glyph_gap'  : 1.1,     # [mm] space between hint symbols
    'glyph_d'    : 0.5,     # [mm] engraving depth of the hint
    'glyph_clear': 1.0,     # [mm] plain ridge kept all round the hint
    'dot_r'      : 0.8,     # [mm] radius of the start dot
    'layer'      : 0.08,    # [mm] slice step of the island check (half a 0.16 layer)
    'depths'     : (None, 4, 3, 2, 1),   # rows of the before/after table
    'render_lo'  : (0.30, 0.11, 0.02),   # render colour of the groove floors (the filament: orange)
    'render_hi'  : (1.00, 0.56, 0.22),   # render colour of the ridges
    'render_fill': (0.20, 0.45, 0.90),   # filled cells in the side views
    'render_hint': (0.45, 0.17, 0.03),   # the engraving, a little darker than the ridge
}


## ---------------------------------------------------------------- reading the tube
def to_manifold(vert, tri):
    '''
    Closed solid from a triangle mesh.

    Args:
        vert (ndarray): vertices (n, 3)
        tri  (ndarray): triangles (m, 3)

    Returns:
        Manifold: the solid (status checked)
    '''
    mesh = m3.Mesh(vert_properties=np.asarray(vert, np.float32), tri_verts=np.asarray(tri, np.uint32))
    mesh.merge()
    man  = m3.Manifold(mesh)
    assert man.status() == m3.Error.NoError, f'not a closed solid: {man.status()}'
    return man


def from_manifold(man):
    '''
    Vertices and triangles of a solid.

    Args:
        man (Manifold): the solid

    Returns:
        tuple: vertices (n, 3), triangles (m, 3)
    '''
    res = man.to_mesh()
    return np.asarray(res.vert_properties)[:, :3].astype(float), np.asarray(res.tri_verts).astype(int)


def exact_rmap(man, dth, dz, z0, nz):
    '''
    Outermost radius of a solid along rays from its axis, at map cell centers (slice by slice).

    Args:
        man (Manifold): the solid, axis on z
        dth (float): [deg] cell in angle
        dz  (float): [mm] cell in height
        z0  (float): [mm] z of the bottom row's lower edge
        nz  (int): number of rows

    Returns:
        ndarray: radius map (nz, nth), 0 where a ray meets nothing
    '''
    th   = np.radians((np.arange(int(round(360 / dth))) + 0.5) * dth)
    d    = np.c_[np.cos(th), np.sin(th)]
    rmap = np.zeros((nz, len(th)))
    for k in range(nz):
        polys = man.slice(z0 + (k + 0.5) * dz).to_polygons()
        if not polys:
            continue
        p1 = np.vstack(polys)
        p2 = np.vstack([np.roll(p, -1, 0) for p in polys])
        c1 = d[:, None, 0] * p1[None, :, 1] - d[:, None, 1] * p1[None, :, 0]
        c2 = d[:, None, 0] * p2[None, :, 1] - d[:, None, 1] * p2[None, :, 0]
        hit = (c1 * c2 <= 0) & (c1 != c2)
        t   = np.where(hit, -c1 / np.where(hit, c2 - c1, 1.0), 0.0)
        q   = p1[None] + t[..., None] * (p2 - p1)[None]
        r   = np.where(hit, q[..., 0] * d[:, None, 0] + q[..., 1] * d[:, None, 1], 0.0)
        rmap[k] = r.max(1)
    return rmap


def find_grid(tube, rmap, z0, rest):
    '''
    Rows, columns and groove shape of the maze, from the radius map and the mesh.

    Args:
        tube (Trimesh): maze tube, axis on z
        rmap (ndarray): outer radius map (nz, nth) from maze_map.radius_map
        z0   (float): [mm] z of the map's bottom row
        rest (tuple): pin rest point, angle [deg] and height [mm]

    Returns:
        dict: rows (z_lo, z_hi) from the cap end down, column angles [deg], start and exit
              columns, top of the start groove, floor and ridge radius, V apex
    '''
    dth, dz = mm.par['dth'], mm.par['dz']
    nz, nth = rmap.shape
    zc      = z0 + (np.arange(nz) + 0.5) * dz
    tc      = (np.arange(nth) + 0.5) * dth
    floor   = rmap < par['rfloor']
    vr      = np.hypot(tube.vertices[:, 0], tube.vertices[:, 1])
    rfl     = np.median(vr[np.abs(vr - 10.0) < 0.1])
    ridge   = vr.max()

    ## rows: bands where most of the way round is floor; edges snapped to the floor vertices
    band = floor.mean(1) > 0.3
    edge = np.flatnonzero(np.diff(np.r_[0, band.astype(int), 0]))
    fz   = np.round(tube.vertices[np.abs(vr - rfl) < 0.005, 2], 3)

    def snap(z):
        near = fz[np.abs(fz - z) < 0.3]
        vals, cnt = np.unique(near, return_counts=True)
        return vals[cnt.argmax()]
    rows = [(snap(zc[a] - dz), snap(zc[b - 1] + dz)) for a, b in zip(edge[::2], edge[1::2])][::-1]

    ## columns: floors between the rows; the largest grid that fits them and has floor at every cell
    gap  = np.zeros(nz, bool)
    for (lo, _), (_, hi) in zip(rows[:-1], rows[1:]):
        gap |= (zc > hi + 0.3) & (zc < lo - 0.3)
    prof = floor[gap].any(0)
    lab  = np.cumsum(np.r_[True, prof[1:] != prof[:-1]]) * prof
    if prof[0] and prof[-1]:
        lab[lab == lab[-1]] = lab[0]
    cens = []
    for k in np.unique(lab[lab > 0]):
        ang = np.radians(tc[lab == k])
        cens.append(np.degrees(np.arctan2(np.sin(ang).mean(), np.cos(ang).mean())) % 360)
    cens = np.array(cens)

    def at(th, z):
        return rmap[np.clip(int((z - z0) / dz), 0, nz - 1), int(th % 360 / dth) % nth]
    best = None
    for n in range(3, 61):
        ph  = np.degrees(np.angle(np.exp(1j * np.radians(cens * n)).mean())) / n
        res = (cens - ph + 180 / n) % (360 / n) - 180 / n
        th  = (ph + np.arange(n) * 360 / n) % 360
        ok  = np.abs(res).max() < 2.0 and all(at(t, 0.5 * (lo + hi)) < par['rfloor'] for lo, hi in rows for t in th)
        if ok:
            best = th
    assert best is not None, 'no column grid fits the grooves'
    start = int(np.argmin(np.abs((best - rest[0] + 180) % 360 - 180)))
    cols  = np.roll(best, -start)
    ## start groove: up from the top row along column 0 to the rest point and beyond
    zs = np.arange(rows[0][1] + 0.3, zc[-1], dz)
    up = np.array([at(cols[0], z) < mm.par['rgroove'] for z in zs])
    assert up[zs < rest[1]].all(), 'no straight groove from the top row to the rest point'
    top = zs[np.argmin(up)] if not up.all() else zs[-1]
    ## exit groove(s): along a column from the bottom row out of the open end
    zx    = np.arange(z0 + 0.2, rows[-1][0] - 0.3, dz)
    exits = [j for j, t in enumerate(cols) if all(at(t, z) < mm.par['rgroove'] for z in zx)]
    assert exits, 'no groove out of the open end'

    ## V of the column grooves: 45 deg sides |y| = x - apex, measured on the start groove
    zm  = 0.5 * (rows[0][1] + min(rest[1], top))
    sec = tube.section(plane_origin=[0, 0, zm], plane_normal=[0, 0, 1]).vertices[:, :2]
    a   = np.radians(cols[0])
    x   = sec[:, 0] * np.cos(a) + sec[:, 1] * np.sin(a)
    y   = -sec[:, 0] * np.sin(a) + sec[:, 1] * np.cos(a)
    r   = np.hypot(x, y)
    fl  = (np.abs(y) < 4) & (x > 0) & (r > rfl + 0.05) & (r < ridge - 0.05)
    apx = np.median(x[fl] - np.abs(y[fl]))
    assert np.ptp(x[fl] - np.abs(y[fl])) < 0.05, 'the start groove sides are not 45 deg planes'
    return {'rows': rows, 'cols': cols, 'start': 0, 'exits': exits, 'top': top, 'floor': rfl, 'ridge': ridge,
            'apex': apx, 'pitch': 360 / len(cols)}


## ---------------------------------------------------------------- the cell graph
class Maze:
    '''
    The maze as cells (row from the cap end, column by angle) and the passages between them.
    '''

    def __init__(self, grid, cells, edges, exit_col):
        self.grid  = grid
        self.nrow  = len(grid['rows'])
        self.ncol  = len(grid['cols'])
        self.cells = set(cells)
        self.edges = set(edges)
        self.start = (0, grid['start'])
        self.goal  = (self.nrow - 1, exit_col)

    @classmethod
    def read(cls, rmap, z0, grid):
        '''
        The cell graph of a radius map: a cell or passage is open where its center is groove.

        Args:
            rmap (ndarray): outer radius map (nz, nth)
            z0   (float): [mm] z of the map's bottom row
            grid (dict): from find_grid

        Returns:
            Maze: the maze, its exit the first exit column the way out reaches
        '''
        nz, nth = rmap.shape
        dth, dz = 360 / nth, mm.par['dz']
        rows, cols, p = grid['rows'], grid['cols'], grid['pitch']

        def open_at(th, z):
            return rmap[np.clip(int((z - z0) / dz), 0, nz - 1), int(th % 360 / dth) % nth] < mm.par['rgroove']
        zr    = [0.5 * (lo + hi) for lo, hi in rows]
        cells = {(i, j) for i in range(len(rows)) for j in range(len(cols)) if open_at(cols[j], zr[i])}
        edges = set()
        for i, j in cells:
            nb = (i, (j + 1) % len(cols))
            if nb in cells and open_at(cols[j] + p / 2, zr[i]):
                edges.add(frozenset({(i, j), nb}))
            nb = (i + 1, j)
            if nb in cells and open_at(cols[j], 0.5 * (rows[i][0] + rows[i + 1][1])):
                edges.add(frozenset({(i, j), nb}))
        mz = cls(grid, cells, edges, grid['exits'][0])
        reach = mz.dist_from([mz.start])
        mz.goal = min(((len(rows) - 1, j) for j in grid['exits']), key=lambda c: reach.get(c, 1e9))
        return mz

    def nbrs(self, cell):
        i, j = cell
        out  = []
        for nb in ((i - 1, j), (i + 1, j), (i, (j - 1) % self.ncol), (i, (j + 1) % self.ncol)):
            if frozenset({cell, nb}) in self.edges:
                out.append(nb)
        return out

    def dist_from(self, seeds):
        '''
        Steps from a set of cells to every cell joined to them (breadth-first).

        Args:
            seeds (list): cells at distance 0

        Returns:
            dict: distance by cell
        '''
        dist = {c: 0 for c in seeds}
        todo = deque(seeds)
        while todo:
            a = todo.popleft()
            for b in self.nbrs(a):
                if b not in dist:
                    dist[b] = dist[a] + 1
                    todo.append(b)
        return dist

    def path(self):
        '''
        The way out: cells from the start (top row, start column) to the exit cell.

        Returns:
            list: cells
        '''
        prev  = {self.start: None}
        queue = deque([self.start])
        while queue:
            a = queue.popleft()
            if a == self.goal:
                break
            for b in self.nbrs(a):
                if b not in prev:
                    prev[b] = a
                    queue.append(b)
        assert self.goal in prev, 'no way out'
        out = [self.goal]
        while prev[out[-1]] is not None:
            out.append(prev[out[-1]])
        return out[::-1]

    def moves(self, path=None):
        '''
        The solver's moves: the pull out of the start groove, the runs along the way out, and
        the pull out of the open end.

        Args:
            path (list): cells (default: the way out)

        Returns:
            list: (kind, cells, start index, end index); kind is pull, push, cw or acw (turns seen from above)
        '''
        path = self.path() if path is None else path
        kind = ['pull']
        for (i0, j0), (i1, j1) in zip(path[:-1], path[1:]):
            if i1 != i0:
                kind.append('pull' if i1 > i0 else 'push')
            else:
                kind.append('cw' if (j1 - j0) % self.ncol == 1 else 'acw')
        kind.append('pull')
        out = []
        for k, kd in enumerate(kind):
            if out and out[-1][0] == kd:
                out[-1][1] += 1
                out[-1][3]  = k
            else:
                out.append([kd, 1, k, k])
        return [tuple(o) for o in out]

    def trimmed(self, depth):
        '''
        A copy with every dead end cut back to at most depth cells off the way out.

        Args:
            depth (int): longest dead end kept, in cells (None: no cut)

        Returns:
            tuple: the trimmed maze, cut cells, cut passages
        '''
        if depth is None:
            return self, set(), set()
        dist  = self.dist_from(self.path())
        keep  = {e for e in self.edges if max(dist[x] for x in e) <= depth}
        ccell = {c for c, d in dist.items() if d > depth}
        mz    = Maze(self.grid, self.cells - ccell, keep, self.goal[1])
        return mz, ccell, self.edges - keep

    def greedy_cost(self, order):
        '''
        Steps of a blind solver who explores depth first, trying the moves in the given order
        at every cell, and backs out of dead ends.

        Args:
            order (tuple): preference of moves (pull, cw, acw, push)

        Returns:
            int: steps taken, backing out included
        '''
        seen  = {self.start}
        stack = [self.start]
        steps = 0
        while stack:
            a = stack[-1]
            if a == self.goal:
                return steps
            i, j = a
            step = {'pull': (i + 1, j), 'push': (i - 1, j), 'cw': (i, (j + 1) % self.ncol), 'acw': (i, (j - 1) % self.ncol)}
            nxt  = [step[k] for k in order if step[k] in self.nbrs(a) and step[k] not in seen]
            if nxt:
                seen.add(nxt[0])
                stack.append(nxt[0])
            else:
                stack.pop()
            steps += 1
        return steps

    def stats(self):
        '''
        Numbers of the maze: way out, dead ends, branches off the way out, deepest dead end,
        blind solver's steps (pull first, then either turn first).

        Returns:
            dict: the numbers
        '''
        p    = self.path()
        onp  = set(p)
        dist = self.dist_from(p)
        return {'cells': len(p), 'moves': len(self.moves(p)), 'dead': len(dist) - len(onp),
                'branches': sum(1 for a in p for b in self.nbrs(a) if b not in onp),
                'deepest': max(dist.values()), 'unreached': len(self.cells - set(dist)),
                'cw': self.greedy_cost(('pull', 'cw', 'acw', 'push')),
                'acw': self.greedy_cost(('pull', 'acw', 'cw', 'push'))}


## ---------------------------------------------------------------- groove solids
def sector(th0, th1, z0, z1, rmax=13.0):
    '''
    Wedge from the axis between two angles, extruded in z.

    Args:
        th0 (float): [deg] start angle
        th1 (float): [deg] end angle (th0 < th1, under 180 deg apart)
        z0  (float): [mm] bottom
        z1  (float): [mm] top
        rmax (float): [mm] reach of the wedge

    Returns:
        Manifold: the wedge
    '''
    n   = max(2, int(np.ceil((th1 - th0) / 5.0)))
    ang = np.radians(np.linspace(th0, th1, n + 1))
    rr  = rmax / np.cos(np.radians((th1 - th0) / n / 2))
    pts = np.r_[[[0.0, 0.0]], np.c_[rr * np.cos(ang), rr * np.sin(ang)]]
    return m3.Manifold.extrude(m3.CrossSection([pts]), z1 - z0).translate((0.0, 0.0, z0))


def ring(z0, z1, r0, r1):
    '''
    Annulus between two radii, from z0 to z1.
    '''
    h = z1 - z0
    return (m3.Manifold.cylinder(h, r1, r1, par['segs'])
            - m3.Manifold.cylinder(h + 2.0, r0, r0, par['segs']).translate((0.0, 0.0, -1.0))).translate((0.0, 0.0, z0))


def vprism(grid, th, z0, z1, grow, rmax=13.0):
    '''
    A column groove: the 90 deg V around a column (sides |y| = x - apex in its frame), in z0..z1.

    Args:
        grid (dict): from find_grid
        th   (float): [deg] column angle
        z0   (float): [mm] bottom
        z1   (float): [mm] top
        grow (float): [mm] sides moved out by this much (negative: in)

    Returns:
        Manifold: the V prism
    '''
    a  = grid['apex']
    w  = rmax - a
    cs = m3.CrossSection([np.array([[a, 0.0], [rmax, -w], [rmax, w]])])
    if grow:
        cs = cs.offset(grow, m3.JoinType.Miter, 4.0)
    return m3.Manifold.extrude(cs, z1 - z0).translate((0.0, 0.0, z0)).rotate((0.0, 0.0, th))


def rowband(grid, i, grow):
    '''
    A row groove all round the tube: floor from z_lo to z_hi, a 45 deg ramp on the open-end
    side and a square wall with a 45 deg chamfer at its outer edge on the cap side.

    Args:
        grid (dict): from find_grid
        i    (int): row, from the cap end
        grow (float): [mm] walls moved out by this much (negative: in)

    Returns:
        Manifold: the band (a solid of revolution)
    '''
    lo, hi = grid['rows'][i]
    fl, rr = grid['floor'], grid['ridge']
    ri, ro = 8.0, 13.0
    rc     = rr - par['chamfer']
    pts = np.array([[ri, lo], [fl, lo], [ro, lo - par['ramp'] * (ro - fl)], [ro, hi + (ro - rc)], [rc, hi], [ri, hi]])
    cs  = m3.CrossSection([pts])
    if grow:
        cs = cs.offset(grow, m3.JoinType.Miter, 4.0)
    return m3.Manifold.revolve(cs, par['segs'])


def cell_cutter(grid, cell, grow):
    i, j = cell
    lo, hi = grid['rows'][i]
    return vprism(grid, grid['cols'][j], lo - 4.0, hi + 2.0, grow) ^ rowband(grid, i, grow)


def edge_cutter(grid, edge, grow):
    '''
    The groove of a passage between two neighbouring cells: the row band between two columns,
    or the column V between two rows.
    '''
    (i0, j0), (i1, j1) = sorted(edge)
    rows, cols, p = grid['rows'], grid['cols'], grid['pitch']
    if i0 == i1:
        th0 = cols[j0] if (j1 - j0) % len(cols) == 1 else cols[j1]
        th0 = th0 % 360
        lo, hi = rows[i0]
        return rowband(grid, i0, grow) ^ sector(th0, th0 + p, lo - 4.0, hi + 2.0)
    return vprism(grid, cols[j0], rows[i1][1] - grow, rows[i0][0] + grow, grow)


def channel_cutters(grid, z0, grow):
    '''
    The straight start groove (up from the top row) and the exit groove(s) (down out of the open end).
    '''
    out = [vprism(grid, grid['cols'][grid['start']], grid['rows'][0][1] - 0.5, grid['top'] + grow, grow)]
    for j in grid['exits']:
        out.append(vprism(grid, grid['cols'][j], z0 - 1.0, grid['rows'][-1][0] + 0.5, grow))
    return out


def maze_cutters(grid, maze, z0, grow):
    '''
    Every groove of a maze (cells, passages, start and exit grooves) as one solid.
    '''
    parts  = [cell_cutter(grid, c, grow) for c in maze.cells]
    parts += [edge_cutter(grid, e, grow) for e in maze.edges]
    parts += channel_cutters(grid, z0, grow)
    return m3.Manifold.batch_boolean(parts, m3.OpType.Add)


def zone(grid):
    '''
    z range of the maze rows with room for the ramps and chamfers.
    '''
    return grid['rows'][-1][0] - 3.0, grid['rows'][0][1] + 1.0


def model_check(tube_m, grid, maze, z0, pocket):
    '''
    Rebuild the designer's grooves from the groove model and compare them with the designer's
    tube over the maze rows (button 2's pocket left out).

    Args:
        tube_m (Manifold): the designer's tube
        grid   (dict): from find_grid
        maze   (Maze): the designer's maze
        z0     (float): [mm] bottom of the tube
        pocket (tuple): pocket center, angle [deg] and height [mm]

    Returns:
        tuple: groove volume [mm3], volume where model and tube differ [mm3], groove surface [mm2]
    '''
    za, zb = zone(grid)
    reg    = ring(za, zb, grid['floor'], grid['ridge'])
    reg    = reg - sector(pocket[0] - 30.0, pocket[0] + 30.0, pocket[1] - 10.0, pocket[1] + 10.0)
    real   = reg - tube_m
    model  = reg ^ maze_cutters(grid, maze, z0, 0.0)
    return real.volume(), (real - model).volume() + (model - real).volume(), real.surface_area()


def fill_solid(grid, maze, ccell, cedge, z0):
    '''
    Solid that closes the cut cells and passages: their grooves (grown into the walls round
    them) up to the ridge, less every groove that stays (grown by the gap). Its top is at the
    lowest point of the designer's faceted ridge, so nothing changes over a wall.

    Args:
        grid  (dict): from find_grid
        maze  (Maze): the trimmed maze (what stays)
        ccell (set): cut cells
        cedge (set): cut passages
        z0    (float): [mm] bottom of the tube

    Returns:
        Manifold: the fill
    '''
    za, zb = zone(grid)
    cut    = [cell_cutter(grid, c, par['grow']) for c in ccell] + [edge_cutter(grid, e, par['grow']) for e in cedge]
    cut    = m3.Manifold.batch_boolean(cut, m3.OpType.Add)
    keep   = maze_cutters(grid, maze, z0, par['gap'])
    return (ring(za, zb, par['rcore'], grid['rtop']) ^ cut) - keep


## ---------------------------------------------------------------- the hint
def glyph(kind):
    '''
    One symbol of the hint, centred on the origin, x to the right and y toward the cap, as
    seen from outside.

    Args:
        kind (str): dot, pull, push, cw or acw (turns as seen from above)

    Returns:
        CrossSection: the symbol
    '''
    h, s = par['glyph_h'], par['glyph_w']
    if kind == 'dot':
        return m3.CrossSection.circle(par['dot_r'], 32)
    if kind in ('pull', 'push'):
        hw, hl = 0.62 * h, 0.42 * h       # [mm] arrowhead width and length
        cs = m3.CrossSection.square((s, h - hl + 0.3)).translate((-s / 2, -h / 2))
        cs = cs + m3.CrossSection([np.array([[-hw / 2, h / 2 - hl], [hw / 2, h / 2 - hl], [0.0, h / 2]])])
        return cs if kind == 'pull' else cs.mirror((0, 1))
    ## the front of a level circle seen a little from above, with the near side moving left
    ## (clockwise from above): a shallow arc, its head on the near side
    ra, rb = 0.38 * h, 0.16 * h          # [mm] half width and half height of the ellipse
    hw, hl = 0.52 * h, 0.34 * h          # [mm] arrowhead width and length
    t   = np.radians(np.linspace(15.0, -165.0, 60))
    c   = np.c_[ra * np.cos(t), rb * np.sin(t)]
    u   = np.c_[ra * np.sin(t), -rb * np.cos(t)]
    u  /= np.hypot(u[:, 0], u[:, 1])[:, None]
    n   = np.c_[-u[:, 1], u[:, 0]]
    arc = m3.CrossSection([np.r_[c + n * s / 2, (c - n * s / 2)[::-1]]], m3.FillRule.NonZero)
    tip = m3.CrossSection([np.array([c[-1] + n[-1] * hw / 2, c[-1] + u[-1] * hl, c[-1] - n[-1] * hw / 2])], m3.FillRule.NonZero)
    cs  = arc + tip
    return cs if kind == 'cw' else cs.mirror((1, 0))


def hint_row(kinds):
    '''
    The symbols in a row, left to right, each centred on its own box.

    Args:
        kinds (list): symbol kinds

    Returns:
        tuple: CrossSection of the row (x from 0, centred on y = 0), its length [mm] and height [mm]
    '''
    row, x, hmax = m3.CrossSection(), 0.0, 0.0
    for k in kinds:
        g  = glyph(k)
        b  = g.bounds()
        w  = b[2] - b[0]
        g  = g.translate((x - b[0], -0.5 * (b[1] + b[3])))
        row  = row + g
        hmax = max(hmax, b[3] - b[1])
        x   += w + par['glyph_gap']
    return row, x - par['glyph_gap'], hmax


def hint_place(emap, z0, grid, length, height):
    '''
    The highest place on plain ridge (with the clearance all round) that holds the row.

    Args:
        emap   (ndarray): exact outer radius map of the filled tube (nz, nth)
        z0     (float): [mm] z of the map's bottom row
        grid   (dict): from find_grid
        length (float): [mm] row length at the ridge
        height (float): [mm] row height

    Returns:
        tuple: row center height [mm], start angle of the row [deg], the ridge run used (start, end) [deg]
    '''
    nz, nth = emap.shape
    dth, dz = 360 / nth, mm.par['dz']
    ridge   = emap >= grid['rtop'] - 1e-3
    hh      = 0.5 * height + par['glyph_clear']
    need    = (length + 2 * par['glyph_clear']) / grid['ridge']
    zc      = z0 + (np.arange(nz) + 0.5) * dz
    for k in range(nz - 1, -1, -1):
        rows = np.abs(zc - zc[k]) <= hh + 0.5 * dz
        if zc[k] + hh > zc[-1] or zc[k] - hh < zc[0]:
            continue
        ok   = ridge[rows].all(0)
        if ok.all():
            run = (0.0, 360.0)
        else:
            dbl  = np.r_[ok, ok]
            best = (0, 0)
            n0   = np.argmin(ok)
            cnt  = 0
            for i in range(n0, n0 + nth + 1):
                if dbl[i]:
                    cnt += 1
                    if cnt > best[0]:
                        best = (cnt, i)
                else:
                    cnt = 0
            run = ((best[1] - best[0] + 1) * dth, (best[1] + 1) * dth)
        if np.radians(run[1] - run[0]) >= need:
            th0 = 0.5 * (run[0] + run[1]) - np.degrees(0.5 * length / grid['ridge'])
            return zc[k], th0, run
    raise SystemExit('no plain ridge band holds the hint')


def hint_cut(row, zc, th0, grid):
    '''
    The engraving: the row wrapped round the tube, from the ridge radius down to the depth.

    Args:
        row  (CrossSection): the row from hint_row
        zc   (float): [mm] row center height
        th0  (float): [deg] angle of the row's left end
        grid (dict): from find_grid

    Returns:
        Manifold: the solid to cut away
    '''
    rr, d = grid['ridge'], par['glyph_d']
    sol   = m3.Manifold.extrude(row, 2 * d).refine_to_length(0.25)

    def wrap(v):
        th  = np.radians(th0) + v[:, 0] / rr
        rad = rr - d + v[:, 2]
        return np.c_[rad * np.cos(th), rad * np.sin(th), zc + v[:, 1]]
    return sol.warp_batch(wrap)


## ---------------------------------------------------------------- checks
def body_pin(zin):
    '''
    The guide pin of the body (designer's mesh), the part inside the bore.

    Returns:
        tuple: pin (Manifold, body coordinates), its center height [mm], the body's top [mm]
    '''
    body = mm.part_mesh(zin, mm.parts['body'])
    bm   = to_manifold(body.vertices, body.faces)
    bz0  = body.bounds[0, 2]
    (px, py, pz) = plate.bore['pin']
    box  = m3.Manifold.cube((px[1] - px[0] + 2.0, py[1] - py[0] + 4.0, pz[1] - pz[0] + 1.0)).translate((px[0] - 1.5, py[0] - 2.0, bz0 + pz[0] - 0.5))
    pin  = bm ^ m3.Manifold.cylinder(200.0, plate.bore['r'] - 0.02, plate.bore['r'] - 0.02, par['segs']).translate((0.0, 0.0, bz0)) ^ box
    bb   = pin.bounding_box()
    return pin, 0.5 * (bb[2] + bb[5]), body.bounds[1, 2]


def way_points(maze, rest, z0, dzr=0.0):
    '''
    The pin's way out in the tube: rest point, cell centers where it turns, and out of the open end.

    Args:
        maze (Maze): the maze
        rest (tuple): pin rest point, angle [deg] and height [mm]
        z0   (float): [mm] bottom of the tube
        dzr  (float): [mm] the pin's height in a row from the floor center

    Returns:
        ndarray: (n, 2) unwrapped angle [deg] and height [mm]
    '''
    grid = maze.grid
    zr   = [0.5 * (lo + hi) + dzr for lo, hi in grid['rows']]
    th   = grid['cols'][maze.start[1]] % 360
    pts  = [(th, rest[1])]
    prev = maze.start
    for c in maze.path():
        if c[1] != prev[1]:
            th += grid['pitch'] if (c[1] - prev[1]) % maze.ncol == 1 else -grid['pitch']
        pts.append((th, zr[c[0]]))
        prev = c
    pts.append((th, z0 - 3.0))
    pts = np.array(pts)
    keep = [0] + [k for k in range(1, len(pts) - 1)
                  if not (np.isclose(pts[k - 1, 0], pts[k + 1, 0]) or np.isclose(pts[k - 1, 1], pts[k + 1, 1]))] + [len(pts) - 1]
    return pts[keep]


def pin_sweep(pin, pz, pts, step=1.0):
    '''
    Space the pin passes through along the way out (tube coordinates).

    Args:
        pin  (Manifold): the pin at angle 0 (body coordinates)
        pz   (float): [mm] the pin's center height in the body
        pts  (ndarray): way points from way_points
        step (float): [deg] turn step

    Returns:
        Manifold: the swept space
    '''
    def at(th, z):
        return pin.translate((0.0, 0.0, z - pz)).rotate((0.0, 0.0, th))
    parts = []
    for (t0, z0), (t1, z1) in zip(pts[:-1], pts[1:]):
        n   = max(1, int(np.ceil(abs(t1 - t0) / step)))
        ths = np.linspace(t0, t1, n + 1)
        zs  = np.linspace(z0, z1, n + 1)
        for k in range(n):
            parts.append(m3.Manifold.batch_hull([at(ths[k], zs[k]), at(ths[k + 1], zs[k + 1])]))
    return m3.Manifold.batch_boolean(parts, m3.OpType.Add)


def air_starts(man, step):
    '''
    Islands that begin in the air when the tube prints cap down: a slice region that touches
    nothing in the slice below it.

    Args:
        man  (Manifold): the tube, axis on z, cap at the top
        step (float): [mm] slice step

    Returns:
        list: print heights [mm] where an island starts in the air
    '''
    flip = man.mirror((0.0, 0.0, 1.0))
    bb   = flip.bounding_box()
    bad, prev = [], None
    for z in np.arange(bb[2] + step / 2, bb[5], step):
        cs = flip.slice(z)
        if prev is not None:
            bad += [z - bb[2] for isl in cs.decompose() if (isl ^ prev).area() < 1e-6]
        prev = cs
    return bad


def footprint(grid, emap, z0, elems, ridge, margin):
    '''
    Map cells covered by grooves: each cell or passage where its groove meets the ridge
    radius (V sides, ramp and chamfer included) or only its floor (where the pin rides).

    Args:
        grid   (dict): from find_grid
        emap   (ndarray): a map of the right shape (nz, nth)
        z0     (float): [mm] z of the map's bottom row
        elems  (list): cells (i, j) and passages (frozensets of two cells); 'start' and 'exit' for the straight grooves
        ridge  (bool): True for the groove at the ridge radius, False for its floor
        margin (float): [mm] grown by this much (negative: shrunk)

    Returns:
        ndarray: boolean map (nz, nth)
    '''
    nz, nth = emap.shape
    dth, dz = 360 / nth, mm.par['dz']
    zc   = z0 + (np.arange(nz) + 0.5) * dz
    tc   = (np.arange(nth) + 0.5) * dth
    rows, cols, p = grid['rows'], grid['cols'], grid['pitch']
    rad  = grid['ridge'] if ridge else grid['floor']
    ## half angle of a column groove at that radius: r (cos a - sin a) = apex
    half = np.degrees(np.arccos(grid['apex'] / (rad * np.sqrt(2)))) - 45.0 + np.degrees(margin / rad)
    up   = par['chamfer'] if ridge else 0.0
    down = par['ramp'] * (grid['ridge'] - grid['floor']) if ridge else 0.0
    mask = np.zeros((nz, nth), bool)

    def box(th, dlo, dhi, zlo, zhi):
        rel = (tc - th + 180) % 360 - 180
        mask[np.ix_((zc >= zlo - margin) & (zc <= zhi + margin), (rel >= dlo) & (rel <= dhi))] = True
    for e in elems:
        if e == 'start':
            box(cols[grid['start']], -half, half, rows[0][1], grid['top'])
        elif e == 'exit':
            for j in grid['exits']:
                box(cols[j], -half, half, z0 - 1.0, rows[-1][0])
        elif isinstance(e, tuple):
            i, j = e
            box(cols[j], -half, half, rows[i][0] - down, rows[i][1] + up)
        else:
            (i0, j0), (i1, j1) = sorted(e)
            if i0 == i1:
                t0 = cols[j0] if (j1 - j0) % len(cols) == 1 else cols[j1]
                box(t0, 0.0, p, rows[i0][0] - down, rows[i0][1] + up)
            else:
                box(cols[j0], -half, half, rows[i1][1], rows[i0][0])
    return mask


def pin_offset(pin, pz, tube_m, th, zc):
    '''
    Height of the pin in a row groove, from the row's floor center, where it is farthest from
    the walls (the designer's tube): the pin's chamfered side fits the row's ramp.

    Args:
        pin    (Manifold): the pin at angle 0 (body coordinates)
        pz     (float): [mm] the pin's center height in the body
        tube_m (Manifold): the designer's tube
        th     (float): [deg] a cell on the way out
        zc     (float): [mm] its row's floor center

    Returns:
        tuple: offset [mm], clearance there [mm]
    '''
    offs = np.arange(-0.8, 0.41, 0.02)
    gaps = np.array([tube_m.min_gap(pin.translate((0.0, 0.0, zc + d - pz)).rotate((0.0, 0.0, th)), 1.0) for d in offs])
    best = offs[gaps >= gaps.max() - 1e-3]
    d    = 0.5 * (best.min() + best.max())
    return d, gaps.max()


## ---------------------------------------------------------------- pictures (local only: they show the solution)
def draw_map(rmap, z0, maze, rest, cut, out, title, note, hint=None):
    '''
    The maze unrolled (seen from outside, cap at the top, a little more than once round), the
    way out in red, the cells and passages to fill in orange.

    Args:
        rmap  (ndarray): outer radius map (nz, nth)
        z0    (float): [mm] z of the map's bottom row
        maze  (Maze): the maze whose way out is drawn
        rest  (tuple): pin rest point, angle [deg] and height [mm]
        cut   (tuple): cut cells and cut passages (empty sets for none)
        out   (str): png to write
        title (str): figure title
        note  (str): text box on the right
        hint  (tuple): hint box (left angle [deg], right angle [deg], bottom [mm], top [mm]), or None
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Rectangle

    grid    = maze.grid
    nz, nth = rmap.shape
    dth, dz = 360 / nth, mm.par['dz']
    pts     = way_points(maze, rest, z0)
    ref     = pts[0, 0]
    lo, hi  = pts[:, 0].min() - ref - 40.0, pts[:, 0].max() - ref + 40.0
    th      = np.arange(lo, hi, dth)
    img     = rmap[:, np.floor(((th + ref) % 360) / dth).astype(int) % nth]
    cmap    = LinearSegmentedColormap.from_list('tube', ['#0f2a17', '#1d5a2e', '#3c9a52', '#6cc27c'])
    fig, ax = plt.subplots(figsize=(13, 9))
    ax.imshow(np.clip(img, grid['floor'], grid['ridge']), origin='lower', cmap=cmap, extent=[lo, hi, 0, nz * dz], interpolation='bilinear')
    ax.set_aspect(180 / (np.pi * grid['ridge']))

    zr = [0.5 * (a + b) - z0 for a, b in grid['rows']]
    def copies(t):
        return [x for x in (t - ref + k * 360 for k in (-2, -1, 0, 1, 2)) if lo - 10 < x < hi + 10]
    ccell, cedge = cut
    for e in cedge:
        (i0, j0), (i1, j1) = sorted(e)
        if i0 == i1:
            t0 = grid['cols'][j0] if (j1 - j0) % maze.ncol == 1 else grid['cols'][j1]
            for x in copies(t0):
                ax.plot([x, x + grid['pitch']], [zr[i0]] * 2, color='#ff8c1a', lw=7, alpha=0.85, solid_capstyle='butt', zorder=3)
        else:
            for x in copies(grid['cols'][j0]):
                ax.plot([x, x], [zr[i0], zr[i1]], color='#ff8c1a', lw=7, alpha=0.85, solid_capstyle='butt', zorder=3)
    for i, j in ccell:
        for x in copies(grid['cols'][j]):
            ax.add_patch(Rectangle((x - 8.0, zr[i] - 1.5), 16.0, 3.0, fc='#ff8c1a', ec='#7a3a00', lw=0.8, alpha=0.9, zorder=4))
    for x in (0, -360, 360):
        if lo < x < hi:
            ax.axvline(x, color='w', ls=':', lw=1.0, alpha=0.7)
    ax.plot(pts[:, 0] - ref, pts[:, 1] - z0, color='#e8282b', lw=3.0, zorder=5)
    ax.plot(pts[0, 0] - ref, pts[0, 1] - z0, 'o', ms=12, mfc='#ffd400', mec='k', zorder=6)
    if hint is not None:
        for x in copies(hint[0]):
            ax.add_patch(Rectangle((x, hint[2] - z0), hint[1] - hint[0], hint[3] - hint[2], fc='none', ec='w', ls='--', lw=1.5, zorder=6))
            ax.text(x + 0.5 * (hint[1] - hint[0]), hint[3] - z0 + 0.8, 'hint', color='w', ha='center', va='bottom', fontsize=9, zorder=6)
    ticks = np.arange(np.ceil(lo / 45) * 45, hi, 45)
    ax.set_xticks(ticks, [f'{t % 360:.0f}' for t in ticks])
    ax.set_xlim(lo, hi)
    ax.set_ylim(-4.0, nz * dz)
    ax.set_xlabel('degrees around the tube (0 = the pin at rest; the map runs past one turn)')
    ax.set_ylabel('height from the open end [mm]')
    ax.set_title(title, fontsize=12)
    ax.text(1.02, 0.98, note, transform=ax.transAxes, va='top', ha='left', fontsize=10, family='monospace', bbox=dict(fc='w', ec='0.6'))
    fig.savefig(out, dpi=170, bbox_inches='tight')
    plt.close(fig)
    print('wrote', out)


def render(final, old, out, hint_at, ridge):
    '''
    Pictures of the new tube: four sides with the filled cells in orange, and the hint close up.

    Args:
        final   (Manifold): the new tube
        old     (Manifold): the designer's tube
        out     (str): folder for the pngs
        hint_at (tuple): angle [deg] and height [mm] of the hint's middle
        ridge   (float): [mm] ridge radius
    '''
    import pyvista as pv
    import trimesh
    from scipy.spatial import cKDTree
    pv.OFF_SCREEN = True
    os.makedirs(out, exist_ok=True)
    v, f   = from_manifold(final)
    vo, fo = from_manifold(old)
    pts    = trimesh.sample.sample_surface(trimesh.Trimesh(vo, fo, process=False), 3_000_000, seed=4)[0]
    cen    = v[f].mean(1)
    new    = cKDTree(pts).query(cen)[0] > 0.12
    rad    = np.hypot(cen[:, 0], cen[:, 1])
    mesh   = pv.PolyData(v, np.c_[np.full(len(f), 3), f].ravel())
    ## colour: groove floors dark, ridges light, filled cells and the engraving set apart
    hint   = new & (np.abs(cen[:, 2] - hint_at[1]) < 4.0)
    lo, hi = np.array(par['render_lo']), np.array(par['render_hi'])
    rgb    = np.interp(rad, [10.0, ridge], [0.0, 1.0])[:, None] * (hi - lo) + lo
    rgb[new & ~hint] = par['render_fill']
    rgb[hint]        = par['render_hint']
    mesh.cell_data['rgb'] = (rgb * 255).astype(np.uint8)
    ## whole tube from four sides (fitted), and the hint face on, about 25 mm across
    shots = [(f'tube_{a:03d}', np.radians(a), 0.0, None) for a in (0, 90, 180, 270)]
    shots.append(('hint_close', np.radians(hint_at[0]), hint_at[1], 7.0))
    for name, ang, zf, half in shots:
        p = pv.Plotter(off_screen=True, window_size=(700, 1400) if half is None else (1600, 900))
        p.add_mesh(mesh, scalars='rgb', rgb=True, smooth_shading=False)
        p.enable_parallel_projection()
        p.camera.position    = (300 * np.cos(ang), 300 * np.sin(ang), zf + (60.0 if half is None else 40.0))
        p.camera.focal_point = (0.0, 0.0, zf)
        p.camera.up          = (0.0, 0.0, 1.0)
        if half is None:
            p.reset_camera()
            p.camera.focal_point = (0.0, 0.0, 0.0)
            p.camera.zoom(2.0)
        else:
            p.camera.parallel_scale = half
        p.screenshot(os.path.join(out, name + '.png'))
        p.close()
    print('wrote', out)


## ---------------------------------------------------------------- main
def table(maze, depths):
    '''
    Before/after numbers for each depth, as markdown rows.
    '''
    lines = ['| dead ends cut to | cells filled | dead-end cells | branches off the way out | deepest dead end | blind-solver steps (clockwise first / anticlockwise first) |',
             '|---|---|---|---|---|---|']
    for d in depths:
        mz, cc, _ = maze.trimmed(d)
        s = mz.stats()
        lines.append(f'| {"not cut" if d is None else f"{d} cell" + "s" * (d != 1)} | {len(cc)} | {s["dead"]} | {s["branches"]} | {s["deepest"]} | {s["cw"]} / {s["acw"]} |')
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--src',   default=os.path.join(here, 'snowman_puzzle_makerworld.3mf'), help="the designer's 3mf")
    parser.add_argument('--out',   default=os.path.join(here, 'out'),                           help='output folder (git-ignored)')
    parser.add_argument('--depth', default=par['depth'], type=int,                              help='[cells] longest dead end kept')
    parser.add_argument('--no-hint',   action='store_true', help='leave the hint off')
    parser.add_argument('--no-render', action='store_true', help='skip the pictures of the tube')
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    dth, dz = mm.par['dth'], mm.par['dz']
    fails   = []

    def check(ok, msg):
        print(('  ok    ' if ok else '  FAIL  ') + msg)
        if not ok:
            fails.append(msg)

    ## read the designer's tube
    zin      = zipfile.ZipFile(args.src)
    tube     = mm.part_mesh(zin, mm.parts['tube'])
    old      = to_manifold(tube.vertices, tube.faces)
    rmap, z0 = mm.radius_map(tube, (9.0, 99.0), dth, dz, mm.par['ngrid'], 'max', seed=2)
    rest, pk = mm.rest_point(zin, rmap, z0)
    grid     = find_grid(tube, rmap, z0, rest)
    maze     = Maze.read(rmap, z0, grid)
    print(f'grid: {len(grid["rows"])} rows x {len(grid["cols"])} columns ({grid["pitch"]:g} deg), floor r {grid["floor"]:.3f}, '
          f'ridge r {grid["ridge"]:.3f}, column V apex {grid["apex"]:.3f}; start groove up to z {grid["top"]:.1f}, {len(grid["exits"])} exit groove')
    gv, dv, ga = model_check(old, grid, maze, z0, pk)
    print(f'groove model vs the designer\'s tube: {dv:.2f} of {gv:.0f} mm3 differ, {1000 * dv / ga:.1f} um on average over {ga:.0f} mm2')
    print(table(maze, par['depths']))

    ## cut and fill
    easy, ccell, cedge = maze.trimmed(args.depth)
    tag  = f'easy{args.depth}'
    def pocket_box(th, z):
        return abs((th - pk[0] + 180) % 360 - 180) < 30 and abs(z - pk[1]) < 10
    zr   = [0.5 * (a + b) for a, b in grid['rows']]
    assert not any(pocket_box(grid['cols'][j], zr[i]) for i, j in ccell), 'a cut cell is next to button 2\'s pocket'
    s0, s1 = maze.stats(), easy.stats()
    note = (f'dead ends cut to {args.depth} cell{"s" * (args.depth != 1)}\n'
            f'cells filled      {len(ccell)}\n'
            f'dead-end cells    {s0["dead"]} -> {s1["dead"]}\n'
            f'branches          {s0["branches"]} -> {s1["branches"]}\n'
            f'deepest dead end  {s0["deepest"]} -> {s1["deepest"]}\n'
            f'blind solver      {s0["cw"]}/{s0["acw"]} -> {s1["cw"]}/{s1["acw"]}\n'
            f'  (steps, clockwise / anticlockwise first)')
    draw_map(rmap, z0, maze, rest, (ccell, cedge), os.path.join(args.out, f'snowman_maze_map_{tag}_before.png'),
             f'Snowman maze tube before: cells and passages to fill (orange), dead ends cut to {args.depth} cell{"s" * (args.depth != 1)}\n'
             'unrolled, seen from outside, cap at the top; red: the way out', note)
    nz     = rmap.shape[0]
    e_old  = exact_rmap(old, dth, dz, z0, nz)
    grid['rtop'] = e_old[e_old > grid['ridge'] - 0.01].min() - 1e-4
    print(f'ridge: r {grid["rtop"]:.4f} to {grid["ridge"]:.4f} between and at the vertices of its facets; fills reach {grid["rtop"]:.4f}')
    fill   = fill_solid(grid, easy, ccell, cedge, z0)
    filled = old + fill

    ## hint: the moves as symbols, on the first plain ridge band out of the body
    e_fill = exact_rmap(filled, dth, dz, z0, nz)
    kinds  = [k for k, *_ in maze.moves()]
    final, hbox = filled, None
    pin, pz, btop = body_pin(zin)
    if not args.no_hint:
        row, length, height = hint_row(['dot'] + kinds)
        zc, th0, run = hint_place(e_fill, z0, grid, length, height)
        final = filled - hint_cut(row, zc, th0, grid)
        th1   = th0 + np.degrees(length / grid['ridge'])
        hbox  = (th0, th1, zc - height / 2, zc + height / 2)
        lead  = 'cap' if kinds[0] == 'pull' else 'open'
        print(f'hint: {len(kinds)} symbols and a dot, {length:.1f} x {height:.1f} mm, {par["glyph_d"]:g} mm deep, at z {hbox[2]:.1f} to {hbox[3]:.1f}, '
              f'{th0:.0f} to {th1:.0f} deg; the {lead} end comes out of the body first; plain ridge there runs {run[0]:.1f} to {run[1]:.1f} deg')
        ## how much of the tube is out of the body after each move
        rim  = btop - (pz - rest[1])
        pull = np.cumsum([abs(s) for k, s, sg, i, j in mm.moves(mm.solve(rmap < mm.par['rgroove'], rest, dth, dz, z0)) if k == 'pull'])
        for k, p in enumerate(pull[:3], 1):
            r = rim - p
            seen = 'all of it' if r <= hbox[2] else ('its top %.1f mm' % (hbox[3] - r) if r < hbox[3] else 'none of it')
            print(f'  after pull {k}: the body\'s top edge is at tube z {r:.1f}; the hint shows {seen}')

    ## checks
    print('checks:')
    fv, ff = from_manifold(final)
    import trimesh
    ftm = trimesh.Trimesh(fv, ff, process=False)
    check(final.status() == m3.Error.NoError and len(final.decompose()) == 1 and ftm.is_watertight and ftm.is_volume and final.genus() == old.genus(),
          f'one closed solid (watertight, {len(final.decompose())} part, genus {final.genus()} as before)')
    check(np.hypot(fv[:, 0], fv[:, 1]).max() <= grid['ridge'] + 1e-6, f'nothing outside the ridge radius ({np.hypot(fv[:, 0], fv[:, 1]).max():.4f} <= {grid["ridge"]:.4f})')
    za, zb = zone(grid)
    added, removed = final - old, old - final
    out_add = (added - ring(za, zb, par['rcore'] - 0.01, grid['ridge'] + 0.01)).volume()
    check(out_add < 1e-6, f'material added only in the maze rows, between r {par["rcore"]:g} and the ridge ({added.volume():.1f} mm3 added, {out_add:.2g} elsewhere)')
    if hbox is not None:
        band = ring(hbox[2] - 1.0, hbox[3] + 1.0, grid['ridge'] - par['glyph_d'] - 0.01, grid['ridge'] + 0.01) ^ sector(hbox[0] - 3.0, hbox[1] + 3.0, hbox[2] - 1.0, hbox[3] + 1.0)
        out_rem = (removed - band).volume()
        check(out_rem < 1e-6, f'material removed only by the hint ({removed.volume():.1f} mm3, {out_rem:.2g} elsewhere): thread, inside, ends untouched')
    else:
        check(removed.volume() < 1e-6, 'no material removed')

    ## outer surface, cell by cell: changes only on the grooves of cut cells and passages, none
    ## on the floor of a groove that stays, and every cut cell closed to the ridge
    nth  = e_old.shape[1]
    diff = np.abs(e_fill - e_old) > 1e-4
    cfp  = footprint(grid, e_old, z0, list(ccell) + list(cedge), True, 0.1)
    kfp  = footprint(grid, e_old, z0, list(easy.cells) + list(easy.edges) + ['start', 'exit'], False, 0.0)
    check(not (diff & ~cfp).any(), f'the outer surface changes only on cut cells and passages ({diff.sum()} map cells changed, {(diff & ~cfp).sum()} elsewhere)')
    check(not (diff & kfp).any(), f'no change on the floor of a groove that stays ({(diff & kfp).sum()} map cells)')
    def px(th, z):
        return int((z - z0) / dz), int(th % 360 / dth) % nth
    shut = [c for c in ccell if e_fill[px(grid['cols'][c[1]], zr[c[0]])] < grid['rtop'] - 1e-3]
    check(not shut, f'every cut cell is solid to the ridge at its center ({len(ccell) - len(shut)} of {len(ccell)})')
    e_fin = exact_rmap(final, dth, dz, z0, nz)
    from scipy import ndimage as nd
    zc_m  = z0 + (np.arange(nz) + 0.5) * dz
    near  = np.array([[pocket_box((t + 0.5) * dth, z) for t in range(nth)] for z in zc_m])
    pmask = nd.binary_dilation(near & (e_old < grid['floor'] - 0.1), np.ones((31, 31), bool))
    check(np.abs(e_fin - e_old)[pmask].max() == 0.0, f"button 2's pocket unchanged ({pmask.sum()} map cells round it)")

    ## read-back of the new tube, as maze_map.py reads the designer's
    rnew, _  = mm.radius_map(ftm, (9.0, 99.0), dth, dz, mm.par['ngrid'], 'max', seed=2)
    rest2, _ = mm.rest_point(zin, rnew, z0)
    back     = Maze.read(rnew, z0, grid)
    check(back.cells == easy.cells and back.edges == easy.edges, f'read-back cell graph is the cut maze ({len(back.cells)} cells, {len(back.edges)} passages)')
    check(back.path() == maze.path() and back.moves() == maze.moves(), f'read-back way out is the same: {len(back.path())} cells, {len(back.moves())} moves')
    p_old = mm.moves(mm.solve(rmap < mm.par['rgroove'], rest, dth, dz, z0))
    p_new = mm.moves(mm.solve(rnew < mm.par['rgroove'], rest2, dth, dz, z0))
    same  = len(p_old) == len(p_new) and all(a[0] == b[0] and a[2] == b[2] and abs(a[1] - b[1]) < 1.5 for a, b in zip(p_old, p_new))
    check(same, 'maze_map.py\'s pixel solve of the new tube gives the same moves')
    sb = back.stats()
    check(sb['deepest'] <= args.depth and sb['unreached'] == 0, f'no dead end deeper than {args.depth} cell{"s" * (args.depth != 1)} (deepest {sb["deepest"]}), no cell cut off')
    if hbox is not None:
        hmask = np.abs(e_fin - e_fill) > 1e-4
        from scipy import ndimage as nd
        cl    = par['glyph_clear']
        st    = np.ones((2 * int(round(cl / dz)) + 1, 2 * int(round(np.degrees(cl / grid['ridge']) / dth)) + 1), bool)
        near  = nd.binary_dilation(hmask, st)
        check(bool((e_fill[near] >= grid['rtop'] - 1e-3).all()), f'hint only on plain ridge, {cl:g} mm clear of every groove edge, the pocket and the grip')
        check(bool(((e_fin < mm.par['rgroove']) == (e_fill < mm.par['rgroove'])).all()) and e_fin[hmask].min() > mm.par['rgroove'],
              f'the hint adds no groove the read-back sees (its floor r {e_fin[hmask].min():.2f} > {mm.par["rgroove"]:g}; pin tip r 10.35)')

    ## the guide pin along the way out, at its best fit in the rows of the designer's tube
    cell0 = maze.path()[1]
    dzr, gap0 = pin_offset(pin, pz, old, grid['cols'][cell0[1]], zr[cell0[0]])
    print(f'  (pin rides {dzr:+.2f} mm from a row floor center, {gap0:.3f} mm from the walls there)')
    sweep = pin_sweep(pin, pz, way_points(maze, rest, z0, dzr))
    v_old, v_new = (sweep ^ old).volume(), (sweep ^ final).volume()
    g_old, g_new = old.min_gap(sweep, 0.5), final.min_gap(sweep, 0.5)
    check(v_new < 1e-4 and g_new >= g_old - 1e-6, f'the pin swept along the way out touches nothing (overlap {v_new:.1e} mm3, designer\'s tube {v_old:.1e}; closest {g_new:.3f} mm, was {g_old:.3f})')

    ## printing cap down: no region of a layer that touches nothing below it
    a_old, a_new = air_starts(old, par['layer']), air_starts(final, par['layer'])
    check(len(a_new) <= len(a_old), f'no layer starts in the air ({len(a_new)} islands without support, designer\'s tube {len(a_old)})')

    ## write the mesh and the pictures (all git-ignored)
    ## indexed (ply), so the solid reads back exactly as checked
    mesh_out = os.path.join(args.out, f'snowman_maze_tube_{tag}.ply')
    ftm.export(mesh_out)
    print('wrote', mesh_out)
    draw_map(rnew, z0, back, rest2, (set(), set()), os.path.join(args.out, f'snowman_maze_map_{tag}_after.png'),
             f'Snowman maze tube after: read back from the new mesh (dead ends cut to {args.depth} cell{"s" * (args.depth != 1)})\n'
             'unrolled, seen from outside, cap at the top; red: the way out', note, hbox)
    if not args.no_render:
        hmid = (0.5 * (hbox[0] + hbox[1]), 0.5 * (hbox[2] + hbox[3])) if hbox else (0.0, 0.0)
        render(final, old, os.path.join(args.out, f'renders_{tag}'), hmid, grid['ridge'])
    if fails:
        raise SystemExit(f'{len(fails)} check(s) failed')
    print('all checks pass')


if __name__ == '__main__':
    main()
