"""
Parker enclosure, v5: snap-together, fitted to Adafruit's board files.

Parametric CadQuery model. Two printed parts:
  front   - the visible shell. Both boards drop into it face-down, each as
            close to the front as its tallest part allows: the VL53L1X on two
            locating pegs, the QT Py ESP32-S3 on side ledges, each between
            two guides; ribs on the back clamp them in place, so nothing on
            the boards has to snap. A small chamfered window over the sensor chip, a
            round open LED window with a light rib, a flexure push button over
            BOOT (calibrate), a pinhole over RESET, and a USB-C slot.
  back    - flat plate that snaps into the front with four latch beams. Each
            beam is a strip along the plate's edge, freed by a slot, with a
            bump that clicks into a groove in the front's wall. The beams
            lie flat in the print, so they flex along the filament instead
            of across layers. The back fits only one way: a key column in one
            corner of the front passes through a notch in it. Screw it to the
            wall, or hold two 8 x 2 mm disc magnets in it: drop them in during
            a print pause, and a ring printed over each edge keeps them in.

Run:  python parker_enclosure.py      (writes STEP + STL next to this file)

Axes: X runs along the length (sensor at -X, USB-C at +X). Y across the
width. Z runs from the front face (z=0, toward the car) to the back (toward
the wall). Mount with the USB-C end pointing down.

Board geometry comes from Adafruit's own files, kept in reference/: the
EagleCAD layouts give part positions and the STEP models give part heights.
sensor_xy() and qtpy_xy() map each board's own coordinates into the
enclosure, so a position read off a layout can be used directly.

Print the front face-down and the back wall-side-down; neither needs
supports. Print the front in white or natural PETG so the NeoPixel shows,
and so the flexure button springs back.
"""
import math
import os

import cadquery as cq

# ---------------------------------------------------------------- boards
# Adafruit VL53L1X breakout (3967), from "Adafruit VL53L1X.brd" and the
# Adafruit_CAD_Parts STEP. Board 25.4 x 17.78, chip centred.
SENSOR_L, SENSOR_W, SENSOR_PCB_T = 25.4, 17.78, 1.57
SENSOR_HOLES = [(2.54, 2.54), (22.86, 15.24)]   # board coords; the diagonal clear of the green LED
SENSOR_HOLE_D = 2.5
SENSOR_TALLEST = 2.96          # STEMMA QT jacks at both ends
CHIP_BX, CHIP_BY = 12.7, 8.86  # chip centre, board coords
CHIP_L, CHIP_W = 2.5, 4.9      # along the board's length, across it
CHIP_H = 1.6                   # chip top above the board face

# Adafruit QT Py ESP32-S3 (5426), from "Adafruit QT Py ESP32-S3.brd" and the
# STEP. Board coords: x across the board, y along it, USB-C at +y.
QTPY_BX0, QTPY_BX1 = -10.8585, 6.9215
QTPY_BY0, QTPY_BY1 = -0.762, 19.939
QTPY_L, QTPY_W = QTPY_BY1 - QTPY_BY0, QTPY_BX1 - QTPY_BX0     # 20.7 x 17.78
QTPY_PCB_T = 1.57              # Adafruit's model says 1.57. VERIFY with calipers
QTPY_TALLEST = 3.2             # USB-C shell above the board face
QTPY_UNDER = 1.1               # tallest part on the underside
BOOT_B = (-4.7625, 10.287)     # Q1 BOOT0, board coords
RESET_B = (-4.7625, 6.35)      # Q2 reset
BTN_H = 1.9                    # button plunger top above the board face
LED_B = (2.2352, 6.2357)       # SK6805-1515 NeoPixel
LED_NEIGHBOUR_H = 1.0          # capacitors beside the LED (C6, C8)
STEMMA_BX = (-2.78, 3.22)      # STEMMA QT jack, across the board; opens toward -y
STEMMA_BY = (-0.26, 4.69)      # along the board
STEMMA_H = 2.96
USB_MOUTH_BX = (-6.44, 2.5)    # receptacle mouth, 8.94 x 3.21
USB_MOUTH_H = 3.21             # mouth sits on the board face

