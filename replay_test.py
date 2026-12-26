"""Replay recorded distance traces through code.py's state machine.

Runs on a normal computer, not the board: stubs out every CircuitPython
module (board, neopixel, digitalio, alarm, microcontroller,
adafruit_vl53l1x) and drives a fake clock, so a whole arrival replays in
milliseconds. Feed it distances, watch which states it enters and what
the LED does.

    python3 replay_test.py              # test current code.py
    python3 replay_test.py old.py new.py   # compare two versions

Added 2026-08-26, when log-20260825.txt turned up an arrival where the
LED never lit. The trace below marked "post-dusk silent park" is that
real arrival, taken from the log - it is the regression test for that
bug. Add traces as new failures turn up; a trace is just a list of mm
readings, or None where the sensor returned nothing.

The traces are printed for a person to read. The CHECKS at the bottom
pass or fail on their own, and any failure makes the script exit 1.
"""
import os
import sys
import tempfile
import types

HOME_MM = 1308.0  # what the log's device was calibrated to


class StopSim(Exception):
    """Raised when a trace runs out - ends the replay."""


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.t += s


CLOCK = FakeClock()
COLOR_LOG = []


def install_stubs(readings, read_cost_s=0.05):
    t = types.ModuleType("time")
    t.monotonic = CLOCK.monotonic
    t.sleep = CLOCK.sleep
    sys.modules["time"] = t

    it = iter(readings)

    class VL53L1X:
        def __init__(self, i2c):
            self.distance_mode = 2
            self.timing_budget = 100

        @property
        def data_ready(self):
            return True

        @property
        def distance(self):
            try:
                d = next(it)
            except StopIteration:
                raise StopSim()
            CLOCK.t += read_cost_s
            return None if d is None else d / 10.0  # library reports cm

        def clear_interrupt(self):
            pass

        def start_ranging(self):
            pass

        def stop_ranging(self):
            pass

    m = types.ModuleType("adafruit_vl53l1x")
    m.VL53L1X = VL53L1X
    sys.modules["adafruit_vl53l1x"] = m

    b = types.ModuleType("board")
    b.STEMMA_I2C = lambda: object()
    b.NEOPIXEL = "NEOPIXEL"
    b.BUTTON = "BUTTON"
    sys.modules["board"] = b

    del COLOR_LOG[:]

    class NeoPixel:
        def __init__(self, *a, **k):
            self.color = (0, 0, 0)

        def fill(self, c):
            if c != self.color:
                COLOR_LOG.append((round(CLOCK.t, 2), tuple(c)))
            self.color = c

    n = types.ModuleType("neopixel")
    n.NeoPixel = NeoPixel
    sys.modules["neopixel"] = n

    class DigitalInOut:
        def __init__(self, pin):
            self.value = True  # pull-up, not pressed

        def switch_to_input(self, pull=None):
            pass

    d = types.ModuleType("digitalio")
    d.DigitalInOut = DigitalInOut
    d.Pull = types.SimpleNamespace(UP="UP")
    sys.modules["digitalio"] = d

    mc = types.ModuleType("microcontroller")
    mc.nvm = bytearray(64)
    mc.cpu = types.SimpleNamespace(reset_reason="ResetReason.POWER_ON")
    sys.modules["microcontroller"] = mc

    class TimeAlarm:
        def __init__(self, monotonic_time=0):
            self.monotonic_time = monotonic_time

    al = types.ModuleType("alarm")
    al.time = types.SimpleNamespace(TimeAlarm=TimeAlarm)

    def light_sleep_until_alarms(*alarms):
        for a in alarms:
            CLOCK.t = max(CLOCK.t, a.monotonic_time)

    al.light_sleep_until_alarms = light_sleep_until_alarms
    sys.modules["alarm"] = al
    return mc


COLOR_NAMES = {
    (0, 0, 0): "off",
    (0, 200, 0): "green (I see you)",
    (255, 170, 0): "yellow (getting close)",
    (255, 20, 0): "red (stop here)",
    (0, 255, 0): "cal ok",
    (255, 0, 0): "cal fail",
    (0, 0, 255): "log write failed",
}


def load(path, readings, home_mm=HOME_MM):
    """Load code.py against the stubs without starting it."""
    import struct

    for name in ("time", "adafruit_vl53l1x", "board", "neopixel", "digitalio",
                 "microcontroller", "alarm"):
        sys.modules.pop(name, None)
    mc = install_stubs(readings)
    mc.nvm[0] = 0xA5
    mc.nvm[1:5] = struct.pack("<f", home_mm)
    CLOCK.t = 0.0

    source = open(path).read().replace("\nrun()\n", "\n")
    ns = {"__name__": "code"}
    exec(compile(source, path, "exec"), ns)
    ns["LOG_TO_FILE"] = False  # don't write log.txt on a dev machine
    return ns


def replay(path, readings, home_mm=HOME_MM):
    ns = load(path, readings, home_mm)
    log = []
    ns["debug"] = log.append
    try:
        ns["run"]()
    except StopSim:
        pass
    return log


