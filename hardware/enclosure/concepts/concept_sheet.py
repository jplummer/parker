"""Layout concepts for the Parker case, drawn to scale from the real board
sizes in ../parker_enclosure.py. Front views, as mounted (up is up).
Run: ../.venv/bin/python concept_sheet.py  -> concepts.png
These are massing sketches, not printable models."""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, FancyBboxPatch, Polygon

# board-local frame: u along the board (+u toward the QT Py's USB end),
# b across it (+b to the right of +u turned 90 degrees ccw). Origin at center.
QTPY = dict(L=20.7, W=17.78, led=(-3.35, -4.2), boot=(0.7, 2.79), reset=(-3.24, 2.79),
            usb=(3.51, 11.41, -4.47, 4.47), jack=(-9.85, -4.9, -5.18, 0.82))
SENS = dict(L=25.4, W=17.78, chip=(-1.25, 1.25, -2.48, 2.42),
            jacks=[(-12.51, -7.56, -3, 3), (7.56, 12.51, -3, 3)])


def xf(c, d, u, b):
    d = np.array(d, float)
    n = np.array([-d[1], d[0]])
    return np.array(c) + u * d + b * n


def rect(ax, c, d, u0, u1, b0, b1, **kw):
    pts = [xf(c, d, u, b) for u, b in [(u0, b0), (u1, b0), (u1, b1), (u0, b1)]]
    ax.add_patch(Polygon(pts, closed=True, **kw))


def qtpy(ax, c, d):
    q = QTPY
    rect(ax, c, d, -q["L"] / 2, q["L"] / 2, -q["W"] / 2, q["W"] / 2, fc="#2b5fa8", ec="k", lw=0.6, alpha=0.85)
    rect(ax, c, d, *q["usb"], fc="#bbbbbb", ec="k", lw=0.5)
    rect(ax, c, d, *q["jack"], fc="#f2f2f2", ec="k", lw=0.5)
    ax.add_patch(Circle(xf(c, d, *q["led"]), 1.0, fc="#36d16b", ec="k", lw=0.5))
    for k in ("boot", "reset"):
        ax.add_patch(Circle(xf(c, d, *q[k]), 0.9, fc="#eeeeee", ec="k", lw=0.5))


def sensor(ax, c, d):
    s = SENS
    rect(ax, c, d, -s["L"] / 2, s["L"] / 2, -s["W"] / 2, s["W"] / 2, fc="#1f1f1f", ec="k", lw=0.6, alpha=0.85)
    for j in s["jacks"]:
        rect(ax, c, d, *j, fc="#f2f2f2", ec="k", lw=0.5)
    rect(ax, c, d, *s["chip"], fc="#e0a020", ec="k", lw=0.5)


def cable(ax, pts):
    pts = np.array(pts, float)
    t = np.linspace(0, 1, 60)[:, None]
    p0, p1, p2, p3 = pts
    curve = (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3
    ax.plot(curve[:, 0], curve[:, 1], color="#d0342c", lw=2.2, solid_capstyle="round", zorder=5)


def case(ax, w, h, title, lines, depth):
    ax.add_patch(FancyBboxPatch((0, 0), w, h, boxstyle="round,pad=0,rounding_size=2.5",
                                fc="#f4f1ea", ec="#555", lw=1.2, zorder=0))
    ax.set_title(title, fontsize=10, fontweight="bold", loc="left")
    ax.text(0, -4, f"{w:.1f} wide x {h:.1f} tall x {depth:.1f} deep mm\n"
                   f"{w * h * depth / 1000:.1f} cm³ box\n" + "\n".join(lines),
            fontsize=8, va="top", ha="left", linespacing=1.35)
    ax.set_xlim(-3, 60); ax.set_ylim(-40, 62)
    ax.set_aspect("equal"); ax.axis("off")


DOWN, RIGHT = (0, -1), (1, 0)
fig, axs = plt.subplots(1, 4, figsize=(13, 5.6))

# A: v7, inline, sensor on top
ax = axs[0]
W, H = 21.5, 59.9
case(ax, W, H, "A. Inline (v7, printed)", [
    "+ narrowest; already works", "+ long face suits a future LED bar",
    "- sensor 45 mm above the bottom", "- longest"], 10.1)
qtpy(ax, (10.75, 11.75), DOWN)
sensor(ax, (10.75, 44.8), DOWN)
cable(ax, [(8.57, 21.6), (6, 27), (14, 27), (10.75, 32.3)])

# B: side by side, both at the bottom, cable U-turn over the top
ax = axs[1]
W, H = 40.3, 39.5
case(ax, W, H, "B. Side by side", [
    "+ USB and sensor both at the bottom", "  (sensor 14 mm up)",
    "+ square badge; same 10 mm depth", "- widest face; 100 mm cable",
    "  loops over the top"], 10.1)
qtpy(ax, (10.74, 11.75), DOWN)
sensor(ax, (29.56, 14.3), DOWN)
cable(ax, [(8.56, 21.6), (8.56, 40), (29.56, 42), (29.56, 27.0)])

# C: stacked, QT Py in front, sensor behind and above it
ax = axs[2]
W, H = 21.5, 45.1
case(ax, W, H, "C. Stacked (QT Py over sensor)", [
    "+ 15 mm shorter than A", "- 14.5 mm deep, more volume than A",
    "- sensor sits ~6 mm behind the QT Py:", "  the front steps back, or the window",
    "  is a deep tunnel", "- the STEMMA plug blocks the lower", "  half of the sensor, so it can't overlap more",
    "- hardest to assemble"], 14.5)
sensor(ax, (10.75, 30.0), DOWN)
qtpy(ax, (10.75, 11.75), DOWN)
cable(ax, [(8.57, 21.6), (7.5, 28), (11.5, 22), (10.75, 17.5)])
ax.text(10.75, 27.0, "behind", fontsize=6, ha="center", color="w", zorder=6)

# D: sensor at the bottom, QT Py above it on its side, USB out the side
ax = axs[3]
W, H = 38.9, 40.8
case(ax, W, H, "D. Sensor lowest, USB out the side", [
    "+ sensor at the very bottom (11 mm up)", "+ LED at the top, most visible",
    "- USB-C exits the right side: wants", "  a right-angle cable to look tidy",
    "- cable loops down the left side"], 10.1)
sensor(ax, (24.8, 11.29), RIGHT)
qtpy(ax, (27.15, 30.07), RIGHT)
cable(ax, [(16.8, 27.9), (3, 28), (3, 11.3), (12.1, 11.3)])

fig.suptitle("Parker case layouts, front view as mounted, to scale (real board outlines). "
             "Blue: QT Py (green LED, buttons, grey USB-C). Black: VL53L1X (orange: sensor). Red: STEMMA QT cable.",
             fontsize=9, x=0.01, ha="left")
fig.tight_layout(rect=(0, 0, 1, 0.95))
fig.savefig("concepts.png", dpi=170)
