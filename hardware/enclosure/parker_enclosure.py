"""
Parker enclosure, v9: snap-together, fitted to Adafruit's board files.

Parametric CadQuery model. Three printed parts:
  front   - the visible shell. Both boards drop into it face-down, each as
            close to the front as its tallest part allows: the VL53L1X on two
            locating pegs, the QT Py ESP32-S3 on side ledges, with the long
            walls as guides; ribs on the back clamp them in place, so nothing on
            the boards has to snap. A small chamfered window over the sensor chip, a
            LED window one layer thick (the LED shines through it) inside a
            light rib, a round hole for the
            button cap over BOOT (calibrate), a pinhole over RESET, a USB-C
            slot, and a pry slot centered on the USB end at the seam.
  back    - flat plate with a hook at its sensor (top) end and a latch beam
            at its USB (bottom) end: a strip along the plate's edge, freed by
            a slot, with two bumps that click into grooves in the end wall. The
            beam lies flat in the print, so it flexes along the filament
            instead of across layers. The hook makes it fit one way only. The
            assembled case hangs on two screws through keyholes in the back,
            or on steel with two 8 x 2 mm disc magnets: drop them in during a
            print pause, and a ring printed over each edge keeps them in.
  button  - a round cap for BOOT. It drops into its hole from inside the
            front before the QT Py goes in; a flange with a 45 degree seat
            keeps it captive, and the board's own switch springs it back.

Run:  python parker_enclosure.py      (writes STEP + STL next to this file)

Axes: X runs along the length (sensor at -X, USB-C at +X). Y across the
width. Z runs from the front face (z=0, toward the car) to the back (toward
the wall). Mount with the USB-C end pointing down.

Board geometry comes from Adafruit's own files, kept in reference/: the
EagleCAD layouts give part positions and the STEP models give part heights.
sensor_xy() and qtpy_xy() map each board's own coordinates into the
enclosure, so a position read off a layout can be used directly.

Print the front and the button face-down and the back wall-side-down;
none needs supports. Print the front in white or natural PETG so the
NeoPixel shows.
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
QTPY_IC_BX, QTPY_IC_BY, QTPY_IC_H = (-1.5, 1.5), (7.61, 10.61), 1.4   # 3 x 3 mm part beside the LED (STEP model)
STEMMA_BX = (-2.78, 3.22)      # STEMMA QT jack, across the board; opens toward -y
STEMMA_BY = (-0.26, 4.69)      # along the board
STEMMA_H = 2.96
USB_MOUTH_BX = (-6.44, 2.5)    # receptacle mouth, 8.94 x 3.21
USB_MOUTH_H = 3.21             # mouth sits on the board face

# ---------------------------------------------------------------- shell
WALL = 2.0                     # the -X (top) end, which holds the hook groove
SIDE_WALL = 1.6                # long walls: they only guide the boards
USB_WALL = 1.2                 # thinner end wall, so the plug seats fully
FRONT_T = 1.2
BACK_T = 2.5
FACE_CLEAR = 0.2               # tallest board part to the inside of the front
CLEAR = 0.4                    # sensor to the -X wall
SIDE_CLEAR = 0.25              # boards to the long walls, which guide them
GAP = 10.0                     # between the boards: plugs, cable fold, magnets
CORNER_R = 2.5
FIT = 0.2
BED_CHAMFER = 0.4              # on edges that sit on the build plate

# sensor window: a boss reaches down to just above the chip, with a window
# tight around the chip at its bottom, flaring out to the front face
WINDOW_MARGIN = 0.3            # each side of the chip, at the chip
CHIP_GAP = 0.3                 # boss to chip top
WINDOW_FLARE = 40.0            # degrees from the axis; the receiver FOV is 27 deg full
BOSS_L, BOSS_W = 8.0, 10.0     # boss footprint, clear of the STEMMA jacks

# LED window: the LED shines through a skin one layer thick (the front's
# first layer on the bed, so it needs no bridging and the face looks unbroken
# when the LED is off), inside a rib that keeps the light in. The STEMMA QT
# jack shadows the sensor side, so the window starts at the jack's edge and
# grows toward USB: the LED sits off centre. At 5 mm the edge gets about a
# third of the brightness over the LED (Lambertian estimate). v7's 0.6 mm
# white skin was too dim; set LED_SKIN = 0 for an open hole.
LED_WIN_D = 5.0
LED_SKIN = 0.2
LED_RIB_T = 0.8
# small holes in the face close up with first-layer squish: a 45 degree
# chamfer on their bed edge keeps them open
HOLE_CHAMFER = 0.3

# button cap over BOOT: a separate round cap in a round hole. Its head stands
# CAP_PROUD out of the face; a 45 degree cone under the head seats in a matching
# countersink inside the front, and a flange above it keeps it from falling
# out. Both 45 degree faces print without supports. The plunger stops CAP_GAP
# short of the switch, so the cap floats that much and the switch returns it.
CAP_D, CAP_PROUD, CAP_CLEAR = 3.6, 1.2, 0.15
CAP_SEAT = 0.5                 # height of the 45 degree seat, ending at the inside face
CAP_FLANGE_T = 0.4
# v8's first print held BOOT down with a 0.2 mm gap, so the real switch stands at
# least ~0.45 mm taller than Adafruit's model (0.2 gap + ~0.25 travel). Tune with the test caps
# The 0.7 test cap worked on the v9 print (0.9 and 1.1 were the other tries).
CAP_PLUNGER_D, CAP_GAP = 2.4, 0.7
CAP_TEST_GAPS = ()             # extra caps to print, to find the right nose length
PINHOLE_D, PINHOLE_WALL = 1.6, 0.5
# the guide tube stops this far short of RESET by Adafruit's model. 0.4 pressed
# RESET on the v9 print: the real switches stand taller than the model (see CAP_GAP)
PINHOLE_TUBE_GAP = 0.8
USB_SLOT_PAD = 0.3             # each side of the receptacle mouth

# boards: no snap hooks (printed upright, they broke after one use). The long
# walls locate them, and ribs and bosses on the back clamp them against the
# front's posts and ledges. The back rests on the boards: CLAMP_GAP is 0.
CLAMP_GAP = 0.0

# the back hooks in at the top (sensor, -X) end and latches at the bottom
# (USB, +X) end: tilt it, slide the hook into the groove in the -X wall, then
# swing the USB end down until the latches click.
BACK_FIT = 0.1                 # back to the walls, all round
# hook: a tongue across the middle of the -X edge, with a 45 degree back face
# so it prints without overhang, in a matching groove in the -X wall
HOOK_W, HOOK_DEPTH, HOOK_FLAT, HOOK_FIT = 12.0, 1.0, 0.4, 0.05
HOOK_RELIEF = 0.4              # lets the hook swing in with the USB end tilted up
# latch: a beam along the back's USB (+X) edge, fixed at both ends and freed
# by a slot behind it, with two bumps either side of the middle that click
# into grooves in the USB end wall; the pry slot sits between them. 45 degree
# ramps both ways: it prints without overhangs and pulls apart by hand. The
# beam is thinner than v7's (0.8 vs 1.0) because two off-centre bumps make it
# stiffer; peak strain stays around 2%.
# The groove sits LATCH_PRELOAD lower than the bump, so the bump's ramp keeps
# pulling the back down onto the boards: no rattle.
LATCH_L, LATCH_T, LATCH_SLOT = 14.0, 0.8, 0.8
LATCH_BUMP, LATCH_BUMP_L, LATCH_FLAT = 0.5, 2.5, 0.4
LATCH_BUMP_Y = 3.0             # each bump's centre, either side of the pry slot
LATCH_FIT, LATCH_PRELOAD = 0.05, 0.1
# pry slot at the bottom (USB) end, at the seam, centred between the grooves:
# a 3 mm flat screwdriver fits
PRY_W, PRY_H, PRY_Y = 3.0, 1.2, 0.0

# logo, debossed into the wall side of the back (Jon's JP mark: four bars,
# from JP_logo.svg, 600 x 600 viewBox), with the top of the mark toward -X
LOGO_RECTS = [(50, 450, 100, 100), (183, 50, 100, 500), (317, 50, 100, 500), (450, 50, 100, 400)]
LOGO_SIZE, LOGO_DEPTH = 12.0, 0.4    # mm across the mark's 500-unit extent
# screw label, debossed beside the keyholes, reading upright when mounted
LABEL_TEXT, LABEL_FONT, LABEL_SIZE = "#6/M3", "DIN Alternate", 6.0

# magnets: 8 mm x 2 mm discs, held in the back. The back prints wall side
# down: MAG_FLOOR of skin, then the pocket, then a pause to drop the magnets
# in, then a ring MAG_RING_T thick printed over each magnet's edge. The open
# centre lets you push a magnet out of a test print. Keep the thicknesses
# multiples of LAYER_H so the pocket top lands on a layer boundary.
MAGNETS = True
MAG_D, MAG_H = 8.3, 2.2         # pocket: 0.3 mm over diameter, 0.2 mm headroom
MAG_FLOOR = 0.4                 # plastic between magnet and the steel (2 layers)
MAG_RING_T = 0.6                # printed over the magnet's edge after the pause (3 layers)
# solid lid over each magnet (0): its first layer bridges the pocket, held all
# round. The v9 open ring (6.0, covering 1 mm of the magnet's edge) left a
# free inner edge 0.2 mm over the magnet that drooped. Set 6.0 to restore it.
MAG_RING_ID = 0.0
MAG_WALL = 0.6                  # pad rim; keeps the pads 0.25 mm clear of both boards in X
MAG_Y = 4.4                     # each side of the centre line; the pads merge between them
LAYER_H = 0.2
# score line: a narrow 90 degree V across the back's inside face, through
# both magnets' centres, the short way. It scores each lid down to its first
# (bridging) layer, so the lid snaps there to free its magnet.
SNAP_GROOVE = True

# keyholes, so the assembled device hangs on two screws. Pan or button head
# screws up to KH_HEAD_D across and kh_head_h() tall (M3 or #6). The head
# drops into the round end and slides up the slot; a pocket behind the slot
# holds it, inside a boss that also clamps the sensor board.
KH_HEAD_D, KH_SLOT_W, KH_TRAVEL = 7.0, 4.0, 5.0
KH_FLOOR, KH_ROOF, KH_WALL = 1.0, 0.6, 0.6

# ---------------------------------------------------------------- derived
INNER_W = SENSOR_W + 2 * SIDE_CLEAR
INNER_L = CLEAR + SENSOR_L + GAP + QTPY_L + FIT
OUT_X0, OUT_X1 = -INNER_L / 2 - WALL, INNER_L / 2 + USB_WALL
OUT_L, OUT_W = OUT_X1 - OUT_X0, INNER_W + 2 * SIDE_WALL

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
jack_x1 = qtpy_xy(0, STEMMA_BY[1])[0]                 # the jack's edge nearest USB
win_x, win_y = max(led_x, jack_x1 + LED_WIN_D / 2), led_y
btn_top_z = qtpy_face_z - BTN_H

mag_pts = [(gap_cx, MAG_Y), (gap_cx, -MAG_Y)]
logo_cx, logo_cy = qtpy_cx - 1.0, 0.0                 # over the QT Py, clear of the latch slot
# keyholes over the sensor, side by side; the head drops in at kh_x and
# slides KH_TRAVEL toward -X (up, once mounted)
kh_x, kh_ys = -11.5, (4.4, -4.4)
kh_bottom_z = sensor_back_z + CLAMP_GAP                # boss face, on the sensor board
hook_x_edge = -INNER_L / 2 + BACK_FIT                  # the back's -X edge
latch_x_edge = INNER_L / 2 - BACK_FIT                  # the back's +X edge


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

    # QT Py: ledges along both long edges (only castellated pads there),
    # two stops at the far end either side of the STEMMA QT jack
    for s in (1, -1):
        ledge = (cq.Workplane("XY").box(QTPY_L - 2.0, 1.2, qtpy_face_z - z_in + 0.01,
                                        centered=(True, True, False))
                 .translate((qtpy_cx, s * (QTPY_W / 2 - 0.4), z_in - 0.01)))
        c = c.union(ledge)
    jy0 = qtpy_xy(STEMMA_BX[0], 0)[1] - 1.0          # the jack, plus room for the plug
    jy1 = qtpy_xy(STEMMA_BX[1], 0)[1] + 1.0
    for y0, y1 in ((-QTPY_W / 2, jy0), (jy1, QTPY_W / 2)):
        if y1 - y0 < 1.5:
            continue
        c = c.union(cq.Workplane("XY").box(1.2, y1 - y0, qtpy_back_z - z_in + 0.01,
                                           centered=(True, True, False))
                    .translate((qtpy_x0 - FIT - 0.6, (y0 + y1) / 2, z_in - 0.01)))

    # LED window: a skin one layer thick, with a rib around it toward the board
    c = c.cut(cq.Workplane("XY").workplane(offset=LED_SKIN - 0.01).center(win_x, win_y)
              .circle(LED_WIN_D / 2).extrude(FRONT_T))
    if LED_SKIN == 0:
        c = c.cut(_bed_chamfer(win_x, win_y, LED_WIN_D / 2))
    rib_bottom = qtpy_face_z - LED_NEIGHBOUR_H - 0.2
    rib = (cq.Workplane("XY").workplane(offset=z_in - 0.01).center(win_x, win_y)
           .circle(LED_WIN_D / 2 + LED_RIB_T).circle(LED_WIN_D / 2)
           .extrude(rib_bottom - z_in + 0.01))
    # the STEMMA QT jack sits beside the LED: the rib stops short of it
    jx1 = qtpy_xy(0, STEMMA_BY[1])[0] + 0.3
    rib = rib.cut(cq.Workplane("XY").box(jx1 - qtpy_x0, QTPY_W, 10, centered=(False, True, False))
                  .translate((qtpy_x0, 0, qtpy_face_z - STEMMA_H - 0.2)))
    # and it stops short of the 1.4 mm part toward USB
    ix0, iy0 = qtpy_xy(QTPY_IC_BX[0], QTPY_IC_BY[0])
    ix1, iy1 = qtpy_xy(QTPY_IC_BX[1], QTPY_IC_BY[1])
    rib = rib.cut(cq.Workplane("XY").box(abs(ix1 - ix0) + 0.6, abs(iy1 - iy0) + 0.6, 10,
                                         centered=(True, True, False))
                  .translate(((ix0 + ix1) / 2, (iy0 + iy1) / 2, qtpy_face_z - QTPY_IC_H - 0.2)))
    c = c.union(rib)

    # round hole for the button cap, with a 45 degree countersink inside
    hr = CAP_D / 2 + CAP_CLEAR
    c = c.cut(cq.Workplane("XY").workplane(offset=-0.01).center(boot_x, boot_y)
              .circle(hr).extrude(z_in + 0.02))
    c = c.cut(cq.Workplane("XY").workplane(offset=z_in - CAP_SEAT).center(boot_x, boot_y)
              .circle(hr).workplane(offset=CAP_SEAT + 0.01).circle(hr + CAP_SEAT + 0.01).loft())
    c = c.cut(_bed_chamfer(boot_x, boot_y, hr))

    # pinhole over RESET, with a guide tube
    c = c.union(cq.Workplane("XY").workplane(offset=z_in - 0.01).center(reset_x, reset_y)
                .circle(PINHOLE_D / 2 + PINHOLE_WALL)
                .extrude(btn_top_z - PINHOLE_TUBE_GAP - z_in + 0.01))
    c = c.cut(cq.Workplane("XY").workplane(offset=-1).center(reset_x, reset_y)
              .circle(PINHOLE_D / 2).extrude(OUT_H))
    c = c.cut(_bed_chamfer(reset_x, reset_y, PINHOLE_D / 2))

    # USB-C slot in the +X wall, around the receptacle mouth
    my0 = qtpy_xy(USB_MOUTH_BX[0], 0)[1]
    my1 = qtpy_xy(USB_MOUTH_BX[1], 0)[1]
    mz0, mz1 = qtpy_face_z - USB_MOUTH_H, qtpy_face_z
    c = c.cut(cq.Workplane("YZ").workplane(offset=INNER_L / 2 - 1)
              .center((my0 + my1) / 2, (mz0 + mz1) / 2)
              .rect(my1 - my0 + 2 * USB_SLOT_PAD, mz1 - mz0 + 2 * USB_SLOT_PAD)
              .extrude(USB_WALL + 2)
              .edges("|X").chamfer(0.8))

    # groove for the back's latch bump, in the USB end wall, set a little
    # low so the bump pulls the back down onto the boards
    for s in (1, -1):
        c = c.cut(_latch_bump(INNER_L / 2 - 0.01, LATCH_BUMP - BACK_FIT + LATCH_FIT + 0.01,
                              LATCH_BUMP_L + 2 * LATCH_FIT, grow=LATCH_FIT)
                  .translate((0, s * LATCH_BUMP_Y, -LATCH_PRELOAD)))
    # groove for the back's hook, in the -X wall
    c = c.cut(_hook(HOOK_FIT))
    # pry slot in the USB end wall, at the seam with the back: hidden on the
    # bottom face once mounted. A screwdriver here levers the back's USB end
    # out and the latch lets go; the hook end then lifts free.
    c = c.cut(cq.Workplane("XY").box(USB_WALL + 2, PRY_W, PRY_H, centered=(False, True, False))
              .translate((INNER_L / 2 - 1, PRY_Y, OUT_H - PRY_H)))
    return c


def _bed_chamfer(x, y, r):
    """A 45 degree cone to cut around a hole's edge on the front face."""
    return (cq.Workplane("XY").workplane(offset=-0.01).center(x, y)
            .circle(r + HOLE_CHAMFER + 0.01).workplane(offset=HOLE_CHAMFER + 0.01).circle(r)
            .loft())


