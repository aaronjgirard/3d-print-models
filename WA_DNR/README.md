# hhh survey relief model (WA DNR 3D survey, Columbia River valley)

Updated 2026-12-26 22:41 MST

## Citation and published files
The receivers are the deployed stations of the WA DNR Horse Heaven Hills 3D survey. Please cite: Girard, A. J., D. R. H. O'Connell, A. Stolzmann, L. Florea, J. Shragge, M. Oristaglio, C. Morgan, J. Turner, R. Beal, A. Bauer, and S. P. Reidel (submitted). An active- and passive-source nodal seismic dataset for CO2 sequestration site characterization in the Columbia River Basalts of south-central Washington, U.S.A. *Seismological Research Letters*.

The repo carries the model to print, `hhh_survey_dots0p9_vexag3_scale_latlon.stl`. The other STLs named below are not in the repo; rebuild them with the commands given, starting from `py_generators/make_print.py` (needs the source files listed under Source data). Model and scripts are Apache-2.0.

## Source data
From the survey project files of Girard et al. (submitted), not in this repo:
- DEM: `merged_dem_timeslice.tif` (3 m lidar, EPSG:32611, UTM 11N)
- Receivers: `receivers_post_plot_deployed.csv` (150 post-plot stations, lat/lon)

## hhh_survey_vexag3.stl, geometry from a fit of the STL to those files
- Horizontal: 1 mm = 29.42 m, no rotation. Model SW corner at E 268132, N 5092508 (UTM 11N); the model covers 5000 x 5590 m.
- Vertical: Z = 15 + (elev - 247.29 m) x 0.10196 mm/m. This is 3.000x exaggeration with a 15 mm base at the lowest ground (247.3 m), so the underside is at about 100 m elevation. The highest ground (442.4 m) is at 34.89 mm. Fit residual is 0.008 mm rms.
- Holes: 145 of the 150 stations. 1019, 1063, 1084, 1090 and 1148 are not on the model; none of them is in the 144-station with-data list. 1138 is on the model but not in that list.
- The 13 holes nearest the edges are 0.65 to 2.32 mm inside their true station positions.

## 0.7 mm dots (3x, raised dots)
- `hhh_survey_dots_vexag3_sealevel.stl`: underside = sea level (heights raised 10.214 mm). Thinnest 25.21 mm, tallest 45.10 mm terrain, 45.68 mm with dots.
- `hhh_survey_dots_vexag3.stl`: the 15 mm base of `hhh_survey_vexag3.stl` (underside about 100 m). Tallest 35.46 mm with dots.
- Dots: 0.7 mm wide, 1.2 mm above the highest terrain under each, at the positions in `dots_true.csv`. The 13 edge dots are at their true station positions; 1046, 1103, 1126 and 1149 are on the outline, so they are trimmed flush with the side wall.

## Scale text on the west wall
- `hhh_survey_dots_vexag3_scale.stl`: the 15 mm-base model with "1:29,420" (1 mm = 29.42 m) recessed 0.8 mm into the long west wall segment, Arial Bold, 7 mm cap height, z 4 to 11 mm, centered on the segment.

## 1.2 mm dots
0.7 mm dots snap off. This version has 1.2 mm dots, a width from the Kilauea dot width test (`../Kilauea/tests/dot_width_sweep`). The dots here are at least 7.3 mm apart, so wider dots never merge.
- `hhh_survey_dots1p2_vexag3.stl`: `stl_holes_to_dots.py py_generators/out/hhh_survey_vexag3.stl hhh_survey_dots1p2_vexag3.stl --dots dots_true.csv --dot_d 1.2`. The same command with `--dot_d 0.7` rebuilds `hhh_survey_dots_vexag3.stl` to within the hole-cap fill (about 33 mm3 differ, of 681,750 mm3). 145 dots, 1.2 mm above the highest terrain under each, edge dots trimmed flush (3.9 mm3). Tallest 35.51 mm.
- `hhh_survey_dots1p2_vexag3_scale.stl`: plus two centred lines on the long west wall segment, same font and 7 mm cap height as on the 0.7 mm model: "1:29,420" at z 14.5 to 21.5 mm over "VE 3×" at z 4 to 11 mm (`add_wall_text.py ... --side west --zc 18`, then `--zc 7.5`). Wall top 29.6 to 31 mm along the text.
- Slice: `../cli_slice` (style `relief`). 177 layers, 35.45 mm, 186.0 g, Klipper estimate 7h39m with margin.

## 0.9 mm dots, brown
Dots 0.9 mm wide, the Kilauea width. This is the version to print.
- `hhh_survey_dots0p9_vexag3.stl`: `stl_holes_to_dots.py py_generators/out/hhh_survey_vexag3.stl hhh_survey_dots0p9_vexag3.stl --dots dots_true.csv --dot_d 0.9`. 145 dots, 1.2 mm above the highest terrain under each, edge dots trimmed flush (1.6 mm3). Tallest 35.48 mm.
- `hhh_survey_dots0p9_vexag3_scale.stl`: same two west wall lines as the 1.2 mm version ("1:29,420" at `--zc 18`, "VE 3×" at `--zc 7.5`).
- `hhh_survey_dots0p9_vexag3_scale_latlon.stl`: the model to print. Plus the array center on the long south (front) wall, which runs from the SW corner 109.7 mm east. Same font, cap height and layout as the west wall: `45°58'28"N` at z 14.5 to 21.5 mm over `119°57'38"W` at z 4 to 11 mm (`add_wall_text.py ... --side south --zc 18`, then `--zc 7.5`). Wall top 22.4 to 26.0 mm along the text. The center is the midpoint of the receiver extent in `receivers_post_plot_deployed.csv` (45.974354 N, 119.960650 W, rounded to whole seconds, about 30 m); the 145 on-model stations give the same point, and the station mean is 0.1 km east (45°58'28.0"N 119°57'33.2"W).
- Slice: `FIL=filament_brown.json ../cli_slice/slice.sh relief ...`, so the relief settings with the PLA+ 2.0 preset named Brown (only name and colour differ from Olive Green). Adaptive cubic 15%, 177 layers, 186.2 g, Klipper estimate 7h44m with margin (Orca 6h32m).

## Scripts
- `add_wall_text.py IN.stl OUT.stl --text "1:29,420" [--side west --cap 7 --depth 0.8 --zc 7.5]`: cuts recessed text into the longest footprint edge facing that side, reading correctly from outside.
- `stl_holes_to_dots.py IN.stl OUT.stl --dots dots_true.csv [--raise_mm 10.2143] [--ve_from 3 --ve_to 3]`: fills the holes, rescales exaggeration, optionally raises the terrain, and adds the dots, working from the STL alone.

## End G-code (Orca, Sovol SV06 ACE with Klipper END_PRINT)
```
G90
G1 Z{min(max_layer_z + 20, max_print_height)} F600
G1 X0 Y{print_bed_max[1]} F6000
END_PRINT
```
