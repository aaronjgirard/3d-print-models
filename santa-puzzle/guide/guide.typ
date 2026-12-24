// Copyright 2026 Aaron Girard
// SPDX-License-Identifier: Apache-2.0
// Santa maze box: assembly guide. Built by guide.py, which writes /out/guide/data.json.

#let d = json("/out/guide/data.json")
#let red = rgb("#b5121b")
#let grey = luma(110)

#set document(title: "Santa maze box: assembly guide", author: "Aaron Girard")
#set page(paper: "a4", margin: (x: 18mm, top: 16mm, bottom: 18mm),
  footer: context [
    #set text(8pt, fill: grey)
    #h(1fr) Santa maze box – assembly guide · page #counter(page).display()
  ])
#set text(font: ("Helvetica Neue", "Helvetica", "Arial"), size: 10pt)
#set par(leading: 0.62em, spacing: 0.9em)
#set list(spacing: 0.55em)
#set enum(spacing: 0.55em)

#let heading1(t) = text(size: 15pt, weight: "medium", fill: rgb("#1f2a44"))[#t]
#let step(n, title, body, img, w: 42%, h: 62mm) = block(breakable: false, width: 100%, above: 4mm, below: 4mm)[
  #grid(columns: (1fr, w), column-gutter: 8mm,
    [#text(fill: red, size: 11.5pt)[#n. #title]
     #v(1mm)
     #body],
    align(center + horizon, image(img, height: h, fit: "contain")))
  #line(length: 100%, stroke: 0.4pt + luma(210))
]
#let moves(xs) = enum(numbering: "a.", ..xs.map(x => [#x]))

// ---------------------------------------------------------------- cover
#grid(columns: (1fr, 1fr), column-gutter: 8mm,
  [
    #text(size: 26pt, fill: rgb("#1f2a44"))[Santa maze box]
    #v(-2mm)
    #text(size: 12pt, fill: grey)[Assembly guide]
    #v(4mm)
    #image("/out/renders/closed.png", height: 190mm, fit: "contain")
  ],
  [
    #v(70mm)
    A Santa that hides money or a small gift. The money is in a tube deep inside his body, the tube is held by
    a hidden maze, and Santa's head is the handle that pulls it out.

    Before the maze, two locks have to be found: Santa's hat only comes off when he stands on his head, and
    the belt buckle is a lock pin that only the key under the hat can pull out.

    This guide shows how to print the parts, put Santa together, and open him again.

    #v(4mm)
    #text(fill: grey)[Closed, Santa is #d.width mm across and #d.height mm tall.]
  ])

#pagebreak()
// ---------------------------------------------------------------- printing
#heading1[Printing]

All parts print in PLA with 0.20 mm layers and no supports. The OrcaSlicer projects carry the rest: 3 walls,
15% gyroid infill, a lift on every travel, the seam at the back, and a 5 mm brim on the maze tube, the pom-pom and
the small parts. Santa faces the front of the bed on every plate.

#table(columns: (auto, 1fr, auto, auto, auto), stroke: 0.4pt + luma(200), inset: 5pt,
  table.header([*plate*], [*parts*], [*filament, g of each*], [*time*], [*g*]),
  ..d.plates.map(r => (r.plate, r.label, r.filament, r.time, r.grams)).flatten())

Filament for Santa, by colour (the fit test not included):
#table(columns: (auto, auto), stroke: 0.4pt + luma(200), inset: 5pt,
  table.header([*filament*], [*g*]),
  ..d.colours.map(r => (r.filament, r.grams)).flatten())

The red plate starts in Cream White for the white hem of the coat and the white band of the hat, then pauses at
#d.swap_z mm (layer #d.swap_layer) to change to Red. Any skin colour will do for the face, any gold or yellow for the key and cap, and any grey or silver for the buckle.

#text(fill: red, size: 11.5pt)[Print the fit test first]

The fit plate holds short pieces cut from the real parts. Before the long prints, try every fit with them:

- *Maze*: lower the short tube into the ring, cap end first, so the pin inside catches the groove at its end. It
  should slide and turn along the bottom rows freely, without wobbling.
- *Cap*: screws into the short tube with the key and stops flush with its end.
- *Head and tube*: the D-shaped peg goes into the socket one way only, snug enough to glue.
- *Hat*: goes on the head's top with the lugs in the slots and turns clockwise to a stop. Drop the square pin
  into the top of the (cut) hat, narrow end first: it falls into the hole in the head and the hat no longer turns.
  Turn both upside down: the pin slides back and the hat turns again.
- *Buckle*: slides in and out of the block freely and lies flat in its seat. The key goes through its slot,
  turns a quarter turn and pulls it out.
- *Button, face, eyes, nose*: press in snugly (a drop of glue holds them anyway).

If a fit is tight, the clearance is a number in `config.json`; rebuild with `python build_project.py`.

#text(fill: red, size: 11.5pt)[Room for the money]

The money goes in the maze tube: a roll up to #d.roll_d mm across and about #d.roll_len mm long. Roll the notes
tightly from a short edge, so the roll is as long as the short side of the note.

#table(columns: (auto, auto), stroke: 0.4pt + luma(200), inset: 5pt,
  table.header([*banknote*], [*short side*]),
  [US dollar (all notes)], [66 mm],
  [5, 10, 20 euro], [62, 67, 72 mm],
  [50, 100, 200 euro], [77 mm],
  [British pound: £5, £10, £20, £50], [65 to 77 mm])

