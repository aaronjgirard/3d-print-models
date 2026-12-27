# Santa maze box

Updated 2026-12-26 22:39 MST

A Santa that hides rolled money in a maze tube inside his body. It is my own design, made after KL Worx's Snowman Maze Box (`../snowman-puzzle/`): the same kind of gift, with different puzzles of about the same difficulty and an easier maze. Nothing is taken from the snowman's files; every part is generated from `config.json` by `santa.py`.

![Santa closed](out/renders/closed.png)

The assembly guide for printing, putting him together and opening him again, with the maze map, is `out/santa_maze_box_guide.pdf` (8 pages, built by `guide.py`). It shows the maze's way out, so it is not in the repo (see "Keeping the maze secret").

## The puzzle

Opening, in order:

1. **Stand Santa on his head.** The hat is on a bayonet (an eighth of a turn), and a loose square pin in the hat drops into a hole in the head when Santa stands up, so the hat does not turn. Upside down, the pin slides back into the hat and the hat comes off.
2. **The key.** A gold key stands in a slot on top of the head, under the hat; it falls out when the hat comes off.
3. **The buckle is a lock pin.** The buckle's face is flush and has nothing to grip. The key's T-shaped tip goes through the slot in the buckle, turns a quarter turn in a chamber behind it and hooks the face, and the buckle pulls out on a 27 mm pin that held the maze tube.
4. **The maze.** Santa's head is glued on the maze tube and is the handle: turn it and pull it up through a blind maze.
5. **The cap.** The same key unscrews the flush cap at the tube's end, and the money tips out.

Compared with the snowman's puzzles:

| | snowman (KL Worx) | Santa |
|---|---|---|
| first lock | hat top unscrews; its underside is a hex key | hat only turns upside down (gravity pin) |
| hidden key | key glued in the hat | key in a slot under the hat |
| hidden lock pin | button 2, pulled out by hand | the buckle, pulled out only with the key |
| threads | left-hand neck and small screws | none to undo before the maze; the cap is right-hand |
| maze | 12 x 9 cells | 12 x 11 cells |

The maze is picked to match the snowman's on numbers measured from its tube (way out 33 cells, 25 dead-end branches off it, 105 steps for a blind solver who always tries a pull first): `maze.py --search` ranks the seeds that meet its rules against them. In the maze built, the way out is 27 cells with 23 branches. Every dead end is cut back to at most 3 cells (`maze.dead_end_depth`; the cut cells are solid): still 23 wrong turns, but each ends within 3 cells, and the solver takes 59 steps, about half the snowman's.

| dead ends cut to | dead-end cells | blind-solver steps |
|---|---|---|
| not cut | 106 | 111 |
| 4 cells | 64 | 67 |
| **3 cells (built)** | 51 | 59 |
| 2 cells | 38 | 49 |

## Plates

| plate | parts | filament | time | g |
|---|---|---|---|---|
| `fit` | 18 short pieces cut from the real parts | any PLA | 2 h 35 min | 52 |
| `red` | body (coat, a name underneath) and hat | Cream White, then Red from 8.8 mm (PAUSE before layer 44) | 4 h 41 min | 106 |
| `white` | head with beard and collar, maze tube, pom-pom | Cream White | 2 h 34 min | 46 |
| `black` | belt, 2 boots, 2 mittens, 3 buttons, 2 eyes, gravity pin | Black | 32 min | 11 |
| `gold` | key, cap, face | Almond Yellow | 10 min | 2.3 |
| `grey` | buckle | Grey | 17 min | 3.0 |
| `nose` | nose | Red | 3 min | 0.3 |

Colours: UJOY3D Hyper PLA+ Red, Cream White, Black and Grey (the buckle, as silver), and Levemaker Matte Almond Yellow for the face, key and cap (the nearest to skin and gold). Any skin or gold colour will do.

`build_project.py --all` also writes `out/santa_all_plates.3mf`, all seven plates in one OrcaSlicer project, each plate on the filament slot of its colour (Cream White, Red, Black, Almond Yellow, Grey) so the 3D view shows Santa's colours, with the red plate's swap; it slices every plate of it and runs the same checks (no tool change commands, no M600). The per-plate projects (`out/santa_PLATE.3mf`) are the same prints.

