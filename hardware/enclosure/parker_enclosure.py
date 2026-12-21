"""
Parker enclosure, v2 (first closed enclosure).

Parametric CadQuery model. Two printed parts:
  base  - flat back that screws to the wall; holds the VL53L1X breakout on
          two standoffs and the QT Py S3 in a slide-in cradle.
  cover - cap over both boards; flared bare aperture over the ToF sensor,
          optional eyebrow, thin diffuser panel over the QT Py so the onboard
          NeoPixel shows through, recessed pin holes for the two buttons,
          and a notch for the USB-C plug.

Run:  python parker_enclosure.py      (writes STEP + STL next to this file)

Axes: X runs along the length (sensor at -X, USB-C plug exits at +X).
      Y across the width. Z points out of the wall.
Mount it on the wall with the USB-C end pointing down, so the sensor end
(and the eyebrow) is on top.

Dimensions marked VERIFY are taken from datasheets or guessed and should be
checked with calipers against real boards before the first print.
"""
import os
import cadquery as cq

# ---------------------------------------------------------------- boards
# Adafruit VL53L1X breakout (3967): 25.4 x 17.8 mm. Hole pattern copied from
# Jon's Onshape scratch plate v1.3, which is known to fit: two holes on a
# diagonal, 20.4 mm apart in X and 12.8 mm apart in Y.
SENSOR_L, SENSOR_W, SENSOR_PCB_T = 25.4, 17.8, 1.6
SENSOR_HOLE_DX, SENSOR_HOLE_DY = 20.4, 12.8
SENSOR_PILOT_D = 2.3           # M2.5 self-tapping into plastic (as in v1.3)
SENSOR_TOP_CLEAR = 3.2          # JST SH connectors stand ~2.9 mm above the PCB
# Where the VL53L1X chip sits relative to the board centre. VERIFY.
CHIP_DX, CHIP_DY = 0.0, 0.0

# Adafruit QT Py S3 2MB PSRAM (5700): 21.7 x 17.8 x 5.7 mm overall.
QTPY_L, QTPY_W, QTPY_PCB_T, QTPY_H = 21.7, 17.8, 1.0, 5.7
QTPY_UNDER_CLEAR = 3.2         # room for the STEMMA QT plug under the board
# Buttons sit beside the USB-C jack. Distance from the USB-end edge and from
# the board centreline. VERIFY - and confirm which side is BOOT (calibrate).
BTN_FROM_USB_EDGE = 3.0
BTN_OFFSET_Y = 6.5
BTN_HOLE_D = 2.4                # a paperclip or toothpick fits

# USB-C plug overmold (typical cable). Cover notch is sized for this.
USB_PLUG_W, USB_PLUG_H = 12.5, 7.5

# ---------------------------------------------------------------- shell
WALL = 2.0
BASE_T = 2.5
TOP_T = 2.0
DIFFUSER_T = 0.6               # thin panel over the QT Py, print in white/natural
CLEAR = 0.6                     # board-to-wall clearance
GAP = 10.0                      # between sensor and QT Py: cable fold + wall screw
LIP_H, LIP_T, FIT = 2.0, 1.2, 0.25
CORNER_R = 3.0

# Aperture: close-fitting throat at the inside, walls flaring outward at
# APERTURE_FLARE degrees (design doc: "40 deg or more") so they stay out of
# the 27 deg receiver field of view.
THROAT_L, THROAT_W = 10.0, 8.0
APERTURE_FLARE = 40.0

EYEBROW = True
EYEBROW_H = 7.0                 # how far it sticks out past the cover face
EYEBROW_T = 1.6

# Wall screws: #6 flat head (3.5 mm shank). One sits under the sensor board,
# one in the gap; drive both before fitting the boards.
WALL_SCREW_D, WALL_CSK_D = 3.6, 7.4

# Cover-to-base screws: M2.5 x 10 flat head, from the front into base bosses.
COVER_SCREW_D, COVER_PILOT_D, COVER_CSK_D = 2.8, 2.2, 5.2

# ---------------------------------------------------------------- derived
INNER_W = SENSOR_W + 2 * (CLEAR + 2.0 + 1.0)   # room for the QT Py rails
INNER_L = CLEAR + SENSOR_L + GAP + QTPY_L + CLEAR
OUT_L, OUT_W = INNER_L + 2 * WALL, INNER_W + 2 * WALL

sensor_cx = -INNER_L / 2 + CLEAR + SENSOR_L / 2
qtpy_cx = INNER_L / 2 - CLEAR - QTPY_L / 2     # USB end hard against +X wall
gap_cx = -INNER_L / 2 + CLEAR + SENSOR_L + GAP / 2