# ---------------------------------------------------------------- shell
WALL = 2.0
USB_WALL = 1.2                 # thinner end wall, so the plug seats fully
FRONT_T = 1.2
BACK_T = 2.5
FACE_CLEAR = 0.2               # tallest board part to the inside of the front
CLEAR = 0.4                    # board-to-wall clearance
GAP = 10.0                     # between the boards: plugs, cable fold, magnets
CORNER_R = 3.0
FIT = 0.2
BED_CHAMFER = 0.4              # on edges that sit on the build plate

# sensor window: a boss reaches down to just above the chip, with a window
# tight around the chip at its bottom, flaring out to the front face
WINDOW_MARGIN = 0.3            # each side of the chip, at the chip
CHIP_GAP = 0.3                 # boss to chip top
WINDOW_FLARE = 40.0            # degrees from the axis; the receiver FOV is 27 deg full
BOSS_L, BOSS_W = 8.0, 10.0     # boss footprint, clear of the STEMMA jacks

# LED window: round, thin, with a rib around it down toward the board
LED_WIN_D = 3.0
DIFFUSER_T = 0.0               # 0 = open hole; a 0.6 mm skin of white PETG was too dim
LED_RIB_ID, LED_RIB_T = 3.0, 0.8

# flexure button over BOOT: a tongue cut free on three sides, hinged on its
# +X end, with the button near its free (-X) end, clear of the RESET pinhole
FLEX_L, FLEX_W, FLEX_T, FLEX_SLOT = 7.0, 4.5, 1.0, 0.6
FLEX_FREE = 1.5                # tongue past the button centre, free end
PLUNGER_D = 2.4
PLUNGER_GAP = 0.3
PINHOLE_D, PINHOLE_WALL = 1.6, 0.6
USB_SLOT_PAD = 0.3             # each side of the receptacle mouth

# boards: no snap hooks (printed upright, they broke after one use). Plain
# guides beside each board locate it, and ribs on the back clamp it against
# the front's posts and ledges, CLAMP_GAP short of touching.
GUIDE_W, GUIDE_T = 4.0, 1.2
CLAMP_GAP = 0.1

# back latches: a beam along each long edge of the plate, fixed at both ends
# and freed by a slot behind it, with a bump in the middle that clicks into
# a groove in the front's wall. 45 degree ramps both ways: it prints without
# overhangs and pulls apart by hand. Peak strain ~12 * bump * t / L^2 = 2.3%.
LATCH_L, LATCH_T, LATCH_SLOT = 16.0, 1.0, 0.8
LATCH_BUMP, LATCH_BUMP_L, LATCH_FLAT = 0.5, 5.0, 0.4

# corner columns: the back rests on three; the fourth is the orientation key
# and passes through a notch in the back, so the back fits one way only
KEY_X, KEY_Y = 2.5, 2.6

# magnets: 8 mm x 2 mm discs, held in the back. The back prints wall side
# down: MAG_FLOOR of skin, then the pocket, then a pause to drop the magnets
# in, then a ring MAG_RING_T thick printed over each magnet's edge. The open
# centre lets you push a magnet out of a test print. Keep the thicknesses
# multiples of LAYER_H so the pocket top lands on a layer boundary.
MAGNETS = True
MAG_D, MAG_H = 8.3, 2.2         # pocket: 0.3 mm over diameter, 0.2 mm headroom
MAG_FLOOR = 0.6                 # plastic between magnet and the steel
MAG_RING_T = 0.6                # printed over the magnet's edge after the pause (3 layers)
MAG_RING_ID = 6.0               # open centre; the ring covers 1 mm of the magnet's edge
MAG_WALL = 0.6                  # pad rim; keeps the pads 0.25 mm clear of both boards in X
LAYER_H = 0.2

# wall screws: #6 flat head
WALL_SCREW_D, WALL_CSK_D = 3.6, 7.4

# ---------------------------------------------------------------- derived
INNER_W = SENSOR_W + 2 * (CLEAR + 2.6)     # room for guides and latches beside the boards
INNER_L = CLEAR + SENSOR_L + GAP + QTPY_L + FIT
OUT_X0, OUT_X1 = -INNER_L / 2 - WALL, INNER_L / 2 + USB_WALL
OUT_L, OUT_W = OUT_X1 - OUT_X0, INNER_W + 2 * WALL

