# Marble Run

Updated 2026-11-29 19:48 MST (plinko_out_ext sent and started, saved bed mesh loaded, no probe; 2026-11-29 17:10 MST: liss_pretzel_l: Pyrce007's Lissajous Pretzel at the 184.8 span with each post one tube tall, the inlet post one level up, tracks moved clear of the freed tower halves; 2026-11-29 16:46 MST: plinko_out_ext: the solid block under the trough replaced by a 45 deg keel on a web, re-sliced, 1 h 29 min, 41.3 g; 2026-11-29 16:39 MST: plinko_out_ext sliced in Hyper PLA+ blue, 1 h 27 min, opened in the OrcaSlicer preview; 2026-11-29 16:32 MST: one folder per piece made so far, files moved into them; new two-post pieces 184.8 between posts, 1 mm longer; plinko_out_ext: outlet extension for the plinko, one tube tall, posts 112.8 apart; 2026-11-28 16:50 MST: plinko_2tube_tubes plate: 8 mm brim on the plinko, 5 mm on the tubes, per-object in an Orca project; 16:18 MST: plinko_2out_v2_2tube at 45 deg with three tube_3_v2, brims on all, sliced; 11:13 MST: plinko_2out_v2, all three heights: the two corners beside the inlet removed, side walls funnel out at 45 deg; 1tube trees lean at 45 deg; all re-sliced; 10:59 MST: plinko_2out_v2_1tube and _2tube: the same plinko with the inlet on one or two tubes, sliced; 09:56 MST: plinko_2out_v2: inlet on three tubes 183.8 from the outlets, outlets 72 apart, sliced in Hyper PLA+ blue; 2026-11-26 00:45 MST: Epitrochoid 3 tubes tall, 4 loops, Orca tree supports, exit window needs no tree; 2026-11-25 11:34 MST: keel_v4 anchored; 09:56 MST: keel_v3 plug 25.75 / 21.6; 09:55 MST: 45 deg keel, tall trees dropped, top post reworked)

Marbleworks-compatible marble run pieces for the SV06 ACE: the Pyrce007
Marbleworks Marble Mazes set, the 1 to 4 pitch tubes designed here, and
generated pieces (buckets, racing finish, peg trays, cascade, merges).
Units are mm, z up.

## License
The generated pieces, tubes and scripts are Apache-2.0 (root `LICENSE`). The Pyrce007 pieces in `stl/marbleworks/` and `ref/marbleworks/` are [Marbleworks Marble Mazes by Pyrce007](https://www.thingiverse.com/thing:4202442), CC BY (`ref/marbleworks/LICENSE.txt`), renamed only. `twopost_1loop_l/twopost_1loop_l.stl`, `clicky_5_half_l/clicky_5_half_l.stl` and `liss_pretzel_l/liss_pretzel_l.stl` are remixes of his `twopost_1loop`, `clicky_5_half` and `liss_pretzel`: they stay CC BY with credit to Pyrce007, and the changes made by `src/refit.py` and `src/trim.py` are Apache-2.0. The `epitrochoid/Epitrochoid_*` files are remixes of his `epi_725` (Epitrochoid 7-2-5): CC BY with credit to Pyrce007; the changes (refit, trees, keel, top post) are Apache-2.0.

## Layout

| folder | contents |
|---|---|
| `stl/marbleworks/` | Pyrce007 pieces, renamed (43) |
| `stl/tubes/` | `tube_1` .. `tube_4`, straight tubes 1 to 4 pitches tall |
| `stl/custom/` | generated pieces not made yet, printable |
| `preview/` | their cut-aways and marble spheres for viewing only, do not print |
| `ref/marbleworks/` | Pyrce007 README, LICENSE, images, `names.md` (short name to original name) |
| `ref/catalog.png` | picture sheet of every piece with name and file name (`python src/catalog.py`) |
| `src/` | generator and import scripts |
| `config/` | `project.json` (folders, tube names, span variants, refit pieces), `marbleworks_names.json` |

Each piece made so far has a folder of its own (2026-11-29; `pieces` in `config/project.json`, read by `piece_dir`,
`prev_dir` and `stl_path` in `src/project.py`): its printable STLs, a `preview/` subfolder (viewing only, do not print),
`slice/` presets where it has them, and its G-code (local, git-ignored). The generators write there. File names in the
notes below are in the piece's folder.

| folder | piece |
|---|---|
| `fit_ladder/` | plug fit ladders and `fit_ladder_step.py` |
| `tubes/` | `tube_1_v2` .. `tube_4_v2`, the first tubes (`tube_single` .. `tube_quad`, `tubes_plate`) and the tube plates |
| `bucket_side2/` | side bucket rev 3 |
| `twopost_1loop_l/` | two posts, one loop, long span |
| `clicky_5_half_l/` | clicky ramp, long span |
| `cascade_l/` | switchback cascade, long span |
| `liss_pretzel_l/` | Lissajous Pretzel, long span, one-tube posts |
| `epitrochoid/` | every `Epitrochoid_*` mesh and its slices |
| `plinko/` | `plinko_2out_v2` on three, two and one tubes, `plinko_out_ext`, their slice presets |

## Environment and builds

```bash
conda activate 3d-print-models                 # python 3.12, manifold3d, trimesh, matplotlib, scipy
python src/build.py                            # all generated pieces (about 5 s)
python src/build.py pieces                     # one script: stand | bucket_v2 | pieces | tubes | refit | cascade
python src/import_parts.py ZIP1 ZIP2           # re-import the Marbleworks zips and tubes (--force to overwrite)
```

## Connector and marble

Generated pieces use the fit-ladder connector (`connector` in `config/project.json`):

| part | size [mm] |
|---|---|
| post OD | 29.6 |
| socket bore | 25.6 |
| plug | split ring, OD 25.75 (fit-ladder step 1.5), bore 21.6, 11 long, 12.8 slot facing +x, the two top corners of the slot rounded r 2 (`plug_slot_r`) |
| shoulder | 45 deg, 2 mm, bore 25.6 to 21.6 |

Rule (Aaron, 2026-11-23): every plug keeps its split-ring gap, and the two corners at the very top
of the gap (where each ring end meets the plug top) are rounded; never one without both.
`src/rounds.py` makes the gap cut; `parts.add_plug`, `stand.post` (the buckets) and
`cascade.plug_open` all use it, so every generated piece gets it.

Fit-ladder steps 1/2/3 are plug OD 25.7/25.8/25.9. Change `plug_od` and
rebuild to switch. Marble diameter is 14.5 (`marble`); channels, windows and
the finish-lane place spacing scale with it.

## Generated pieces

| file | script | piece |
|---|---|---|
| `bucket_ring` | `stand.py` | post in the middle, round trough all around |
| `bucket_side` | `stand.py` | post at one end, 100 x 90 rounded bucket |
| `bucket_kid` | `stand.py` | smaller 74 x 66 side bucket |
| `bucket_side2` | `bucket_v2.py` | side bucket rev 3, 200 x 118 x 58.3: 145.4 mm cavity (`--w`; 130 gives the 184.6 mm length printed 2026-11-14), post one tube pitch tall (`--post_h`); marbles drop onto a concave curve in the post (`--fil_rise`) that runs flat into a floor falling 6 mm away from the post (`--tilt`); slot open from the floor to the shoulder, 25.6 wide at the post and 30 at the bucket wall, never narrower than the bore; far-end bottom radius 45 (`--r_end`); beaded rim with lip, flared base, rim flat at the post top within 5 mm of the post, ramping up to 50 over 30 mm (`ramp_gap`, `ramp_len`) |
| `finish_raised` | `pieces.py` | racing finish lane, 10 places, raised labels |
| `finish_inset` | `pieces.py` | racing finish lane, inset labels |
| `plinko_1out` | `pieces.py` | peg tray, one outlet to a receiver post |
| `plinko_2out` | `pieces.py` | peg tray, two outlets to two receiver posts |
| `cascade` | `pieces.py` | three stacked switchback ramps |
| `merge_y` | `pieces.py` | two emit posts merging into one receiver |
| `merge_opp` | `pieces.py` | two emit posts on opposite sides of one receiver |
| `tube_1_v2` .. `tube_4_v2` | `tubes.py` | straight tubes 1 to 4 pitches tall (47.3 mm, `tube_pitch`) with the fit-ladder plug; the old `stl/tubes` have a 25.4 plug |
| `twopost_1loop_l` | `refit.py` | Pyrce007 `twopost_1loop` refit to the long span: posts 185.8 apart, 216.8 x 95 x 105.6, both posts two levels (94.6) plus the plug |
| `clicky_5_half_l` | `refit.py` | Pyrce007 `clicky_5_half` refit to the long span: posts 185.8 apart, 216.8 x 31 x 105.6, upper post one level up, ramp about 19.5 deg (15 as imported); 45 deg keel 5 mm deep under the ramp, cone ceiling over the raised post's socket, pointed top on the lower ramp opening, upper exit opening cut back to 45 deg with its slot open to the top, so only the raised post needs support |
| `liss_pretzel_l` | `refit.py`, `trim.py` | Pyrce007 `liss_pretzel` refit to the fit span: posts 184.8 apart, 160.9 x 162.4 x 105.6 with the posts on the diagonal (215.8 x 115.8 along and across them), each post one tube tall: inlet post one level up (47.3 to 94.6), outlet post on the ground; see "Lissajous Pretzel" below (config `refit.clear`) |
| `cascade_l` | `cascade.py` | switchback cascade on 183.8 mm post spacing (the clicky span less 2 mm), 213.4 x 29.6 x 152.9: raised post two pitches up (bottom 94.6), low post on the bed, three ramps stacked in one plane at 5.4 deg with 31.5 mm floor-to-floor drops through holes open to the front; a back plate on the bed carries each ramp on a 45 deg shelf; raised socket under a 45 deg cone; both windows 17 wide, open to the top through the shoulder and a C plug (config `cascade`) |
| `plinko_2out_v2` | `plinko2.py` | peg board, inlet on three tubes 183.8 from the midpoint of two outlets 72 apart (the clicky span), 213.4 x 101.6 x 200.2; see "Plinko" below (config `plinko2`) |
| `plinko_2out_v2_1tube` | `plinko2.py` | the same plinko with the inlet on one tube, tray 17.7 deg, 213.4 x 101.6 x 105.6 (`--levels 1`) |
| `plinko_2out_v2_2tube` | `plinko2.py` | the same plinko with the inlet on two tubes, tray 32.0 deg, 213.4 x 101.6 x 152.9 (`--levels 2`) |
| `plinko_out_ext` | `plinko_ext.py` | outlet extension for `plinko_2out_v2`, one tube tall: goes under one plinko outlet and carries it 112.8 further out, so the other outlet and this piece's outlet are 184.8 apart, 142.4 x 31.1 x 58.3; see "Plinko" below (config `plinko_ext`) |

Last build (2026-11-13 10:50 MST): all 11 watertight, one body each.
`bucket_side2` and `tube_*_v2` rebuilt 2026-11-13 17:14 MST: watertight, one body each, plug 25.75 / 21.6, socket 25.6.
`bucket_side2` rev 3 built 2026-11-14 20:46 MST: watertight, one body, 311 cm3. The staged
`bucket_side2_short_*` G-code below is the rev 2 bucket.
`bucket_side2` lengthened to 200 mm (cavity 145.4, same 6 mm floor fall, now about 4 deg) and rebuilt 2026-11-14 22:10 MST:
watertight, one body, 336 cm3. With the 5 mm brim it spans 5 to 215 mm on the bed, 5 mm past the
probed area (10 to 210 mm) at each end; Aaron chose that over 190 mm. Every `bucket_side2_rev3_*`
G-code below is the 184.6 mm bucket. A plate of the 200 mm bucket plus three `tube_3_v2` sliced to
5 h 36 min (5 h 53 min with margin) in the scratchpad; layout not checked, not staged, not sent.
`twopost_1loop_l` and `clicky_5_half_l` built 2026-11-15 11:59 MST after Aaron approved preview
images, rebuilt 12:32 MST at the remeasured span (185.8, was 184.5) with the leftover source plug
slots under the new shoulders filled (Aaron: "fill it, no tree"): watertight, one body each
(94.4 and 37.8 cm3), sockets 25.6 for 16 mm, plugs 25.75 / 21.6.
Both are 216.8 mm long, so each goes on the bed turned 45 deg (168.5 and 162.4 mm square), one per
plate; the two cannot share a plate with a brim.
`clicky_5_half_l` rebuilt 2026-11-15 13:02 MST with the support-free options (Aaron: "add the clicky
ramp 45 deg keel so I can see"; the ceiling and the two window changes were added to clear the trees
he pointed at inside the posts): watertight, one body, 46.8 cm3. Checked against the previous mesh:
the channel floor, the inlet floor and everything else seen from above are unchanged except at the
two openings; the keel ridge is 5.15 mm under the old underside and at least 16.5 mm off the bed;
2.2 mm of inlet floor is left over the cone at its thinnest. `twopost_1loop_l` is unchanged.
`cascade_l` built 2026-11-17 16:30 MST: watertight, one body, 183.7 cm3. Every downward face is
45 deg or steeper except the raised post's bottom ring, and a 0.2 mm layer check finds nothing else
starting in the air.
All pieces rebuilt 2026-11-24 00:00 MST with the gap top corners rounded (r 2): every STL in
`stl/custom` watertight, one body each; each changed only by about 4.14 mm3 per plug (6.29 on the
`cascade_l` open-slot plug). Every G-code staged before this has square gap corners.
`plinko_*` (234 to 237 mm) and `merge_opp` (240 mm) are longer than the
220 mm bed side and need a diagonal placement; `finish_*` is 217 mm.

## Printed

2026-11-13 17:14 MST: `bucket_side2_tubes_1x2_2x2_PLA_0.20mm_4h29m.gcode`, `bucket_side2` plus two
`tube_1_v2` and two `tube_2_v2` on one plate, black PLA. Sliced with
`cli_slice/slice.sh relief` plus the fit_ladder_1p5 wall settings (Classic, 2
loops, outer line 0.35, X-Y hole compensation 0.1, walls 200/270 mm/s at
6000/8000) and its infill and shells (10%, 3 top, 3 bottom, gap fill nowhere),
Orca auto-arrange. Planner estimate 4 h 29 min, 137 g. That bucket has the
old 70 mm post (81 mm with the plug).

2026-11-13 20:54 MST: `bucket_side2_short_tubes_1x2_2x2_PLA_0.20mm_4h23m.gcode`, the same plate
and settings with the bucket post cut to one tube pitch (58.3 mm with the plug) and the
rim ramped down to the post top beside it. Staged, not sent.

2026-11-14 20:48 MST: `bucket_side2_rev3_PLA_0.20mm_2h43m.gcode`, the rev 3 bucket alone with the
settings of the 2026-11-13 plate (G-code config blocks identical). Planner estimate 2 h 35 min,
2 h 43 min with the 5% margin, 90.5 g, 291 layers. Staged, not sent.

2026-11-14 21:57 MST: `bucket_side2_rev3_tubes_3x3_PLA_0.20mm_5h40m.gcode`, the rev 3 bucket plus
three `tube_3_v2` (152.9 mm tall) on one plate, black PLA, same settings (G-code config block
identical to the bucket-alone slice), Orca auto-arrange: tubes in a row in front of the bucket,
2 mm apart. Planner estimate 5 h 24 min, 5 h 40 min with the 5% margin, 175.5 g, 764 layers.
Sent and started 21:55 MST at Aaron's request. Finished; Aaron reported 2026-11-15 that the bucket
and the triple tubes fit the real set well.

2026-11-15 13:04 MST: `twopost_1loop_l_PLA_0.20mm_8h06m.gcode` and
`clicky_5_half_l_PLA_0.20mm_1h56m.gcode`, one piece per plate at the 185.8 span, same wall, infill
and shell settings as the plates above, plus an 8 mm brim and slim tree supports from the bed only
(`tree_slim`, 150 mm/s), as Aaron asked. They replace the organic-tree loop (11 h 02 min, 189 g)
and the unkeeled clicky (3 h 01 min, 62.7 g) staged at 12:33, which were deleted.
Loop: threshold 40 deg, planner 7 h 43 min, 8 h 06 min with margin, 183.0 g (81 g of it support);
the inlet floor inside the first post is not reached by the slim trees, and trees still stand
inside both posts under the track (z 34 and 52).
Clicky with the keel: threshold 20 deg, planner 1 h 51 min, 1 h 56 min with margin, 38.8 g
(3.8 g of it support, all under the raised post, which starts 47.3 mm in the air). At 40 deg the
slicer also puts thin trees under the keel ridge (8.2 g of support, 2 h 13 min); the ridge runs at
19.5 deg, so a threshold of 20 or less leaves it alone. Only 0.4 cm2 of this piece's undersides lie
between 20 and 40 deg.
Slicing notes: each piece is sliced from a copy of the STL turned 45 deg about z, because the Orca
CLI `--rotate 45` sank the part halfway into the bed. A flat or sloped edge across an opening still
gets a tree (its first layer starts in the air); only a pointed top, closing from both sides at
45 deg, is left alone. Staged, not sent; untested on the printer.

2026-11-17 13:29 MST: `tubes_1x3_2x2_PLA_0.20mm_2h37m.gcode`, three `tube_1_v2` and two
`tube_2_v2` on one plate, same settings as the 2026-11-14 tube plate (config block identical),
Orca auto-arrange, 2 mm apart. Planner 2 h 30 min, 2 h 37 min with margin, 71.3 g, 528 layers.
Seven `tube_1_v2` instead slice to 2 h 46 min and 74.8 g. Staged, not sent.

2026-11-17 16:51 MST: `cascade_l_PLA_0.20mm_3h33m.gcode`, `cascade_l` alone turned 45 deg, same
settings as the `clicky_5_half_l` slice (slim trees from the bed, 8 mm brim) at threshold 40 deg,
with thin branches (`--tree-support-branch-diameter 2 --tree-support-wall-count 1`; Aaron asked for
thin, minimal trees). Planner 3 h 23 min, 3 h 33 min with margin, 96.7 g, 5.5 g of it support, one
tree, all under the raised post. It replaces the 5 mm branch slice (3 h 36 min, 7.0 g of support).
Staged, not sent.

2026-11-24 00:03 MST: `tubes_2x3_4x2_matte_PLA_0.20mm_4h50m.gcode`, two `tube_3_v2` and four
`tube_2_v2` (gap top corners rounded) on one plate, matte rainbow PLA. Presets rebuilt from the
2026-11-17 tube plate with `cli_slice/presets_from_gcode.py`; the config block differs from it only
in the filament name, colour and max volumetric speed (15 mm3/s for matte, was 18); temperatures
220 / 210, fan 80 to 100%. Orca auto-arrange: a 2 x 3 grid, 2 mm apart. Planner 4 h 36 min,
4 h 50 min with margin (Orca says 3 h 03 min), 135.0 g, 764 layers. Sent and started 2026-11-24 00:06 MST at Aaron's request.

## Plinko, two outlets (`plinko_2out_v2`)

Designed with Aaron 2026-11-28 (`src/plinko2.py`, config `plinko2`; replaces `plinko_2out`, which is 237 mm long and
was never printed). The inlet post stands on three `tube_1_v2` (its bottom 141.9 = 3 x 47.3); the two receiver posts
stand on the ground 72 apart, their midpoint 183.8 from the inlet (the clicky ramp spacing as corrected for
`cascade_l`; Aaron: "inlet to midpoint of both outlets is 183", the outlets considerably closer together). The tray
slope follows from that length: 43.0 deg, so its underside needs no tree (Orca supports only flatter than 30).

- Inlet: the marble lands on a floor tilted 30 deg toward the window (no flat spot). The window is open from that
  floor through the shoulder and a C plug (gap top corners rounded). At the marble it is 26.3 wide, its edges 5 mm
  further uphill than an 18 mm slot (`win_up`; Aaron: the post wall was closing around the ball at the exit); 16 mm
  above the sill a 45 deg top narrows it to the 18 mm slot, so the plug keeps a proper C. The tray end wall is flush
  with those edges and its two outer corners are rounded 8 mm (fingers and clothes). From those edges the side walls
  run out at 45 deg (`funnel`) and reach the full width 38.6 mm down the tray (2026-11-28 11:13 MST, Aaron: remove
  the two corners beside the inlet; they were empty floor 45 mm out on each side).
- Board: 90 wide, six rows of triangular pegs (1, 2, 1, 2, 1, 2), tips uphill, with wall deflectors on the
  second and third single-peg rows (the funnel does the first row's job; it clears that peg by 20.8). Pegs and walls are vertical, so clearances are horizontal gaps seen from above: the smallest is
  18.1 mm (marble 14.5). A divider from 163 mm down the tray splits the marbles into two 18 mm lanes that run
  straight into the receiver windows, which face up the tray and are open to the top through a C plug whose gap
  faces the tray. The divider walls stand on the bed.
- Checks (`python src/plinko2.py --png plinko/preview/plinko_2out_v2.png`): watertight, one body, 134.3 cm3,
  213.4 x 101.6 x 200.2; the only region that starts in the air (0.2 mm layer check) is the inlet post's bottom
  ring at 141.9 mm (173 mm2), which must stay clear to sit on a tube. Pictures: `plinko/preview/plinko_2out_v2.png`,
  `plinko/preview/plinko_2out_v2_inlet.png` (the inlet close-up is from the earlier, shorter layout; the inlet is the same).

```bash
python src/plinko2.py --png plinko/preview/plinko_2out_v2.png      # writes plinko/plinko_2out_v2.stl
```

Slice, 2026-11-28 11:13 MST: `plinko_2out_v2_hyperblue_PLA_0.20mm_5h55m.gcode`, Hyper PLA+ blue (220 / 220, 18 mm3/s,
fan 80 to 100%). Presets in `plinko/slice/plinko_2out_v2/`, rebuilt from the config block of the 2026-11-24 tube plate
(its plugs and sockets fit the set: Classic walls, outer line 0.35, X-Y hole compensation 0.1) plus
`overrides.json`: 3 walls, Orca organic tree from the bed only, threshold 30, branch diameter 8 (2) and diameter
angle 10 (5), no brim (the piece is 213.4 long on the 220 bed: the inlet and the receivers sit about 3.3 mm from
the left and right edges, about 7 mm past the probed area), z-hop 1.0 (0.4). One tree, under the inlet post, one
piece from the bed to the ring: about 55 mm across at the bed (Orca trims it at the bed's left edge), 26 mm at its
thinnest (85 mm up); knock-over index 8. Klipper planner 5 h 38 min, 5 h 55 min with margin, 161.2 g, 1001
layers. Opened in OrcaSlicer preview only; not sent. (Superseded and deleted: the 6 h 05 min slice with the
corners still on, and a 4 h 49 min slice of the earlier layout, outlets 183.8 apart on two tubes.)

```bash
python3 -I ../cli_slice/presets_from_gcode.py tubes/tubes_2x3_4x2_matte_PLA_0.20mm_4h50m.gcode \
    --outdir plinko/slice/plinko_2out_v2 --overrides plinko/slice/plinko_2out_v2/overrides.json
OPEN=0 bash ../cli_slice/slice.sh ../Marble_Run/plinko/slice/plinko_2out_v2 plinko/plinko_2out_v2.stl 0 plinko/slice/plinko_2out_v2/out
```

### Lower versions: inlet on one or two tubes

Added 2026-11-28 10:59 MST (Aaron: three tubes is too much; versions on one and two tubes, even if they need
trees). Same plan, inlet and outlets; the inlet stays 183.8 from the outlets' midpoint, so the tray is flatter.
Both watertight, one body; the only region starting in the air is the inlet post's bottom ring (173 mm2). Numbers
below are with the corners beside the inlet removed (11:13 MST).

| piece | tubes under the inlet | tray | size | volume | slice |
|---|---|---|---|---|---|
| `plinko_2out_v2_2tube` | 2 (94.6) | 32.0 deg | 213.4 x 101.6 x 152.9 | 120.7 cm3 | `..._2tube_hyperblue_PLA_0.20mm_4h34m.gcode` (presets `plinko/slice/plinko_2out_v2`), 125.7 g, 764 layers |
| `plinko_2out_v2_1tube` | 1 (47.3) | 17.7 deg | 213.4 x 101.6 x 105.6 | 111.2 cm3 | `..._1tube_hyperblue_PLA_0.20mm_7h20m.gcode` (presets `plinko/slice/plinko_2out_v2_1tube`), 172.0 g, 528 layers |

- Two tubes: the tray underside (32 deg) is just steeper than Orca's 30 deg threshold, so it gets no tree and
  will droop a little. One tree, under the inlet post: 42 mm across at the bed, 18 mm at its thinnest (59 mm up),
  knock-over index 16.
- One tube: the tray underside (17.7 deg) needs support everywhere. With the `plinko_2out_v2` tree settings the
  trees filled the space under the tray, including the triangle under its inlet end (16% of the support below the
  45 deg line from the tray's inlet end down to the bed; 229.6 g, 9 h 43 min). Aaron: "couldn't the trees run at
  45deg so pink is gone and blue stays". Presets `plinko/slice/plinko_2out_v2_1tube`: branch angle 45 (40), preferred
  branch angle 45 (25), diameter angle 5 (10). Now 6% of the support is below that line (the trunk beside the
  inlet tree and one trunk where the line meets the bed), 12 trunks 11 to 14 mm across up to about 50 mm tall,
  172.0 g, Klipper planner 6 h 59 min, 7 h 20 min with margin. Also tried: branch angle 60 with branch distance 2
  (5%, 171.2 g, about the same); before the corners came off, Orca's default branch sizes (2 and 5: 29 thinner
  trees, 13 h 19 min) and grid support (8 h 29 min, stepped underside, harder removal).

```bash
python src/plinko2.py --levels 2 --name plinko_2out_v2_2tube --png plinko/preview/plinko_2out_v2_2tube.png
python src/plinko2.py --levels 1 --name plinko_2out_v2_1tube --png plinko/preview/plinko_2out_v2_1tube.png
OPEN=0 bash ../cli_slice/slice.sh ../Marble_Run/plinko/slice/plinko_2out_v2 plinko/plinko_2out_v2_2tube.stl 0 plinko/slice/plinko_2out_v2/out_2tube
python3 -I ../cli_slice/presets_from_gcode.py tubes/tubes_2x3_4x2_matte_PLA_0.20mm_4h50m.gcode \
    --outdir plinko/slice/plinko_2out_v2_1tube --overrides plinko/slice/plinko_2out_v2_1tube/overrides.json
OPEN=0 bash ../cli_slice/slice.sh ../Marble_Run/plinko/slice/plinko_2out_v2_1tube plinko/plinko_2out_v2_1tube.stl 0 plinko/slice/plinko_2out_v2_1tube/out
```

### Plate: two-tube plinko with three `tube_3_v2`, brims on all

Added 2026-11-28 16:18 MST (Aaron: slice `plinko_2out_v2_2tube` with three three-tall tubes around it, with brims,
and "add a brim to the piece too"). The plinko stands on only two thin post rings and the divider wall (plus the tree
under the inlet), so it gets a brim as well; lying straight it is 213.4 long and a brim does not fit on the 220
bed, so `src/plate.py` (config `plates`, `plinko_2tube_tubes`) turns it 45 deg (185 x 185, centred), puts two tubes
in the front-right corner (161, 28 and 192, 59) and one in the back-left (36, 184), and checks that every
footprint plus its brim, and the inlet tree (a 24 mm circle), stays 8 mm inside the bed and 3 mm from the
others (closest pair 4.2 mm, the two front-right tubes). It writes the placed STLs to `plinko/slice/plinko_2tube_tubes/stl/`
and has OrcaSlicer make them into a project, `plinko/slice/plinko_2tube_tubes/plinko_2tube_tubes.3mf` (License field
Apache-2.0), without moving them; an item's `settings` are set on its object there.

Brims (16:50 MST, Aaron chose 8 mm on the plinko and 5 on the tubes): outer only, no gap. The tubes keep 5 mm, as on
the tube plates that printed (three `tube_3_v2` on 2026-11-14, finished and fit); the plinko gets 8 mm, like the
clicky, loop and cascade slices, since it stands on less (two thin post rings and the divider wall, the tree at the
other end). Orca has one brim width per plate, so 8 mm is a per-object setting in the project.

Slice: `plinko_2out_v2_2tube_tubes_3x3_hyperblue_PLA_0.20mm_7h40m.gcode`, presets `plinko/slice/plinko_2tube_tubes`
(`plinko/slice/plinko_2out_v2` with an outer brim, 5 mm, no gap). Every object sits where the layout puts it; measured on
the first layer the brim reaches 7.6 to 7.7 mm from both receiver posts and the divider wall and 4.6 mm from each
tube (to the line centres). One tree, under the inlet post. Klipper planner 7 h 18 min, 7 h 40 min with margin
(Orca says 5 h 40 min), 211.5 g, 764 layers. Opened in OrcaSlicer preview only; not sent. (Replaces the 16:18 slice
with 5 mm on everything, deleted.)

```bash
python src/plate.py --plate plinko_2tube_tubes                 # placed STLs and the Orca project
python3 -I ../cli_slice/presets_from_gcode.py tubes/tubes_2x3_4x2_matte_PLA_0.20mm_4h50m.gcode \
    --outdir plinko/slice/plinko_2tube_tubes --overrides plinko/slice/plinko_2tube_tubes/overrides.json
OPEN=0 bash ../cli_slice/slice.sh ../Marble_Run/plinko/slice/plinko_2tube_tubes \
    plinko/slice/plinko_2tube_tubes/plinko_2tube_tubes.3mf 0 plinko/slice/plinko_2tube_tubes/out --arrange 0
```

### Outlet extension (`plinko_out_ext`)

Added 2026-11-29 16:32 MST (Aaron: a piece one tube tall, long enough that one outlet of the plinko and the outlet of this piece
are the normal piece distance apart, the new one; `src/plinko_ext.py`, config `plinko_ext`). The plinko's outlets are
72 apart, so no normal piece joins the two towers under them. This piece goes under one outlet and carries it 112.8
further out: 184.8 (`spans.long.fit`) less 72. Pointing straight away from the other outlet, its outlet is 184.8 from
that one. A single `tube_1_v2` under the other outlet keeps the plinko level, and the plinko's inlet stands one tube
higher.

- Two posts on the bed 112.8 apart, each one tube tall (47.3, 58.3 with the plug), 142.4 x 31.1 x 58.3 overall. The
  inlet post's plug goes into the plinko receiver's socket. The inlet is the plinko's (floor tilted 30 deg,
  window 26.3 wide at the marble, C plug with its gap toward the trough, gap top corners rounded), its sill 26 above
  the bed (24 on the plinko) for more fall.
- Trough: floor from 24.8 at the inlet post to 17.0 at the outlet post (the cascade's sill, above the 11 mm plug in
  the socket), 5.4 deg, the slope of the cascade ramps. The lane is 26.3 wide at the inlet and narrows evenly to the
  18 mm outlet window; walls 18 high.
- Under the floor (2026-11-29 16:46 MST; Aaron, on the first slice, which had a solid block there: "a lot of hollow filled space
  below the ramp. Minimize it without needing trees"): a 45 deg keel on a 2.4 mm web (`web`) that stands on the bed.
  The keel falls at 45 deg from the foot of each outer wall face to the web, so the trough is a Y in section; the web
  is 3.8 mm tall at the outlet post and 8.2 at the inlet post. Every layer grows from the one below.
- Checks: watertight, one body, 56.7 cm3 (83.9 with the block); nothing starts in the air (0.2 mm layer check) and
  nothing underneath is flatter than 45 deg (the keel faces are 45.1), so it needs no support.
- Picture with the measurements, on `plinko_2out_v2_2tube`: `plinko/preview/plinko_out_ext.png`.

```bash
python src/plinko_ext.py --png plinko/preview/plinko_out_ext.png     # writes plinko/plinko_out_ext.stl
```

Slice, 2026-11-29 16:46 MST: `plinko_out_ext_hyperblue_PLA_0.20mm_1h29m.gcode`, Hyper PLA+ blue (220 / 220, 18 mm3/s, fan 80 to
100%; Aaron: "keep it BLUE HyperPLA+"). Presets `plinko/slice/plinko_out_ext`: the `plinko_2out_v2` presets with
supports off and an outer brim, 5 mm, no gap, as on the tube plates that printed (3 walls, 10% adaptive cubic,
z-hop 1.0). Lying straight in the middle of the bed: the part covers x 39 to 181, y 95 to 125, the brim x 35 to 185,
y 90 to 130. No support in the G-code; its one bridge is the 2 mm tip of the socket cone under the inlet floor
(z 29). Klipper planner 1 h 25 min, 1 h 29 min with margin (Orca says 1 h 11 min), 41.3 g, 291 layers. Opened in
the OrcaSlicer preview; sent and started 2026-11-29 19:47 MST at Aaron's request ("send it to the printer. No need
to calibrate the bed.") as `plinko_out_ext_hyperblue_PLA_0.20mm_1h29m_noprobe.gcode`: the same file with the
`START_PRINT` line replaced by `CLEAR_PAUSE`, `CLEAN_NOZZLE`, `BED_MESH_PROFILE LOAD=default`, so the saved 5 x 5
mesh is loaded and the bed is not probed.

The keel took a third off the volume but little off the print: the 16:39 slice with the solid block (deleted) was
44.3 g and 1 h 27 min. The block was 10% infill, and the keel's sloped faces are walls; about 70% of the filament
in this slice is walls and about 6% sparse infill.

```bash
python3 -I ../cli_slice/presets_from_gcode.py tubes/tubes_2x3_4x2_matte_PLA_0.20mm_4h50m.gcode \
    --outdir plinko/slice/plinko_out_ext --overrides plinko/slice/plinko_out_ext/overrides.json
OPEN=0 bash ../cli_slice/slice.sh ../Marble_Run/plinko/slice/plinko_out_ext plinko/plinko_out_ext.stl 0 plinko/slice/plinko_out_ext/out
```

## Lissajous Pretzel, one-tube posts (`liss_pretzel_l`)

Added 2026-11-29 17:10 MST (Aaron: "lissajous pretzel but with only onetube tall in on left and right, but the whole
thing twotube tall"). Pyrce007's `liss_pretzel` has one track: in at the top of one post, round the pretzel, out low on
the other. Both of its posts are two levels tall. Here the inlet post keeps only its upper level (bottom at 47.3, it
stands on a tube) and the outlet post only its lower level, so the tube under the inlet and the place over the outlet
are free for other pieces. Refit by `src/refit.py` like the loop and the clicky (47.3 pitch, 25.6 sockets, fit-ladder
plugs), at the fit span 184.8 (134.0 as imported). Picture: `liss_pretzel_l/preview/liss_pretzel_l.png`.

- Taking a level off a post (`src_levels` on a post in `refit.pieces`, `src/trim.py`, config `refit.clear`): in the
  source each track is fused to the post half that goes, the low track to the inlet post's lower tube and the high
  track to the outlet post's upper tube. Its channel comes right to the post's outer surface there (15.52 and 15.54
  from the axis), so the post wall was the track's wall. The track is pushed 2.7 mm off the tower axis (in full within
  40 mm, fading out by 100 mm, and over 3.3 to 15 mm of height toward the kept half), everything within 18.3 of the
  axis is removed over the freed half, and the track wall is rebuilt on the cylinder from 16.2 to 18.4 over the
  footprint the track had on the post (about 13.5 x 13 mm). That wall runs on as a curtain to the kept half, where a
  45 deg bracket ties it to the post: 2.3 mm up to the inlet post's bottom ring, 17.5 mm up from the outlet post's top
  beside its plug. Its free lower edge under the inlet post climbs at 45 deg in 0.55 mm steps.
- Inlet socket: 25.6 for 16 mm under a 45 deg cone. The landing floor sits lower than the cone's point, so the cone is
  kept only where it stays under the floor (`"ceiling": "part"`); the floor's old underside is left over about 8 mm in
  the middle. Window, landing floor and outlet window are the source's. Plug gaps face the windows.
- Checks: watertight, one body, 92.2 cm3. Nothing lies within 16.15 mm of either freed tower axis (a tube is 14.8, a
  refit post 15.5), and the kept half of each post is unchanged from the source. Layer check every 0.1 mm: no island; the
  inlet post's bottom ring starts at 47.3 tied to the low track on one side only, so it still wants a tree. Area flatter
  than 45 deg: 16,900 mm2, the round track undersides, so it needs slicer supports like `twopost_1loop_l`. It stands
  on the bed only on the outlet post's ring. Fits the bed as built (162 x 161).
- Floor line, inlet window to outlet window: 611 mm, 51.4 mm of drop, 4.8 deg on average; the flattest 30 mm runs at
  2.1 deg, the first 90 mm at about 2.5 and the last 60 mm at about 2.6. The stretch to 184.8 made the track longer:
  at 134.0 the same heights give 463 mm, 6.3 deg on average and 3.7 at the flattest. Not sliced, not printed.

```bash
python src/refit.py --pieces liss_pretzel --png      # liss_pretzel_l/liss_pretzel_l.stl and preview/liss_pretzel_l.png
```

## Epitrochoid (`epi_725` remix)

Pyrce007's Epitrochoid 7-2-5 refit to the 47.3 mm pitch, with designed-in trees, then reworked for
printing (Aaron, 2026-11-25). One solid, 193 x 194 x 247.5 mm. The plug top is exactly five
`tube_1_v2` pitches plus the plug (shoulder 236.5 = 5 x 47.3, plug 11), so it lines up with a stack
of five single tubes. Its plug is the current fit-ladder plug (25.75 OD, 21.6 ID, 11 tall, as on the
v2 tubes; replaced the Nov 8 25.36 / 19.96 plug 2026-11-25 09:56 MST); the post's funnel bore under it is kept and
only its last 1 mm is opened to 21.6.

| file in `epitrochoid/` | what |
|---|---|
| `Epitrochoid_refit_47p3.stl` | the refit without trees (2026-11-08) |
| `Epitrochoid_supports_only.stl` | the designed-in trees alone (37 bodies, 68 cm3; from the 2026-11-08 build) |
| `Epitrochoid_plain.stl` | the refit with the reworked top post and exit window, no keel or trees (for slicer supports) |
| `Epitrochoid_3tube.stl` | **print this one**: 3 tubes tall (152.9 mm), 4 loops, slicer tree supports |

`Epitrochoid_3tube.stl` (`src/epi_top.py --plain`, then `src/epi_short.py`; config `epi_top`, `epi_short`;
Aaron 2026-11-26: 3 single tubes tall, 4 loops, a toy for a 4.5 year old, so a rough underside is
fine but no trees that fall over):
- The track is one loop repeated: turned -102.85 deg about the post and raised 29.275 mm, every loop
  lies on the one above (measured by matching the piece to itself between Z 60 and 100: median 0.36,
  max 1.2 mm; 7-2-5 gives 720 / 7 = 102.86 deg). Three loops are cut out at Z 80 and the two parts
  joined, the lower one turned to meet the upper (the upper holds the fine exit-window work). The
  last 6.8 mm come out of Z 17 to 95 by scaling z there by 0.913 (the channel is 8.7% lower inside
  there, about 18.4 mm for a 14.5 mm marble); socket, exit window and plug keep their sizes. Plug top
  152.9 = 3 x 47.3 + 11.
- Exit window (in `src/epi_top.py`, also in the 5-tube pieces): nothing that needs a tree. The ramp
  under the landing floor is cut 0.1 mm into the bore so the 0.04 mm ledge at Z 206 is gone; the gap
  between the landing floor and that ramp (the floor was only about 14 deg there) is filled, so the
  floor's underside is the 45 deg ramp; a bracket under the flat start of the track outside the
  window has a 45 deg underside rising from the post wall. The opening itself is unchanged.
- Checks: watertight before writing (a dozen hairline faces under 0.06 mm2 at the bracket top
  after rounding to float32; the piece loads as a valid solid with an exact vertex merge).

```bash
python src/epi_top.py --plain --src epitrochoid/Epitrochoid_refit_47p3.stl --out epitrochoid/Epitrochoid_plain.stl   # about 1 min
python src/epi_short.py                                                                                             # writes epitrochoid/Epitrochoid_3tube.stl
```

Slice, 2026-11-26 00:25 MST: `epitrochoid_3tube_hyperred_PLA_0.28mm_6h55m.gcode`, Hyper PLA+ red
(220 / 220, 18 mm3/s, fan 80 to 100%), stock `0.20mm Standard @Sovol SV06 ACE` with layer height
0.28, Orca supports on: Tree (auto), hybrid style, threshold 10 deg, hollow base, independent support
layer height on (Aaron asked for it back), z-hop 1.0 (was 0.4), avoid crossing walls. Planner 6 h 55
min with margin, 187.1 g, 914 layers. The tallest unbraced support column scores 16 on a knock-over
index (1000 L / d^3, L the height above a level, d its filled diameter) where the v4 bed trees that
fell score 1,305. Sent and started 2026-11-26 00:36 MST at Aaron's request.

`Epitrochoid_keel_v5.stl` (git-ignored, never printed; `python src/epi_top.py` with config
`epi_keel.struts`): v4 plus a thin fin under each keel ridge with 45 deg arches between 57 struts
(`src/epi_struts.py`) landing on lower outer walls or the bed, and tapered sleeves on every
freestanding column over 25 mm (bed trees and struts). It halves the area flatter than 45 deg, but
the struts on the walls stay about 4 mm thick (no room to widen them beside the track) and still
score about 1,000 on the knock-over index, so it was set aside for slicer supports.

`Epitrochoid_keel_v4.stl` (superseded, git-ignored; commit 661a57b) (`src/epi_keel.py`, then `src/epi_top.py`; config `epi_keel`, `epi_top`):

`Epitrochoid_keel_v4.stl` (`src/epi_keel.py`, then `src/epi_top.py`; config `epi_keel`, `epi_top`):
- 45 deg V keel under every track underside, like `clicky_5_half_l`, followed layer by layer where the
  track passes over itself, never within 16.5 mm of the layer below (marble 14.5 + 2).
- No keel starts in midair. Every keel bottom is raised where needed until it climbs, by at least
  0.02 mm per mm, from an anchor: the bed, a kept tree, the post, or track with no keel under it. The
  flood that does this runs over exactly the squares the keel mesh is built from.
- The keel is joined to the post (tube). Its inner edge runs 1.4 mm into the post wall. Within 6 mm of
  the wall, the keel bottom falls at 45 deg straight in to it, so the lowest ridge grows out of the
  post from about Z 10 (at most 14.7 mm under the old underside there).
- Trees: the 12 bed trees no taller than 117.5 mm (one turn, against shaking) and the 20 short struts
  between turns are kept; the five tall bed trees (147 to 210 mm) are gone.
- Top post: current plug (25.75 / 21.6); its gap faces the exit window with the window's own side faces (+-49 deg) carried
  straight up through the shoulder and plug, top corners rounded r 2; the midair cone under the landing
  floor is now a 45 deg underside rising from the exit-side wall (Z 196.2) to the back wall; a web
  fills the slit between the right-hand track wall and the window edge, flat at the shoulder top and
  falling 45 deg along the wall.
- Checks: watertight, one body, **0 islands starting in the air** (slices every 0.2 mm, Z 0 to 247.5);
  area flatter than 45 deg 6,569 mm2 (17,661 with the full trees).

```bash
python src/epi_top.py          # wrote Epitrochoid_keel_v4.stl (now writes v5; drop "struts" from epi_keel for v4)
```
Superseded and git-ignored: `Epitrochoid_refit_with_supports.stl` (47p3 + every tree, 2026-11-08),
`Epitrochoid_refit_with_supports_v2.stl` (that with the top-post changes, no keel; set `"keel": false`
in `epi_top` to rebuild it from the first) and `Epitrochoid_keel_v3.stl` (commit ffd6530).

v3 failed on the printer, 2026-11-25 about 11:00 MST: spaghetti from layer 75 (Z 15). Its keel was
masked 0.7 mm short of the post. The lowest point of its ridge (Z 13.65, beside the post) had nothing
under it, and every bump along the ridge (it climbs only about 5 deg with the track) started a new
island: 323 in all. The island check had reported them before slicing.

Slice, 2026-11-25 11:28 MST: `epitrochoid_keel_v4_matte_PLA_0.20mm_12h27m.gcode`, stock
`0.20mm Standard @Sovol SV06 ACE` with Orca supports off, matte rainbow PLA (220 / 210, 15 mm3/s,
fan 80 to 100%). Planner 11 h 52 min, 12 h 27 min with margin (Orca 9 h 37 min), 277.8 g, 1237
layers. Sent and started by Aaron 2026-11-25 about 11:30 MST.

v4 on the printer, 2026-11-25, cancelled 20:04 MST at layer 405 of 1237: its keel bottom climbed at
only 1 deg from its anchors, so each layer reached up to 10 mm into the air and hung loops of
filament. Strings collected on the tops of the 4.8 mm bed trees, and the nozzle (z-hop 0.4) knocked
three of them over (they stood 68 to 110 mm unbraced). With no trees under it, the track above them
could not be printed. A partial clog from hours paused hot also made the extruder slip, so the
runout switch tripped five times. Aaron cleared it with the needle and a cold pull.

## Naming

Short `snake_case` names, family first (`hypo_`, `liss_`, `cycloid_`,
`split_`, `bucket_`, `plinko_`, `merge_`), then what sets the piece apart.
Two-post pieces will get a span suffix: `_s` (short) and `_l` (long), for
example `merge_y_s.stl`, `merge_y_l.stl`.

## Span variants

Two versions of each two-post piece, from measurements of the physical set
(raw readings in `config/project.json`):

- short: 125.5 mm, socket inner wall to socket inner wall. Centre spacing not derived: which
  inner walls is unconfirmed.
- long: 156.2 mm gap between the outsides of the two sockets, remeasured by Aaron 2026-11-15
  12:30 MST (first reading 154.9, tape about 155). Centre spacing 185.8 mm: the gap plus a 29.6
  socket, which is the design diameter and has not been measured on the set.
- fit, the centre spacing new two-post pieces are built to (`spans.long.fit`): 184.8 mm from 2026-11-29. The printed
  `clicky_5_half_l` at 185.8 was about 2 mm too long (2026-11-17), so `cascade_l` and `plinko_2out_v2` were built at
  183.8; the printed plinko was a little too short (Aaron, 2026-11-29: make the pieces 1 mm longer from here on out).
  The `cascade_l` and plinko STLs are still the 183.8 ones that were printed.
- the set's plugs measure 25.4 mm.

The Pyrce007 pieces do not fit the set as imported: two-post pieces are 134.0 mm centre to
centre (232.1 for the out-and-back pieces and the clicky ramp), sockets are 27.0, plugs taper
from 27.0 to 26.6, and levels are 50 mm, against 25.6 / 25.75 and 47.3 here.

`src/refit.py` rebuilds an imported piece for the set (`refit` in `config/project.json`): the run
between the two posts is stretched or squeezed to the span with the posts left unchanged, heights
are scaled by 47.3 / 50, each socket gets a sleeve down to 25.6 for 16 mm with a 45 deg lead-out,
and the plugs are replaced by the fit-ladder plug. A source plug slot that ends in the wall is
closed with the post's own wall; one that opens into a window is left open to the top. Options in
the config take away the need for supports: `keel` (45 deg keel under the track between the
posts), `ceiling` (45 deg cone ceiling over a socket nothing passes through; the socket keeps its
16 mm), `gable` (a window top made into a 45 deg point) and `arch` (the shallow shoulders of a
round window top cut back to 45 deg). A post can also lose a level the source has (`src_levels`, see "Lissajous
Pretzel" above), and a piece can name the span value it is built to (`"span": "fit"`; the loop and the clicky stay
at `centre`, 185.8). Output is `<name>_l` in the piece's own folder.

Design goal (Aaron, 2026-11-15 13:46 MST): a piece should need support only on its higher, floating side,
under a post that starts in the air. `clicky_5_half_l` meets it; `twopost_1loop_l` does not yet.

## Attribution

`stl/marbleworks/` is "Marbleworks Marble Mazes" by Pyrce007,
https://www.thingiverse.com/thing:4202442, licensed CC BY. Files are renamed
only; `ref/marbleworks/names.md` maps each to its original name.
`twopost_1loop_l`, `clicky_5_half_l` and `liss_pretzel_l` (each in its own folder) are modified from those pieces by
`src/refit.py` (span, heights and connectors changed; for the pretzel a level taken off each post by `src/trim.py`),
same licence.
The `epitrochoid/Epitrochoid_*` files are modified from `epi_725` (refit, trees, keel, top post, loops removed), same licence.