qtpy_pcb_z = BASE_T + QTPY_UNDER_CLEAR
qtpy_top_z = qtpy_pcb_z + QTPY_H
inner_top_z = max(qtpy_top_z, 0) + 0.4
sensor_pcb_top_z = inner_top_z - SENSOR_TOP_CLEAR
sensor_pcb_z = sensor_pcb_top_z - SENSOR_PCB_T
STANDOFF_H = sensor_pcb_z - BASE_T
OUT_H = inner_top_z + TOP_T

usb_center_z = qtpy_pcb_z + QTPY_PCB_T + 1.6
# Both cover screws sit in the gap between the boards, clear of the wall
# screw; the lip holds the ends of the cover.
cover_screw_pts = [(gap_cx, INNER_W / 2 - 2.6), (gap_cx, -(INNER_W / 2 - 2.6))]


def base():
    b = (cq.Workplane("XY").rect(OUT_L, OUT_W).extrude(BASE_T)
         .edges("|Z").fillet(CORNER_R))
    # locating lip the cover slides over
    lip_o = (OUT_L - 2 * WALL - 2 * FIT, OUT_W - 2 * WALL - 2 * FIT)
    lip = (cq.Workplane("XY").workplane(offset=BASE_T)
           .rect(*lip_o).extrude(LIP_H)
           .cut(cq.Workplane("XY").workplane(offset=BASE_T)
                .rect(lip_o[0] - 2 * LIP_T, lip_o[1] - 2 * LIP_T).extrude(LIP_H)))
    # gap in the lip under the USB notch
    lip = lip.cut(cq.Workplane("XY").box(10, USB_PLUG_W + 2, 20)
                  .translate((OUT_L / 2, 0, 0)))
    b = b.union(lip)

    # sensor standoffs on the diagonal
    pts = [(sensor_cx + SENSOR_HOLE_DX / 2, SENSOR_HOLE_DY / 2),
           (sensor_cx - SENSOR_HOLE_DX / 2, -SENSOR_HOLE_DY / 2)]
    so = (cq.Workplane("XY").workplane(offset=BASE_T).pushPoints(pts)
          .circle(2.6).extrude(STANDOFF_H))
    b = b.union(so)
    b = b.cut(cq.Workplane("XY").workplane(offset=1.0).pushPoints(pts)
              .circle(SENSOR_PILOT_D / 2).extrude(20))

    # QT Py cradle: two rails with a PCB groove, open at the USB end,
    # small stops at the sensor end of each groove.
    rail_h = QTPY_UNDER_CLEAR + QTPY_PCB_T + 1.0
    groove_depth = 1.0
    rail_t = 2.0 + groove_depth
    y_in = QTPY_W / 2 + FIT - groove_depth          # inner face of each rail
    for s in (1, -1):
        rail = (cq.Workplane("XY")
                .box(QTPY_L + 1.0, rail_t, rail_h, centered=(True, True, False))
                .translate((qtpy_cx, s * (y_in + rail_t / 2), BASE_T)))
        groove = (cq.Workplane("XY")
                  .box(QTPY_L + 2.0, 2 * (groove_depth + FIT), QTPY_PCB_T + 2 * FIT,
                       centered=(True, True, False))
                  .translate((qtpy_cx + 0.5, s * y_in, qtpy_pcb_z - FIT)))
        stop = (cq.Workplane("XY")
                .box(1.0, rail_t, rail_h, centered=(True, True, False))
                .translate((qtpy_cx - QTPY_L / 2 - FIT - 0.5, s * (y_in + rail_t / 2), BASE_T)))
        b = b.union(rail.cut(groove)).union(stop)

    # wall screws (countersunk from the front face of the base)
    for x in (sensor_cx, gap_cx):
        b = b.cut(cq.Workplane("XY").center(x, 0).circle(WALL_SCREW_D / 2).extrude(30))
        b = b.cut(cq.Solid.makeCone(WALL_SCREW_D / 2, WALL_CSK_D / 2,
                                    (WALL_CSK_D - WALL_SCREW_D) / 2,
                                    pnt=cq.Vector(x, 0, BASE_T - (WALL_CSK_D - WALL_SCREW_D) / 2)))
        # keep the screw head below the board
    # bosses for the cover screws, driven from the front through the cover
    for (x, y) in cover_screw_pts:
        b = b.union(cq.Workplane("XY").workplane(offset=BASE_T).center(x, y)
                    .circle(2.4).extrude(inner_top_z - BASE_T - FIT))
        b = b.cut(cq.Workplane("XY").workplane(offset=1.0).center(x, y)
                  .circle(COVER_PILOT_D / 2).extrude(30))
    return b


