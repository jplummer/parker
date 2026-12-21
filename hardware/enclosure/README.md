# Parker enclosure v4

A snap-together case for the QT Py S3 and VL53L1X. Both boards snap face-down into the front, and the back snaps into the front. You don't need any screws except the two that hold the back to the wall, and magnets can replace those.

v4 fits the boards from Adafruit's own CAD files instead of estimates (see `reference/`), and follows Jon's review of v3: each board sits as close to the front as its tallest part allows, a small chamfered window over the sensor chip, a round LED window with a light rib, chamfers instead of fillets on the bed, through-holes for pegs, no unsupported overhangs, and a back that fits only one way.

![Front, inside of the front, and both sides of the back](enclosure-preview.png)

![Sections through the assembly](enclosure-section.png)

Outside size: 59.9 × 27.8 × 10.1 mm (v3 was 61.9 × 27.8 × 12.4), plus the optional eyebrow.

## Files

- `parker_enclosure.py` – parametric CadQuery model. Every dimension is a named constant at the top. Run `pip install cadquery` and then `python parker_enclosure.py` to rebuild the STEP and STL files. On Jon's Mac, CadQuery lives in `.venv` here (Homebrew Python 3.14; 3.15 has no CadQuery build yet), so run `.venv/bin/python parker_enclosure.py`. To recreate it: `/opt/homebrew/bin/python3.14 -m venv .venv && .venv/bin/pip install cadquery`.
- `parker-front.step` / `.stl` – the visible shell.
- `parker-back.step` / `.stl` – the wall plate.
- `parker-eyebrow.step` / `.stl` – optional sun shade.
- `reference/` – Adafruit's board files, the source for every board dimension in the model: `5426 QT Py ESP32-S3.step` and `3967 VL53L1X TOF Sensor.step` from [Adafruit_CAD_Parts](https://github.com/adafruit/Adafruit_CAD_Parts), and the EagleCAD layouts `Adafruit QT Py ESP32-S3.brd` ([Adafruit-QT-Py-ESP32-S3-PCB](https://github.com/adafruit/Adafruit-QT-Py-ESP32-S3-PCB)) and `Adafruit VL53L1X.brd` ([Adafruit-VL53L1X-PCB](https://github.com/adafruit/Adafruit-VL53L1X-PCB)). The layouts give part positions; the STEP models give heights. `qtpy_xy()` and `sensor_xy()` in the script map a board's own coordinates into the case.

## What it does

- **Boards snap into the front.** The sensor drops onto two pegs through two of its mounting holes, and two hooks on its long edges click over the back of the board. The QT Py sits on two ledges along its long edges, with its USB-C jack in the slot, and two hooks hold it. Two short stops at its far end sit either side of the STEMMA QT jack, so the cable plugs straight in. To remove a board, ease a hook back with a fingernail.
- **Each board at its own depth.** The front is 1.2 mm thick, and each board sits 0.2 mm below its tallest part: the USB-C jack on the QT Py, the STEMMA QT jacks on the sensor.
- **Calibrate button.** A flexure tongue in the front sits over BOOT, hinged toward the USB end, with a plunger underneath. Press the dimple and the plunger presses the button, then the tongue springs back.
- **Reset pinhole.** A 1.6 mm hole over RESET, beside BOOT, with a guide tube so a paperclip lands on the button.
- **Back snaps in, one way only.** Four hooks on the back catch grooves inside the front's long walls, and the back rests on three corner columns. The fourth column, at the USB end, runs full height and passes through a notch in the back, so the back won't go in turned around. An arrow on the wall side points to the USB end. There's a pry notch at the sensor end for a flat screwdriver.
- **Mounting.** Screw the back to the wall with two #6 flat head screws, then snap the front on. You can pull the front off later without touching the wall. For steel surfaces, use two 8 × 2 mm disc magnets sealed inside the back. You drop them in during a pause in the print, and the print closes over them, so there's no glue and nothing to pop out. About 0.6 mm of plastic sits between each magnet and the steel.
- **Sensor window.** A bare opening, no cover. A boss reaches down to 0.3 mm above the chip, and the window at its bottom is the chip plus 0.3 mm each side (3.1 × 5.5 mm), so the board doesn't show. It flares out at 40° to the front face, which clears the 27° receiver field of view.
- **Eyebrow.** Optional. It pegs into two through-holes above the window and leans out along the same 40° flare. Glue it if the pegs are loose.
- **NeoPixel.** A round 3 mm window, thinned to 0.6 mm, sits over the LED. A rib around it reaches down toward the board to keep the light from spreading through the front. It stops 0.2 mm short of the capacitors beside the LED, and is cut back where it meets the STEMMA QT jack.

Mount it with the USB-C end pointing down, so the eyebrow sits on top.

## Print settings

- Front: face down, no supports. Use white or natural PETG, so the NeoPixel shows through and the flexure springs back. PLA flexures tend to crack.
- Back: wall side down, no supports. The bed edges are chamfered. For magnets, add a pause (M601, or your slicer's "pause print" or color change) after the layer at 2.8 mm, so it stops before printing the layer at 3.0 mm. Drop a magnet into each pocket, then resume. The nozzle is steel and will tug at the magnets as it passes, so stack them all the same way up and press them flat; a snug fit holds them, and a dot of glue is a fallback if one lifts. The rebuild prints the pause height, and it moves if you change `MAG_FLOOR`, `MAG_H`, or the layer height. Skip the pause and the pockets stay sealed and empty.
- Eyebrow: on its side, or flat with its pegs up.
- 0.2 mm layers, 3 walls, 20% infill. Print the first layer at 0.2 mm, because the flexure tongue is five layers thick and the front six.

## Assembly

1. Plug the STEMMA QT cable into the sensor's jack at the end nearest the gap.
2. Press the sensor face-down onto the pegs until both hooks click.
3. Plug the cable into the QT Py's jack, at the end away from USB-C, then press the QT Py face-down onto its ledges, USB-C into the slot, until its hooks click. Fold the spare cable into the gap between the boards.
4. Screw the back to the wall, or stick it to steel with the sealed-in magnets.
5. Plug the USB-C cable through the slot and snap the front onto the back.

## Check before the first print

Board dimensions now come from Adafruit's files, so most of the old caliper list is gone. Three things are still worth a look:

- **Board version.** Adafruit's files are for the QT Py ESP32-S3 (5426). Parker uses the 2MB PSRAM version (5700). Adafruit's guide covers both as versions of one board, which differ in the chip, but Adafruit doesn't say outright that they share a layout. Compare your board with `reference/5426 QT Py ESP32-S3.step`: BOOT and RESET in a line about 4 mm apart near the middle of one long edge, the NeoPixel on the other side, the STEMMA QT jack at the far end from USB-C.
- `QTPY_PCB_T`: Adafruit's model shows the QT Py at 1.57 mm. Measure it; a thinner board leaves a gap under the hooks.
- `GAP` (10 mm between the boards) holds the two plugs and the folded cable. Check that your STEMMA QT cable folds into it. Longer cables need a bigger gap.

The snap fits use 0.2 mm clearance and 0.6–0.7 mm hook lips. Snaps that are too tight or too loose are the most likely thing to change after a first print. Adjust `FIT`, `HOOK_LIP`, and `SNAP_LIP`.

## Open questions

- No dust screen yet. A bare lens collecting months of garage dust is the tradeoff the design doc names for going windowless.