def report(path, label, readings, home_mm=HOME_MM):
    log = replay(path, list(readings), home_mm)
    print("  {}".format(label))
    for line in log:
        if "->" in line or line.startswith("idle trace"):
            print("      {}".format(line))
    shown, seq = None, []
    for _, c in COLOR_LOG:
        name = COLOR_NAMES.get(c, str(c))
        if name != shown:
            seq.append(name)
            shown = name
    # collapse the TOO_CLOSE blink into one entry
    collapsed = []
    for name in seq:
        if len(collapsed) >= 2 and collapsed[-2:] == [name, "off"]:
            collapsed[-2:] = [name + " [blinking]", "off"]
        elif not collapsed or collapsed[-1] != name:
            collapsed.append(name)
    print("      LED: {}".format(" -> ".join(collapsed) or "never lit"))
    print()


TRACES = [
    # The real post-dusk arrival from log-20260825.txt. Before 2026-08-26
    # this produced no LED at all - the regression test for that bug.
    ("post-dusk silent park (real, log-20260825)",
     [None] * 4 + [1497, 1567, 1299, 1314, 1259, 1234, 1221] + [1230] * 40),
    # The pre-dusk arrival from the same log, which always worked.
    ("pre-dusk arrival (real, log-20260825)",
     [None] * 4 + [2570, 2427, 2392, 2201, 2070, 1882, 1829, 1671, 1597,
                   1525, 1399, 1400, 1328, 1222, 1212, 1184, 1127, 1124,
                   1149, 1144, 1115, 1132] + [1121] * 40),
    # Not a car: something crosses the beam near home and leaves again.
    ("someone walks past at 1.3m",
     [None] * 4 + [1300, 1290] + [None] * 40),
    # Arrival that keeps going well past home.
    ("arrival that overshoots",
     [None] * 4 + [2400, 1900, 1500, 1250, 1000, 800] + [700] * 40),
]


# Something stops too close and stays there, wobbling by less than
# STALL_DELTA_MM the way real readings do. Long enough to stall and then
# sit in PARKED_WRONG for minutes.
STOPS_TOO_CLOSE = [None] * 4 + [2400, 1900, 1500, 1250, 1000, 800]
SITS_STILL = [700, 704, 697, 702] * 75


def transitions(path, readings):
    return [line for line in replay(path, list(readings)) if line.startswith("->")]


def check_stalled_too_close_stays_dark(path):
    """Before 2026-12-26, PARKED_WRONG went straight back to TOO_CLOSE
    while nothing was moving, so the red blink never stopped."""
    seen = transitions(path, STOPS_TOO_CLOSE + SITS_STILL)
    assert seen[-1] == "-> PARKED_WRONG (stalled too close, dark)", (
        "expected to end dark in PARKED_WRONG, ended with: {}".format(seen[-1]))
    assert seen.count(seen[-1]) == 1, "stalled more than once: {}".format(seen)
    assert COLOR_LOG[-1][1] == (0, 0, 0), "LED still lit at the end"


def check_moving_closer_blinks_again(path):
    """Staying dark must not swallow a real move while still too close."""
    seen = transitions(path, STOPS_TOO_CLOSE + SITS_STILL + [600] * 5)
    assert seen[-2:] == ["-> PARKED_WRONG (stalled too close, dark)",
                         "-> TOO_CLOSE (from PARKED_WRONG)"], (
        "expected dark, then blinking again, got: {}".format(seen[-2:]))
    assert seen.count(seen[-1]) == 1, "woke before anything moved: {}".format(seen)


def check_parked_car_logs_sparingly(path):
    """An hour of nothing happening is a handful of lines, but a real
    change in distance is still logged right away."""
    parked = [line for line in replay(path, [1300] * 3600 + [1330])
              if line.startswith("PARKED_IDLE d=")]
    assert len(parked) <= 8, "{} lines for one quiet hour".format(len(parked))
    assert parked[-1] == "PARKED_IDLE d=1330.0", "missed the change: {}".format(parked[-1])


def check_log_rotates(path):
    """A full log becomes the old log, and the newest lines always survive."""
    ns = load(path, [])
    with tempfile.TemporaryDirectory() as folder:
        new, old = os.path.join(folder, "log.txt"), os.path.join(folder, "log-old.txt")
        limit = 1000
        ns.update(DEBUG=False, LOG_TO_FILE=True, LOG_PATH=new, LOG_OLD_PATH=old,
                  LOG_MAX_BYTES=limit)
        for i in range(500):  # enough to rotate several times
            ns["debug"]("line {}".format(i))
        assert os.path.exists(old), "never rotated; log.txt is {} bytes".format(os.path.getsize(new))
        lines = []
        for name in (old, new):
            if os.path.exists(name):  # absent just after a rotation
                assert os.path.getsize(name) < limit + 50, "{} is too big".format(name)
                with open(name) as f:
                    lines += [int(line.split()[-1]) for line in f]
        assert lines == list(range(lines[0], 500)), "lines lost or out of order"


CHECKS = [check_stalled_too_close_stays_dark, check_moving_closer_blinks_again,
          check_parked_car_logs_sparingly, check_log_rotates]


def main(paths):
    failed = 0
    for path in paths:
        print("=== {} ===".format(path))
        for label, trace in TRACES:
            report(path, label, trace)
        for check in CHECKS:
            try:
                check(path)
                print("  PASS {}".format(check.__name__))
            except AssertionError as e:
                failed += 1
                print("  FAIL {}: {}".format(check.__name__, e))
        print()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["code.py"]))
