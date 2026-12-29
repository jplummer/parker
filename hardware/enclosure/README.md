# Parker enclosure v9

A snap-together case for the QT Py S3 and VL53L1X. Both boards drop face-down into the front, and the back hooks into the front and clamps them. The assembled case hangs on two screws through keyhole slots in the back, or sticks to steel with magnets.

v9 follows the print of v8. The LED shines through a 5 mm skin one layer thick instead of an open hole, small holes in the face get a 0.3 mm chamfer at the bed so first-layer squish doesn't close them, and the button cap stands 1.2 mm proud with a shorter nose: v8's held BOOT down all the time, because the real switch stands taller than Adafruit's model. Of three test caps, the longest nose (0.7 mm short of the switch by the model) worked. A narrow V score line across the back's inside face runs through both magnets' centres and scores each magnet's lid down to its first layer, so a lid snaps there and you can reclaim its magnet ([drawing](snap-groove.png)).

v8 follows the print of v7. A separate round cap replaces the flexure button, the pry slot moves to the middle of the USB end, and the screw label is bigger (`#6/M3` at 6 mm; v7's 3 mm `#6/M3 pan` was unreadable). To make room for the centered pry slot, the latch now has two bumps, one either side of it.

v7 is 6.3 mm narrower than v6. The long walls guide the boards directly, so the guides, the long-side latches and the corner columns are gone. A single latch beam at the USB end replaces the two side latches, the back rests on the boards, and Jon's logo replaces the arrow on the back.

v6 follows the print of v5. The button is round, the back hooks in at the top and latches at the bottom to stop the rattle, the case hangs on keyholes so it goes on the wall already assembled, and the pry notch at the top is gone in favor of a slot hidden in the bottom end.

v5 follows the first print of v4. Snap hooks printed upright broke after one use, so nothing that flexes stands upright any more: the boards are clamped by the back, and the back latches with beams that lie flat in the print. The LED window is an open hole, the eyebrow is gone, and the magnets sit under a ring you can pry them out through.

v4 fit the boards from Adafruit's own CAD files instead of estimates (see `reference/`), and follows Jon's review of v3: each board sits as close to the front as its tallest part allows, a small chamfered window over the sensor chip, a round LED window with a light rib, chamfers instead of fillets on the bed, through-holes for pegs, no unsupported overhangs, and a back that fits only one way.

![Front, inside of the front, and both sides of the back](enclosure-preview.png)

![Sections through the assembly](enclosure-section.png)

![The wall side as mounted, USB end down](enclosure-wall.png)

Outside size: 59.9 × 21.5 × 10.1 mm (v6 was 59.9 × 27.8 × 10.1, v3 61.9 × 27.8 × 12.4).

## Files

- `parker_enclosure.py` – parametric CadQuery model. Every dimension is a named constant at the top. Run `pip install cadquery` and then `python parker_enclosure.py` to rebuild the STEP and STL files. On Jon's Mac, CadQuery lives in `.venv` here (Homebrew Python 3.14; 3.15 has no CadQuery build yet), so run `.venv/bin/python parker_enclosure.py`. To recreate it: `/opt/homebrew/bin/python3.14 -m venv .venv && .venv/bin/pip install cadquery`.
- `parker-front.step` / `.stl` – the visible shell.
- `parker-back.step` / `.stl` – the wall plate.
- `parker-button.step` / `.stl` – the calibrate button cap. Its nose stops 0.7 mm short of the switch by Adafruit's model, the longest of three test caps, and the one that worked.
- `concepts/` – a to-scale sketch of four board layouts (inline, side by side, stacked, sensor lowest), from 2026-12-21. Jon kept the inline layout.
- `reference/` – Adafruit's board files, the source for every board dimension in the model: `5426 QT Py ESP32-S3.step` and `3967 VL53L1X TOF Sensor.step` from [Adafruit_CAD_Parts](https://github.com/adafruit/Adafruit_CAD_Parts), and the EagleCAD layouts `Adafruit QT Py ESP32-S3.brd` ([Adafruit-QT-Py-ESP32-S3-PCB](https://github.com/adafruit/Adafruit-QT-Py-ESP32-S3-PCB)) and `Adafruit VL53L1X.brd` ([Adafruit-VL53L1X-PCB](https://github.com/adafruit/Adafruit-VL53L1X-PCB)). The layouts give part positions; the STEP models give heights. `qtpy_xy()` and `sensor_xy()` in the script map a board's own coordinates into the case.

## What it does

- **Boards drop into the front, and the back clamps them.** The sensor drops onto two pegs through two of its mounting holes. The QT Py sits on two ledges along its long edges, with its USB-C jack in the slot. The long walls, 0.25 mm from each board's edges, keep both boards centered. Two short stops at the QT Py's far end sit either side of the STEMMA QT jack, so the cable plugs straight in. Ribs and bosses on the back rest on each board's back face (the QT Py's along its bare long edges), so the boards stay put once the back is on, and lift straight out when it's off. Nothing on the boards has to snap.
- **Each board at its own depth.** The front is 1.2 mm thick, and each board sits 0.2 mm below its tallest part: the USB-C jack on the QT Py, the STEMMA QT jacks on the sensor.
- **Calibrate button.** A separate 3.6 mm round cap sits in a round hole over BOOT and stands 1.2 mm proud of the face, with a 0.15 mm gap around it. Under the face, a 45° cone on the cap seats in a matching countersink, and a flange keeps it from falling out, so it's captive once the QT Py is in. Its plunger stops 0.7 mm short of the switch by Adafruit's model, which is really less, because the real switch stands taller. The board's own switch pushes it back out. The hole and the RESET pinhole have a 0.3 mm chamfer at the face so they print open.
- **Reset pinhole.** A 1.6 mm hole over RESET, beside BOOT, with a guide tube so a paperclip lands on the button. The tube stops 0.8 mm short of the switch by Adafruit's model; at 0.4 mm it held RESET down on a print, because the real switch stands taller.
- **Back hooks in at the top and latches at the bottom, one way only.** A 12 mm hook on the back's sensor end (the top, once mounted) fits a groove in the front's end wall. At the USB end, a slot across the back frees a 0.8 mm strip along its edge, 14 mm long and fixed at both ends, with two bumps, 2.5 mm long and centered 3 mm either side of the middle, that click into grooves in the USB end wall. The strip lies flat in the print, so it bends along the filament instead of across layers, and the bumps have 45° ramps both ways, so the back comes off and goes back on as often as you like. The grooves sit 0.1 mm closer to the front than the bumps, so the bumps' ramps pulls the back down onto the boards, and the back has 0.1 mm of clearance to the walls all round. Together these stop the rattle. With the hook at one end only, the back can't go in turned around.
- **Logo and label.** Jon's mark, 12 mm tall and 0.4 mm deep, on the wall side of the back over the QT Py, and `#6/M3` in 6 mm DIN Alternate above the keyholes (the first print's 3 mm `#6/M3 pan` was unreadable), so whoever hangs it knows which screws to use. Both read upright with the case mounted USB end down. (DIN Alternate ships with macOS; if CadQuery can't find it, it falls back to a default font.)
- **Pry slot.** A 3 × 1.2 mm slot centered in the USB end wall, at the seam on the wall side, between the two latch grooves, takes a small flat screwdriver to pop the latch. Mounted, it faces the floor, above the cable.
- **Mounting.** Two keyhole slots in the back hang the assembled case on two screws, 8.8 mm apart, side by side. Each head drops into the round end and the case slides down 5 mm, so the head ends up behind the slot. The pockets take a pan or button head up to 7 mm across and 2.5 mm tall (#6 or M3), with a shank under 4 mm. Leave each head about 1.2 mm off the wall, since the slot's floor is 1 mm thick. The pocket bosses rest on the sensor board, so they clamp it as well. For steel surfaces, use two 8 × 2 mm disc magnets held in the back. You drop them in during a pause in the print, and a solid lid printed over each one holds it in, with no glue. The lid's first layer bridges the pocket 0.2 mm above the magnet, held all the way round. (v9's open ring, with a 6 mm hole, drooped at its free inner edge; set `MAG_RING_ID = 6.0` to bring it back.) A score line across both lids lets you snap one open to reclaim its magnet. About 0.2 mm of plastic (one layer) sits between each magnet and the steel.
- **Sensor window.** A bare opening, no cover. A boss reaches down to 0.3 mm above the chip, and the window at its bottom is the chip plus 0.3 mm each side (3.1 × 5.5 mm), so the board doesn't show. It flares out at 40° to the front face, which clears the 27° receiver field of view.
- **NeoPixel.** The LED shines through a 5 mm round window that is only the front's first layer (0.2 mm), so it prints without bridging and the face looks unbroken when the LED is off. The STEMMA QT jack shadows the sensor side, so the window starts at the jack's edge and the LED sits about 1 mm off its centre, toward USB-C. Expect the edge to be about a third as bright as the spot over the LED. The v9 test print in grey PETG looked great. A rib around the window reaches toward the board to keep the light in; it stops 0.2 mm short of the parts under it and is cut back over the jack. (v7's 0.6 mm white skin was too dim. Set `LED_SKIN` to 0 for an open hole, or change `LED_WIN_D`.)

Mount it with the USB-C end pointing down.

## Print settings

- **Material:** PETG recommended, PCTG if you have it, PLA for test fits. PETG flexes enough for the latch and handles the heat in a garage. PCTG prints much the same and resists cracking better. PLA is more brittle, and it slowly gives under pressure, so the latch can loosen.
- **Bed temperature, if you use magnets:** stay toward the low end of what your filament needs, around 70 °C for PETG. Ordinary neodymium magnets can permanently lose strength above about 80 °C, and they sit close to the bed. That rules out ASA and ABS, whose beds usually run at 90–110 °C.
- **Color:** the LED shines through one layer of the front. Grey PETG works well, and white or natural should be brighter. Black may block too much. The back and button can be any color.
- Front: face down, no supports.
- Button: face down, no supports. It's tiny, so print it with the front.
- Back: wall side down, no supports. The bed edges are chamfered. For magnets, add a pause (M601, or your slicer's "pause print" or color change) after the layer at 2.4 mm, so it stops before printing the layer at 2.6 mm. Drop a magnet into each pocket, one at a time and with opposite poles facing up, then resume. At this spacing (0.8 mm apart), opposite poles grip steel harder than matching ones. To set them, let the two magnets stack, pull them apart, and flip one over. The nozzle is steel and will tug at the magnets as it passes, so press them flat; a snug fit holds them, and a dot of glue is a fallback if one lifts. The rebuild prints the pause height, and it moves if you change `MAG_FLOOR`, `MAG_H`, or the layer height. Skip the pause and the pockets stay empty.
- 0.2 mm layers, 3 walls, 20% infill. Print the first layer at 0.2 mm, because the front is six layers thick.

## Assembly

1. Plug the STEMMA QT cable into the sensor's jack at the end nearest the gap.
2. With the front face-down on the table, drop the button cap into its hole from inside, flange up. Then drop the sensor face-down onto its pegs.
3. Plug the cable into the QT Py's jack, at the end away from USB-C, then lay the QT Py face-down on its ledges, USB-C into the slot. Fold the spare cable into the gap between the boards, toward the front.
4. Put the back on: hook its sensor end into the groove at the sensor end of the front, holding the back slightly toward the USB end, then swing it down and press until the latch clicks. The back's ribs and bosses now hold both boards.
5. Drive two screws 8.8 mm apart, side by side, leaving each head about 1.2 mm off the wall. Plug in the USB-C cable, hang the case on the screws with the USB-C end down, and let it drop 5 mm. On steel, just stick it on.

To open it, take it off the wall, put a small flat screwdriver in the pry slot above the USB-C jack, and lift the back's USB end.

## Check before the first print

Board dimensions now come from Adafruit's files, so most of the old caliper list is gone. Three things are still worth a look:

- **Board version.** Adafruit's files are for the QT Py ESP32-S3 (5426). Parker uses the 2MB PSRAM version (5700). Adafruit's guide covers both as versions of one board, which differ in the chip, but Adafruit doesn't say outright that they share a layout. Compare your board with `reference/5426 QT Py ESP32-S3.step`: BOOT and RESET in a line about 4 mm apart near the middle of one long edge, the NeoPixel on the other side, the STEMMA QT jack at the far end from USB-C.
- `QTPY_PCB_T`: Adafruit's model shows the QT Py at 1.57 mm. Measure it; a thinner board rattles under the clamp ribs. (Jon measured just under 1.6 mm, which matches.)
- `GAP` (10 mm between the boards) holds the two plugs and the folded cable. Check that your STEMMA QT cable folds into it. Longer cables need a bigger gap.

The latch and hook are the most likely things to change after a print. The beam is 14 mm long and 0.8 mm wide, with two 0.5 mm bumps; it bends about 0.4 mm going in, because the back has 0.1 mm of clearance to the wall. If the back still rattles, raise `LATCH_PRELOAD`; if the hook end lifts, lower `HOOK_FIT`. If the back won't swing in, raise `HOOK_RELIEF`. If the button rattles or doesn't reach the switch, change `CAP_GAP`; if it binds in its hole, raise `CAP_CLEAR`. Make `LATCH_BUMP` bigger for a firmer hold, or `LATCH_T` thinner or `LATCH_L` longer for an easier one. The back now rests on the boards (`CLAMP_GAP` is 0), so if it won't latch, raise `CLAMP_GAP` a little.

## Open questions

- No dust screen yet. A bare lens collecting months of garage dust is the tradeoff the design doc names for going windowless.