z_in = FRONT_T                                       # inside of the front
sensor_face_z = z_in + SENSOR_TALLEST + FACE_CLEAR
sensor_back_z = sensor_face_z + SENSOR_PCB_T
qtpy_face_z = z_in + QTPY_TALLEST + FACE_CLEAR
qtpy_back_z = qtpy_face_z + QTPY_PCB_T
back_in_z = max(qtpy_back_z + QTPY_UNDER, sensor_back_z) + 0.3
OUT_H = back_in_z + BACK_T                           # front face to wall

sensor_x0 = -INNER_L / 2 + CLEAR                     # board's -X edge
qtpy_x1 = INNER_L / 2 - FIT                          # board's USB edge


def sensor_xy(bx, by):
    """VL53L1X board coords -> enclosure X, Y (board face-down)."""
    return sensor_x0 + bx, -(by - SENSOR_W / 2)


def qtpy_xy(bx, by):
    """QT Py board coords -> enclosure X, Y (board face-down, USB at +X)."""
    return qtpy_x1 - (QTPY_BY1 - by), bx - (QTPY_BX0 + QTPY_BX1) / 2


sensor_cx = sensor_x0 + SENSOR_L / 2
qtpy_x0 = qtpy_x1 - QTPY_L
qtpy_cx = qtpy_x1 - QTPY_L / 2
gap_cx = sensor_x0 + SENSOR_L + GAP / 2
chip_x, chip_y = sensor_xy(CHIP_BX, CHIP_BY)
chip_top_z = sensor_face_z - CHIP_H
boss_z = chip_top_z - CHIP_GAP                       # bottom of the window boss
boot_x, boot_y = qtpy_xy(*BOOT_B)
reset_x, reset_y = qtpy_xy(*RESET_B)
led_x, led_y = qtpy_xy(*LED_B)
btn_top_z = qtpy_face_z - BTN_H

latch_xs = (-16.0, 16.0)       # clear of the corner columns, magnets and screws
mag_pts = [(gap_cx, 6.0), (gap_cx, -6.0)]
wall_screw_xs = (sensor_cx, qtpy_cx + 3.0)
corners = [(sx * (INNER_L / 2 - KEY_X / 2), sy * (INNER_W / 2 - KEY_Y / 2))
           for sx in (1, -1) for sy in (1, -1)]
key_corner = corners[0]                              # +X (USB end), +Y


def window_grow(depth):
    return depth * math.tan(math.radians(WINDOW_FLARE))


