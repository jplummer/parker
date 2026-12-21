"""
Parker enclosure, v3: snap-together.

Parametric CadQuery model. Three printed parts:
  front   - the visible shell. Both boards snap into it face-down: the
            VL53L1X on two locating pegs plus two hooks, the QT Py S3 between
            side ledges plus two hooks. Flared bare aperture over the sensor,
            a flexure push button over BOOT (calibrate), a pinhole over
            RESET, a thin diffuser panel over the NeoPixel, and a USB-C slot.
  back    - flat plate that snaps into the front with four cantilever hooks.
            Screw it to the wall first, then snap the front on. Two optional
            sealed pockets for 8 x 2 mm disc magnets, for mounting on steel:
            pause the print, drop the magnets in, and the print closes over
            them.
  eyebrow - optional sun shade that pegs into the front above the aperture.

Run:  python parker_enclosure.py      (writes STEP + STL next to this file)

Axes: X runs along the length (sensor at -X, USB-C at +X). Y across the
width. Z runs from the front face (z=0, toward the car) to the back (toward
the wall). Mount with the USB-C end pointing down.

Print the front face-down and the back outside-face-down; neither needs
supports. Print the front in white or natural PETG so the NeoPixel shows,
and so the flexure button springs back.

Because the boards sit face-down in the front, every board position below is
measured looking at the front of the enclosure, which mirrors the board's
own top view left-to-right. Dimensions marked VERIFY should be checked with
calipers before the first print.
"""
import math
import os

import cadquery as cq

# ---------------------------------------------------------------- boards
# Adafruit VL53L1X breakout (3967). Hole pattern from Jon's Onshape v1.3
# plate, known to fit: two holes on a diagonal, 20.4 x 12.8 mm apart.
SENSOR_L, SENSOR_W, SENSOR_PCB_T = 25.4, 17.8, 1.6
SENSOR_HOLE_DX, SENSOR_HOLE_DY = 20.4, 12.8
SENSOR_HOLE_D = 2.5
SENSOR_FRONT_CLEAR = 3.2       # JST SH connectors stand ~2.9 mm off the face
CHIP_DX, CHIP_DY = 0.0, 0.0    # chip offset from board centre. VERIFY

# Adafruit QT Py S3 2MB PSRAM (5700): 21.7 x 17.8 mm.
QTPY_L, QTPY_W = 21.7, 17.8
QTPY_PCB_T = 1.0               # VERIFY
QTPY_FRONT_CLEAR = 3.5         # tallest top-side part (USB-C jack). VERIFY
QTPY_BACK_CLEAR = 3.4          # STEMMA QT plug on the underside. VERIFY
# Buttons sit beside the USB-C jack: distance from the USB-end edge, and
# offset from the centreline as seen from the front. VERIFY both, and
# which side is BOOT. BOOT gets the flexure button, RESET the pinhole.
BTN_FROM_USB_EDGE = 3.0
BTN_OFFSET_Y = 6.5
BOOT_SIDE = 1                  # +1 or -1: which side BOOT is on, seen from the front
BTN_H = 1.5                    # button top above the PCB face. VERIFY
USB_SLOT_W, USB_SLOT_H = 9.5, 4.0   # receptacle opening; plug overmold sits outside

# ---------------------------------------------------------------- shell
WALL = 2.0
FRONT_T = 2.0
BACK_T = 2.5
CLEAR = 0.4                     # board-to-wall clearance
GAP = 10.0                      # between the boards: cable fold + magnets
CORNER_R = 3.0
FIT = 0.2

THROAT_L, THROAT_W = 10.0, 8.0  # aperture at the inside face
APERTURE_FLARE = 40.0           # degrees; clears the 27 deg receiver FOV

DIFFUSER_T = 0.6

# flexure button: a tongue cut free on three sides, hinged on the -X side
FLEX_L, FLEX_W, FLEX_T, FLEX_SLOT = 7.0, 5.5, 1.0, 0.6
PLUNGER_D = 2.4
PINHOLE_D = 1.6

# board snap hooks
HOOK_W, HOOK_T, HOOK_LIP = 4.0, 1.2, 0.6

# back snaps: cantilever arms on the back, catching a groove in the walls
SNAP_W, SNAP_T, SNAP_LIP = 5.0, 1.2, 0.7

# magnets: 8 mm x 2 mm discs, sealed inside the back. The back prints wall
# side down: MAG_FLOOR of skin, then the pocket, then a pause to drop the
# magnets in, then MAG_ROOF printed over them. Keep all three multiples of
# LAYER_H so the pocket top lands on a layer boundary.
MAGNETS = True
MAG_D, MAG_H = 8.3, 2.2         # pocket: 0.3 mm over diameter, 0.2 mm headroom
MAG_FLOOR = 0.6                 # plastic between magnet and the steel
MAG_ROOF = 0.8                  # sealed over the magnet after the pause
MAG_WALL = 0.8                  # pad rim around the pocket, inside the back
LAYER_H = 0.2

