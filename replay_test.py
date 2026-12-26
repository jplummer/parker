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
import math
import os
import sys
import tempfile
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


class Restarted(StopSim):
    """Raised when code.py restarts the board - also ends the replay."""


DAY_S = 24 * 60 * 60


def board_float(x, bits=22):
    """Round x down to what the board can hold. CircuitPython keeps 22
    significant bits of a float (24 inside its C code), so time.monotonic()
    moves in 0.25 s steps after 6 days up and 2 s steps after 48."""
    if x == 0:
        return x
    step = 2.0 ** (math.frexp(x)[1] - bits)
    return math.floor(x / step) * step


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        return board_float(self.t)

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
        raise Restarted()

    mc.reset = reset
    sys.modules["microcontroller"] = mc

    wd = types.ModuleType("watchdog")
    wd.WatchDogMode = types.SimpleNamespace(RESET="RESET", RAISE="RAISE")
    sys.modules["watchdog"] = wd

    class TimeAlarm:
        def __init__(self, monotonic_time=0):
            self.monotonic_time = board_float(monotonic_time)
            if self.monotonic_time < board_float(CLOCK.t, bits=24):
                raise ValueError("Time is in the past.")  # as the board does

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


def load(path, readings, home_mm=HOME_MM, uptime_s=0.0):
    """Load code.py against the stubs without starting it."""
    import struct

    for name in ("time", "adafruit_vl53l1x", "board", "neopixel", "digitalio",
                 "microcontroller", "alarm", "watchdog"):
        sys.modules.pop(name, None)
    mc = install_stubs(readings)
    mc.nvm[0] = 0xA5
    mc.nvm[1:5] = struct.pack("<f", home_mm)
    CLOCK.t = uptime_s
    del SENSOR_INITS[:]

    source = open(path).read()
    source = source.replace("\nrun()\n", "\n").replace("\nmain()\n", "\n")
    ns = {"__name__": "code"}
    exec(compile(source, path, "exec"), ns)
    ns["LOG_TO_FILE"] = False  # don't write log.txt on a dev machine
    return ns


def replay(path, readings, home_mm=HOME_MM, uptime_s=0.0):
    ns = load(path, readings, home_mm, uptime_s)
    log = []
    ns["debug"] = log.append
    # Versions from 2026-12-19 on set up the sensor and error handling
    # in main(); older ones did it at import and start at run().
    entry = ns["main"] if "main" in ns else ns["run"]
    try:
        entry()
    except Restarted:
        log.append("-> (restarted)")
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


# Something stops too close and stays there, wobbling by less than
# STALL_DELTA_MM the way real readings do. Long enough to stall and then
# sit in PARKED_WRONG for minutes.
STOPS_TOO_CLOSE = [None] * 4 + [2400, 1900, 1500, 1250, 1000, 800]
SITS_STILL = [700, 704, 697, 702] * 75


def transitions(path, readings, uptime_s=0.0):
    return [line for line in replay(path, list(readings), uptime_s=uptime_s)
            if line.startswith("->")]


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


def check_restarts_when_quiet(path):
    """After 4 days up, Parker restarts to reset its clock, whether the bay
    is empty, the car is parked, or the car is parked in the wrong spot."""
    for label, readings in (("empty bay", [None] * 300),
                            ("parked car", [1300] * 300),
                            ("car parked too close", STOPS_TOO_CLOSE + SITS_STILL)):
        seen = transitions(path, readings, uptime_s=4 * DAY_S - 120)
        assert seen and seen[-1] == "-> (restarted)", "{}: never restarted".format(label)
        early = transitions(path, readings)
        assert "-> (restarted)" not in early, "{}: restarted too soon".format(label)


def check_no_restart_mid_arrival(path):
    """A restart that comes due while a car is arriving waits until it's parked."""
    arrival = [None] * 4 + [2400, 2000, 1700, 1500] + [1300] * 60
    seen = transitions(path, arrival, uptime_s=4 * DAY_S - 5)
    assert seen[-3:] == ["-> CORRECT", "-> PARKED_IDLE", "-> (restarted)"], (
        "expected to park, then restart, got: {}".format(seen))


def check_idle_sleep_survives_long_uptime(path):
    """If Parker somehow stays up past 48 days, the idle sleep still sleeps
    instead of stopping the program."""
    ns = load(path, [], uptime_s=50 * DAY_S + 0.5)
    try:
        for _ in range(10):
            before = CLOCK.t
            ns["light_sleep"](1.0)
            assert CLOCK.t - before >= 0.5, "didn't sleep"
    except ValueError as e:
        raise AssertionError("the board would stop with: {}".format(e))


CHECKS = [check_stalled_too_close_stays_dark, check_moving_closer_blinks_again,
          check_parked_car_logs_sparingly, check_log_rotates,
          check_restarts_when_quiet, check_no_restart_mid_arrival,
          check_idle_sleep_survives_long_uptime]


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