def front():
    outer = (cq.Workplane("XY").center((OUT_X0 + OUT_X1) / 2, 0)
             .rect(OUT_L, OUT_W).extrude(OUT_H)
             .edges("|Z").fillet(CORNER_R)
             .faces("<Z").edges().chamfer(0.8))
    c = outer.cut(cq.Workplane("XY").workplane(offset=z_in)
                  .rect(INNER_L, INNER_W).extrude(OUT_H))

    # sensor window: a boss down to just above the chip, with a window tight
    # around the chip at its bottom, flaring out to the front face
    c = c.union(cq.Workplane("XY").workplane(offset=z_in - 0.01).center(chip_x, chip_y)
                .rect(BOSS_L, BOSS_W).extrude(boss_z - z_in + 0.01)
                .edges("|Z").chamfer(1.0))
    wl, ww = CHIP_L + 2 * WINDOW_MARGIN, CHIP_W + 2 * WINDOW_MARGIN
    grow = window_grow(boss_z)
    c = c.cut(cq.Workplane("XY").workplane(offset=-0.01).center(chip_x, chip_y)
              .rect(wl + 2 * grow, ww + 2 * grow)
              .workplane(offset=boss_z + 0.02).rect(wl, ww).loft())

    # sensor: two support posts with locating pegs through the board's holes
    holes = [sensor_xy(*h) for h in SENSOR_HOLES]
    c = c.union(cq.Workplane("XY").workplane(offset=z_in - 0.01).pushPoints(holes)
                .circle(2.0).extrude(sensor_face_z - z_in + 0.01))
    c = c.union(cq.Workplane("XY").workplane(offset=sensor_face_z).pushPoints(holes)
                .circle(SENSOR_HOLE_D / 2 - 0.15).extrude(SENSOR_PCB_T + 0.6))
    # two guides on the long edges
    for s in (1, -1):
        y = s * (SENSOR_W / 2 + FIT + GUIDE_T / 2)
        c = c.union(_board_guide(sensor_cx, y, sensor_back_z))

    # QT Py: ledges along both long edges (only castellated pads there),
    # two stops at the far end either side of the STEMMA QT jack, two guides
    for s in (1, -1):
        ledge = (cq.Workplane("XY").box(QTPY_L - 2.0, 1.2, qtpy_face_z - z_in + 0.01,
                                        centered=(True, True, False))
                 .translate((qtpy_cx, s * (QTPY_W / 2 - 0.4), z_in - 0.01)))
        c = c.union(ledge)
        y = s * (QTPY_W / 2 + FIT + GUIDE_T / 2)
        c = c.union(_board_guide(qtpy_cx - 3.0, y, qtpy_back_z))
    jy0 = qtpy_xy(STEMMA_BX[0], 0)[1] - 1.0          # the jack, plus room for the plug
    jy1 = qtpy_xy(STEMMA_BX[1], 0)[1] + 1.0
    for y0, y1 in ((-QTPY_W / 2, jy0), (jy1, QTPY_W / 2)):
        if y1 - y0 < 1.5:
            continue
        c = c.union(cq.Workplane("XY").box(1.2, y1 - y0, qtpy_back_z - z_in + 0.01,
                                           centered=(True, True, False))
                    .translate((qtpy_x0 - FIT - 0.6, (y0 + y1) / 2, z_in - 0.01)))

    # round LED window, thin, with a rib around it toward the board
    c = c.cut(cq.Workplane("XY").workplane(offset=DIFFUSER_T - 0.01).center(led_x, led_y)
              .circle(LED_WIN_D / 2).extrude(FRONT_T))
    rib_bottom = qtpy_face_z - LED_NEIGHBOUR_H - 0.2
    rib = (cq.Workplane("XY").workplane(offset=z_in - 0.01).center(led_x, led_y)
           .circle(LED_RIB_ID / 2 + LED_RIB_T).circle(LED_RIB_ID / 2)
           .extrude(rib_bottom - z_in + 0.01))
    # the STEMMA QT jack sits beside the LED: the rib stops short of it
    jx1 = qtpy_xy(0, STEMMA_BY[1])[0] + 0.3
    rib = rib.cut(cq.Workplane("XY").box(jx1 - qtpy_x0, QTPY_W, 10, centered=(False, True, False))
                  .translate((qtpy_x0, 0, qtpy_face_z - STEMMA_H - 0.2)))
    c = c.union(rib)

    # flexure button over BOOT: a U slot frees a tongue hinged on its +X end;
    # thin the tongue from inside, and add a plunger down to the button
    t_cx = boot_x - FLEX_FREE + FLEX_L / 2
    c = c.cut(cq.Workplane("XY").workplane(offset=FLEX_T).center(t_cx, boot_y)
              .rect(FLEX_L, FLEX_W).extrude(FRONT_T))
    slot = (cq.Workplane("XY").center(t_cx - FLEX_SLOT / 2, boot_y)
            .rect(FLEX_L + FLEX_SLOT, FLEX_W + 2 * FLEX_SLOT).extrude(FRONT_T + 1)
            .cut(cq.Workplane("XY").center(t_cx, boot_y)
                 .rect(FLEX_L, FLEX_W).extrude(FRONT_T + 1)))
    c = c.cut(slot.translate((0, 0, -0.5)))
    c = c.union(cq.Workplane("XY").workplane(offset=FLEX_T - 0.01).center(boot_x, boot_y)
                .circle(PLUNGER_D / 2).extrude(btn_top_z - PLUNGER_GAP - FLEX_T + 0.01))
    # a shallow dimple on the face so a finger finds it
    c = c.cut(cq.Workplane("XY").workplane(offset=-0.01).center(boot_x, boot_y)
              .circle(1.6).extrude(0.3))

    # pinhole over RESET, with a guide tube
    c = c.union(cq.Workplane("XY").workplane(offset=z_in - 0.01).center(reset_x, reset_y)
                .circle(PINHOLE_D / 2 + PINHOLE_WALL)
                .extrude(btn_top_z - 0.4 - z_in + 0.01))
    c = c.cut(cq.Workplane("XY").workplane(offset=-1).center(reset_x, reset_y)
              .circle(PINHOLE_D / 2).extrude(OUT_H))

    # USB-C slot in the +X wall, around the receptacle mouth
    my0 = qtpy_xy(USB_MOUTH_BX[0], 0)[1]
    my1 = qtpy_xy(USB_MOUTH_BX[1], 0)[1]
    mz0, mz1 = qtpy_face_z - USB_MOUTH_H, qtpy_face_z
    c = c.cut(cq.Workplane("YZ").workplane(offset=INNER_L / 2 - 1)
              .center((my0 + my1) / 2, (mz0 + mz1) / 2)
              .rect(my1 - my0 + 2 * USB_SLOT_PAD, mz1 - mz0 + 2 * USB_SLOT_PAD)
              .extrude(USB_WALL + 2)
              .edges("|X").chamfer(0.8))

    # grooves for the back's latch bumps, in both long walls
    for x in latch_xs:
        for s in (1, -1):
            c = c.cut(_latch_bump(x, s, s * (INNER_W / 2 - 0.01), LATCH_BUMP + FIT,
                                  LATCH_BUMP_L + 2 * FIT, grow=FIT))
    # corner columns: the back rests on three, the key runs full height
    for (x, y) in corners:
        top = OUT_H if (x, y) == key_corner else back_in_z
        c = c.union(cq.Workplane("XY").box(KEY_X, KEY_Y, top - z_in + 0.01,
                                           centered=(True, True, False))
                    .translate((x, y, z_in - 0.01)))
    # pry notch at the -X end of the back edge
    c = c.cut(cq.Workplane("XY").box(WALL * 3, 6, 1.6, centered=(True, True, False))
              .translate((OUT_X0, 0, OUT_H - 1.6)))
    return c