def _hook(grow=0.0):
    """The back's hook tongue (or, grown, its groove): flat on the front side,
    45 degrees on the wall side, so neither part needs support. The groove's
    floor sits HOOK_RELIEF lower than the tongue so the hook can swing in."""
    xe = hook_x_edge + 0.5                       # overlaps the plate
    xt = -INNER_L / 2 - HOOK_DEPTH - grow        # tip, inside the -X wall
    z0 = back_in_z - grow
    z1 = back_in_z + HOOK_FLAT + grow
    relief = HOOK_RELIEF if grow > 0 else 0.0    # the groove floor sits lower
    pts = [(xe, z0 - relief), (xt, z0 - relief), (xt, z1), (xe, z1 + (xe - xt))]
    return (cq.Workplane("XZ").polyline(pts).close()
            .extrude((HOOK_W + 2 * grow) / 2, both=True))


def kh_head_h():
    return OUT_H - KH_FLOOR - KH_ROOF - kh_bottom_z


def _stadium(x0, x1, y, w, z0, h):
    return (cq.Workplane("XY").workplane(offset=z0).center((x0 + x1) / 2, y)
            .slot2D(x1 - x0 + w, w).extrude(h))


def _latch_bump(x_base, depth, length, grow=0.0):
    """Bump (or groove, with grow) on the +X end: 45 degree ramps, flat top.
    x_base is where it starts; it sticks out by depth toward +X."""
    z0 = back_in_z - grow
    z1 = z0 + depth
    z2 = z1 + LATCH_FLAT + 2 * grow
    z3 = z2 + depth
    pts = [(x_base, z0), (x_base + depth, z1), (x_base + depth, z2), (x_base, z3)]
    return (cq.Workplane("XZ").polyline(pts).close()
            .extrude(length / 2, both=True))


