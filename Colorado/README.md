# Colorado relief (125 mm, VE 10x, four colours)

Updated 2026-12-26 22:41 MST

A relief of the whole state, 125 mm across the south line, with vertical exaggeration 10x, "COLORADO" recessed into the south wall, and four colours from filament swaps at set elevations: olive for the plains and the low western valleys, almond for the foothills, parks and mesas, brown for the high country, and white for the summits. Built by `make_colorado.py` from `config.json`; every number below comes from that config.

![oblique view from the south](colorado_125mm_10x_oblique.png)

## Geometry
- Outline: the state lines, 37 to 41 N and 102 02' 48" to 109 02' 48" W, in a Lambert conformal conic projection (standard parallels 37.5 and 40.5 N, central meridian 105.5467 W, NAD83). The north and south lines are parallels, so they curve as on a map (about 1.2 mm across the print) and the north line is 118.2 mm long, 5.5% shorter than the south line.
- Scale: 125 mm = 623 km along the south line, 1 mm = 4985 m (1:4,984,737). Footprint 125.0 x 90.2 mm.
- Surface: $z = 6 + 10 \cdot (h - 1000) / 4984.7 = 6 + 0.002006\,(h - 1000)$ mm for elevation $h$ in metres, over a flat bottom at $z = 0$. Nodes every 0.25 mm (1246 m on the ground), each a bilinear sample of the DEM smoothed to about that spacing. Elevations at the nodes inside the state run from 1024 m (the Arkansas River at the Kansas line) to 4120 m (the Mosquito Range by Mount Lincoln, 4356 m); the smoothing takes the summits down by a few hundred metres (Mount Elbert is 4401 m). The top of the print is 12.26 mm and the plains wall is 6.05 mm at its lowest.
- Name: "COLORADO", Arial Bold, 5 mm cap height (as on the 127 mm Rainier), 38.8 mm wide, recessed 0.8 mm into the south wall at z 1.7 to 6.7 mm, centred on the central meridian and bent to follow the wall's curve so the depth is the same along it. The text spans 106.63 to 104.46 W; the wall top along it is at least 8.40 mm (2199 m, west of Raton Pass), 1.70 mm above the letters.
- `colorado_125mm_10x.stl`: 361,434 triangles, one closed solid (genus 0), 88.7 cm3.

## Colours
Each band starts at the layer boundary nearest its elevation (0.25 mm first layer, then 0.20 mm, so one layer is about 100 m of elevation), and a `PAUSE` before that layer is the filament swap. Shares are of the map area; grams are the extrusion in each band before purging.

| band | from | z cut | first layer | share of map | filament |
|---|---|---|---|---|---|
| olive | base | 0 mm | 1 | 50.0% | 36.3 g |
| almond | 2000 m | 8.05 mm | 41 | 37.8% | 7.0 g |
| brown | 3000 m | 10.05 mm | 51 | 10.5% | 0.9 g |
| white | 3600 m | 11.25 mm | 57 | 1.7% | 0.03 g |

The snow line is at 3600 m (about 11,800 ft, just above treeline), so the white covers the crest of every main range. A snow line at 3800 m shows only as specks, because the nodes average the summits down. The almond tongue reaching east onto the plains is the Palmer Divide (Black Forest, above 2000 m), and the almond dot near the southeast corner is Mesa de Maya; both are real. The text lies wholly in the olive base band.

