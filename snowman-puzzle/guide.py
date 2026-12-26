#!/usr/bin/env python3
## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
The Snowman Maze Box booklet with the solution: the designer's assembly guide (from the 3MF)
with two pages added after it, the way out move by move on the maze map, and what the
surprise engraved on the maze tube means.

The moves are read from the maze tube's mesh the way maze_map.py reads the designer's, and
checked against the designer's tube, so the pages always match the tube. The booklet shows the
solution and carries the designer's pages, so it stays local (out/, git-ignored). Run
easy_maze.py first; Typst and qpdf build the pages and the booklet.

Usage: python guide.py [--tube out/snowman_maze_tube_easy1.ply] [--out out/snowman_maze_box_guide.pdf]
'''
import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile


here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)   # maze_map.py and easy_maze.py, also under python -I
import maze_map as mm
import easy_maze as em

par = {
    'glyph_scale' : 3.0,    # legend and row drawn this many times their size on the tube
    'glyph_ink'   : '#2b2b2b',
    'map_colours' : ['#3a1503', '#8a3a08', '#d9661c', '#ff9a4d'],   # the tube's filament: orange
}
kinds_text = {
    'pull': 'pull: the tube moves up, out of the body',
    'push': 'push: the tube moves back in',
    'cw'  : 'turn clockwise (seen from above): the side facing you moves left',
    'acw' : 'turn anticlockwise (seen from above): the side facing you moves right',
}

## the added pages; every number and move comes from data.json
TEMPLATE = r'''// Snowman maze box: pages added to the designer's assembly guide. Written by guide.py.
#let d = json("/data.json")
#let red = rgb("#b5121b")
#let navy = rgb("#1f2a44")
#let grey = luma(110)

#set document(title: "Snowman maze box: the solution", author: "Aaron Girard")
#set page(paper: "a4", margin: (x: 18mm, top: 16mm, bottom: 18mm),
  footer: context [
    #set text(8pt, fill: grey)
    #h(1fr) Snowman maze box – assembly guide · page #counter(page).display()
  ])
#set text(font: ("Helvetica Neue", "Helvetica", "Arial"), size: 10pt)
#set par(leading: 0.62em, spacing: 0.9em)
#set enum(spacing: 0.55em)
#counter(page).update(d.first_page)

#let heading1(t) = text(size: 15pt, weight: "medium", fill: navy)[#t]
#let sub(t) = text(fill: red, size: 11.5pt)[#t]
#let caption(t) = text(size: 8.5pt, fill: grey)[#t]

// ---------------------------------------------------------------- the way out
#heading1[The solution]

The way out of the maze, for when help is needed. Turn directions are as seen from above, with the snowman
standing; hold the body and move the maze tube by its knurled grip.

#sub[Before the maze]

Open the snowman as in "Opening it again" on page #(d.first_page - 1), steps 1 to 4: the hat, the head and the
scarf, the neck screw and the small screw, then button 2.

#sub[Solve the maze]

#enum(..d.moves.map(m => [#m]))

If the tube will not move, check that it is at the start of the next step. Never force it: the guide pin is
printed and can snap. Then take the money out as in step 6 on page #(d.first_page - 1).

#v(2mm)
#align(center, image("/maze_map.png", height: 138mm))
#caption[The maze tube unrolled, seen from outside with the cap at the top; the map runs a little past one turn,
so the line at 0 degrees appears twice. The red line is the guide pin's way out, from the yellow dot (locked,
button 2 in) to the open end; the numbers are the moves above.]

#pagebreak()
// ---------------------------------------------------------------- the surprise
#heading1[The surprise on the maze tube]

Just under the knurled grip of the maze tube, a row of small symbols is engraved: the solution, for when
he is stuck. The row comes out of the body with the second pull. Read it from left to right, starting at
the dot, with the cap end up. Each symbol is one move and shows which way the tube moves:

#v(2mm)
#grid(columns: (32mm, 1fr), row-gutter: 3mm, column-gutter: 5mm, align: horizon,
  ..d.legend.map(x => (align(center, image(x.img, height: 13mm)), [#x.text])).flatten())

#v(4mm)
#sub[The row as engraved]
#v(1mm)
#align(center, image("/hint_row.png", width: 100%))
#caption[Three times its size on the tube: #d.row_size.]

#v(3mm)
#align(center, image("/hint_close.png", width: 100%))
#caption[The middle of the row on the tube (a render; the engraving is shown a little darker).]
'''


def designer_pdf(zin, dst):
    '''
    Copy the designer's assembly guide out of the 3MF.

    Args:
        zin (ZipFile): the designer's 3mf
        dst (str): pdf to write

    Returns:
        int: its number of pages
    '''
    name = next(n for n in zin.namelist() if n.lower().endswith('assembly guide.pdf'))
    with open(dst, 'wb') as fid:
        fid.write(zin.read(name))
    return int(subprocess.run(['qpdf', '--show-npages', dst], capture_output=True, text=True, check=True).stdout)


def read_way(zin, mesh):
    '''
    The way out of a maze tube, read as maze_map.py reads the designer's.

    Args:
        zin  (ZipFile): the designer's 3mf (for the body, which sets the rest point)
        mesh (Trimesh): the maze tube

    Returns:
        tuple: radius map, its bottom z [mm], rest point, pocket center, pin path, moves
    '''
    rmap, z0   = mm.radius_map(mesh, (9.0, 99.0), mm.par['dth'], mm.par['dz'], mm.par['ngrid'], 'max', seed=2)
    rest, pkt  = mm.rest_point(zin, rmap, z0)
    path       = mm.solve(rmap < mm.par['rgroove'], rest, mm.par['dth'], mm.par['dz'], z0)
    return rmap, z0, rest, pkt, path, mm.moves(path)


def kind_of(step):
    '''
    pull, push, cw or acw (seen from above) for a move from maze_map.moves.
    '''
    kind, _, sign, _, _ = step
    if kind == 'pull':
        return 'pull' if sign < 0 else 'push'
    return 'cw' if sign > 0 else 'acw'


def move_text(steps):
    '''
    The moves in words, numbered as on the map.

    Args:
        steps (list): moves from maze_map.moves

    Returns:
        list: one sentence per move
    '''
    out = []
    for k, step in enumerate(steps):
        kd, size = kind_of(step), step[1]
        if kd in ('cw', 'acw'):
            turn = 'half a turn' if 150 <= size <= 210 else ('a quarter turn' if 60 <= size <= 120 else f'{size:.0f} degrees')
            out.append(f'Turn it {"clockwise" if kd == "cw" else "anticlockwise"} {turn}.')
        elif kd == 'push':
            out.append(f'Push it back in about {size:.0f} mm.')
        elif k == 0:
            out.append(f'Pull the tube straight up as far as it goes (about {size:.0f} mm).')
        elif k == len(steps) - 1:
            out.append(f'Pull the tube out (about {size:.0f} mm to its end).')
        else:
            out.append(f'Pull it up about {size:.0f} mm.')
    return out


def draw_glyphs(cs, dst, scale):
    '''
    A hint symbol (or row) as an image, filled, at a true scale times scale.

    Args:
        cs    (CrossSection): the symbol(s), in mm
        dst   (str): png to write
        scale (float): drawing scale
    '''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon
    b   = cs.bounds()
    pad = 0.4
    w, h = b[2] - b[0] + 2 * pad, b[3] - b[1] + 2 * pad
    fig  = plt.figure(figsize=(w * scale / 25.4, h * scale / 25.4))
    ax   = fig.add_axes([0, 0, 1, 1])
    for p in cs.to_polygons():
        ax.add_patch(Polygon(p, closed=True, fc=par['glyph_ink'], ec='none'))
    ax.set_xlim(b[0] - pad, b[2] + pad)
    ax.set_ylim(b[1] - pad, b[3] + pad)
    ax.set_aspect(1)
    ax.axis('off')
    fig.savefig(dst, dpi=300)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--src',  default=os.path.join(here, 'snowman_puzzle_makerworld.3mf'), help="the designer's 3mf")
    parser.add_argument('--tube', default=os.path.join(here, 'out', f'snowman_maze_tube_easy{em.par["depth"]}.ply'), help='the maze tube from easy_maze.py')
    parser.add_argument('--out',  default=os.path.join(here, 'out', 'snowman_maze_box_guide.pdf'),  help='booklet to write (git-ignored)')
    args = parser.parse_args()
    import trimesh

    work = os.path.join(os.path.dirname(args.out), 'guide')
    os.makedirs(work, exist_ok=True)
    tag  = os.path.splitext(os.path.basename(args.tube))[0].replace('snowman_maze_tube_', '')
    rend = os.path.join(os.path.dirname(args.tube), f'renders_{tag}', 'hint_close.png')
    for f in (args.tube, rend):
        assert os.path.exists(f), f'{f} is missing: run easy_maze.py first'

    ## the way out of both tubes: they must agree
    zin   = zipfile.ZipFile(args.src)
    old   = mm.part_mesh(zin, mm.parts['tube'])
    new   = trimesh.load(args.tube, process=False)
    r_old, z0, rest_o, _, _, s_old = read_way(zin, old)
    r_new, _, rest_n, pkt, path, s_new = read_way(zin, new)
    same  = len(s_old) == len(s_new) and all(kind_of(a) == kind_of(b) and abs(a[1] - b[1]) < 1.5 for a, b in zip(s_old, s_new))
    assert same, 'the tube does not have the designer\'s way out'
    kinds = [kind_of(s) for s in s_new]

    ## dead ends of both, on the designer's grid
    grid  = em.find_grid(old, r_old, z0, rest_o)
    m_old = em.Maze.read(r_old, z0, grid)
    m_new = em.Maze.read(r_new, z0, grid)
    st_o, st_n = m_old.stats(), m_new.stats()
    print(f'way out: {len(s_new)} moves; dead ends {st_o["deepest"]} -> {st_n["deepest"]} cells deep, {len(m_old.cells - m_new.cells)} cells filled')

    ## pictures
    mm.draw(r_new, z0, path, s_new, pkt, os.path.join(work, 'maze_map.png'), bare=True, colours=par['map_colours'])
    row, length, height = em.hint_row(['dot'] + kinds)
    draw_glyphs(row, os.path.join(work, 'hint_row.png'), par['glyph_scale'])
    legend = []
    for k in [k for k in ('pull', 'push', 'cw', 'acw') if k in kinds] + [k for k in ('pull', 'push', 'cw', 'acw') if k not in kinds]:
        img = f'glyph_{k}.png'
        draw_glyphs(em.glyph(k), os.path.join(work, img), par['glyph_scale'])
        legend.append({'img': '/' + img, 'text': kinds_text[k] + ('' if k in kinds else ' (not in this maze)')})
    shutil.copy(rend, os.path.join(work, 'hint_close.png'))

    ## pages
    npage = designer_pdf(zin, os.path.join(work, 'designer.pdf'))
    data  = {
        'first_page': npage + 1,
        'moves'     : move_text(s_new),
        'row_size'  : f'{length:.0f} mm long and {height:.1f} mm tall, a dot and {len(kinds)} symbols, {em.par["glyph_d"]:g} mm deep',
        'legend'    : legend,
    }
    with open(os.path.join(work, 'data.json'), 'w') as fid:
        json.dump(data, fid, indent=1)
    with open(os.path.join(work, 'solution.typ'), 'w') as fid:
        fid.write(TEMPLATE)
    subprocess.run(['typst', 'compile', '--root', work, os.path.join(work, 'solution.typ'), os.path.join(work, 'solution.pdf')], check=True)
    subprocess.run(['qpdf', '--empty', '--pages', os.path.join(work, 'designer.pdf'), os.path.join(work, 'solution.pdf'), '--', args.out], check=True)
    n = int(subprocess.run(['qpdf', '--show-npages', args.out], capture_output=True, text=True, check=True).stdout)
    print(f'wrote {args.out}: {n} pages, the designer\'s {npage} and {n - npage} added')


if __name__ == '__main__':
    main()