def _label():
    """LABEL_TEXT, LOGO_DEPTH deep in the wall face, between the hook end and
    the keyholes. Baseline along +Y, top toward -X: upright when mounted."""
    x = (-INNER_L / 2 + BACK_FIT + BED_CHAMFER + kh_x - KH_TRAVEL - KH_HEAD_D / 2 - KH_WALL) / 2
    plane = cq.Plane(origin=(x, 0, OUT_H - LOGO_DEPTH), xDir=(0, 1, 0), normal=(0, 0, 1))
    return cq.Workplane(plane).text(LABEL_TEXT, LABEL_SIZE, LOGO_DEPTH + 1, font=LABEL_FONT,
                                    kind="bold", halign="center", valign="center")


def _logo():
    """Jon's mark as a solid LOGO_DEPTH deep, to cut into the wall face. The
    viewBox's x runs along +Y and its y (downward) along +X, so the mark reads
    upright with the case mounted USB end down."""
    k = LOGO_SIZE / 500.0
    w = cq.Workplane("XY")
    for (rx, ry, rw, rh) in LOGO_RECTS:
        cx = logo_cx + (ry + rh / 2 - 300) * k
        cy = logo_cy + (rx + rw / 2 - 300) * k
        w = w.union(cq.Workplane("XY").box(rh * k, rw * k, LOGO_DEPTH + 1, centered=(True, True, False))
                    .translate((cx, cy, OUT_H - LOGO_DEPTH)))
    return w