Any note with a short side up to about #d.roll_len mm fits. About 5 notes rolled together fit.

#pagebreak()
// ---------------------------------------------------------------- assembly
#heading1[Assembly]

Assemble from the inside out. Turn directions are as seen from above. Use superglue (CA) where it says glue.

#step(1, [Face], [
  Press the two eyes into the holes in the face, then press the face into the oval on the front of the head.
  Push the nose's peg through the hole under the eyes into the head. A drop of glue behind each part keeps it there.
], "/out/renders/step1_face.png", h: 55mm)

#step(2, [Coat], [
  Glue the three buttons into the coat front, and press the two boots into the recesses under the hem, peg up.

  Slide the belt down over the shoulders until it rests on the belly, its gap at the front around the square hole.
  Push the buckle in to check that its face lies flat between the belt's ends, then take it out again. Glue the
  belt with a few drops inside it at the back and sides, none near its ends or the square hole, so it stays put
  when Santa is turned upside down and the buckle is never glued in.

  Glue a mitten on the flat seat past the end of each sleeve, with a #d.pin_len mm piece of 1.75 mm filament in
  the two pin holes.
], "/out/renders/step2_body.png", h: 78mm)

#step(3, [Head on the maze tube], [
  Glue the head onto the top of the maze tube: the D-shaped peg goes into the socket under the head, flat side
  to the back, so the face is in line with the maze. Let the glue set before you go on: the head is the handle
  that pulls the tube through the maze.
], "/out/renders/step3_head_on_tube.png", h: 72mm)

#pagebreak()
#step(4, [Put the money in], [
  Roll the notes tightly from a short edge and slide them into the open end of the tube. Screw the cap in
  clockwise with the key (its T-shaped tip fits the slot in the cap) until it stops, flush with the end of the tube.
], "/out/renders/step4_money.png", h: 80mm)

#step(5, [Maze tube into the body], [
  Hold the body upright and lower the tube into the hole on top, cap end first, so the guide pin inside catches
  the groove at the tube's end. Then work the maze backwards:
  #moves(d.closing)
  The head is now down on the body, facing the front.
], "/out/renders/step5_maze_in.png", h: 95mm)

#pagebreak()
#step(6, [Buckle], [
  Push the buckle through the gap in the belt into the square hole until its face lies flat in its seat. Its long
  pin reaches into a pocket in the maze tube and locks it: the head no longer turns or lifts.
], "/out/renders/step6_buckle.png", h: 55mm)

#step(7, [Key], [
  Stand the key in the slot on top of the head, star up.
], "/out/renders/step7_key.png", h: 55mm)

#step(8, [Hat], [
  Put the hat on the head with its two slots over the two lugs (they fit only one way round) and turn it
  clockwise until it stops, about #d.lock_turn° (an eighth of a turn): the hat's tip now leans to the back.

  Drop the gravity pin into the hole at the hat's tip, narrow end first. It slides down into a hole in the head
  and locks the hat. Glue the pom-pom into the tip, over the pin.

  The hat should now not turn. It only turns when Santa stands on his head, and the pin slides back into the hat.
], "/out/renders/step8_hat.png", h: 82mm)

#pagebreak()
// ---------------------------------------------------------------- opening
#heading1[Opening it again]

#step(1, [Stand Santa on his head], [
  Hold Santa upside down: the pin inside the hat slides back into the hat. Keep him upside down and turn the hat
  as if you were unscrewing a lid while you look at the pom-pom (anticlockwise), about an eighth of a turn, then
  pull it off. The key falls out of the top of the head.

  If the hat will not turn, tap it: the pin has to slide back first.
], "/out/renders/open1_upside_down.png", h: 82mm)

#step(2, [Pull the buckle], [
  Push the key's T-shaped tip into the slot in the buckle as far as it goes, turn it a quarter turn, and pull:
  the buckle comes out with its long pin.
], "/out/renders/open2_buckle.png", h: 52mm)

#pagebreak()
#step(3, [Solve the maze], [
  Hold the body and solve the maze with the head:
  #moves(d.opening)
  If the head will not move, check that it is at the start of the next step. Never force it: the guide pin is
  printed and can snap.
], "/out/renders/open3_head_out.png", h: 100mm)

#step(4, [The money], [
  Unscrew the cap with the key (anticlockwise, looking at the cap) and tip the money out.
], "/out/renders/open4_money.png", h: 70mm)

#pagebreak()
// ---------------------------------------------------------------- map and lock
#heading1[The maze]

The maze tube unrolled, seen from outside with the head end at the top. The red line is the guide pin's way out;
the numbers are the moves of "Solve the maze".

#image("/out/santa_maze_map.png", width: 100%)

#v(3mm)
#grid(columns: (1fr, 52%), column-gutter: 8mm,
  [#text(fill: red, size: 11.5pt)[How the hat lock works]

   A square pin (blue) rides in a square hole in the hat. When Santa stands up it drops into a hole in the head,
   so the hat cannot turn out of its bayonet. Upside down, it slides back into the hat and the hat turns free.
   The key (gold) stands in its slot under the hat.],
  image("/out/renders/lock_cutaway.png", height: 70mm, fit: "contain"))