Times are the Klipper planner estimate with margin (`../cli_slice/klipper_time.py`). Settings (the `project` block in `config.json`, over the `track_pla` presets): 0.20 mm layers, 3 walls, 15% gyroid, retract and lift on every travel and 5000 mm/s2 travel acceleration (the body is tall, and a nozzle that catches on infill at full travel speed can shift the layers), seam at the back (Santa faces the front of the bed), no supports, a 5 mm outer brim on the maze tube, pom-pom, belt and the small parts. OrcaSlicer gives no warning on any plate (`build_project.py` stops on one). The red plate's swap is written into the project (`Metadata/custom_gcode_per_layer.xml`), so Orca's preview shows the white hem and hat band.

## Fit test (print this first)

Each piece is cut from the real part in its print pose, so it prints the same way. If a fit is wrong, the number to change is given; then run `python build_project.py` again.

| try | should | if tight or loose |
|---|---|---|
| `fit_tube` into `fit_bore`, cap end first | pin catches the end groove; slides and turns along the bottom rows freely, no wobble | `body.bore_d` (26.9 for a 26.0 tube), `tube.groove_w` (4.2 for a 3.2 pin) |
| `cap` into `fit_tube`, with the key | screws in by hand and stops flush | `thread.clear` (0.4) |
| `fit_boss` into `fit_socket` | goes in one way only, snug enough to glue | `tube.boss_clear` (0.3) |
| `fit_hat` on `fit_head_top` | lugs in the slots, turns clockwise to a stop; drop `gravity_pin` in from the top, narrow end first, and the hat no longer turns; upside down the pin slides back and it turns | `boss.clear` (0.4), `gravity.clear` (0.4) |
| `key` in `fit_head_top`'s slot | slides in and out freely | `boss.key_slot` |
| `buckle` in `fit_buckle` | slides in and out, face flat in its seat; the key goes through the slot, turns a quarter turn and pulls the buckle out | `buckle.hole_d` (14.4 for 14.2), `buckle.slot_w` (3.6), `buckle.chamber_d` (10.4) |
| `button1` in `fit_button`, `face` in `fit_face`, `eye_l`, `eye_r` in the face, `nose` through the face | press in snugly | `buttons.hole_d`, `head.face_clear`, `head.eye_hole_d`, `head.nose_hole_d` |

The buckle has a test plate of its own, since nothing but its fit holds it in the body: too loose, and it drops out when Santa is tipped forward, so the key is not needed. `buckle_test.py` makes three buckles with shafts of 14.2, 14.3 and 14.4 (1, 2 and 3 dots on the shoulder at the shaft's end, hidden once the buckle is in; `--sizes` to change) on one plate (`out/santa_buckle_test.3mf`), 30 min and 8.7 g. Keep the one that slides in snugly, stays in with Santa tipped face down and still pulls out with the key, then set `buckle.shaft_d` to its size. On the SV06 ACE a shaft drawn 13.6 measured 13.3 and the hole drawn 14.4 measured 14.2 across, and the 14.2 shaft (the config's value) is the one that fits.

## How it is built

Organic shapes (coat and arms, head and beard, hat, pom-pom, nose, boots, mittens) are signed distance functions meshed on a 0.2 to 0.4 mm grid (`sdf.py`, trimmed from `../octopus/sdf.py`), with anything that would overhang past 44 degrees filled in beneath. The mechanisms are exact solids cut and added with manifold3d. Dimensions in mm (all in `config.json`):

