# Parker enclosure v5

A snap-together case for the QT Py S3 and VL53L1X. Both boards drop face-down into the front, and the back snaps into the front and clamps them. You don't need any screws except the two that hold the back to the wall, and magnets can replace those.

v5 follows the first print of v4. Snap hooks printed upright broke after one use, so nothing that flexes stands upright any more: the boards are clamped by the back, and the back latches with beams that lie flat in the print. The LED window is an open hole, the eyebrow is gone, and the magnets sit under a ring you can pry them out through.

v4 fit the boards from Adafruit's own CAD files instead of estimates (see `reference/`), and follows Jon's review of v3: each board sits as close to the front as its tallest part allows, a small chamfered window over the sensor chip, a round LED window with a light rib, chamfers instead of fillets on the bed, through-holes for pegs, no unsupported overhangs, and a back that fits only one way.

![Front, inside of the front, and both sides of the back](enclosure-preview.png)

![Sections through the assembly](enclosure-section.png)

Outside size: 59.9 × 27.8 × 10.1 mm (v3 was 61.9 × 27.8 × 12.4).

## Files

- `parker_enclosure.py` – parametric CadQuery model. Every dimension is a named constant at the top. Run `pip install cadquery` and then `python parker_enclosure.py` to rebuild the STEP and STL files. On Jon's Mac, CadQuery lives in `.venv` here (Homebrew Python 3.14; 3.15 has no CadQuery build yet), so run `.venv/bin/python parker_enclosure.py`. To recreate it: `/opt/homebrew/bin/python3.14 -m venv .venv && .venv/bin/pip install cadquery`.
- `parker-front.step` / `.stl` – the visible shell.
- `parker-back.step` / `.stl` – the wall plate.
- `reference/` – Adafruit's board files, the source for every board dimension in the model: `5426 QT Py ESP32-S3.step` and `3967 VL53L1X TOF Sensor.step` from [Adafruit_CAD_Parts](https://github.com/adafruit/Adafruit_CAD_Parts), and the EagleCAD layouts `Adafruit QT Py ESP32-S3.brd` ([Adafruit-QT-Py-ESP32-S3-PCB](https://github.com/adafruit/Adafruit-QT-Py-ESP32-S3-PCB)) and `Adafruit VL53L1X.brd` ([Adafruit-VL53L1X-PCB](https://github.com/adafruit/Adafruit-VL53L1X-PCB)). The layouts give part positions; the STEP models give heights. `qtpy_xy()` and `sensor_xy()` in the script map a board's own coordinates into the case.

## What it does