# wall screws: #6 flat head
WALL_SCREW_D, WALL_CSK_D = 3.6, 7.4

EYEBROW_H, EYEBROW_T, EYEBROW_PEG_D = 7.0, 1.6, 2.0

# ---------------------------------------------------------------- derived
INNER_W = SENSOR_W + 2 * (CLEAR + 2.6)     # room for hooks beside the boards
INNER_L = CLEAR + SENSOR_L + GAP + QTPY_L + CLEAR
OUT_L, OUT_W = INNER_L + 2 * WALL, INNER_W + 2 * WALL

sensor_cx = -INNER_L / 2 + CLEAR + SENSOR_L / 2
qtpy_cx = INNER_L / 2 - QTPY_L / 2 - FIT   # USB end against the +X wall
gap_cx = -INNER_L / 2 + CLEAR + SENSOR_L + GAP / 2

z_in = FRONT_T                                       # inside of the front
sensor_face_z = z_in + SENSOR_FRONT_CLEAR
sensor_back_z = sensor_face_z + SENSOR_PCB_T
qtpy_face_z = z_in + QTPY_FRONT_CLEAR
qtpy_back_z = qtpy_face_z + QTPY_PCB_T
back_in_z = max(qtpy_back_z + QTPY_BACK_CLEAR, sensor_back_z + 1.0)
OUT_H = back_in_z + BACK_T                           # front face to wall

boot_y, reset_y = BOOT_SIDE * BTN_OFFSET_Y, -BOOT_SIDE * BTN_OFFSET_Y
btn_x = INNER_L / 2 - FIT - BTN_FROM_USB_EDGE
snap_z0 = back_in_z - 4.5                            # groove position
snap_xs = (sensor_cx - 7.5, qtpy_cx + 4.5)   # clear of the board hooks
mag_pts = [(gap_cx, 6.0), (gap_cx, -6.0)]
wall_screw_xs = (sensor_cx, qtpy_cx + 3.0)


