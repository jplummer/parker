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
"""
import sys
import types

HOME_MM = 1308.0  # what the log's device was calibrated to


class StopSim(BaseException):
    """Raised when a trace runs out - ends the replay. A BaseException,
    not an Exception, so code.py's catch-all error handler in main()
    lets it through instead of treating it as a crash."""


# Readings that stand for a sensor fault rather than a distance, for
# traces that test the 2026-12-19 recovery path.
HANG = "hang"  # data_ready never comes true for this reading
I2C_ERROR = "i2c_error"  # the I2C read raises OSError


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.t += s


CLOCK = FakeClock()
COLOR_LOG = []
SENSOR_INITS = []  # fake-clock times the sensor was (re)initialized


def install_stubs(readings, read_cost_s=0.05):
    t = types.ModuleType("time")
    t.monotonic = CLOCK.monotonic
    t.sleep = CLOCK.sleep
    sys.modules["time"] = t

    it = iter(readings)
    pending = []  # the reading data_ready has already peeked at

    def peek():
        if not pending:
            try:
                pending.append(next(it))
            except StopIteration:
                raise StopSim()
        return pending[0]

    class VL53L1X:
        def __init__(self, i2c):
            self.distance_mode = 2
            self.timing_budget = 100
            SENSOR_INITS.append(round(CLOCK.t, 2))
            if pending and pending[0] == HANG:
                pending.pop(0)  # re-initializing is what clears a hang

        @property
        def data_ready(self):
            d = peek()
            if d == HANG:
                CLOCK.t += 0.001  # the I2C round trip
                return False  # never ready; code.py has to give up
            if d == I2C_ERROR:
                pending.pop(0)
                raise OSError(116)  # ETIMEDOUT, what a stuck bus gives
            return True

        @property
        def distance(self):
            peek()
            d = pending.pop(0)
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

    class Watchdog:
        timeout = None
        mode = None

        def feed(self):
            pass

        def deinit(self):
            pass

    mc.watchdog = Watchdog()

    def reset():
        raise StopSim()  # a reset ends the replay

    mc.reset = reset
    sys.modules["microcontroller"] = mc

    wd = types.ModuleType("watchdog")
    wd.WatchDogMode = types.SimpleNamespace(RESET="RESET", RAISE="RAISE")
    sys.modules["watchdog"] = wd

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


def replay(path, readings, home_mm=HOME_MM):
    import struct

    for name in ("time", "adafruit_vl53l1x", "board", "neopixel", "digitalio",
                 "microcontroller", "alarm", "watchdog"):
        sys.modules.pop(name, None)
    mc = install_stubs(readings)
    mc.nvm[0] = 0xA5
    mc.nvm[1:5] = struct.pack("<f", home_mm)
    CLOCK.t = 0.0
    del SENSOR_INITS[:]

    source = open(path).read()
    source = source.replace("\nrun()\n", "\n").replace("\nmain()\n", "\n")
    ns = {"__name__": "code"}
    exec(compile(source, path, "exec"), ns)
    ns["LOG_TO_FILE"] = False  # don't write log.txt on a dev machine

    log = []
    ns["debug"] = log.append
    # Versions from 2026-12-19 on set up the sensor and error handling
    # in main(); older ones did it at import and start at run().
    entry = ns["main"] if "main" in ns else ns["run"]
    try:
        entry()
    except StopSim:
        pass
    return log


def report(path, label, readings, home_mm=HOME_MM):
    log = replay(path, list(readings), home_mm)
    print("  {}".format(label))
    for line in log:
        if ("->" in line or line.startswith("idle trace")
                or line.startswith("sensor") or line.startswith("FATAL")):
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
    # 2026-12-19: the sensor stops answering mid-arrival, the shape every
    # unexplained restart in the logs has. Before that date this hung
    # forever inside read_distance_mm() - the replay never returns. Now
    # it should log the fault, re-initialize, and carry on to CORRECT.
    ("sensor stops answering mid-arrival",
     [None] * 4 + [2400, 1900, 1500, HANG, 1250, 1240] + [1230] * 40),
    # Same, but the I2C read itself fails instead of going quiet.
    ("I2C error mid-arrival",
     [None] * 4 + [2400, 1900, I2C_ERROR, 1500, 1250, 1240] + [1230] * 40),
]


def main(paths):
    for path in paths:
        print("=== {} ===".format(path))
        for label, trace in TRACES:
            report(path, label, trace)


if __name__ == "__main__":
    main(sys.argv[1:] or ["code.py"])