- **Boards drop into the front, and the back clamps them.** The sensor drops onto two pegs through two of its mounting holes. The QT Py sits on two ledges along its long edges, with its USB-C jack in the slot. A guide on each long edge keeps each board centered. Two short stops at the QT Py's far end sit either side of the STEMMA QT jack, so the cable plugs straight in. Ribs on the back come down to 0.1 mm from each board's back face (the QT Py's along its bare long edges), so the boards stay put once the back is on, and lift straight out when it's off. Nothing on the boards has to snap.
- **Each board at its own depth.** The front is 1.2 mm thick, and each board sits 0.2 mm below its tallest part: the USB-C jack on the QT Py, the STEMMA QT jacks on the sensor.
- **Calibrate button.** A flexure tongue in the front sits over BOOT, hinged toward the USB end, with a plunger underneath. Press the dimple and the plunger presses the button, then the tongue springs back.
- **Reset pinhole.** A 1.6 mm hole over RESET, beside BOOT, with a guide tube so a paperclip lands on the button.
- **Back snaps in, one way only.** Four latch beams hold it. A slot along each long edge of the back frees a 1 mm strip, fixed at both ends, with a bump in its middle that clicks into a groove in the front's wall. The strips lie flat in the print, so they bend along the filament instead of across layers, and the bumps have 45° ramps both ways, so the back pulls off by hand and goes back on as often as you like. The back rests on three corner columns. The fourth column, at the USB end, runs full height and passes through a notch in the back, so the back won't go in turned around. An arrow on the wall side points to the USB end. There's a pry notch at the sensor end for a flat screwdriver.
- **Mounting.** Screw the back to the wall with two #6 flat head screws, then snap the front on. You can pull the front off later without touching the wall. For steel surfaces, use two 8 × 2 mm disc magnets held in the back. You drop them in during a pause in the print, and a ring printed over each one's edge holds it in, with no glue. The ring covers 1 mm of the magnet's edge and leaves a 6 mm hole in the middle, so you can pry a magnet out of a test print. About 0.6 mm of plastic sits between each magnet and the steel.
- **Sensor window.** A bare opening, no cover. A boss reaches down to 0.3 mm above the chip, and the window at its bottom is the chip plus 0.3 mm each side (3.1 × 5.5 mm), so the board doesn't show. It flares out at 40° to the front face, which clears the 27° receiver field of view.
- **NeoPixel.** A round 3 mm hole sits over the LED. (A 0.6 mm skin of white PETG was too dim; set `DIFFUSER_T` above 0 for a skin again.) A rib around it reaches down toward the board to keep the light from spreading through the front. It stops 0.2 mm short of the capacitors beside the LED, and is cut back where it meets the STEMMA QT jack.

Mount it with the USB-C end pointing down.

## Print settings

- Front: face down, no supports. Use PETG, so the flexure springs back. PLA flexures tend to crack.
- Back: wall side down, no supports. The bed edges are chamfered. For magnets, add a pause (M601, or your slicer's "pause print" or color change) after the layer at 2.8 mm, so it stops before printing the layer at 3.0 mm. Drop a magnet into each pocket, then resume. The nozzle is steel and will tug at the magnets as it passes, so stack them all the same way up and press them flat; a snug fit holds them, and a dot of glue is a fallback if one lifts. The rebuild prints the pause height, and it moves if you change `MAG_FLOOR`, `MAG_H`, or the layer height. Skip the pause and the pockets stay empty.
- 0.2 mm layers, 3 walls, 20% infill. Print the first layer at 0.2 mm, because the flexure tongue is five layers thick and the front six.

## Assembly

1. Plug the STEMMA QT cable into the sensor's jack at the end nearest the gap.
2. With the front face-down on the table, drop the sensor face-down onto its pegs.
3. Plug the cable into the QT Py's jack, at the end away from USB-C, then lay the QT Py face-down on its ledges, USB-C into the slot. Fold the spare cable into the gap between the boards, toward the front.
4. Screw the back to the wall, or stick it to steel with its magnets.
5. Plug the USB-C cable through the slot and press the front onto the back until the four latches click. The back's ribs now hold both boards.

## Check before the first print

Board dimensions now come from Adafruit's files, so most of the old caliper list is gone. Three things are still worth a look:

- **Board version.** Adafruit's files are for the QT Py ESP32-S3 (5426). Parker uses the 2MB PSRAM version (5700). Adafruit's guide covers both as versions of one board, which differ in the chip, but Adafruit doesn't say outright that they share a layout. Compare your board with `reference/5426 QT Py ESP32-S3.step`: BOOT and RESET in a line about 4 mm apart near the middle of one long edge, the NeoPixel on the other side, the STEMMA QT jack at the far end from USB-C.
- `QTPY_PCB_T`: Adafruit's model shows the QT Py at 1.57 mm. Measure it; a thinner board rattles under the clamp ribs. (Jon measured just under 1.6 mm, which matches.)
- `GAP` (10 mm between the boards) holds the two plugs and the folded cable. Check that your STEMMA QT cable folds into it. Longer cables need a bigger gap.

The latches are the most likely thing to change after a print. Each beam is 16 mm long and 1 mm wide, with a 0.5 mm bump; it bends about 0.3 mm going in, because the back has 0.2 mm of clearance to the wall. Make `LATCH_BUMP` bigger for a firmer hold, or `LATCH_T` thinner or `LATCH_L` longer for an easier one. If the boards rattle, lower `CLAMP_GAP`.

## Open questions

- No dust screen yet. A bare lens collecting months of garage dust is the tradeoff the design doc names for going windowless.