def front():
    outer = (cq.Workplane("XY").rect(OUT_L, OUT_W).extrude(OUT_H)
             .edges("|Z").fillet(CORNER_R)
             .faces("<Z").edges().chamfer(0.8))
    c = outer.cut(cq.Workplane("XY").workplane(offset=z_in)
                  .rect(INNER_L, INNER_W).extrude(OUT_H))

    # aperture: throat at the inside, flared to the front face
    ax, ay = sensor_cx + CHIP_DX, CHIP_DY
    grow = FRONT_T * math.tan(math.radians(APERTURE_FLARE))
    c = c.cut(cq.Workplane("XY").workplane(offset=-0.01).center(ax, ay)
              .rect(THROAT_L + 2 * grow, THROAT_W + 2 * grow)
              .workplane(offset=FRONT_T + 0.02).rect(THROAT_L, THROAT_W).loft())

    # sensor: two support posts with locating pegs through the board's holes
    holes = [(sensor_cx + SENSOR_HOLE_DX / 2, SENSOR_HOLE_DY / 2),
             (sensor_cx - SENSOR_HOLE_DX / 2, -SENSOR_HOLE_DY / 2)]
    c = c.union(cq.Workplane("XY").workplane(offset=z_in).pushPoints(holes)
                .circle(2.3).extrude(SENSOR_FRONT_CLEAR))
    c = c.union(cq.Workplane("XY").workplane(offset=sensor_face_z).pushPoints(holes)
                .circle(SENSOR_HOLE_D / 2 - 0.15).extrude(SENSOR_PCB_T + 0.6))
    # two hooks on the long edges
    for s in (1, -1):
        y = s * (SENSOR_W / 2 + FIT + HOOK_T / 2)
        c = c.union(_board_hook(sensor_cx, y, -s, sensor_back_z))

    # QT Py: ledges along both long edges, an end stop, two hooks
    for s in (1, -1):
        # stop short of the USB end so the ledges clear the buttons
        ledge_l = QTPY_L - 7.0
        ledge = (cq.Workplane("XY").box(ledge_l, 1.2, QTPY_FRONT_CLEAR,
                                        centered=(True, True, False))
                 .translate((qtpy_cx - QTPY_L / 2 + 1.0 + ledge_l / 2,
                             s * (QTPY_W / 2 - 0.4), z_in)))
        c = c.union(ledge)
        y = s * (QTPY_W / 2 + FIT + HOOK_T / 2)
        c = c.union(_board_hook(qtpy_cx - 3.0, y, -s, qtpy_back_z))
    stop = (cq.Workplane("XY").box(1.2, QTPY_W - 6, QTPY_FRONT_CLEAR + QTPY_PCB_T,
                                   centered=(True, True, False))
            .translate((qtpy_cx - QTPY_L / 2 - FIT - 0.6, 0, z_in)))
    c = c.union(stop)

    # diffuser over the QT Py, clear of the buttons
    c = c.cut(cq.Workplane("XY").workplane(offset=DIFFUSER_T)
              .center(qtpy_cx - 3.0, 0).rect(QTPY_L - 9.0, QTPY_W - 5.0)
              .extrude(FRONT_T))

    # flexure button over BOOT: thin the tongue from inside, cut a U slot,
    # add a plunger that reaches the button
    fx0 = btn_x - FLEX_L / 2 - 1.0                # hinge line (-X side)
    tongue = cq.Workplane("XY").center(fx0 + FLEX_L / 2, boot_y).rect(FLEX_L, FLEX_W)
    c = c.cut(tongue.extrude(FRONT_T + 0.01).translate((0, 0, FLEX_T)))
    slot = (cq.Workplane("XY").center(fx0 + FLEX_L / 2, boot_y)
            .rect(FLEX_L + 2 * FLEX_SLOT, FLEX_W + 2 * FLEX_SLOT).extrude(FRONT_T + 1)
            .cut(cq.Workplane("XY").center(fx0 + FLEX_L / 2 - FLEX_SLOT, boot_y)
                 .rect(FLEX_L + FLEX_SLOT, FLEX_W).extrude(FRONT_T + 1)))
    c = c.cut(slot.translate((0, 0, -0.5)))
    plunger_top = qtpy_face_z - BTN_H - 0.3
    c = c.union(cq.Workplane("XY").workplane(offset=FLEX_T - 0.01).center(btn_x, boot_y)
                .circle(PLUNGER_D / 2).extrude(plunger_top - FLEX_T + 0.01))
    # a shallow dimple on the face so a finger finds it
    c = c.cut(cq.Workplane("XY").workplane(offset=-0.01).center(btn_x, boot_y)
              .circle(1.8).extrude(0.3))

    # pinhole over RESET, with a guide tube
    c = c.union(cq.Workplane("XY").workplane(offset=z_in).center(btn_x, reset_y)
                .circle(PINHOLE_D / 2 + 0.8).extrude(qtpy_face_z - BTN_H - 0.6 - z_in))
    c = c.cut(cq.Workplane("XY").workplane(offset=-1).center(btn_x, reset_y)
              .circle(PINHOLE_D / 2).extrude(OUT_H))

    # USB-C slot in the +X wall, centred on the jack
    usb_z = z_in + QTPY_FRONT_CLEAR / 2
    c = c.cut(cq.Workplane("YZ").workplane(offset=OUT_L / 2 - WALL - 1)
              .center(0, usb_z).rect(USB_SLOT_W, USB_SLOT_H).extrude(WALL + 2)
              .edges("|X").fillet(1.2))

    # grooves for the back's snap hooks, in both long walls
    for x in snap_xs:
        for s in (1, -1):
            c = c.cut(cq.Workplane("XY")
                      .box(SNAP_W + 1.0, 2 * (SNAP_LIP + FIT), 1.4,
                           centered=(True, True, False))
                      .translate((x, s * INNER_W / 2, snap_z0)))
    # stop ledges at both ends set how deep the back sits
    for s in (1, -1):
        c = c.union(cq.Workplane("XY").box(1.2, INNER_W - 8, 1.5, centered=(True, True, False))
                    .translate((s * (INNER_L / 2 - 0.6), 0, back_in_z - 1.5)))
    # pry notch at the -X end of the back edge
    c = c.cut(cq.Workplane("XY").box(WALL * 3, 6, 1.6, centered=(True, True, False))
              .translate((-OUT_L / 2, 0, OUT_H - 1.6)))

    # eyebrow peg holes above the aperture (the -X side once mounted)
    ex = ax - THROAT_L / 2 - grow - EYEBROW_T / 2
    for y in (-5.0, 5.0):
        c = c.cut(cq.Workplane("XY").workplane(offset=-0.01).center(ex, y)
                  .circle(EYEBROW_PEG_D / 2 + 0.1).extrude(1.6))
    return c


def _board_hook(x, y, toward, z_board_back):
    """Hook rising from the inside of the front; lip leans toward the board."""
    h = z_board_back - z_in + FIT
    arm = (cq.Workplane("XY").box(HOOK_W, HOOK_T, h + 1.4, centered=(True, True, False))
           .translate((x, y, z_in)))
    edge = y + toward * HOOK_T / 2
    # triangle in YZ: flat catch at the board's back face, ramp above it
    pts = [(edge, z_in + h), (edge + toward * HOOK_LIP, z_in + h),
           (edge, z_in + h + 1.4)]
    lip = (cq.Workplane("YZ").polyline(pts).close()
           .extrude(HOOK_W / 2, both=True).translate((x, 0, 0)))
    return arm.union(lip)