def _latch_bump(x, s, y_base, depth, length, grow=0.0):
    """Bump (or groove, with grow) on a long side: 45 degree ramps, flat top.
    y_base is where it starts; it sticks out by depth toward s * Y."""
    z0 = back_in_z - grow
    z1 = z0 + depth
    z2 = z1 + LATCH_FLAT + 2 * grow
    z3 = z2 + depth
    pts = [(y_base, z0), (y_base + s * depth, z1), (y_base + s * depth, z2), (y_base, z3)]
    return (cq.Workplane("YZ").polyline(pts).close()
            .extrude(length / 2, both=True).translate((x, 0, 0)))


def _board_guide(x, y, z_board_back):
    """Post beside a board's edge, up to its back face: locates, doesn't flex."""
    return (cq.Workplane("XY").box(GUIDE_W, GUIDE_T, z_board_back - z_in + 0.01,
                                   centered=(True, True, False))
            .translate((x, y, z_in - 0.01)))


def back():
    pw, pl = INNER_W - 2 * FIT, INNER_L - 2 * FIT
    b = (cq.Workplane("XY").workplane(offset=back_in_z).rect(pl, pw).extrude(BACK_T)
         .edges("|Z").fillet(1.0)
         .faces(">Z").edges().chamfer(BED_CHAMFER))
    # notch that fits the front's key column: the back goes in one way only
    b = b.cut(cq.Workplane("XY").box(KEY_X + 2 * FIT, KEY_Y + 2 * FIT, 40)
              .translate((key_corner[0] + FIT, key_corner[1] + FIT, back_in_z)))
    # arrow on the wall face pointing to the USB end: mount this end down
    ax0, ay0 = wall_screw_xs[1] - 2.0, -7.0      # beside the screw, away from the notch
    arrow = (cq.Workplane("XY").workplane(offset=OUT_H - 0.4)
             .polyline([(ax0, ay0 + 2.5), (ax0 + 4.0, ay0), (ax0, ay0 - 2.5)]).close()
             .extrude(1.0))
    b = b.cut(arrow)
    # latch beams: a slot frees a strip along each long edge; a bump in the
    # middle of the strip clicks into the groove in the front's wall
    for x in latch_xs:
        for s in (1, -1):
            slot_y = s * (pw / 2 - LATCH_T - LATCH_SLOT / 2)
            b = b.cut(cq.Workplane("XY").box(LATCH_L, LATCH_SLOT, 40).translate((x, slot_y, 0))
                      .edges("|Z").fillet(LATCH_SLOT / 2 - 0.01))
            b = b.union(_latch_bump(x, s, s * (pw / 2 - 0.01), LATCH_BUMP, LATCH_BUMP_L))
    # ribs that clamp the boards: the sensor against its posts, the QT Py
    # against its ledges (along its long edges, where the underside is bare)
    for s in (1, -1):
        b = b.union(cq.Workplane("XY").box(8, 1.2, back_in_z - sensor_back_z - CLAMP_GAP + 0.01,
                                           centered=(True, True, False))
                    .translate((sensor_cx, s * 5.0, sensor_back_z + CLAMP_GAP)))
        b = b.union(cq.Workplane("XY").box(QTPY_L - 4.0, 1.0,
                                           back_in_z - qtpy_back_z - CLAMP_GAP + 0.01,
                                           centered=(True, True, False))
                    .translate((qtpy_cx, s * (QTPY_W / 2 - 0.6), qtpy_back_z + CLAMP_GAP)))
    # wall screws, countersunk on the inside so the head sits flush
    for x in wall_screw_xs:
        b = b.cut(cq.Workplane("XY").center(x, 0).circle(WALL_SCREW_D / 2).extrude(40))
        h = (WALL_CSK_D - WALL_SCREW_D) / 2
        b = b.cut(cq.Solid.makeCone(WALL_CSK_D / 2, WALL_SCREW_D / 2, h,
                                    pnt=cq.Vector(x, 0, back_in_z - 0.01)))
    if MAGNETS:
        # pockets with a retaining ring; a pad on the inside makes room for it
        pad_h = MAG_FLOOR + MAG_H + MAG_RING_T - BACK_T
        for (x, y) in mag_pts:
            if pad_h > 0:
                b = b.union(cq.Workplane("XY").workplane(offset=back_in_z - pad_h)
                            .center(x, y).circle(MAG_D / 2 + MAG_WALL).extrude(pad_h + 0.01))
            b = b.cut(cq.Workplane("XY").workplane(offset=OUT_H - MAG_FLOOR - MAG_H)
                      .center(x, y).circle(MAG_D / 2).extrude(MAG_H))
            b = b.cut(cq.Workplane("XY").workplane(offset=back_in_z - pad_h - 0.01)
                      .center(x, y).circle(MAG_RING_ID / 2).extrude(MAG_RING_T + 0.02))
    return b


def mag_pause_z():
    # print height (from the bed) of the last layer before the pause
    return MAG_FLOOR + MAG_H


def notes():
    return (f"outer {OUT_L:.1f} x {OUT_W:.1f} x {OUT_H:.1f} mm; "
            f"sensor face z={sensor_face_z:.2f}, QT Py face z={qtpy_face_z:.2f}, "
            f"back inside z={back_in_z:.2f}"
            + (f"; magnet pause after the layer at {mag_pause_z():.1f} mm, "
               f"before the layer at {mag_pause_z() + LAYER_H:.1f} mm" if MAGNETS else ""))


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    for old in ("parker-eyebrow",):
        for ext in (".step", ".stl"):
            if os.path.exists(os.path.join(here, old + ext)):
                os.remove(os.path.join(here, old + ext))
    for name, part in (("parker-front", front()), ("parker-back", back())):
        cq.exporters.export(part, os.path.join(here, name + ".step"))
        cq.exporters.export(part, os.path.join(here, name + ".stl"),
                            tolerance=0.02, angularTolerance=0.1)
    print(notes())
