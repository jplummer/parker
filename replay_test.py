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


class WatchdogBite(StopSim):
    """Raised when the watchdog restarts the board because it went unfed."""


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
        self.watchdog = None

    def monotonic(self):
        return board_float(self.t)

    def sleep(self, s):
        self.t += s
        dog = self.watchdog
        if dog and dog.mode == "RESET" and self.t - dog.fed_at > dog.timeout:
            raise WatchdogBite()


CLOCK = FakeClock()
COLOR_LOG = []
SENSOR_INITS = []  # fake-clock times the sensor was (re)initialized
READ_TIMES = []  # when each distance reading was taken


def install_stubs(readings, read_cost_s=0.05, presses=(), pin_alarm_works=True):
    """presses is a list of (start, end) times when the button is down."""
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
            READ_TIMES.append(CLOCK.t)
            return None if d is None else d / 10.0  # library reports cm

        def _read_register(self, address, length=1):
            """What the sensor says about a miss: weak signal (4), 1812 mm
            measured anyway, signal 24, daylight 400."""
            block = bytearray(17)
            block[0] = 4
            block[7:9] = (50).to_bytes(2, "big")  # code.py multiplies by 8
            block[13:15] = (1812).to_bytes(2, "big")
            block[15:17] = (3).to_bytes(2, "big")
            return block[:length]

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
    del READ_TIMES[:]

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

    pins_in_use = set()

    class DigitalInOut:
        def __init__(self, pin):
            if pin in pins_in_use:
                raise ValueError("{} in use".format(pin))
            pins_in_use.add(pin)
            self.pin = pin
            self.is_input = False

        def switch_to_input(self, pull=None):
            self.is_input = True

        def deinit(self):
            pins_in_use.discard(self.pin)
            self.is_input = False

        @property
        def value(self):  # pull-up, so True means not pressed
            assert self.is_input, "read the button while it wasn't set up"
            return not any(start <= CLOCK.t < end for start, end in presses)

    d = types.ModuleType("digitalio")
    d.DigitalInOut = DigitalInOut
    d.Pull = types.SimpleNamespace(UP="UP")
    sys.modules["digitalio"] = d

    mc = types.ModuleType("microcontroller")
    mc.nvm = bytearray(64)
    mc.cpu = types.SimpleNamespace(reset_reason="ResetReason.POWER_ON")

    class Watchdog:
        """Like the board's: once armed there's no turning it off. It has
        no deinit(), found on the board 2026-12-30."""
        timeout = None
        mode = None
        fed_at = 0.0

        def feed(self):
            self.fed_at = CLOCK.t

    mc.watchdog = CLOCK.watchdog = Watchdog()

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

    class PinAlarm:
        """Like the board's: refuses a pin that a DigitalInOut holds."""
        def __init__(self, pin, value, edge=False, pull=False):
            if pin in pins_in_use or not pin_alarm_works:
                raise ValueError("{} in use".format(pin))
            assert not value and not edge and pull, "wouldn't wake on a press"

    al.pin = types.SimpleNamespace(PinAlarm=PinAlarm)

    slept_s = [0.0]

    def light_sleep_until_alarms(*alarms):
        if slept_s[0] > DAY_S:
            raise StopSim()  # a Parker with no distance set never runs out of readings
        wake = max(CLOCK.t, min(a.monotonic_time for a in alarms
                                if isinstance(a, TimeAlarm)))
        if any(isinstance(a, PinAlarm) for a in alarms):
            for start, end in presses:
                if end > CLOCK.t:
                    wake = min(wake, max(CLOCK.t, start))
        slept_s[0] += wake - CLOCK.t
        CLOCK.t = wake

    al.light_sleep_until_alarms = light_sleep_until_alarms
    sys.modules["alarm"] = al
    return mc


COLOR_NAMES = {
    (0, 0, 0): "off",
    (0, 200, 0): "green (I see you)",
    (255, 170, 0): "yellow (getting close)",
    (255, 20, 0): "red (stop here)",  # before 2026-12-26
    (0, 255, 0): "cal ok",
    (255, 0, 0): "red (stop here)",  # also three blinks for "not saved"
    (0, 0, 255): "blue (setting)",  # also a failed log write, at startup
}


START = "\ntry:\n    run()\nfinally:\n    save_log()"