def back():
    pw, pl = INNER_W - 2 * FIT, INNER_L - 2 * FIT
    b = (cq.Workplane("XY").workplane(offset=back_in_z).rect(pl, pw).extrude(BACK_T)
         .edges("|Z").fillet(1.0))
    # snap arms pointing toward the front, hooks outward into the grooves
    arm_len = back_in_z - snap_z0
    for x in snap_xs:
        for s in (1, -1):
            y = s * (pw / 2 - SNAP_T / 2 - 0.6)
            arm = (cq.Workplane("XY").box(SNAP_W, SNAP_T, arm_len, centered=(True, True, False))
                   .translate((x, y, snap_z0)))
            edge = y + s * SNAP_T / 2
            pts = [(edge, snap_z0), (edge, snap_z0 + 1.2),
                   (edge + s * (SNAP_LIP + 0.6), snap_z0 + 1.2),
                   (edge + s * (SNAP_LIP + 0.6), snap_z0 + 0.6)]
            lip = (cq.Workplane("YZ").polyline(pts).close()
                   .extrude(SNAP_W / 2, both=True).translate((x, 0, 0)))
            b = b.union(arm).union(lip)
    # light ribs that press the sensor board against its posts
    for s in (1, -1):
        b = b.union(cq.Workplane("XY").box(8, 1.2, back_in_z - sensor_back_z - FIT,
                                           centered=(True, True, False))
                    .translate((sensor_cx, s * 5.0, sensor_back_z + FIT)))
    # wall screws, countersunk on the inside so the head sits flush
    for x in wall_screw_xs:
        b = b.cut(cq.Workplane("XY").center(x, 0).circle(WALL_SCREW_D / 2).extrude(40))
        h = (WALL_CSK_D - WALL_SCREW_D) / 2
        b = b.cut(cq.Solid.makeCone(WALL_CSK_D / 2, WALL_SCREW_D / 2, h,
                                    pnt=cq.Vector(x, 0, back_in_z - 0.01)))
    if MAGNETS:
        # sealed pockets; a pad on the inside makes room for the roof
        pad_h = MAG_FLOOR + MAG_H + MAG_ROOF - BACK_T
        for (x, y) in mag_pts:
            if pad_h > 0:
                b = b.union(cq.Workplane("XY").workplane(offset=back_in_z - pad_h)
                            .center(x, y).circle(MAG_D / 2 + MAG_WALL).extrude(pad_h))
            b = b.cut(cq.Workplane("XY").workplane(offset=OUT_H - MAG_FLOOR - MAG_H)
                      .center(x, y).circle(MAG_D / 2).extrude(MAG_H))
    return b


def mag_pause_z():
    # print height (from the bed) of the last layer before the pause
    return MAG_FLOOR + MAG_H


def eyebrow():
    # a hood leaning out along the aperture flare, with two pegs
    slope = math.tan(math.radians(APERTURE_FLARE))
    prof = (cq.Workplane("XZ")
            .polyline([(0, 0), (EYEBROW_T, 0),
                       (EYEBROW_T - EYEBROW_H * slope, -EYEBROW_H),
                       (-EYEBROW_H * slope, -EYEBROW_H)]).close()
            .extrude(10.0, both=True))
    pegs = (cq.Workplane("XY").pushPoints([(EYEBROW_T / 2, -5.0), (EYEBROW_T / 2, 5.0)])
            .circle(EYEBROW_PEG_D / 2).extrude(1.4))
    base = cq.Workplane("XY").box(EYEBROW_T + 2.4, 20, 1.0, centered=(True, True, False)) \
        .translate((EYEBROW_T / 2 - 1.2, 0, -1.0))
    return prof.union(base).union(pegs)


def notes():
    return (f"outer {OUT_L:.1f} x {OUT_W:.1f} x {OUT_H:.1f} mm; "
            f"sensor face z={sensor_face_z:.1f}, QT Py face z={qtpy_face_z:.1f}, "
            f"back inside z={back_in_z:.1f}"
            + (f"; magnet pause after the layer at {mag_pause_z():.1f} mm, "
               f"before the layer at {mag_pause_z() + LAYER_H:.1f} mm" if MAGNETS else ""))


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    for old in ("parker-base", "parker-cover"):
        for ext in (".step", ".stl"):
            p = os.path.join(here, old + ext)
            if os.path.exists(p):
                os.remove(p)
    for name, part in (("parker-front", front()), ("parker-back", back()),
                       ("parker-eyebrow", eyebrow())):
        cq.exporters.export(part, os.path.join(here, name + ".step"))
        cq.exporters.export(part, os.path.join(here, name + ".stl"),
                            tolerance=0.02, angularTolerance=0.1)
    print(notes())