- **Body**: 100 tall, 75 across at the belly; a solid of revolution with arms that end in flat seats for the mittens. Bore 26.9 from a 3 mm floor; the guide pin is a diamond 3.2 high and wide at z 95 on the back, reaching 1.85 into the grooves (0.6 above their floor). Everything above the belt groove (r 36.0) stays inside it, so the C-shaped belt ring (r 36.3 to 38.7) slides down over the arms and stops on the belly. A name is engraved under the body (`body.name`, empty for none): Arial Bold, 11 mm tall, 0.6 mm deep (three layers), mirrored so it reads from below with Santa's back at the top; the bore floor keeps 2.4 mm above the letters (`name_cap`, `name_depth`).
- **Maze tube**: 26.0 across, 95.5 long, a D-shaped peg on top for the head. Grooves 4.2 wide and 2.0 deep on a grid of 12 columns (30 degrees) and 13 rows (6.8 mm), 11 of them the maze. The maze is a random spanning tree (`maze.py`; the seed is in the git-ignored `maze_seed.json`) with its dead ends cut back to 3 cells; the buckle's pocket (6.2 across, 2.5 deep) is in a solid cell at the front. Inside: a cavity 15.8 across and 80 long for the money, closed by a flush cap on a 2.5 mm pitch thread with 45 degree flanks and 0.4 clearance.
- **Hat lock**: a boss on the head (15.6 radius, 45 degree cone top) with two lugs of different width (28 and 18 degrees, so the hat goes on one way only) in a bayonet with a 50 degree turn, 0.4 clearance. The gravity pin is square, 6 with a 4 tip, in a square bore at 11.5 radius at the back; locked, its tip reaches 1.6 to 5.6 into the head, and it has to slide back 6.9 (room for 14.8) to free the hat.
- **Buckle**: face 20 x 16 x 3.6 in a seat between the belt's ends, slot 9.8 x 3.6, chamber 10.4 across and 4.2 deep behind it, shaft 14.2 in a 14.4 teardrop hole, tip 5.6 into the tube.
- **Key**: star bow, an octagonal shaft 2.6 across (2.81 across its corners, so it turns in the 3.6 slots) and a T bar 9.0 x 2.5, 2.6 thick, printed flat.
- **Small parts**: buttons on flat seats sunk 0.8 into the coat; boots in recesses under the hem, held by a peg; mittens glued on flat seats with a 1.75 mm filament pin; face plate, eyes and nose press-fit into the head.

## Checks (`check.py`)

All pass:

- every part is one closed solid, and no two of the 21 parts overlap with Santa closed;
- the guide pin runs the whole way out without touching the tube, the bore stays clear of the tube, and a move into a wall does run the pin into it (so the check can fail);
- the maze read back from the tube's surface by rays has exactly the cells and passages it was made from;
- the hat goes on at its entry angle and turns to lock; locked, its lugs stop it lifting and the pin stops it turning; upside down the pin slides back and clears the head;
- the key goes into the buckle, turns a quarter turn and then hooks the face; the buckle slides out, and while in it stops the tube; the key under the hat is clear;
- the cap unscrews two turns without touching the tube;
- no print pose has a layer that starts in the air.

## Keeping the maze secret

The maze's way out stays off GitHub. These files are git-ignored: `maze_seed.json` (the built maze's seed; with the code it gives the moves), the map `out/santa_maze_map.png`, the guide `out/santa_maze_box_guide.pdf` (map and moves), and every file with the maze tube's mesh (`out/stl/tube.stl`, `out/stl/fit_tube.stl`, `out/santa_white.3mf`, `out/santa_fit.3mf`, `out/santa_all_plates.3mf`). The head carries a surprise, so its mesh (`out/stl/head.stl`, `out/stl/fit_head_top.stl`) and the renders that show the top of the head (`open1`, `open3`, `open4`, `step1`, `step3`, `step5`, `step7`, `step8`) are git-ignored too. `config.json` has `maze.seed` null; without `maze_seed.json` the scripts stop and ask for a seed, so a rebuild from GitHub makes a maze of your own.

## Rebuild

```bash
conda activate 3d-print-models
cd santa-puzzle
python maze.py --search 8000   # rank maze seeds against the snowman's numbers; put the chosen one in maze_seed.json as {"seed": N}
python maze.py                 # the moves and out/santa_maze_map.png
python check.py                # every check; exits 1 on a failure
python build_project.py --all  # out/stl, out/santa_PLATE.3mf, slices in out/gcode, and out/santa_all_plates.3mf
python render.py               # out/renders
python guide.py                # out/santa_maze_box_guide.pdf
python buckle_test.py --filament Grey --colour '#8a8a8a'   # buckle fit test: shafts 14.2, 14.3, 14.4 on one plate (--sizes to change)
```
The meshed shapes are cached in `cache/` (rebuilt when the config or the code changes). Nothing is sent to the printer.
