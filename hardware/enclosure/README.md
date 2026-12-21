# Parker enclosure v2

A closed two-part case for the QT Py S3 and VL53L1X, replacing the Onshape backing plate (Temporary garage ToF enclosure v1.3). It keeps the parts of v1.3 that worked: the sensor's diagonal M2.5 hole pattern and a slide-in cradle for the QT Py. It adds a cover built on the "Future considerations: enclosure and cover window" section of the [design doc](../../garage-parking-indicator-design.md).

![Exploded view and inside of the cover](enclosure-preview.png)

![Sections through the assembly](enclosure-section.png)

Outside size: 62.3 × 29.0 × 13.8 mm, plus a 7 mm eyebrow.

## Files

- `parker_enclosure.py` – parametric CadQuery model. Every dimension is a named constant at the top. Run `pip install cadquery` and then `python parker_enclosure.py` to rebuild the STEP and STL files.
- `parker-base.step`, `parker-cover.step` – for Onshape or Fusion, if you'd rather edit there.
- `parker-base.stl`, `parker-cover.stl` – ready to slice.

## What the cover does

- A bare aperture over the sensor, with no window. A close throat flares outward at 40°, which clears the 27° receiver field of view. This is the design doc's leading idea: no crosstalk from a cover glass and no air-gap tolerances to hit.
- An eyebrow on the top edge, leaning out along the same 40° flare so it stays out of the beam. It shades the receiver from ceiling light. It does nothing about sun coming straight in through an open door.
- A 0.6 mm diffuser panel over the QT Py, so the NeoPixel reads as a glowing patch. Print the cover in white or natural PETG. A dark filament will hide the light.
- Two recessed pin holes over the QT Py's buttons, one for BOOT (calibrate) and one for RESET. The first unit picked up false calibrations from fingers brushing the button while plugging in USB. A pin hole with a counterbore stops that, and a paperclip still works.
- A notch for the USB-C plug, open at the bottom edge, so the cover drops on over a plugged-in cable.

## Mounting

Mount it with the USB-C end pointing down. That puts the sensor and the eyebrow on top and lets the cable hang straight. Two #6 flat head screws go through the base: one under the sensor board and one in the gap between the boards. Drive both before fitting the boards. The back is flat, so foam tape works too.

## Print settings

- Base: flat side down, no supports.
- Cover: open side down, as modeled. The eyebrow and aperture walls lean 40° from vertical, which prints without supports. The top bridges 24 mm, so turn bridging on or add light supports inside if your printer droops.
- 0.2 mm layers, 3 walls, 20% infill. The 0.6 mm diffuser panel comes out as three layers at 0.2 mm.

## Assembly

1. Screw the base to the wall.
2. Plug the STEMMA QT cable into the sensor's connector nearest the gap.
3. Screw the sensor to the standoffs, lens facing out, with two M2.5 × 6 screws.
4. Plug the other end of the cable into the QT Py, then slide the QT Py into the cradle from the open end, USB-C toward the notch, until it hits the stops.
5. Plug in USB-C, drop the cover on, and drive the two M2.5 × 10 flat head screws through the cover into the base bosses. The cover comes off without taking the base off the wall.

## Check with calipers before the first print

The datasheets don't give these, and I couldn't reach Adafruit's board CAD from here. Each one is a constant in `parker_enclosure.py`.

- `CHIP_DX`, `CHIP_DY`: where the VL53L1X chip sits relative to the center of its breakout. The model assumes centered. The 10 × 8 mm throat absorbs about 2 mm of error either way.
- `BTN_FROM_USB_EDGE`, `BTN_OFFSET_Y`: where the QT Py's two buttons sit, and which side is BOOT. Mark the cover once you know.
- `QTPY_PCB_T` and `QTPY_UNDER_CLEAR`: QT Py board thickness, and the space under it for the STEMMA QT plug. The model allows 3.2 mm.
- The sensor hole pattern (20.4 × 12.8 mm on a diagonal) comes from your v1.3 plate, so it should already fit.

## Open questions

- The garage-mount orientation for Matt's car (facing the car head-on vs. facing the door) changes nothing here, but it does change which way the eyebrow should point. Rotate the case if the light comes from somewhere other than overhead.
- No dust screen yet. Months of garage dust and cobwebs on a bare lens is the tradeoff the design doc names for going windowless.