def back():
    pw, pl = INNER_W - 2 * BACK_FIT, INNER_L - 2 * BACK_FIT
    b = (cq.Workplane("XY").workplane(offset=back_in_z).rect(pl, pw).extrude(BACK_T)
         .edges("|Z").fillet(1.0)
         .faces(">Z").edges().chamfer(BED_CHAMFER))
    # Jon's logo on the wall face, and the screw size beside the keyholes
    b = b.cut(_logo())
    b = b.cut(_label())
    # latch beam: a slot frees a strip along the USB edge; two bumps on the
    # strip click into the grooves in the end wall
    slot_x = latch_x_edge - LATCH_T - LATCH_SLOT / 2
    b = b.cut(cq.Workplane("XY").box(LATCH_SLOT, LATCH_L, 40).translate((slot_x, 0, 0))
              .edges("|Z").fillet(LATCH_SLOT / 2 - 0.01))
    for s in (1, -1):
        b = b.union(_latch_bump(latch_x_edge - 0.01, LATCH_BUMP, LATCH_BUMP_L)
                    .translate((0, s * LATCH_BUMP_Y, 0)))
    # hook at the -X end
    b = b.union(_hook())
    # the QT Py is clamped against its ledges by ribs along its long edges,
    # where the underside is bare; the keyhole bosses clamp the sensor
    for s in (1, -1):
        b = b.union(cq.Workplane("XY").box(QTPY_L - 4.0, 1.0,
                                           back_in_z - qtpy_back_z - CLAMP_GAP + 0.01,
                                           centered=(True, True, False))
                    .translate((qtpy_cx, s * (QTPY_W / 2 - 0.6), qtpy_back_z + CLAMP_GAP)))
    # keyholes: the head drops through the round end and slides toward -X
    # in a pocket; the boss around the pocket rests on the sensor board
    x0, x1 = kh_x - KH_TRAVEL, kh_x
    for y in kh_ys:
        b = b.union(_stadium(x0, x1, y, KH_HEAD_D + 2 * KH_WALL, kh_bottom_z,
                             back_in_z - kh_bottom_z + 0.01))
    for y in kh_ys:
        b = b.cut(_stadium(x0, x1, y, KH_HEAD_D, kh_bottom_z + KH_ROOF, kh_head_h()))
        b = b.cut(_stadium(x0, x1, y, KH_SLOT_W, OUT_H - KH_FLOOR - 0.01, KH_FLOOR + 1))
        b = b.cut(cq.Workplane("XY").workplane(offset=OUT_H - KH_FLOOR - 0.01).center(x1, y)
                  .circle(KH_HEAD_D / 2).extrude(KH_FLOOR + 1))
    if MAGNETS:
        # pockets with a retaining ring; a pad on the inside makes room for it
        pad_h = MAG_FLOOR + MAG_H + MAG_RING_T - BACK_T
        clip = cq.Workplane("XY").rect(pl, pw).extrude(40).translate((0, 0, -20))
        for (x, y) in mag_pts:
            if pad_h > 0:
                b = b.union(cq.Workplane("XY").workplane(offset=back_in_z - pad_h)
                            .center(x, y).circle(MAG_D / 2 + MAG_WALL).extrude(pad_h + 0.01)
                            .intersect(clip))
            b = b.cut(cq.Workplane("XY").workplane(offset=OUT_H - MAG_FLOOR - MAG_H)
                      .center(x, y).circle(MAG_D / 2).extrude(MAG_H))
            if MAG_RING_ID > 0:
                b = b.cut(cq.Workplane("XY").workplane(offset=back_in_z - pad_h - 0.01)
                          .center(x, y).circle(MAG_RING_ID / 2).extrude(MAG_RING_T + 0.02))
        if SNAP_GROOVE:
            top = back_in_z - pad_h - 0.01                # the rings' top face
            # one layer short of the magnets, so the bridging layer stays whole
            apex = top + MAG_RING_T - (LAYER_H if MAG_RING_ID == 0 else 0)
            w = apex - top
            b = b.cut(cq.Workplane("XZ").polyline([(gap_cx - w, top), (gap_cx + w, top), (gap_cx, apex)])
                      .close().extrude(20, both=True))
    return b


