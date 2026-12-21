# Parker enclosure v3

A snap-together case for the QT Py S3 and VL53L1X. Both boards snap face-down into the front, and the back snaps into the front. You don't need any screws except the two that hold the back to the wall, and magnets can replace those.

v3 replaces the v2 base-and-cover design. It keeps the sensor's hole pattern from the Onshape v1.3 plate (Temporary garage ToF enclosure v1.3), and the cover-window guidance from the [design doc](../../garage-parking-indicator-design.md).

![Front, inside of the front, and both sides of the back](enclosure-preview.png)

![Sections through the assembly](enclosure-section.png)

Outside size: 61.9 × 27.8 × 12.4 mm, plus the optional eyebrow.

## Files

- `parker_enclosure.py` – parametric CadQuery model. Every dimension is a named constant at the top. Run `pip install cadquery` and then `python parker_enclosure.py` to rebuild the STEP and STL files. On Jon's Mac, CadQuery lives in `.venv` here (Homebrew Python 3.14; 3.15 has no CadQuery build yet), so run `.venv/bin/python parker_enclosure.py`. To recreate it: `/opt/homebrew/bin/python3.14 -m venv .venv && .venv/bin/pip install cadquery`.
- `parker-front.step` / `.stl` – the visible shell.
- `parker-back.step` / `.stl` – the wall plate.
- `parker-eyebrow.step` / `.stl` – optional sun shade.

## What it does

- **Boards snap into the front.** The sensor drops onto two pegs through its mounting holes, and two hooks on its long edges click over the back of the board. The QT Py sits on two ledges against an end stop, with its USB-C jack at the slot, and two hooks hold it. To remove a board, ease a hook back with a fingernail.
- **Calibrate button.** A flexure tongue in the front sits over BOOT, with a plunger underneath. Press the dimple and the plunger presses the button, then the tongue springs back.
- **Reset pinhole.** A 1.6 mm hole over RESET, with a guide tube so a paperclip lands on the button.
- **Back snaps in.** Four hooks on the back catch grooves inside the front's long walls. There's a pry notch at the sensor end for a flat screwdriver.
- **Mounting.** Screw the back to the wall with two #6 flat head screws, then snap the front on. You can pull the front off later without touching the wall. For steel surfaces, use two 8 × 2 mm disc magnets sealed inside the back. You drop them in during a pause in the print, and the print closes over them, so there's no glue and nothing to pop out. About 0.6 mm of plastic sits between each magnet and the steel.
- **Sensor aperture.** A bare opening with no window. A close throat flares outward at 40°, which clears the 27° receiver field of view.
- **Eyebrow.** Optional. It pegs into two holes above the aperture and leans out along the same 40° flare. Glue it if the pegs are loose.
- **NeoPixel.** The front is thinned to 0.6 mm over the QT Py, so the LED glows through.

Mount it with the USB-C end pointing down, so the eyebrow sits on top.

## Print settings

- Front: face down, no supports. Use white or natural PETG, so the NeoPixel shows through and the flexure springs back. PLA flexures tend to crack.
- Back: wall side down, no supports. For magnets, add a pause (M601, or your slicer's "pause print" or color change) after the layer at 2.8 mm, so it stops before printing the layer at 3.0 mm. Drop a magnet into each pocket, then resume. The nozzle is steel and will tug at the magnets as it passes, so stack them all the same way up and press them flat; a snug fit holds them, and a dot of glue is a fallback if one lifts. The rebuild prints the pause height, and it moves if you change `MAG_FLOOR`, `MAG_H`, or the layer height. Skip the pause and the pockets stay sealed and empty.
- Eyebrow: on its side, or flat with its pegs up.
- 0.2 mm layers, 3 walls, 20% infill. Print the first layer at 0.2 mm, because the flexure tongue is five layers thick.

## Assembly

1. Plug the STEMMA QT cable into the sensor's connector at the end nearest the gap.
2. Press the sensor face-down onto the pegs until both hooks click.
3. Plug the cable into the QT Py, then press the QT Py face-down onto its ledges, USB-C into the slot, until its hooks click.
4. Screw the back to the wall, or stick it to steel with the sealed-in magnets.
5. Plug the USB-C cable through the slot and snap the front onto the back.

## Check with calipers before the first print

The datasheets don't give these. Each one is a constant in `parker_enclosure.py`. The boards sit face-down, so measure positions as seen from the front, which is the board's top view flipped left to right.

- `BTN_FROM_USB_EDGE`, `BTN_OFFSET_Y`, `BOOT_SIDE`: where the QT Py's buttons are, and which one is BOOT. This matters more than before, because the plunger has to land on the button.
- `BTN_H`: how far the buttons stand off the board.
- `QTPY_FRONT_CLEAR`, `QTPY_PCB_T`, `QTPY_BACK_CLEAR`: USB-C jack height, board thickness, and room for the STEMMA QT plug on the underside.
- `CHIP_DX`, `CHIP_DY`: where the VL53L1X chip sits on its breakout. The model assumes centered. The throat absorbs about 2 mm of error.

The snap fits use 0.2 mm clearance and 0.6–0.7 mm hook lips. Snaps that are too tight or too loose are the most likely thing to change after a first print. Adjust `FIT`, `HOOK_LIP`, and `SNAP_LIP`.

## Open questions

- No dust screen yet. A bare lens collecting months of garage dust is the tradeoff the design doc names for going windowless.