def cover():
    outer = (cq.Workplane("XY").workplane(offset=BASE_T)
             .rect(OUT_L, OUT_W).extrude(OUT_H - BASE_T)
             .edges("|Z").fillet(CORNER_R)
             .faces(">Z").edges().chamfer(0.8))
    inner = (cq.Workplane("XY").workplane(offset=BASE_T - 0.01)
             .rect(INNER_L, INNER_W).extrude(inner_top_z - BASE_T + 0.01))
    c = outer.cut(inner)

    # aperture: throat at inner face, flared to the outer face
    ax, ay = sensor_cx + CHIP_DX, CHIP_DY
    import math
    grow = TOP_T * math.tan(math.radians(APERTURE_FLARE))
    ap = (cq.Workplane("XY").workplane(offset=inner_top_z - 0.01).center(ax, ay)
          .rect(THROAT_L, THROAT_W)
          .workplane(offset=TOP_T + 0.02)
          .rect(THROAT_L + 2 * grow, THROAT_W + 2 * grow).loft())
    c = c.cut(ap)

    if EYEBROW:
        # hood on the -X (upper, once mounted) side, leaning out along the flare
        hood_len = THROAT_W + 2 * grow + 8
        slope = math.tan(math.radians(APERTURE_FLARE))
        x0 = ax - THROAT_L / 2 - grow
        prof = (cq.Workplane("XZ")
                .polyline([(x0 - EYEBROW_T, OUT_H),
                           (x0, OUT_H),
                           (x0 - EYEBROW_H * slope, OUT_H + EYEBROW_H),
                           (x0 - EYEBROW_H * slope - EYEBROW_T, OUT_H + EYEBROW_H)])
                .close().extrude(hood_len / 2, both=True))
        c = c.union(prof)

    # diffuser: thin the top over the QT Py so the NeoPixel glows through
    pocket = (cq.Workplane("XY").workplane(offset=inner_top_z - 0.01)
              .center(qtpy_cx - 1.0, 0)
              .rect(QTPY_L - 4.0, QTPY_W - 3.0)
              .extrude(TOP_T - DIFFUSER_T + 0.01))
    c = c.cut(pocket)

    # recessed button pin holes with guide tubes down toward the buttons
    bx = qtpy_cx + QTPY_L / 2 - BTN_FROM_USB_EDGE
    for s in (1, -1):
        tube = (cq.Workplane("XY").workplane(offset=qtpy_top_z + 0.2)
                .center(bx, s * BTN_OFFSET_Y).circle(BTN_HOLE_D / 2 + 1.0)
                .extrude(inner_top_z - qtpy_top_z - 0.2))
        c = c.union(tube)
        c = c.cut(cq.Workplane("XY").center(bx, s * BTN_OFFSET_Y)
                  .circle(BTN_HOLE_D / 2).extrude(40))
        # shallow counterbore so a finger can't press it by accident
        c = c.cut(cq.Workplane("XY").workplane(offset=OUT_H - 1.0)
                  .center(bx, s * BTN_OFFSET_Y).circle(BTN_HOLE_D / 2 + 1.2).extrude(5))

    # USB-C notch from the open bottom edge of the +X wall
    notch_top = usb_center_z + USB_PLUG_H / 2
    c = c.cut(cq.Workplane("XY").box(WALL * 4, USB_PLUG_W, notch_top - BASE_T + 0.01,
                                     centered=(True, True, False))
              .translate((OUT_L / 2, 0, BASE_T - 0.01)))

    # countersunk clearance holes for the cover screws
    for (x, y) in cover_screw_pts:
        c = c.cut(cq.Workplane("XY").center(x, y).circle(COVER_SCREW_D / 2).extrude(40))
        h = (COVER_CSK_D - COVER_SCREW_D) / 2
        c = c.cut(cq.Solid.makeCone(COVER_SCREW_D / 2, COVER_CSK_D / 2, h,
                                    pnt=cq.Vector(x, y, OUT_H - h)))
    return c


def notes():
    return (f"outer {OUT_L:.1f} x {OUT_W:.1f} x {OUT_H:.1f} mm (plus eyebrow {EYEBROW_H} mm); "
            f"sensor standoffs {STANDOFF_H:.1f} mm; inner top at z={inner_top_z:.1f}")


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    b, c = base(), cover()
    for name, part in (("parker-base", b), ("parker-cover", c)):
        cq.exporters.export(part, os.path.join(here, name + ".step"))
        cq.exporters.export(part, os.path.join(here, name + ".stl"), tolerance=0.02,
                            angularTolerance=0.1)
    print(notes())