def button(gap=CAP_GAP):
    """The BOOT cap, in place (seated against its countersink), with its
    plunger gap short of the switch. Print it head down."""
    r, hr = CAP_D / 2, CAP_D / 2 + CAP_CLEAR
    z_cone0 = z_in - CAP_SEAT - CAP_CLEAR        # cone touches the countersink
    z_cone1 = z_cone0 + CAP_SEAT
    head = (cq.Workplane("XY").workplane(offset=-CAP_PROUD).center(boot_x, boot_y)
            .circle(r).extrude(z_cone0 + CAP_PROUD)
            .faces("<Z").edges().chamfer(0.3))
    cone = (cq.Workplane("XY").workplane(offset=z_cone0).center(boot_x, boot_y)
            .circle(r).workplane(offset=CAP_SEAT).circle(r + CAP_SEAT).loft())
    flange = (cq.Workplane("XY").workplane(offset=z_cone1).center(boot_x, boot_y)
              .circle(r + CAP_SEAT).extrude(CAP_FLANGE_T))
    plunger = (cq.Workplane("XY").workplane(offset=z_cone1 + CAP_FLANGE_T - 0.01)
               .center(boot_x, boot_y).circle(CAP_PLUNGER_D / 2)
               .extrude(btn_top_z - gap - z_cone1 - CAP_FLANGE_T + 0.01))
    return head.union(cone).union(flange).union(plunger)


