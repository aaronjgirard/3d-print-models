#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
The Santa maze: a perfect maze on the cells of the maze tube, its way out,
the moves a solver makes, and the unrolled map.

Cells are (row, col): row 0 is at the top of the tube (by the head), col 0 is
where the guide pin is when Santa is closed. The pin starts in cell (0, 0) and
runs straight down a stem of stem_rows rows into the maze; every other cell
above the maze is solid, and so is the cell under the buckle's pocket. The
exit is a groove from a bottom-row cell out through the tube's open end.

The pin is fixed in the body. Pulling the head up moves the pin down the map,
pushing it down moves the pin up; turning the head clockwise (seen from above)
moves the pin to the right on the map, which is the tube seen from outside.

Usage:
    python maze.py                 # the configured maze: moves and map
    python maze.py --search 4000   # rank seeds that meet the rules
'''
import argparse
import json
import os
from collections import deque

import numpy as np

here = os.path.dirname(os.path.abspath(__file__))


def load_cfg(path=os.path.join(here, 'config.json')):
    '''
    Read the config, dropping the notes. The printed maze's seed is kept in
    maze_seed.json next to it (git-ignored, so the maze's solution stays off
    GitHub); when that file exists it sets maze.seed.

    Args:
        path (str): config file

    Returns:
        dict: config blocks
    '''
    def strip(d):
        return {k: strip(v) if isinstance(v, dict) else v for k, v in d.items() if not k.startswith('_')}
    with open(path) as f:
        cfg = strip(json.load(f))
    local = os.path.join(os.path.dirname(os.path.abspath(path)), 'maze_seed.json')
    if os.path.exists(local):
        with open(local) as f:
            cfg['maze'].update(strip(json.load(f)))
    return cfg


class Maze:
    '''
    Perfect maze on a cylinder of rows x cols cells.
    '''

    def __init__(self, cfg, seed, exit_col=-1):
        '''
        Args:
            cfg      (dict): config
            seed     (int) : random seed of the maze
            exit_col (int) : bottom-row column of the exit (-1: the one that makes the hardest maze within the rules)
        '''
        t, m       = cfg['tube'], cfg['maze']
        self.rows  = t['rows']
        self.cols  = t['cols']
        self.stem  = m['stem_rows']
        self.cfg   = cfg
        self.seed  = seed
        self.block = {(m['pocket_row'], m['pocket_col'])}
        self.block |= {(r, c) for r in range(self.stem) for c in range(1, self.cols)}
        self.edges = self._kruskal(seed)
        for r in range(self.stem):
            self.edges.add(frozenset({(r, 0), (r + 1, 0)}))
        self.exit = exit_col

    def free(self, cell):
        r, c = cell
        return 0 <= r < self.rows and cell not in self.block

    def _kruskal(self, seed):
        '''
        Random spanning tree of the maze cells (rows from stem_rows down).

        Args:
            seed (int): random seed

        Returns:
            set: edges as frozensets of two cells
        '''
        rng   = np.random.default_rng(seed)
        cells = [(r, c) for r in range(self.stem, self.rows) for c in range(self.cols) if (r, c) not in self.block]
        cand  = []
        for r, c in cells:
            for nb in ((r, (c + 1) % self.cols), (r + 1, c)):
                if nb in cells or (self.free(nb) and nb[0] >= self.stem):
                    cand.append(((r, c), nb))
        order = rng.permutation(len(cand))
        par   = {c: c for c in cells}

        def find(a):
            while par[a] != a:
                par[a] = par[par[a]]
                a      = par[a]
            return a
        edges = set()
        for i in order:
            a, b   = cand[i]
            ra, rb = find(a), find(b)
            if ra != rb:
                par[ra] = rb
                edges.add(frozenset({a, b}))
        return edges

    def nbrs(self, cell):
        r, c = cell
        out  = []
        for nb in ((r - 1, c), (r + 1, c), (r, (c - 1) % self.cols), (r, (c + 1) % self.cols)):
            if frozenset({cell, nb}) in self.edges:
                out.append(nb)
        return out

    def path_to(self, goal, start=(0, 0)):
        '''
        The only path between two cells.

        Args:
            goal  (tuple): end cell
            start (tuple): start cell

        Returns:
            list: cells from start to goal
        '''
        prev  = {start: None}
        queue = deque([start])
        while queue:
            a = queue.popleft()
            if a == goal:
                break
            for b in self.nbrs(a):
                if b not in prev:
                    prev[b] = a
                    queue.append(b)
        out = [goal]
        while prev[out[-1]] is not None:
            out.append(prev[out[-1]])
        return out[::-1]

    def path(self):
        return self.path_to((self.rows - 1, self.exit))

    def moves(self, path=None):
        '''
        The solver's moves along the way out: straight runs of the pin on the map.

        Args:
            path (list): cells (default: the way out)

        Returns:
            list: (kind, cells, start index, end index); kind is pull, push, cw or acw
        '''
        path = self.path() if path is None else path
        kind = []
        for (r0, c0), (r1, c1) in zip(path[:-1], path[1:]):
            if r1 > r0:
                kind.append('pull')
            elif r1 < r0:
                kind.append('push')
            else:
                kind.append('cw' if (c1 - c0) % self.cols == 1 else 'acw')
        out = []
        for i, k in enumerate(kind):
            if out and out[-1][0] == k:
                out[-1][1] += 1
                out[-1][3]  = i + 1
            else:
                out.append([k, 1, i, i + 1])
        ## the last move pulls the tube out of the body: a pull that ends the way merges into it
        if out and out[-1][0] == 'pull':
            out[-1][0] = 'out'
        else:
            out.append(['out', 0, len(path) - 1, len(path) - 1])
        return [tuple(o) for o in out]

    def greedy_cost(self, order=('pull', 'cw', 'acw', 'push')):
        '''
        Cells a blind solver visits who explores depth first, trying a pull first,
        then a turn either way, then a push, and backs out of dead ends.

        Args:
            order (tuple): preference of moves

        Returns:
            int: steps taken, backing out included
        '''
        goal  = (self.rows - 1, self.exit)
        seen  = {(0, 0)}
        stack = [(0, 0)]
        steps = 0
        while stack:
            a = stack[-1]
            if a == goal:
                return steps
            r, c = a
            step = {'pull': (r + 1, c), 'push': (r - 1, c), 'cw': (r, (c + 1) % self.cols), 'acw': (r, (c - 1) % self.cols)}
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
        Numbers that rank a maze: moves, pushes, branches off the way out, the greedy solver's cost.

        Returns:
            dict: the numbers
        '''
        p      = self.path()
        mv     = self.moves(p)
        onp    = set(p)
        branch = sum(1 for a in p for b in self.nbrs(a) if b not in onp)
        turns  = [n * 360 / self.cols for k, n, _, _ in mv if k in ('cw', 'acw')]
        greedy = 0.5 * (self.greedy_cost() + self.greedy_cost(('pull', 'acw', 'cw', 'push')))
        return {'moves': len(mv), 'pushes': [n for k, n, _, _ in mv if k == 'push'], 'turn_max': max(turns) if turns else 0,
                'branches': branch, 'greedy': greedy, 'cells': len(p)}

    def ok(self, s):
        m = self.cfg['maze']
        return (m['moves_min'] <= s['moves'] <= m['moves_max'] and s['pushes'] == [1] and s['turn_max'] <= 180)

    def misfit(self, s):
        '''
        How far a maze's numbers are from the target (the snowman's maze, a little harder for the push).

        Args:
            s (dict): stats()

        Returns:
            float: 0 on target
        '''
        t = self.cfg['maze']['target']
        return abs(s['greedy'] - t['greedy']) / 10 + abs(s['branches'] - t['branches']) / 2 + abs(s['cells'] - t['cells']) / 2

    def best_exit(self):
        '''
        Exit column that meets the rules and comes closest to the target.

        Returns:
            tuple: (column, stats) or (None, None)
        '''
        best = (None, None, 1e9)
        for c in range(self.cols):
            if not self.free((self.rows - 1, c)):
                continue
            self.exit = c
            s = self.stats()
            if self.ok(s):
                score = self.misfit(s)
                if score < best[2]:
                    best = (c, s, score)
        self.exit = best[0] if best[0] is not None else -1
        return best[0], best[1]

    def trim(self, depth):
        '''
        Cut every dead end back to at most depth cells off the way out; the cut cells are solid.

        Args:
            depth (int): longest dead end kept, in cells
        '''
        dist = {c: 0 for c in self.path()}
        todo = deque(dist)
        while todo:
            a = todo.popleft()
            for b in self.nbrs(a):
                if b not in dist:
                    dist[b] = dist[a] + 1
                    todo.append(b)
        self.edges = {e for e in self.edges if max(dist[x] for x in e) <= depth}


