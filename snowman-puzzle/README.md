# Snowman Maze Box on the SV06 ACE

Updated 2026-12-22 22:44 MST

KL Worx's "Snowman Maze Box – a gift box with a secret" (MakerWorld design `US50fba5e749f1c5G`, profile 1256814357, Bambu Studio project dated 2026-12-17): a snowman that hides rolled money in a maze tube behind threaded parts. The model is under MakerWorld's Standard Digital File License, so the designer's 3MF and everything built from it stay local (`.gitignore`); only this README and the scripts (`plate.py`, `maze_map.py`, `easy_maze.py`, `guide.py`) are published (Apache-2.0).

## What `plate.py` does

- Cuts the designer's 5-plate Bambu project down to one plate and lays it out on the 220 mm bed (the white plate by hand, the others in the designer's layout centered on the bed), keeping the meshes, the per-object settings and the designer's layer-height ranges: 0.2 mm below the threads, 0.16 mm on them (body to 95.4 mm, head to 18 mm; everything else 0.16 mm). `layer_config_ranges.xml` numbers objects by their order in the file, not by object id.
- Adds 0.65 mm (three layers: 0.25, 0.2, 0.2) under the body's bottom disc and engraves a name into that new material (default `MIHAI`, Arial Bold, 11 mm tall, 0.65 mm deep), mirrored so it reads correctly from below. Layer 4 bridges the letters, and the designer's 2.0 mm bore floor stays whole above them (without the added base the letters left 1.35 mm). The layer range moves up with it (0.2 mm to 96.05, 0.16 above).
- Widens the bore 0.25 mm per side (24.04 to 24.54 mm across) from its floor to the neck thread, keeping the guide pin (z 91.6 to 94.2 on the designer's body, +x side) and the wall behind it. See "Fit" below.
- Slices with the OrcaSlicer 2.5.0 command line and the HyperPLA+ presets copied from `../spiky-twisty-sphere/slice/` into `slice/`, overriding layer height 0.16, seam Back, outer brim 5 mm (none on the body, where the engraved A's island would get one), High Temp Plate.
- Checks each object's center in the G-code, then rewrites the time lines with `../cli_slice/klipper_time.py` and pads for Obico.

Nothing is sent to the printer.

## Supports: none on the body and head

The designer's settings (tree auto at 25 degrees, build plate only, plus painted enforcers on the head) put a 77 mm tree up the front of the body into the upper button slot, and short trees into the head's eye, nose and mouth holes. Every surface they hold up is a hole or slot ceiling 2.6 to 3.7 mm wide (12.3 mm for the mouth arc), and Orca prints each one as a bridge once supports are off (checked in the G-code, 2026-12-19). The bottom flare of the body is 40 degrees from vertical and needs nothing. Support left in those holes would spoil the fit of the buttons, eyes, nose and mouth. `--support designer` brings the trees back.

The face side of both parts points to -y (the front of the bed), so seam Back puts the seam opposite the face.

## Fit (measured from the designer's meshes, 2026-12-19)

| part | size | against |
|---|---|---|
| body bore | 24.04 across, floor 2.0 thick, neck thread from z 95.9 | |
| maze tube | 23.64 across its ridges, 94.0 long, groove floor 20.0 across | bore: 0.20 per side; guide pin tip at r 10.37 |
| inside tube | 15.42 across, 56.0 long | screws into the maze tube (not touched) |
| neck screw | thread crest 25.86 across | body thread root 26.60 across (0.37 per side) |
| plus key | cross 13.6 across, arms 2.61 wide, 19.5 long | head and hat bottom cross holes 13.8 / 2.78 (0.1 per side); neck screw and small screw slots 14.0 / 2.96 (0.2 per side) |

0.2 mm per side suits a Bambu printer. This printer prints bores 0.3 to 0.6 mm small even with 0.1 hole compensation (train-connectors, marble-run fit test) and outer diameters 0.3 to 0.4 small, so the bore is widened 0.25 per side in the mesh. Orca's X-Y hole compensation would not do it: the upper button slot (z 68 to 77) opens into the bore, so in those layers the bore is part of the outer contour, not a hole. Checked in the G-code: the bore wall line is at r 12.47 at every height (surface 12.26), the pin is printed, and the thread is unchanged. Loose is safe here (the pin still overlaps the maze ridges by more than 1 mm); tight would trap the money.

Assembly check, 2026-12-20 11:58 MST: everything printed so far (all plates but the hat, which was printing) fits well, with the widened bore and the smaller red key.

Finished, 2026-12-20 14:10 MST: the hat plate completed, and the assembled snowman works great. All plates are printed.

## Plates

| plate | parts | colour | status |
|---|---|---|---|
| `white` | body, head | Cream White (UJOY3D Hyper PLA+) | printed 2026-12-19 11:28 MST: the head came out fine; the body had a layer shift at about z 36 to 42 mm (hole and infill off the outer wall, seen from above) and was cancelled at z 42.5. Its head is 0.16 mm throughout (sliced before the range numbering was fixed; no effect on fit) |
| `body` | body only (reprint after the shift) | Cream White (UJOY3D Hyper PLA+) | printed 2026-12-19 13:22 to 15:46 MST after he tightened the bed belt, same travel settings as the first: completed in 2 h 19 min (estimate 2 h 26), 76.5 g; no step visible in the webcam stills, no driver or MCU errors in klippy.log. Not yet checked by hand |
| `black` | hat crown, buttons 1 to 3, eyes, mouth | Black (UJOY3D Hyper PLA+; or Sovol PLA Black) | sliced 2026-12-19 11:36 MST: 46 min, 7.6 g; started 2026-12-20 10:49 MST, completed in 43 min |
| `hat` | hat brim and band | Black, then Cream White from the layer ending 3.77 mm (PAUSE with `M117 Load Cream White`) | sliced 2026-12-19 11:37 MST: 30 min, 7.7 g; started 2026-12-20 11:47 MST in Black, swapped to Cream White at the pause; completed and works great (reported 14:10 MST) |
| `green` | maze tube, inside tube, neck screw, small screw, key | Christmas Green (UJOY3D Hyper PLA+) | sliced 2026-12-19 11:46 MST: 2 h 33 min, 28.7 g; printed 16:10 to 18:42 MST (original travel settings). The key is very tight in the head's cross hole, so the hat would get stuck: a smaller key goes on the red plate |
| `red` | scarf (green in the designer's version), and a second plus key 0.15 mm smaller per side (13.3 across, arms 2.31) | Red (UJOY3D Hyper PLA+) | first try 2026-12-20 09:09 MST (no brim, no supports): the scarf turned to spaghetti at about z 4 and was cancelled at 09:29. Resliced with a 5 mm brim inside and outside the scarf's ring and snug normal supports: 53 min (Klipper estimate), 7.2 g; printed 09:37 to 10:32 MST, came out well |
| `orange` | nose | Orange (UJOY3D Hyper PLA+; or Levemaker PLA Orange) | sliced 2026-12-19 11:35 MST: 7 min, 0.5 g; printed 15:52 MST in Orange Hyper PLA+ (completed, 6.5 min) |
| `maze` | maze tube alone, with every dead end cut back to 1 cell by `easy_maze.py` (see "Easier maze") | Orange (UJOY3D Hyper PLA+) | sliced 2026-12-20 23:42 MST with an outer brim, lift on every travel and 5000 mm/s2 travel acceleration: 1 h 53 min, 17.7 g; started 2026-12-22 22:43 MST in Orange Hyper PLA+ |

Supports only on the red plate (checked in each part's print orientation). Elsewhere the flagged surfaces are the 0.4 mm crotch of the split pins, key-socket ceilings under 4 mm wide, and an internal 15 mm ceiling in the maze tube that no support could reach. The scarf was first printed without them too, judged by its knit bumps (under 1 mm), and failed: it stands on a ring only 4 mm wide, Orca's auto brim gave it no brim, and its rim flares out 3 mm between z 2 and 4, with the outer wall stepping out up to 0.85 mm per 0.16 mm layer. The red plate now has a 5 mm brim inside and outside the ring and snug normal supports at 40 degrees on the build plate with Orca's small-overhang filter off (`--support snug`). Orca's tree supports made nothing for the scarf at 25, 40 or 60 degrees. Brims: Orca's auto brim, plus an outer brim on the maze tube and inside tube (tall and thin), outer and inner on the scarf, and none on the neck screw and small screw (threaded down to the bed). The face and button pegs are split pins 0.13 to 0.18 mm per side under their holes (buttons 8.74 and 8.64 in 9.00, eyes 7.74 in 8.00, nose 5.92 in 6.20); they print standing, so this printer's small outer diameters only add play.

## Plus key (2026-12-20)

The head's cross hole (and the hat bottom's, where the key is glued) leaves the key 0.1 mm per side by design. This printer prints holes small, so the first key, printed on the green plate, was very tight in the head and the hat would have got stuck. `plate.py` moves every face of the key in by `--key-inset` (0.15 mm by default) before slicing: each vertex moves that much toward the axis in x and in y, which moves the flat faces in by exactly that and the rounded arm ends and corner fillets by up to 0.21 mm (no vertex is within 0.5 mm of an axis). Checked in the G-code: the arm tips are 0.16 mm closer to the center than on the green plate's key. In the screw slots it then has 0.35 per side, loose but still turns them.

## Maze map

`maze_map.py` draws the maze tube unrolled, as seen from outside with the cap at the top, and the guide pin's way out (`out/snowman_maze_map.png`, git-ignored because it shows the designer's maze). It samples the tube's outer surface into a radius map in angle and height (grooves are below 10.9 mm, ridges 11.82, groove floor 10.0), shrinks the grooves by a small pin, and finds the path by a breadth-first search. The start comes from the body: with button 2 (hole at 270 degrees, z 72.6) in the tube's pocket (270 degrees, 22.6 mm above the tube's middle), the pin (0 degrees, z 92.4) is at the top of the 0 degree channel, next to the cap. The path goes almost a full turn around the tube, so the map runs a little past one turn and the path is never cut at an edge.

The moves are listed on the map (turns as seen from above). They match the designer's assembly guide, except that the guide leaves out the first straight pull from the locked position.

## Easier maze (2026-12-20)

- 2026-12-20 23:08 MST: maze tube with every dead end cut back to 1 cell built, checked and sliced, not printed: `out/snowman_orange_maze_tube_HyperPLA_0.16mm_1h53m.gcode` (1 h 53 min Klipper estimate, 17.7 g of UJOY3D Hyper PLA+ Orange: the tube is hidden in the body, so it need not match the other green parts; the tube alone, outer brim, `--lift-travel --travel-accel 5000`). Every check below passes and OrcaSlicer gives no slicing warning.
- 2026-12-22 22:43 MST: started in Orange UJOY3D Hyper PLA+ (printer on standby, 587 layers); the swap below follows when it completes.
- 2026-12-20 23:08 MST: booklet with the solution, `out/snowman_maze_box_guide.pdf` (git-ignored: it carries the designer's pages and the way out). It has the designer's 6 pages, then page 7 with the way out move by move on the maze map (including the first straight pull, which the designer's page 6 leaves out) and page 8 on the surprise. `guide.py` reads the moves from the tube's mesh, checks them against the designer's tube, and builds the pages with Typst and qpdf; the script holds no moves.

The blind maze turned out harder than wanted for the gift (it did not show while the solution was at hand), so `easy_maze.py` does to it what was done to the Santa's maze: every dead end is cut back to 1 cell off the way out, and the cut cells are made solid. The way out and its moves are unchanged and the solver still meets all 25 wrong turns, but each one ends after a single cell. Everything is read from the designer's 3MF, and the script holds no cells, path or moves: the grid comes from the tube's groove floors (12 columns 30 degrees apart, 9 rows 6.8 mm apart), the cells and passages from the radius map of `maze_map.py`, the way out from a breadth-first search, and each dead end's depth from a second search out from the way out.

| dead ends cut to | cells filled | dead-end cells | branches off the way out | deepest dead end | blind-solver steps (clockwise first / anticlockwise first) |
|---|---|---|---|---|---|
| not cut | 0 | 75 | 25 | 6 | 108 / 102 |
| 4 cells | 9 | 66 | 25 | 4 | 102 / 96 |
| 3 cells | 18 | 57 | 25 | 3 | 94 / 88 |
| 2 cells | 30 | 45 | 25 | 2 | 80 / 74 |
| **1 cell (built)** | 50 | 25 | 25 | 1 | 56 / 54 |

The blind solver explores depth first, always trying a pull first, then a turn (the two columns are the two turn orders), and backs out of dead ends. Most of the snowman's dead ends are short already (57 of its 75 dead-end cells lie within 3 cells of the way out), so a cut to 3 cells would change little. At 1 cell every wrong turn is a one-cell nub, and the solver takes 55 steps on average instead of 105, about the same as the Santa's maze (59). `--depth N` builds any other depth.

How a cell is filled. The fill copies the designer's groove shapes: across a column groove a 90 degree V (floor 1.54 mm wide at r 10.0, sides at 45 degrees), and along a row groove a 45 degree ramp on the open-end side and a square wall with a 0.4 mm chamfer on the cap side. Rebuilt from these shapes, the designer's grooves match the 3MF to 0.4 um on average. Each cut cell's and passage's groove, grown 0.1 mm into the walls round it, is filled from r 9.9 up to the lowest point of the ridge's facets (r 11.811; the ridge is 11.820 at its vertices). Every groove that stays is subtracted from the fill, kept 0.03 mm clear, and the fill is unioned onto the designer's mesh with manifold3d. A new dead end therefore ends the way the designer's do: on a V side, or on a ramp, which is a 45 degree ceiling when the tube prints cap down.

There is also a surprise, engraved 0.5 mm deep into plain ridge (`--no-hint` leaves it off).

Checks, all run by `easy_maze.py` (it stops on a failure):

- one closed solid, genus as before; nothing beyond the ridge radius (11.8204), so the tube slides in the bore as before
- material added only in the maze rows between r 9.9 and the ridge (2012 mm3), and removed only by the surprise (25 mm3): the thread, the inside and the ends are untouched
- outer surface mapped every 0.5 degree and 0.1 mm, the designer's tube against the new one: it changes only on the cut cells and passages and never on the floor of a groove that stays; button 2's pocket is unchanged
- read back the way `maze_map.py` reads the designer's tube: the cut maze's cells and passages, the same way out (33 cells, 9 moves) and the same pixel solve; no dead end deeper than 1 cell; the surprise adds no groove the read-back sees
- the body's guide pin (its real shape from the body mesh), swept along the way out at its best fit in the rows, touches nothing: closest 0.177 mm, the same as on the designer's tube
- printed cap down, no region of a layer starts in the air (sliced every 0.08 mm)
- in the G-code, the outer wall follows the new tube, not the designer's (checked in two rows with filled cells). The one plate notice in the Orca project, `bed_temperature_too_high_than_filament`, comes from the HyperPLA+ preset (60 C bed, 45 C vitrification) and is on every snowman plate printed so far

Kept local in `out/` (git-ignored, since they show the way out): the tube `snowman_maze_tube_easy1.ply`, the maps `snowman_maze_map_easy1_before.png` (the cells to fill marked) and `snowman_maze_map_easy1_after.png` (read back from the new tube), the renders in `renders_easy1/`, the plate, its G-code and the booklet.

### Swapping the new tube into the finished snowman

1. Open the snowman as in the designer's guide ("Opening it again", steps 1 to 5): the hat top, then the hat bottom with the key; the head (anticlockwise, past the click) and the scarf; with the key, the neck screw and then the small screw (left-hand threads: clockwise to undo); button 2; then solve the maze and pull the designer's tube out.
2. Unscrew the inside tube from the designer's maze tube with the hex key under the hat top. Keep the inside tube, both screws, the key and button 2.
3. With the body open at the top, slide the new tube through the whole maze once and back, to check that it runs freely (the guide's note under "Printing").
4. Screw the inside tube, with the money in it, into the new tube with the hex key (guide step 3).
5. Put it in, then button 2, the small screw, the neck screw, the scarf, the head and the hat, as in guide steps 4 to 10. The way out is the designer's, so the guide's steps apply as written.

## Layer shift on the first body (2026-12-19, notes updated 15:52 MST)

- What: the body printed at 11:28 shifted by roughly 2 to 3 mm (judged from the top photo: hole and infill off the lower, wider wall; a step on one side). The head, printed in the same layers up to 28.6 mm, came out fine, so the shift happened between 28.6 and 35.85 mm (the first pause, from the touchscreen, came after he had seen it). Cancelled at 42.5 mm.
- Likely mechanism: the presets travel at 600 mm/s with 10000 mm/s2 and skip the retract (so also the 0.4 mm Z-hop) on travels inside infill (`reduce_infill_retraction = 1`), and the body's 0.2 mm range uses the designer's adaptive cubic, whose lines cross in every layer. In z 28.5 to 96 the G-code has 617 travels longer than 10 mm across that infill at layer height. A catch on a crossing with a loose bed belt can jump a tooth (GT2: 2 mm). He tightened the bed (Y) belt before the reprint.
- Not the cause: no TMC or MCU errors in klippy.log; no runout event; the pauses came after the shift.
- Safer option, not yet printed: `--lift-travel --travel-accel 5000` (lift on every travel, half the travel acceleration): 0 long unlifted travels over infill, 2 h 37 min instead of 2 h 26. Gyroid in the range instead would remove the crossings too but takes 4 h 34.
- To confirm the axis: on the failed body (face holes = front of the bed, -y), a step on the front or back means Y (bed belt), on the sides X; a 2.0 mm step means one belt tooth.
- Reprint (same G-code settings, bed belt tightened): completed 15:46 MST with no visible shift and a clean klippy.log, so the tighter belt was enough this time. One good print does not rule out the travel catches, so the lift and 5000 settings remain the choice for the next tall part.
- Timelapse is on in layermacro mode, but these presets have no layer-change G-code (no `TIMELAPSE_TAKE_FRAME`, no `SET_PRINT_STATS_INFO`), so there are no frames and Mainsail guesses the layer from the height.

## Rebuild

```bash
conda activate 3d-print-models
cp ~/Downloads/"snowman puzzle.3mf" snowman_puzzle_makerworld.3mf
mkdir -p slice && cp ../spiky-twisty-sphere/slice/{machine,process,filament}.json slice/
python -I plate.py                      # white plate: MIHAI, no supports
for p in black hat green red orange; do python -I plate.py --plate $p; done
python -I plate.py --text ""            # no engraving
python -I plate.py --support designer   # the designer's trees and painted enforcers
open -a OrcaSlicer out/snowman_white_body_head.gcode
python -I plate.py --plate red --key-inset 0.15   # scarf (brim, snug supports) and the smaller key
python -I maze_map.py && open out/snowman_maze_map.png
python -I easy_maze.py                  # maze tube with dead ends cut to 1 cell (--depth N), its checks, maps and renders in out/
python -I plate.py --plate maze --lift-travel --travel-accel 5000   # the new tube alone, sliced
python -I guide.py && open out/snowman_maze_box_guide.pdf          # the designer's guide plus the solution pages (needs typst, qpdf)
```