def mag_pause_z():
    # print height (from the bed) of the last layer before the pause
    return MAG_FLOOR + MAG_H


def notes():
    return (f"outer {OUT_L:.1f} x {OUT_W:.1f} x {OUT_H:.1f} mm; "
            f"sensor face z={sensor_face_z:.2f}, QT Py face z={qtpy_face_z:.2f}, "
            f"back inside z={back_in_z:.2f}; keyhole screw head up to {kh_head_h():.2f} mm tall"
            + (f"; magnet pause after the layer at {mag_pause_z():.1f} mm, "
               f"before the layer at {mag_pause_z() + LAYER_H:.1f} mm" if MAGNETS else ""))


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    for old in ("parker-eyebrow",):
        for ext in (".step", ".stl"):
            if os.path.exists(os.path.join(here, old + ext)):
                os.remove(os.path.join(here, old + ext))
    for name, part in [("parker-front", front()), ("parker-back", back()),
                       ("parker-button", button())] + [
            (f"parker-button-gap{g:.1f}".replace(".", ""), button(g)) for g in CAP_TEST_GAPS]:
        cq.exporters.export(part, os.path.join(here, name + ".step"))
        cq.exporters.export(part, os.path.join(here, name + ".stl"),
                            tolerance=0.02, angularTolerance=0.1)
    print(notes())