def build(cfg):
    '''
    The configured maze.

    Args:
        cfg (dict): config

    Returns:
        Maze: maze with its exit set
    '''
    m  = cfg['maze']
    if m['seed'] is None:
        raise ValueError('no maze seed: pick one with maze.py --search and write {"seed": N} to maze_seed.json')
    mz = Maze(cfg, m['seed'], m['exit_col'])
    if mz.exit < 0:
        c, s = mz.best_exit()
        if c is None:
            raise ValueError('seed %d has no exit that meets the rules; run maze.py --search' % m['seed'])
    ## shorter dead ends make it easier; the way out stays the same
    if m.get('dead_end_depth') is not None:
        mz.trim(m['dead_end_depth'])
    return mz


def cell_z(cfg, r):
    '''[mm] tube height of a row's centre'''
    return cfg['tube']['row_top'] - r * cfg['tube']['row_pitch']


def cell_ang(cfg, c):
    '''[deg] tube angle of a column's centre (the tube is in its closed position)'''
    return cfg['body']['pin_ang'] + c * 360.0 / cfg['tube']['cols']


def describe(mz, cfg):
    '''
    The moves as text, opening and closing.

    Args:
        mz  (Maze): maze
        cfg (dict): config

    Returns:
        tuple: (opening lines, closing lines)
    '''
    pitch = cfg['tube']['row_pitch']
    step  = 360.0 / mz.cols
    mv    = mz.moves()
    opn, cls = [], []
    for kind, n, i, j in mv:
        if kind == 'pull':
            opn.append('pull the head up %.0f mm' % (n * pitch))
            cls.append('push it in %.0f mm' % (n * pitch))
        elif kind == 'push':
            opn.append('push the head back down %.0f mm' % (n * pitch))
            cls.append('pull it back up %.0f mm' % (n * pitch))
        elif kind == 'out':
            opn.append('pull it out (%.0f mm to the end)' % (n * pitch + cell_z(cfg, mz.rows - 1)))
            cls.append('push in %.0f mm' % (n * pitch + cell_z(cfg, mz.rows - 1)))
        else:
            way  = 'clockwise' if kind == 'cw' else 'anticlockwise'
            back = 'anticlockwise' if kind == 'cw' else 'clockwise'
            opn.append('turn %s %.0f°' % (way, n * step))
            cls.append('turn %s %.0f°' % (back, n * step))
    return opn, cls[::-1]