def load(path, readings, home_mm=HOME_MM, uptime_s=0.0, **stub_options):
    """Load code.py against the stubs without starting it."""
    import struct

    for name in ("time", "adafruit_vl53l1x", "board", "neopixel", "digitalio",
                 "microcontroller", "alarm", "watchdog"):
        sys.modules.pop(name, None)
    mc = install_stubs(readings, **stub_options)
    if home_mm is not None:
        mc.nvm[0] = 0xA5
        mc.nvm[1:5] = struct.pack("<f", home_mm)
    CLOCK.t = uptime_s
    del SENSOR_INITS[:]

    source = open(path).read()
    # main() is code.py from 2026-12-19 on; the others are older versions.
    for start in ("\nmain()\n", START, "\nrun()\n"):
        source = source.replace(start, "\n")
    ns = {"__name__": "code"}
    exec(compile(source, path, "exec"), ns)
    ns["LOG_TO_FILE"] = False  # don't write log.txt on a dev machine
    if "init_sensor" in ns:
        # From 2026-12-19 main() sets up the sensor before run(); do it
        # here so checks that call run() directly still work.
        ns["init_sensor"]()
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
                  LOG_MAX_BYTES=limit, LOG_WAITING_MAX_BYTES=100)
        for i in range(500):  # enough to rotate several times
            ns["debug"]("line {}".format(i))
        ns["save_log"]()
        assert os.path.exists(old), "never rotated; log.txt is {} bytes".format(os.path.getsize(new))
        lines = []
        for name in (old, new):
            if os.path.exists(name):  # absent just after a rotation
                assert os.path.getsize(name) < limit + 150, "{} is too big".format(name)
                with open(name) as f:
                    lines += [int(line.split()[-1]) for line in f]
        assert lines == list(range(lines[0], 500)), "lines lost or out of order"