## Print
- `build_project.py` writes the OrcaSlicer project `colorado_125mm_10x.3mf`: the STL at the bed centre, the `../cli_slice/relief` settings (0.20 mm layers, 15% adaptive cubic, 5 mm brim, PLA+ 2.0 preset at 220/210 C first/other layers) laid over `../secret_drawers/project_settings_base.json`, and a colour change with the band's colour at the first layer of almond, brown and white. It slices the project with the Orca command line and checks the G-code: the `cli_slice` checks, the object at 110, 110, the layer lines Mainsail reads, and each swap right before its band's first layer. Then `../cli_slice/klipper_time.py` rewrites the time lines. Both 3MFs are git-ignored and rebuilt by the script.
- The slice: 61 layers, 12.25 mm, 44.2 g. Klipper estimate 2h49m with margin, plus the time at the three swaps. The G-code is not committed; the script writes it next to the STL.
- `colorado_125mm_10x_4color_PLAplus_0.20mm_sliced.3mf`: the same slice saved inside the project, to look at. Open it in OrcaSlicer, go to Preview and pick Filament in the legend's menu (top right of the 3D view). The bands show in their colours, with the swaps on the layer slider.
- How the swaps are written (OrcaSlicer 2.5.0): Orca writes no G-code of its own for a colour change on a single-extruder printer (that code is compiled out in its `GCode.cpp`), and writes the entry's text instead. So each entry's text is Orca's colour change tag, `M117 Load <band>` and `PAUSE` (`swap_gcode` in `config.json`), and the build stops if the G-code after a tag reads anything else. The Orca command line also rebuilds each preset from the system one plus the keys the project lists as changed, so the script lists every key of the style files; without that, the relief style's layer lines and end G-code are dropped.
- At each pause the screen shows "Load almond", "Load brown" or "Load white". Start the print with olive loaded. Unload, load that colour, extrude until it runs clean, pull the strand off the nozzle, then Resume in Mainsail. A `PAUSE` rather than a colour change (`M600`): `PAUSE` is the ACE preset's own pause command, the one Klipper runs on a filament runout.
- The white band is only the top 5 layers of the highest ridges (0.03 g), so nearly all the white at that swap goes to the purge.

## 190 mm version
`config_190mm.json` builds the map at 190.0 x 137.1 mm (1:3,279,432): base 6 mm, 7 mm text at z 1.5 to 8.5 mm, top 15.69 mm, 233.6 cm3; bands start at layers 46, 61 and 70; 106.2 g and 6h50m. Its STL is not in the repo; `python make_colorado.py --config config_190mm.json --render` builds the STL and renders.

## Data
SRTM15+ V2.7 at 15 arc-seconds (SRTM on land), read through the GMT remote data server with pygmt (`igpp` 15s) and cached in `dem/` (git-ignored):
- Tozer, B., D. T. Sandwell, W. H. F. Smith, C. Olson, J. R. Beale, and P. Wessel (2019). Global bathymetry and topography at 15 arc sec: SRTM15+. *Earth and Space Science*, 6, 1847-1864. https://doi.org/10.1029/2019EA000658

## Rebuild
```bash
conda activate 3d-print-models
python make_colorado.py --render                              # STL, band table, colour preview PNGs
python make_colorado.py --config config_190mm.json --render   # the 190 mm version
python make_colorado.py --vexag 15 --name colorado_125mm_15x  # another exaggeration
python make_colorado.py --zmode sqrt --sqrt-zero 1000 --name colorado_125mm_sqrt1000   # square-root heights
python build_project.py                                       # project 3MF, slice, checks, G-code and sliced 3MF
python build_project.py --open                                # and open the sliced 3MF in OrcaSlicer
python build_project.py --no-slice                            # the project 3MF only
```
`build_project.py` takes the same `--config`, `--vexag`, `--zmode`, `--sqrt-zero` and `--name` as the model build, and they must match it.
Heights are linear. Square-root heights (`z_mode sqrt`, as on Anson Liu's USA of Plastic maps), with the root taken from sea level or from 1000 m and the top matched to 10x, stretch the plains and flatten the mountains, the opposite of what this map is for.

The colour bands, base, text and scale are all in `config.json`, and the project settings in its `project` block. `build_project.py` reads the band heights from the config and puts each colour change at the top of the band's first layer, so after changing a band, the base or the exaggeration, rebuild the STL with `make_colorado.py` and then run `build_project.py`.