def draw_map(mz, cfg, out):
    '''
    Draw the maze unrolled (tube seen from outside, head end at the top), with the way out.

    Args:
        mz  (Maze): maze
        cfg (dict): config
        out (str) : png to write
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Ellipse

    t     = cfg['tube']
    rout  = t['od'] / 2
    step  = 360.0 / mz.cols
    gw    = np.degrees(t['groove_w'] / rout)          # [deg] groove width at the surface
    p     = mz.path()
    ## unwrap the path's columns so it never jumps across the edge of the map
    cu    = [0.0]
    for (r0, c0), (r1, c1) in zip(p[:-1], p[1:]):
        d = (c1 - c0 + mz.cols // 2) % mz.cols - mz.cols // 2
        cu.append(cu[-1] + d)
    cu    = np.array(cu) * step
    lo    = min(cu.min(), 0) - step * 1.0
    hi    = max(cu.max(), 0) + step * 1.0
    if hi - lo < 360 + step:
        hi = lo + 360 + step
    zs    = np.array([cell_z(cfg, r) for r, _ in p])

    fig, ax = plt.subplots(figsize=(11, 10))
    ax.add_patch(Rectangle((lo, 0), hi - lo, t['len'], fc='#6cc27c', ec='none', zorder=0))

    def groove_rect(x0, x1, z0, z1):
        for sh in np.arange(np.floor((lo - x1) / 360) * 360, hi - x0 + 360, 360):
            ax.add_patch(Rectangle((x0 + sh, z0), x1 - x0, z1 - z0, fc='#123b1f', ec='none', zorder=1))
    half_z = t['groove_w'] / 2
    for e in mz.edges:
        a, b = sorted(e)
        za, zb = cell_z(cfg, a[0]), cell_z(cfg, b[0])
        xa = a[1] * step
        if a[1] == b[1]:
            groove_rect(xa - gw / 2, xa + gw / 2, min(za, zb) - half_z, max(za, zb) + half_z)
        else:
            d  = (b[1] - a[1]) % mz.cols
            x0 = xa if d == 1 else b[1] * step
            groove_rect(x0 - gw / 2, x0 + step + gw / 2, za - half_z, za + half_z)
    xe = mz.exit * step
    groove_rect(xe - gw / 2, xe + gw / 2, -1, cell_z(cfg, mz.rows - 1) + half_z)
    ## the buckle's pocket
    pr, pc = cfg['maze']['pocket_row'], cfg['maze']['pocket_col']
    for sh in (-360, 0, 360):
        x = pc * step + sh
        if lo - 10 < x < hi + 10:
            pd = cfg['buckle']['pocket_d']
            ax.add_patch(Ellipse((x, cell_z(cfg, pr)), np.degrees(pd / rout), pd, fc='#b8902c', ec='none', zorder=2))
            ax.text(x, cell_z(cfg, pr) + pd / 2 + 2.6, 'buckle pocket', color='k', fontsize=8, fontweight='bold', ha='center', va='center', zorder=3)
    ax.set_aspect(180 / (np.pi * rout))
    for x in np.arange(np.ceil(lo / 360) * 360, hi, 360):
        ax.axvline(x, color='w', ls=':', lw=1.2, alpha=0.9, zorder=2)

    ax.plot(cu, zs, color='#e8282b', lw=3.2, solid_capstyle='round', zorder=5)
    ax.plot(cu[0], zs[0], 'o', ms=13, mfc='#ffd400', mec='k', zorder=6)
    ax.annotate('', xy=(cu[-1], -3), xytext=(cu[-1], zs[-1]),
                arrowprops=dict(arrowstyle='-|>', color='#e8282b', lw=3.2, mutation_scale=22), zorder=6)
    opn, _ = describe(mz, cfg)
    for k, (kind, n, i, j) in enumerate(mz.moves(p), 1):
        if kind == 'out':
            x, z = cu[-1], (zs[i] + 0.0) / 2
        else:
            x, z = (cu[i] + cu[j]) / 2, (zs[i] + zs[j]) / 2
        ax.text(x, z, str(k), ha='center', va='center', fontsize=11, fontweight='bold', color='k', zorder=7,
                bbox=dict(boxstyle='circle,pad=0.25', fc='w', ec='#e8282b', lw=1.5))
    ax.text(cu[0] + 6, zs[0] + 1.5, 'start: closed\n(buckle in)', color='#ffd400', fontsize=10, fontweight='bold',
            ha='left', va='bottom', zorder=7, bbox=dict(fc='#123b1f', ec='none', pad=1.5))
    ax.text(cu[-1] + 5, 1.0, 'open end', color='k', fontsize=10, fontweight='bold', ha='left', va='bottom', zorder=7)
    ticks = np.arange(np.ceil(lo / 90) * 90, hi + 1, 90)
    ax.set_xticks(ticks, [f'{t % 360:.0f}' for t in ticks])
    ax.set_xlim(lo, hi)
    ax.set_ylim(-4, t['len'] + 2)
    ax.set_xlabel('degrees around the tube (0 = the pin when closed; the map runs past one turn, so 0 shows twice)')
    ax.set_ylabel('height from the open end [mm]')
    ax.set_title('Santa maze box: maze tube unrolled, seen from outside, head end at the top\n'
                 "red: the guide pin's way out (turns of Santa's head as seen from above)", fontsize=12)
    lines = ['%d. %s' % (k, s) for k, s in enumerate(opn, 1)]
    ax.text(1.02, 0.98, '\n'.join(lines), transform=ax.transAxes, va='top', ha='left', fontsize=11, family='monospace',
            bbox=dict(fc='w', ec='0.6'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=200, bbox_inches='tight')
    plt.close(fig)
    print('wrote', out)


def search(cfg, n):
    '''
    Print the seeds whose best exit meets the rules, best first.

    Args:
        cfg (dict): config
        n   (int) : seeds to try
    '''
    rows = []
    for s in range(n):
        mz = Maze(cfg, s)
        c, st = mz.best_exit()
        if c is not None:
            rows.append((mz.misfit(st), s, c, st))
    rows.sort()
    for score, s, c, st in rows[:25]:
        print('seed %5d exit %2d  misfit %4.1f  moves %2d  branches %2d  greedy %5.1f  path cells %2d  turn max %3.0f' %
              (s, c, score, st['moves'], st['branches'], st['greedy'], st['cells'], st['turn_max']))
    print('%d of %d seeds meet the rules' % (len(rows), n))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--config', default=os.path.join(here, 'config.json'))
    parser.add_argument('--search', type=int, default=0, help='rank this many seeds')
    parser.add_argument('--out',    default=os.path.join(here, 'out', 'santa_maze_map.png'))
    args = parser.parse_args()
    cfg  = load_cfg(args.config)
    if args.search:
        search(cfg, args.search)
        return
    mz = build(cfg)
    print('seed %d exit column %d:' % (mz.seed, mz.exit), mz.stats())
    opn, cls = describe(mz, cfg)
    print('opening:')
    for k, s in enumerate(opn, 1):
        print('  %d. %s' % (k, s))
    print('closing:')
    for k, s in enumerate(cls, 1):
        print('  %d. %s' % (k, s))
    draw_map(mz, cfg, args.out)


if __name__ == '__main__':
    main()