def check_restarts_when_quiet(path):
    """After 4 days up, Parker restarts to reset its clock, whether the bay
    is empty, the car is parked, or the car is parked in the wrong spot."""
    for label, readings in (("empty bay", [None] * 1500),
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


BLUE, RED, OFF = (0, 0, 255), (255, 0, 0), (0, 0, 0)


def press_button(path, readings, presses, home_mm=HOME_MM, **stub_options):
    """Replay with button presses. Returns the log and the saved distance."""
    CLOCK.t = 0.0
    ns = load(path, list(readings), home_mm, presses=presses, **stub_options)
    log = []
    ns["debug"] = log.append
    try:
        ns["run"]()
    except StopSim:
        pass
    return log, ns["load_home_distance"]()


def first_shown(color, after=0.0):
    return next((t for t, c in COLOR_LOG if c == color and t >= after), None)


def check_press_lights_blue_right_away(path):
    """Any press shows blue within a quarter second, even while asleep, and
    letting go early goes dark with nothing changed."""
    arrival = [None] * 4 + [2400, 2000, 1700, 1500] + [1300] * 60
    for label, readings, at, works in (
            ("parked", [1300] * 60, 10.3, True),
            ("empty bay", [None] * 60, 10.3, True),
            ("parked, no wake on press", [1300] * 60, 10.3, False),
            ("stop light on", arrival, 7.6, True),
            ("leaving", [1300] * 4 + [2000] * 60, 10.3, True),
            ("confirming a departure", [1300] * 4 + [2000] * 60, 4.7, True)):
        _, home = press_button(path, readings, [(at, at + 0.35)], pin_alarm_works=works)
        lit = first_shown(BLUE, at)
        assert lit is not None and lit - at <= 0.25, (
            "{}: pressed at {}, blue at {}".format(label, at, lit))
        after = [c for t, c in COLOR_LOG if t > lit]
        assert after and after[0] == OFF, "{}: stayed lit after a tap".format(label)
        assert home == HOME_MM, "{}: a tap changed the distance".format(label)


CAL_GREEN = (0, 255, 0)


def check_hold_until_green_saves(path):
    """Holding shows steady blue until the green blinks, within 3 seconds,
    and holding on past them doesn't start over."""
    for held_s in (3.0, 9.0):
        log, home = press_button(path, [1300] * 5 + [1200] * 80, [(5.3, 5.3 + held_s)])
        assert home == 1200.0, "held {} s: saved {}".format(held_s, home)
        lit, green = first_shown(BLUE, 5.3), first_shown(CAL_GREEN, 5.3)
        assert green is not None and green - lit <= 3, "green at {}".format(green)
        assert {c for t, c in COLOR_LOG if lit <= t < green} == {BLUE}, "blue wasn't steady"
        greens = [c for _, c in COLOR_LOG if c == CAL_GREEN]
        assert len(greens) == 3, "{} green blinks".format(len(greens))
        assert sum("sampling" in line for line in log) == 1, "measured more than once"
        assert COLOR_LOG[-1][1] == OFF, "LED still lit afterward"


def check_letting_go_early_changes_nothing(path):
    """Letting go at any point before the blinks, measuring included, goes
    dark and keeps the old distance."""
    for held_s in (0.2, 0.7, 1.2, 1.6):
        _, home = press_button(path, [1300] * 5 + [1200] * 80, [(5.3, 5.3 + held_s)])
        assert home == HOME_MM, "held {} s: saved {}".format(held_s, home)
        dark = first_shown(OFF, first_shown(BLUE, 5.3))
        assert dark is not None and dark - (5.3 + held_s) <= 0.25, (
            "held {} s: dark at {}".format(held_s, dark))
        assert {c for t, c in COLOR_LOG if t >= 5.3} == {BLUE, OFF}, "blinked a result"


def check_bad_readings_keep_old_distance(path):
    """Something right at the sensor (27 mm, as in log-20260817.txt), or
    nothing in range, blinks red three times and saves nothing."""
    for label, bad in (("too close", 27), ("no target", None)):
        _, home = press_button(path, [1300] * 5 + [bad] * 21 + [1300] * 30, [(5.3, 8.6)])
        assert home == HOME_MM, "{}: saved {}".format(label, home)
        blinks = [c for _, c in COLOR_LOG if c == RED]
        assert len(blinks) == 3, "{}: {} red blinks".format(label, len(blinks))


def check_never_set_blinks_blue(path):
    """With no distance saved, a short blue blink every few seconds, and
    setting works from there."""
    _, home = press_button(path, [1200] * 60, [(20.3, 23.6)], home_mm=None)
    before = [t for t, c in COLOR_LOG if c == BLUE and t < 20]
    assert 4 <= len(before) <= 12, "{} blinks in 20 seconds".format(len(before))
    assert home == 1200.0, "saved {}".format(home)


def log_to_folder(path, folder, readings, **options):
    """Run with a real log file. Returns the module, when each write
    happened, and the log's text."""
    ns = load(path, list(readings), **options)
    log_path, writes = os.path.join(folder, "log.txt"), []

    def counting_open(name, mode="r"):
        if "a" in mode or "w" in mode:
            writes.append(CLOCK.t)
        return open(name, mode)

    ns.update(DEBUG=False, LOG_TO_FILE=True, LOG_PATH=log_path,
              LOG_OLD_PATH=os.path.join(folder, "old.txt"), open=counting_open)
    try:
        ns["run"]()
    except (StopSim, Restarted):
        pass
    return ns, writes, open(log_path).read()


def check_log_waits_for_quiet(path):
    """An arrival is saved in one go once the car's been still for a while,
    and moving around in front of Parker doesn't cause writes."""
    arrival = [None] * 4 + [2400, 2000, 1700, 1500] + [1300] * 100
    with tempfile.TemporaryDirectory() as folder:
        _, writes, text = log_to_folder(path, folder, arrival)
        assert len(writes) == 2, "{} writes: startup and one more expected".format(len(writes))
        assert "-> APPROACHING" in text and "-> PARKED_IDLE" in text, "arrival not saved"
        times = [float(line.split()[0]) for line in text.splitlines()]
        assert times == sorted(times), "lines out of order"
        assert writes[1] - times[-1] >= 25, "wrote {:.0f} s after the last line".format(
            writes[1] - times[-1])
    with tempfile.TemporaryDirectory() as folder:
        # someone handling a Parker with nothing else in view
        _, writes, _ = log_to_folder(path, folder, [None, 3900] * 40, home_mm=1300.0)
        assert len(writes) == 1, "{} writes while being handled".format(len(writes))


def check_log_saved_when_stopping(path):
    """Ctrl-C, an error, or the scheduled restart loses nothing."""
    source = open(path).read()
    has_main = "\ndef main():" in source  # code.py from 2026-12-19 on
    assert has_main or START in source, "code.py doesn't save the log when it stops"

    def stop_with(ns, exc):
        def stopping():
            ns["debug"]("last words")
            raise exc
        ns["run"] = stopping
        try:
            if has_main:
                ns["main"]()
            else:
                exec(START, ns)
        except (KeyboardInterrupt, StopSim):
            pass
        return open(ns["LOG_PATH"]).read()

    with tempfile.TemporaryDirectory() as folder:
        ns, _, _ = log_to_folder(path, folder, [1300] * 5)
        assert "last words" in stop_with(ns, KeyboardInterrupt()), "lost on Ctrl-C"
    if has_main:
        # An error: logged with its traceback, then a reset.
        with tempfile.TemporaryDirectory() as folder:
            ns, _, _ = log_to_folder(path, folder, [1300] * 5)
            text = stop_with(ns, OSError(5))
            assert "last words" in text and "FATAL:" in text, "error not logged"
    with tempfile.TemporaryDirectory() as folder:
        _, _, text = log_to_folder(path, folder, [1300] * 50, uptime_s=5 * DAY_S)
        assert "restarting to reset the clock" in text, "lost on the scheduled restart"


def check_error_saved_before_blinking(path):
    """After a crash Parker blinks for 30 s, and someone may well unplug
    it then. The error has to be on the drive before the first blink."""
    with tempfile.TemporaryDirectory() as folder:
        ns, _, _ = log_to_folder(path, folder, [1300] * 5)
        if "main" not in ns:
            return  # older versions didn't catch errors at all

        def crash():
            raise OSError(5)

        def unplugged(*args):
            raise StopSim()

        ns.update(run=crash, blink=unplugged)
        try:
            ns["main"]()
        except StopSim:
            pass
        assert "FATAL:" in open(ns["LOG_PATH"]).read(), "unplugging mid-blink loses the error"


def check_crash_restarts_itself(path):
    """After a crash Parker blinks, then restarts itself, and waits as long
    as the button is down: restarting then would start the bootloader. The
    watchdog must not cut in on either."""
    for label, presses in (("button up", ()), ("button held", [(0, 100)])):
        ns = load(path, [1300] * 5, presses=presses)
        if "main" not in ns:
            return  # older versions didn't catch errors at all

        def crash():
            raise OSError(5)

        ns.update(run=crash, debug=lambda msg: None)
        try:
            ns["main"]()
        except WatchdogBite:
            raise AssertionError("{}: watchdog cut in after {:.0f} s".format(label, CLOCK.t))
        except Restarted:
            assert CLOCK.t >= (100 if presses else 30), "{}: restarted early".format(label)


def check_empty_bay_polled_often(path):
    """With the bay empty, a car is noticed within about a third of a second."""
    replay(path, [None] * 200)
    gaps = [b - a for a, b in zip(READ_TIMES[5:], READ_TIMES[6:])]
    assert max(gaps) <= 0.35, "{:.2f} s between looks".format(max(gaps))


def check_misses_say_why(path):
    """A miss is logged with the sensor's reason, both in the run-up to an
    arrival and during it."""
    log = replay(path, [None] * 4 + [2400, None, 1900] + [1300] * 40)
    trace = [line for line in log if line.startswith("idle trace")][0]
    assert trace.count("None/4/1812/24/400") == 3, trace  # startup used the first
    assert "APPROACHING d=None/4/1812/24/400" in log, "no reason during the arrival"


CHECKS = [check_crash_restarts_itself, check_error_saved_before_blinking, check_empty_bay_polled_often,
          check_misses_say_why, check_stalled_too_close_stays_dark, check_moving_closer_blinks_again,
          check_parked_car_logs_sparingly, check_log_rotates,
          check_restarts_when_quiet, check_no_restart_mid_arrival,
          check_idle_sleep_survives_long_uptime,
          check_press_lights_blue_right_away, check_hold_until_green_saves,
          check_letting_go_early_changes_nothing, check_bad_readings_keep_old_distance,
          check_never_set_blinks_blue, check_log_waits_for_quiet,
          check_log_saved_when_stopping]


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
