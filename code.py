# Garage Parking Indicator - phase 1 state machine
# Hardware: QT Py S3 (2MB PSRAM) + VL53L1X (STEMMA QT) + onboard NeoPixel
#           + GPIO0 "boot" button, read as a plain input for calibration.
# See garage-parking-indicator-design.md for the full design rationale.
#
# STATUS: running on real hardware. board.STEMMA_I2C() / board.NEOPIXEL /
# board.BUTTON pin names confirmed against the QT Py S3. See design doc
# Transitions section for the bug history: LEAVING getting stuck with no
# path back to CORRECT, a calibration failure being reported as success,
# a noise-oscillation fix (2026-07-31) adding debounce before PARKED_IDLE
# -> LEAVING and before every path into CORRECT plus a CORRECT rework to
# keep sensing during its green-hold, a new PARKED_WRONG state (2026-08-05)
# for a car left too-close or short-of-home so it goes dark instead of
# polling awake forever, and (2026-08-12, since used in the garage)
# a fix for booting blind into PARKED_IDLE regardless of where the car
# actually was - now takes one real reading at startup and classifies the
# starting state from it - and a four-color live display scheme (same
# day, superseding an earlier blink-ramped-blue version): green ("I see
# you") -> yellow ("you're getting close", new GETTING_CLOSE state) ->
# red ("stop here") -> blinking red ("you've gone too far"). The display
# is live throughout, decoupled from SETTLE_DEBOUNCE_S, which still only
# gates the formal CORRECT state's hold/logging/power posture. The
# colors were confirmed on a 2026-08-14 walk test and have been used in
# the garage since.
#
# 2026-08-14: a real test drive produced no log.txt at all, with every
# debug() file write failing silently (the old bare except OSError: pass
# had no trace anywhere). check_log_write() now tests write access once
# at boot and a failed test flashes COLOR_LOG_FAIL (blue, 5x) so this is
# visible on the LED even with nothing plugged in to watch serial. See
# design doc "On-board logging" for the write-access mechanic this
# depends on.
#
# 2026-08-15: first real drive (logging finally working, see above).
# Confirmed a real gap: APPROACHING/GETTING_CLOSE/TOO_CLOSE's "did we
# leave" check had no debounce at all, so a single noisy or None reading
# could drop straight to EMPTY_IDLE (dark) mid-arrival - matches "green
# flashed on then immediately dark again" exactly. All three now use the
# same DEPART_DEBOUNCE_S confirmation everywhere else already used.
# Also widened TOLERANCE_MM (75->200) and NEAR_MARGIN_MM (500->750): the
# stop zone was too narrow for any real reaction time, and yellow's true
# width (NEAR_MARGIN_MM minus TOLERANCE_MM) would have shrunk if only
# TOLERANCE_MM moved. NOT YET RE-TESTED on hardware. See design doc
# Transitions, 2026-08-15.
#
# 2026-08-15, later same day: replaced the fixed APPROACH_MARGIN_MM with
# a learned empty-bay background (is_present(), background_mm) - no
# configuration needed, detects across the sensor's full real range
# instead of a guessed 1.5m. Confirmed running correctly on real hardware
# 2026-08-17. See design doc Transitions.
#
# 2026-08-18: real driving feedback (two trips) showed green coming on
# late and crossing into yellow almost immediately - EMPTY_IDLE was
# silently re-learning background_mm the instant the garage door opened,
# so the door-opening event itself produced no reaction, only the car
# eventually did. Added door_opened(), the farther-direction counterpart
# to is_present(): a meaningful farther jump (the door opening, in a
# door-facing mount) now triggers APPROACHING immediately, without
# updating background_mm, so the old reference point is still there to
# correctly recognize the actual car once it's closer than that. If
# nothing follows, the existing DEPART_DEBOUNCE_S path backs it out to
# EMPTY_IDLE on its own. Every "-> EMPTY_IDLE" transition now re-seeds
# background_mm to the confirming reading, closing a re-trigger loop this
# would otherwise cause on a door that stays open with nothing coming.
# NOT YET TESTED on hardware. See design doc Transitions and "Future
# considerations: sensor mount orientation," 2026-08-18.
#
# 2026-08-26: log-20260825.txt caught an arrival where the LED never lit
# at all. After dusk, with headlights on the board, the first reading out
# of EMPTY_IDLE came in at 1497mm - 11mm inside the far edge of the
# tolerance band - and classify_from_reading() called that PARKED_IDLE.
# No APPROACHING, no GETTING_CLOSE, no CORRECT, so nothing ever lit. A
# fresh detection out of EMPTY_IDLE now always enters the guidance path
# (GETTING_CLOSE when the first reading is already in the zone), because
# a car that was absent one poll ago is arriving, not parked. Replaying
# both of that log's arrivals through the state machine confirms it: the
# pre-dusk one is unchanged, the post-dusk one now goes yellow -> red.
#
# Same day, three supporting changes. TOLERANCE_MM split into a tight
# asymmetric guidance band (STOP_NEAR_MM / STOP_FAR_MM) and a loose
# presence band (PARKED_TOLERANCE_MM) - one constant was answering two
# different questions that want opposite values. Calibration now takes
# the median of a burst instead of one reading, and logs the raw samples
# (home was 1308 while the car actually settled at 1196 and 1121 - a
# ~190mm error that shifted the whole band outward, which is what the
# silent-park bug tripped over). And EMPTY_IDLE keeps a ring buffer of
# recent readings, dumped on the way out, so a late detection arrives
# with its run-up attached instead of as one lone line 24 seconds after
# the last heartbeat. All defaults unchanged, so the band split is a
# dial, not a behavior change. NOT YET TESTED on hardware. See design
# doc Transitions and Distance parameters, 2026-08-26.
#
# Also established 2026-08-26, by counting across all five logs: the
# sensor sees NOTHING when the bay is empty. 15,039 EMPTY_IDLE readings,
# and background_mm was None at all 30 transitions out of EMPTY_IDLE.
# door_opened() has therefore never fired, not once, and is_present()
# reduces to "did the sensor return a number." Both are kept as written -
# they are correct for a mount that can see something, and either tilting
# the sensor down to catch the floor or moving to a wide-beam ultrasonic
# would give them a real background for the first time.
#
# 2026-12-19: the "stops working until restarted" problem. Every
# mid-run restart in the logs (log-20260824.txt at 1,186s and at
# 601,093s, log-20260825.txt at 100,409s) has the same shape: the log
# stops mid-arrival, between two readings, with no transition and no
# error, and the next line is a fresh boot with reset_reason=POWER_ON -
# someone unplugged it. Nothing in this file could have logged what
# happened, because (a) read_distance_mm() waits on vl53.data_ready with
# no timeout, so a sensor that stops ranging (glitch on the STEMMA QT
# bus, a supply dip that resets the VL53L1X but not the board) hangs the
# whole loop forever with the LED frozen, and (b) any exception -
# an I2C OSError, say - ends code.py with the traceback going only to
# the serial console nobody is watching. Fixed three ways, from the
# inside out: read_distance_mm() now gives up after SENSOR_POLL_LIMIT
# polls, logs it, and re-initializes the sensor; any uncaught exception
# is written to log.txt and followed by a reset; and a hardware
# watchdog resets the board if the loop ever stops feeding it for
# WATCHDOG_TIMEOUT_S. A periodic "health" line logs uptime, free memory
# and sensor-fault counts. Bench-tested 2026-12-30 (sensor cable pulled,
# forced crash); NOT YET TESTED in the garage. See design doc "Open,
# unconfirmed - 2026-08-05 - stuck-green after re-taping", which first
# suspected the data_ready loop.
#
# 2026-12-30: "didn't light up until I was in the red." The log from the
# garage agrees: in three of six arrivals the first reading was already in
# the stop zone, twice with the car stopped or barely moving, so the
# sensor had been missing a car well inside its range. Cause not known
# yet. Two changes: the empty bay is checked about four times a second
# instead of once (EMPTY_POLL_S), and every miss is logged with the
# sensor's own reason (describe_miss()). NOT YET TESTED in the garage.
#
# Needs these libraries in CIRCUITPY/lib:
#   adafruit_vl53l1x.mpy
#   neopixel.mpy
#
# 2026-12-26: setting the distance shows blue from the moment the button
# is pressed until it's done: hold until it blinks. The button now wakes
# light sleep. The button and lights work on hardware (2026-12-26); waking
# by button on wall power is NOT YET TESTED. See design doc "Calibration".

import gc
import os
import struct
import time

import adafruit_vl53l1x
import alarm
import board
import digitalio
import microcontroller
import neopixel

try:
    import traceback
except ImportError:  # older builds without it - fall back to repr()
    traceback = None

try:
    from watchdog import WatchDogMode
except ImportError:  # no watchdog module on this build - run without one
    WatchDogMode = None

# ---------------------------------------------------------------------------
# Tunable parameters - see design doc "Distance parameters" for rationale.
# These are starting guesses, not measured values. Expect to retune on the
# bench once real distance traces are logged.
# ---------------------------------------------------------------------------
# Widened from 75 to 200, 2026-08-15, after the first real drive: a
# 150mm-wide stop zone leaves almost no margin for reaction time at any
# real approach speed - even a slow 0.5 m/s creep crosses 150mm in 0.3s,
# well under typical perception-reaction time. Driver reported braking
# as soon as red appeared but still overshot into TOO_CLOSE most of the
# time. 400mm total width gives real stopping room without losing the
# spot's precision by much. Still a starting guess - see design doc
# Transitions and Distance parameters, 2026-08-15.
TOLERANCE_MM = 200  # +/- around home = "correct" zone

# Split into two bands, 2026-08-26. One constant was answering two
# unrelated questions:
#
#   "where should the driver stop?" - guidance. Wants to be tight, and
#   wants to be ASYMMETRIC, because the two ways of being wrong are not
#   the same thing. Too far in eats the walking space in front of the
#   car, which is what the home position was chosen to protect. Not far
#   enough in fouls the garage door - a harder limit, but with some
#   leeway before it. And because the display goes red live on the first
#   in-zone sample, the FAR edge of this band is in practice where people
#   stop: they see red and brake. So STOP_FAR_MM is not slack, it is a
#   systematic offset applied to every park.
#
#   "is the parked car still where we left it?" - presence. Wants to be
#   loose: it only decides whether anything changed enough to wake up and
#   pay attention, and a tight value here just makes PARKED_IDLE cry
#   departure at ordinary noise.
#
# Coupled, those fight: tightening the stop zone to something useful for
# guidance would have made a correctly parked car look like it was
# leaving, every poll. Split, each can be set for its own job.
#
# All three default to TOLERANCE_MM so today's behavior is unchanged -
# these are the dials, not new settings. Set STOP_FAR_MM once the real
# door-clearance distance is measured; it wants to be much smaller than
# STOP_NEAR_MM, likely well under 100. Do NOT guess it from here: too
# small and the band is unreachable, too large and every park creeps
# toward the door. See design doc Distance parameters, 2026-08-26.
STOP_NEAR_MM = TOLERANCE_MM  # how far past home (toward the sensor) still reads "stop here"
STOP_FAR_MM = TOLERANCE_MM  # how far short of home still reads "stop here"
PARKED_TOLERANCE_MM = TOLERANCE_MM  # +/- around home that still counts as "still parked"

# Retired 2026-08-15: APPROACH_MARGIN_MM (a fixed "start caring at
# home + 1500mm" distance). First real drive showed the device lighting
# up late, well after the car was already deep in the bay - the fixed
# margin was always going to be a guess against actual garage depth,
# needing hand-tuning per installation. Jon's idea: the sensor already
# sees a consistent reading when the bay is empty (the door, or nothing
# in range at all) - compare against THAT instead of a fixed distance
# from home, and detect a car the moment it's meaningfully closer than
# whatever "empty" currently looks like. No configuration needed, and it
# detects across the sensor's full real range (confirmed >= ~2.9m from
# the 2026-08-14 walk test log) instead of being capped at 1.5m.
#
# APPROACH_DELTA_MM is how much closer than the learned background
# counts as "something's here." Needs to comfortably clear normal
# sensor noise (readings have jittered by a few tens of mm at a fixed
# distance in every log so far) without being so large it misses a real
# car. Starting guess, unmeasured - see design doc Transitions and
# Distance parameters, 2026-08-15.
APPROACH_DELTA_MM = 300

# New 2026-08-18, promoted from a 2026-07-30 brainstorm ("Future
# considerations: sensor mount orientation") after real driving feedback:
# green was coming on late, then crossing into yellow almost immediately -
# consistent with EMPTY_IDLE silently re-learning background_mm to match
# the garage door the instant it opens, so the door-opening event itself
# never produces any reaction, only the car does, once it's already deep
# into the approach. In a door-facing mount, the door opening usually
# produces a real, early, farther-direction jump in the reading (the beam
# now reaches past the door to the driveway/street) before the car is
# anywhere close - a usable early cue this device wasn't using at all.
# DOOR_OPEN_DELTA_MM is how much farther than background counts as "the
# door just opened" rather than ordinary noise. Starting at the same value
# as APPROACH_DELTA_MM, but kept as its own constant since there's no
# reason the right threshold in each direction has to match - long-range
# readings are noisier than short-range ones, and a car already idling
# close behind a still-closed door may only produce a jump of roughly the
# door's own thickness when it opens, per the original brainstorm's own
# caveat. Starting guess, unmeasured. See design doc Transitions and
# "Future considerations: sensor mount orientation," 2026-08-18.
DOOR_OPEN_DELTA_MM = 300
SETTLE_DEBOUNCE_S = 1.5  # must hold inside tolerance this long to call it CORRECT
DEPART_DEBOUNCE_S = 1.0  # must hold outside approach zone this long to call it EMPTY
PARKED_EXIT_DEBOUNCE_S = 2.0  # must hold out of tolerance this long before leaving PARKED_IDLE

# Setting the distance, reworked 2026-12-26: hold until it blinks. It used
# to take a 2 s hold and another 2 s of measuring with nothing on the LED
# until the very end. Now the LED is blue from the press until the result,
# and letting go before that changes nothing. See design doc "Calibration".
CAL_HOLD_S = 0.5  # before measuring starts, so a bump doesn't count
# Closer than any car would park, so it must be a hand or a cable. A 27 mm
# reading in log-20260817.txt came from a press nobody meant to make.
# Starting guess.
CAL_MIN_HOME_MM = 100
BUTTON_DEBOUNCE_S = 0.03  # contacts bounce, so check a change twice this far apart
UNSET_BLINK_S = 0.1  # with no distance saved, blink blue this long...
UNSET_BLINK_GAP_S = 3.0  # ...this often, so Parker doesn't look dead

# Calibration sampling, new 2026-08-26. Home used to be a single reading,
# which makes the one number the whole device is built around exactly as
# good as the noisiest sample of the day - and log-20260825.txt shows
# what that costs: home_mm=1308 while the car actually settled at 1196 on
# one park and 1121 on the next. A ~190mm error in home shifts the entire
# tolerance band outward, and it was the far edge of that shifted band
# that the silent-park bug tripped over. A median of a short burst throws
# out the odd wild sample for free, and CAL_MIN_VALID means a burst taken
# in conditions too poor to range (headlights on the sensor, say) fails
# loudly instead of quietly saving garbage. Raw samples are logged so a
# bad calibration can be diagnosed after the fact rather than guessed at
# - the teach event appears nowhere in any log we have.
CAL_SAMPLES = 20
CAL_MIN_VALID = 12  # of CAL_SAMPLES; below this the calibration is refused
CAL_SAMPLE_GAP_S = 0.05
CORRECT_HOLD_S = 3.5  # how long the green acknowledgment stays lit before going quiet

# How long APPROACHING or TOO_CLOSE can hold a roughly-unchanging reading
# before giving up on a live decision (settle / overshoot / back-out) and
# dropping to PARKED_WRONG - dark, light_sleep, low power - instead of
# staying fully awake at ACTIVE_POLL_S forever. Starting guess, not
# measured: long enough that a driver easing in slowly, or pausing for a
# garage door, shouldn't get cut off mid-arrival; short enough not to
# waste power once they've actually stopped and walked away. See design
# doc "Transitions", 2026-08-05 entries.
STALL_TIMEOUT_S = 20.0
# How far a reading has to move to count as "still changing" for the
# stall check above, and (separately) to wake PARKED_WRONG back into
# APPROACHING if the car gets repositioned. Larger than
# READING_LOG_DELTA_MM on purpose - that one's tuned for log noise
# tolerance, this one's tuned to avoid false "it moved" wakes.
STALL_DELTA_MM = 30

IDLE_POLL_S = 1.0  # how often we wake to check distance with a car parked or leaving
# With the bay empty, look more often: a car can cover a meter in one
# second, and every bit of that comes out of the driver's warning. Each
# look also waits up to TIMING_BUDGET_MS for the reading, so this is about
# four a second. Uses more power, which is fine on the wall adapter; on
# batteries it would matter. New 2026-12-30.
EMPTY_POLL_S = 0.15
ACTIVE_POLL_S = 0.15  # how often we sample while actively tracking a car

# Four-phase traffic-light color scheme, 2026-08-12 - replaces the
# earlier blink-ramped-blue approach entirely (2026-08-12, superseded
# same day). That version kept CORRECT as a debounced, after-the-fact
# confirmation and used blink *rate* on a single blue to carry "getting
# warmer." Jon requested a different, plain-language scheme after
# talking it through with a few people: green ("I see you") -> yellow
# ("you're getting close") -> red ("stop here") -> blinking red ("you've
# gone too far"). NEAR_MARGIN_MM is the new threshold between green and
# yellow, measured from home - must be larger than TOLERANCE_MM (where
# red starts). Starting guess, unmeasured against a real approach - see
# design doc Transitions and Distance parameters.
# Widened from 500 to 750, 2026-08-15: the yellow band's actual width is
# NEAR_MARGIN_MM minus TOLERANCE_MM, so widening TOLERANCE_MM alone
# would have squeezed yellow narrower, not wider. First real drive
# reported never seeing yellow at all - some of that is the intended
# "roll straight through without pausing" behavior when closing distance
# fast, but a yellow band that only spans a few hundred mm was also
# likely just too brief to register at any real speed. Widened alongside
# TOLERANCE_MM so yellow keeps a real ~550mm of room instead of shrinking
# to ~300mm. Still > TOLERANCE_MM (200). Starting guess - see design doc
# Transitions and Distance parameters, 2026-08-15.
NEAR_MARGIN_MM = 750

# Restart once Parker has been up this long, the next time nothing is
# happening. time.monotonic() gets coarser the longer the board stays on:
# 0.25 s steps after 6 days, which upsets the 0.15 s polling and the red
# blink, and 2 s steps after 48 days, too coarse for a 1 s sleep. Only a
# restart sets the clock back to zero. Calibration survives it. Added
# 2026-12-26 - see design doc "Long uptime".
RESTART_AFTER_S = 4 * 24 * 60 * 60

BLINK_TICK_S = 0.02  # how finely blink timing and the button are checked between sensor reads
TOO_CLOSE_BLINK_PERIOD_S = 0.5  # full on/off cycle for "you've gone too far"

# VL53L1X distance_mode: 1 = short (<=136cm), 2 = long (<=360cm).
# Long covers more garages; short is more tolerant of bright ambient light.
# Pick based on actual mount distance once measured.
DISTANCE_MODE = 2
TIMING_BUDGET_MS = 100

BRIGHTNESS = 0.2

COLOR_OFF = (0, 0, 0)
COLOR_APPROACH = (0, 200, 0)  # green: "I see you" - detected, still far (APPROACHING)
COLOR_GETTING_CLOSE = (255, 170, 0)  # yellow: "you're getting close" (GETTING_CLOSE)
COLOR_CORRECT = (255, 0, 0)  # red: "stop here" - the correct spot, steady.
# Every red is the same pure red since 2026-12-26; this and TOO_CLOSE were
# slightly orange, (255, 20, 0), for no recorded reason.
# Also shown live, steady, the instant any approach-family state's
# current reading lands in tolerance - not gated behind SETTLE_DEBOUNCE_S,
# which only gates the *formal* CORRECT state (its hold, its logging,
# its power posture). See design doc Transitions, 2026-08-12.
COLOR_TOO_CLOSE = (255, 0, 0)  # red: "you've gone too far" - same hue as
# COLOR_CORRECT on purpose; blink pattern is what distinguishes them, not hue.
COLOR_CAL_OK = (0, 255, 0)
COLOR_SETTING = (0, 0, 255)  # blue: setting the distance, or it's never been set
COLOR_CAL_FAIL = (255, 0, 0)  # three blinks, then stops; "too far" keeps going
# Blue is otherwise unused now that the live scheme has moved off it
# (was APPROACHING's color pre-2026-08-12). Shared with COLOR_SETTING
# since 2026-12-26: this one is five quick blinks, only at startup.
COLOR_LOG_FAIL = (0, 0, 255)
# Magenta: code.py hit an error it couldn't handle and is about to reset.
# Not used anywhere else, so seeing it on the wall means exactly that.
COLOR_FATAL = (255, 0, 255)

# Debug prints. Flip to False once things are working - printing over USB
# serial has a small cost and isn't needed once the state machine is trusted.
DEBUG = True

# On-board logging to a file, for runs with nothing plugged in to watch the
# serial console (e.g. taped to a garage wall). Needs boot.py alongside this
# file - see design doc "On-board logging". Every debug() call below writes
# to LOG_PATH in addition to (or instead of) printing. If the filesystem
# happens to still be computer-writable when this runs (boot.py's button
# check went the other way, or boot.py is missing), the write just fails
# silently - the state machine itself never depends on logging succeeding.
#
# When LOG_PATH reaches LOG_MAX_BYTES it becomes LOG_OLD_PATH, replacing
# the previous one, and a new log starts. Added 2026-12-26, after a log
# filled the ~940 KB drive in nine days: logging stopped, and there was
# no room to copy new code on. Two full logs still leave about 200 KB.
LOG_TO_FILE = True
LOG_PATH = "/log.txt"
LOG_OLD_PATH = "/log-old.txt"
LOG_MAX_BYTES = 300 * 1024

# Lines wait in memory and are saved together once things go quiet, new
# 2026-12-26. Every write to the drive erases and rewrites whole 4 KB
# blocks, and one of those holds the directory for every file. Losing
# power in the middle of that can destroy any of them; it's the likely
# reason code.py came back from the garage with its last 1 KB blank.
# Someone unplugging Parker sets off readings, and each used to be a write.
# Now they put writing off instead. See design doc "On-board logging".
LOG_QUIET_S = 30  # save once this long has passed with nothing new to log
LOG_WAITING_MAX_BYTES = 4096  # ...or when this much is waiting, quiet or not

_log_waiting = []
_log_waiting_bytes = 0
_log_last_added = 0.0

_log_write_ok = None  # None = untested this boot; True/False after the first attempt

# Sensor fault handling, new 2026-12-19. See the 2026-12-19 note at the
# top of this file. SENSOR_POLL_LIMIT counts polls of data_ready rather
# than seconds on purpose: time.monotonic() is a float that loses
# precision with uptime (readings at 601,093s in log-20260824.txt step
# by 0.25s), and a deadline that rounds onto "now" would make every read
# time out. 200 polls at 5ms each is at least 1s - ten times the 100ms
# timing budget - so a timeout means the sensor has stopped, not that it
# is slow.
SENSOR_POLL_LIMIT = 200
SENSOR_POLL_GAP_S = 0.005
SENSOR_MAX_RECOVERY_FAILS = 3  # failed re-inits in a row before a full reset

# Hardware watchdog, new 2026-12-19. The board resets itself if the loop
# goes this long without feeding it - the backstop for any hang the
# timeout above doesn't cover, including one inside the sensor library
# itself (its own init waits on data_ready with no timeout either). The
# longest legitimate gap between feeds is a few seconds (calibration,
# the 3.5s CORRECT hold), so 30s leaves plenty of room. A watchdog reset
# shows up on the next boot as reset_reason=...WATCHDOG.
WATCHDOG_TIMEOUT_S = 30

# After an uncaught exception: how long to blink before resetting.
# Long enough to see on the wall, and it keeps a permanent fault (sensor
# unplugged) from turning into a reset every few seconds.
FATAL_RESET_DELAY_S = 30

HEALTH_LOG_INTERVAL_S = 600  # how often the "health:" line is written


def log_line(msg):
    return "{:.1f} {}\n".format(time.monotonic(), msg)


def write_log(text):
    """Add text to the log, then rotate if it's full. Raises OSError if
    the drive can't be written."""
    with open(LOG_PATH, "a") as f:
        f.write(text)
        size = f.tell()
    if size >= LOG_MAX_BYTES:
        try:
            os.remove(LOG_OLD_PATH)  # rename won't replace an existing file
        except OSError:
            pass  # no old log yet
        os.rename(LOG_PATH, LOG_OLD_PATH)


def check_log_write():
    """Test file-write access once per boot and cache the result, instead of
    letting every debug() call attempt (and possibly silently fail) its own
    open(). Real-hardware gap found 2026-08-14: a test drive produced no
    log.txt at all, with nothing to explain why - LOG_TO_FILE writes were
    failing on every single call and the old bare `except OSError: pass`
    swallowed each one with no trace anywhere, on-board or off. See design
    doc "On-board logging" for the mechanic this depends on: write access
    is decided once, at boot, by whether the calibration button was held
    during that reset (or by whether a computer still has the drive
    mounted) - so a boot that came up in the wrong mode fails every write
    for the rest of the run, not just the first one."""
    global _log_write_ok
    if _log_write_ok is not None:
        return _log_write_ok
    try:
        write_log(log_line("log write access confirmed"))
        _log_write_ok = True
    except OSError:
        _log_write_ok = False
    return _log_write_ok


def save_log():
    """Write the waiting lines to the drive."""
    global _log_waiting_bytes
    if not _log_waiting:
        return
    text = "".join(_log_waiting)
    del _log_waiting[:]
    _log_waiting_bytes = 0
    try:
        write_log(text)
    except OSError:
        pass  # shouldn't happen once check_log_write() has confirmed
        # access, but stay defensive rather than ever raising out of
        # a debug() call and taking down the state machine over logging.


def save_log_if_quiet():
    if _log_waiting and time.monotonic() - _log_last_added >= LOG_QUIET_S:
        save_log()


def debug(msg):
    global _log_waiting_bytes, _log_last_added
    if DEBUG:
        print(msg)
    if LOG_TO_FILE and check_log_write():
        line = log_line(msg)
        _log_waiting.append(line)
        _log_waiting_bytes += len(line)
        _log_last_added = time.monotonic()
        if _log_waiting_bytes >= LOG_WAITING_MAX_BYTES:
            save_log()


# Per-reading log throttling for the slow, potentially long-lived states
# (EMPTY_IDLE, PARKED_IDLE, LEAVING). Logging every single 1Hz reading is
# fine for a bench session but would fill log.txt with thousands of
# near-identical lines over a day of a car just sitting there correctly
# parked - a real problem once the device has to run for days between
# bench visits. State transitions (every "-> STATE" debug() call) are
# NOT throttled - those are the rare, always-worth-keeping events. This
# only throttles the routine "still here, reading is X" lines, and it
# throttles by *value*, not just by clock: any real change in the
# reading - which is exactly what an oscillation or noise event looks
# like - still logs immediately, so nothing interesting gets lost.
# Raised from 30 s to 10 minutes, 2026-12-26: these lines were about 90%
# of a log that filled the drive in nine days.
READING_LOG_INTERVAL_S = 600  # log an unchanged idle reading at least this often
READING_LOG_DELTA_MM = 20  # ...or immediately, if it moved at least this much

_last_logged_reading = "unset"  # sentinel, distinct from a real None reading
_last_logged_reading_time = 0.0


def log_reading(label, d):
    global _last_logged_reading, _last_logged_reading_time
    now = time.monotonic()
    if _last_logged_reading == "unset" or _last_logged_reading is None or d is None:
        changed = d != _last_logged_reading
    else:
        changed = abs(d - _last_logged_reading) >= READING_LOG_DELTA_MM
    stale = (now - _last_logged_reading_time) >= READING_LOG_INTERVAL_S
    if changed or stale:
        debug("{} d={}".format(label, d))
        _last_logged_reading = d
        _last_logged_reading_time = now


# Ring buffer of recent EMPTY_IDLE readings, dumped whenever the state
# machine leaves EMPTY_IDLE. New 2026-08-26.
#
# log_reading()'s throttling is right for a car sitting still for a day,
# but it destroys exactly the evidence needed to explain a late detection:
# in log-20260825.txt the whole post-dusk approach reads as a single line,
# 24 seconds after the previous heartbeat, with the car already at 1497mm.
# There is no way to tell from that whether the sensor was returning None
# the whole way in (ambient IR from headlights collapsing its usable
# range) or simply wasn't looked at. This keeps every idle reading in RAM
# and spills the recent ones on the way out, so the moment of detection
# always arrives with its own run-up attached. Costs one short list and
# one log line per arrival - nothing like logging every idle poll
# forever, which is what log_reading() exists to prevent.
IDLE_TRACE_LEN = 60  # readings kept; at EMPTY_POLL_S that's ~15 seconds

_idle_trace = []


def record_idle_reading(d):
    _idle_trace.append((time.monotonic(), _last_miss if d is None else int(d)))
    if len(_idle_trace) > IDLE_TRACE_LEN:
        del _idle_trace[0]


def dump_idle_trace():
    """Emit the run-up to whatever just happened, then start fresh."""
    if not _idle_trace:
        return
    now = time.monotonic()
    parts = []
    for t, d in _idle_trace:
        parts.append("{:+.1f}:{}".format(t - now, d))
    debug("idle trace ({} readings, oldest first): {}".format(
        len(_idle_trace), " ".join(parts)))
    del _idle_trace[:]


# ---------------------------------------------------------------------------
# Non-volatile storage for the calibrated home distance.
# Survives power loss, unlike anything held in RAM. Layout:
#   byte 0:   0xA5 marker if a calibration has been saved, else unset
#   bytes 1-4: home distance in mm, packed as a little-endian float
# ---------------------------------------------------------------------------
NVM_MARKER = 0xA5


def load_home_distance():
    data = microcontroller.nvm[0:5]
    if data[0] != NVM_MARKER:
        return None
    return struct.unpack("<f", bytes(data[1:5]))[0]


def save_home_distance(mm):
    packed = struct.pack("<f", mm)
    microcontroller.nvm[0:5] = bytes([NVM_MARKER]) + packed


# ---------------------------------------------------------------------------
# Hardware setup
# ---------------------------------------------------------------------------
# The sensor is no longer set up here at import time, 2026-12-19: a
# missing or unresponsive sensor used to crash code.py before a single
# line reached log.txt. init_sensor() runs inside main()'s error
# handling instead, and read_distance_mm() calls it again to recover.
i2c = None
vl53 = None


def init_sensor():
    """(Re)create the sensor object and start ranging. Called once at
    startup and again whenever read_distance_mm() decides the sensor has
    stopped answering. Raises if the sensor can't be reached."""
    global i2c, vl53
    if i2c is None:
        i2c = board.STEMMA_I2C()
    vl53 = adafruit_vl53l1x.VL53L1X(i2c)
    vl53.distance_mode = DISTANCE_MODE
    vl53.timing_budget = TIMING_BUDGET_MS
    vl53.start_ranging()


pixel = neopixel.NeoPixel(board.NEOPIXEL, 1, brightness=BRIGHTNESS)

# GPIO0 / "BOOT" button. Adafruit's product notes describe this pin as usable
# for user input after boot, in addition to its bootloader-select role.
# board.BUTTON confirmed correct via REPL (import board; print(dir(board))).
def make_button():
    new_button = digitalio.DigitalInOut(board.BUTTON)
    new_button.switch_to_input(pull=digitalio.Pull.UP)  # assumed active-low
    return new_button


button = make_button()  # light_sleep() replaces this every time it sleeps


def button_pressed():
    return not button.value


def button_released():
    """True once the button is really up, not just bouncing."""
    if button_pressed():
        return False
    time.sleep(BUTTON_DEBOUNCE_S)
    return not button_pressed()


def wait_for_release():
    while not button_released():
        feed_watchdog()  # a button held down for good would otherwise reset the board
        time.sleep(BLINK_TICK_S)


def wait(seconds):
    """Sleep, but return early if the button is pressed. Counts ticks
    instead of watching the clock, which is too coarse after weeks up."""
    for _ in range(round(seconds / BLINK_TICK_S)):
        if button_pressed():
            return
        time.sleep(BLINK_TICK_S)


def show_color(rgb):
    pixel.fill(rgb)


def blink(color, times):
    for _ in range(times):
        show_color(color)
        time.sleep(0.15)
        show_color(COLOR_OFF)
        time.sleep(0.15)


# Hardware watchdog - see WATCHDOG_TIMEOUT_S. None until start_watchdog()
# succeeds, so feed_watchdog() is safe to call before then or on a build
# with no watchdog support.
_watchdog = None


def start_watchdog():
    global _watchdog
    if WatchDogMode is None:
        debug("watchdog: not available on this build")
        return
    try:
        wd = microcontroller.watchdog
        wd.timeout = WATCHDOG_TIMEOUT_S
        wd.mode = WatchDogMode.RESET
        wd.feed()
        _watchdog = wd
        debug("watchdog: armed, {}s".format(WATCHDOG_TIMEOUT_S))
    except Exception as e:  # never let the safety net itself stop the device
        debug("watchdog: could not start: {!r}".format(e))


# There's no turning it off: this CircuitPython has no watchdog.deinit().
# CircuitPython does that itself when code.py ends, so stopping with Ctrl-C
# doesn't bring a surprise restart. Both checked on the board 2026-12-30.
def feed_watchdog():
    if _watchdog is not None:
        _watchdog.feed()


# Sensor fault counters, reported in the "health:" line.
_sensor_timeouts = 0  # data_ready never came true within SENSOR_POLL_LIMIT polls
_sensor_errors = 0  # an I2C call raised (OSError, RuntimeError)
_sensor_recoveries = 0  # successful re-inits after either of the above
_recovery_fails_in_row = 0


class SensorLost(Exception):
    """The sensor stopped answering and re-initializing it didn't help."""


def recover_sensor(reason):
    """Log what went wrong, then try to bring the sensor back. After
    SENSOR_MAX_RECOVERY_FAILS failures in a row, give up and raise
    SensorLost, which main() turns into a logged reset."""
    global _sensor_recoveries, _recovery_fails_in_row
    debug("sensor fault: {} - re-initializing".format(reason))
    try:
        init_sensor()
    except Exception as e:
        _recovery_fails_in_row += 1
        debug("sensor re-init failed ({}/{}): {!r}".format(
            _recovery_fails_in_row, SENSOR_MAX_RECOVERY_FAILS, e))
        if _recovery_fails_in_row >= SENSOR_MAX_RECOVERY_FAILS:
            raise SensorLost(reason)
        return
    _recovery_fails_in_row = 0
    _sensor_recoveries += 1
    debug("sensor re-initialized (recovery #{})".format(_sensor_recoveries))


# Why the last reading came back None, for the log. New 2026-12-30.
RESULT_REGISTER = 0x0089  # start of the sensor's 17-byte result block
_last_miss = "None"


def describe_miss():
    """Say why the sensor rejected its own reading, as
    None/<status>/<mm>/<signal>/<ambient>. The library drops all of this
    and returns None for any status but "good" (9).

    status: 4 = signal too weak, 6 = too noisy to trust, 5 = out of
    bounds, 7 = echo from beyond its range. mm is what it measured anyway.
    signal (light that came back) and ambient (daylight and headlights)
    are both in thousands of counts per second.

    Layout is from ST's own driver (VL53L1X_GetResult). The library has no
    public way to read it, hence the underscore."""
    r = vl53._read_register(RESULT_REGISTER, 17)
    return "None/{}/{}/{}/{}".format(
        r[0] & 0x1F, r[13] << 8 | r[14], (r[15] << 8 | r[16]) * 8, (r[7] << 8 | r[8]) * 8)


def describe(d):
    """A reading for the log: the distance, or why there isn't one."""
    return _last_miss if d is None else d


def read_distance_mm():
    """Wait for a fresh reading, return distance in mm, or None if no
    valid target was found - or if the sensor stopped answering, in
    which case it is re-initialized before returning. Every state already
    treats None as "nothing seen" behind a debounce, so a fault costs one
    or two missed readings instead of a hung device. See the 2026-12-19
    note at the top of this file."""
    global _sensor_timeouts, _sensor_errors, _last_miss
    feed_watchdog()
    _last_miss = "None/fault"  # unless the sensor answers
    try:
        for _ in range(SENSOR_POLL_LIMIT):
            if vl53.data_ready:
                break
            time.sleep(SENSOR_POLL_GAP_S)
        else:
            _sensor_timeouts += 1
            recover_sensor("no data after {} polls".format(SENSOR_POLL_LIMIT))
            return None
        d_cm = vl53.distance  # library reports centimeters
        if d_cm is None:
            _last_miss = describe_miss()  # before the next reading replaces it
        vl53.clear_interrupt()
    except (OSError, RuntimeError) as e:
        _sensor_errors += 1
        recover_sensor("I2C error {!r}".format(e))
        return None
    if d_cm is None:
        return None
    return d_cm * 10.0


def light_sleep(seconds):
    """Pause execution without losing RAM state. Cheaper than staying fully
    awake, much cheaper to resume than deep sleep. See design doc for why
    deep sleep is wrong for a once-a-second poll cadence.

    A button press ends the sleep early. CircuitPython won't make a
    PinAlarm for a pin that's in use, and it resets the pin after every
    sleep, so the button is released first and set up again afterward."""
    global button
    save_log_if_quiet()  # only the dark, idle states sleep this way
    slept = False
    button.deinit()
    try:
        time_alarm = alarm.time.TimeAlarm(monotonic_time=time.monotonic() + seconds)
        press_alarm = alarm.pin.PinAlarm(board.BUTTON, value=False, pull=True)
        # A coarse clock can also round the wake time down to right now.
        if time_alarm.monotonic_time > time.monotonic():
            alarm.light_sleep_until_alarms(time_alarm, press_alarm)
            slept = True
    except ValueError:
        # "Time is in the past": the clock is too coarse to add a second to,
        # after 48 days up. restart_if_due() should prevent that, but an
        # error here would stop Parker until someone unplugged it. Also
        # covers a board that won't wake on this pin.
        pass
    finally:
        button = make_button()
    if not slept:
        wait(seconds)  # uses more power, but still notices the button


def restart_if_due():
    """Restart the board if it's been up for RESTART_AFTER_S. Call only
    when nothing is happening: bay empty, or a car sitting still. On the
    way back up, classify_boot_state() works out which of those it is."""
    uptime_s = time.monotonic()
    if uptime_s >= RESTART_AFTER_S:
        debug("restarting to reset the clock, up {:.1f} days".format(uptime_s / 86400))
        save_log()
        microcontroller.reset()


# ---------------------------------------------------------------------------
# Calibration
# ---------------------------------------------------------------------------
def sample_while_held():
    """Take a short burst of readings, or return None if the button is let
    go before they're all in."""
    samples = []
    for _ in range(CAL_SAMPLES):
        samples.append(read_distance_mm())
        time.sleep(CAL_SAMPLE_GAP_S)
        if button_released():
            return None
    return samples


def home_from_samples(samples):
    """Return the median, or None if too few were valid to trust or it's
    too close to be a car. Logs the raw samples either way - see
    CAL_SAMPLES above for why the single-reading version wasn't enough."""
    # List comprehensions, not generator expressions - CircuitPython is
    # fine with both, but list comps are the safer bet across builds and
    # this runs at most once per calibration.
    debug("calibration samples: {}".format(
        " ".join(["None" if s is None else "{:.0f}".format(s) for s in samples])))
    valid = sorted([s for s in samples if s is not None])
    if len(valid) < CAL_MIN_VALID:
        debug("calibration: only {}/{} valid, need {}".format(
            len(valid), CAL_SAMPLES, CAL_MIN_VALID))
        return None
    mid = len(valid) // 2
    median = valid[mid] if len(valid) % 2 else (valid[mid - 1] + valid[mid]) / 2.0
    debug("calibration: {}/{} valid, median={:.1f} spread={:.0f}..{:.0f}".format(
        len(valid), CAL_SAMPLES, median, valid[0], valid[-1]))
    if median < CAL_MIN_HOME_MM:
        debug("calibration: {:.0f}mm is too close to be a car, need {}".format(
            median, CAL_MIN_HOME_MM))
        return None
    return median


def try_calibrate():
    """Call as soon as the button is observed pressed. Blocks until release.
    Blue while it's held, then three green blinks if a distance was saved
    or three red if not. Letting go before the blinks changes nothing.
    Returns True only if a distance was saved."""
    show_color(COLOR_SETTING)  # before the log write, so it's immediate
    debug("button pressed, waiting for {}s hold to calibrate".format(CAL_HOLD_S))
    press_start = time.monotonic()
    while time.monotonic() - press_start < CAL_HOLD_S:
        if button_released():
            show_color(COLOR_OFF)
            debug("button released before hold threshold - no calibration")
            return False
        feed_watchdog()
        time.sleep(BLINK_TICK_S)

    debug("hold threshold reached, sampling {} readings".format(CAL_SAMPLES))
    samples = sample_while_held()
    if samples is None:
        show_color(COLOR_OFF)
        debug("button released while measuring - no calibration")
        return False
    d = home_from_samples(samples)
    # Only report success when a distance was actually saved. A
    # failed attempt (no target in range) must NOT force a state
    # change - previously this returned True either way, which
    # could jump to PARKED_IDLE with no home distance ever set.
    if d is None:
        debug("calibration failed - not saved")
        blink(COLOR_CAL_FAIL, 3)
        wait_for_release()
        return False
    save_home_distance(d)
    debug("calibrated: home_mm={}".format(d))
    blink(COLOR_CAL_OK, 3)
    wait_for_release()  # or this press would start over
    return True


# ---------------------------------------------------------------------------
# Health logging, new 2026-12-19
# ---------------------------------------------------------------------------
_last_health_time = None


def log_health(state, force=False):
    """One line every HEALTH_LOG_INTERVAL_S saying the loop is alive and
    how it's doing. If the device ever stops again, the last health line
    brackets when, and the counters say whether the sensor had been
    struggling first. A free-memory number that falls line after line
    would point at a leak; a flat one rules it out."""
    global _last_health_time
    now = time.monotonic()
    if not force and _last_health_time is not None and \
            now - _last_health_time < HEALTH_LOG_INTERVAL_S:
        return
    _last_health_time = now
    gc.collect()
    mem_free = gc.mem_free() if hasattr(gc, "mem_free") else None
    debug("health: uptime={:.0f}s state={} mem_free={} sensor_timeouts={} "
          "sensor_errors={} sensor_recoveries={}".format(
              now, state, mem_free, _sensor_timeouts, _sensor_errors,
              _sensor_recoveries))


# ---------------------------------------------------------------------------
# State machine
# ---------------------------------------------------------------------------
STATE_EMPTY_IDLE = "EMPTY_IDLE"
STATE_PARKED_IDLE = "PARKED_IDLE"
STATE_APPROACHING = "APPROACHING"
STATE_GETTING_CLOSE = "GETTING_CLOSE"
STATE_CORRECT = "CORRECT"
STATE_TOO_CLOSE = "TOO_CLOSE"
STATE_PARKED_WRONG = "PARKED_WRONG"
STATE_LEAVING = "LEAVING"


def in_tolerance(d_mm, home_mm):
    """Presence: is the parked car still where we left it? Loose on
    purpose - see PARKED_TOLERANCE_MM. Used by PARKED_IDLE and by boot
    classification, NOT for deciding what to show a driver."""
    return d_mm is not None and abs(d_mm - home_mm) <= PARKED_TOLERANCE_MM


def in_stop_zone(d_mm, home_mm):
    """Guidance: is this where the driver should stop? Asymmetric - see
    STOP_NEAR_MM / STOP_FAR_MM. Used by every state that lights the LED."""
    if d_mm is None:
        return False
    return (home_mm - STOP_NEAR_MM) <= d_mm <= (home_mm + STOP_FAR_MM)


def too_close(d_mm, home_mm):
    """Guidance: has the car gone past the stop zone, toward the sensor?
    The near-side counterpart to in_stop_zone()."""
    return d_mm is not None and d_mm < (home_mm - STOP_NEAR_MM)


def within_near(d_mm, home_mm):
    """True once the reading has crossed into the "getting close" (yellow)
    zone - closer than NEAR_MARGIN_MM but not yet in tolerance. Always
    False for d_mm=None."""
    return d_mm is not None and d_mm <= (home_mm + NEAR_MARGIN_MM)


def is_present(d_mm, background_mm):
    """True if d_mm represents something meaningfully closer than the
    learned empty-bay background - i.e., something's here that wasn't
    before. Replaces the old fixed within_approach(d, home_mm) check,
    2026-08-15 - see design doc Transitions for why.

    A real reading where none was expected (background_mm is None -
    nothing in range when the bay's empty, e.g. door open) always
    counts as present. A real reading meaningfully closer than a real
    background also counts. A None reading never counts - nothing
    detected can't be "present," regardless of background.

    Used both directions: EMPTY_IDLE calls this to decide whether
    something new has arrived, and every other active state calls it
    (with the same background_mm, read-only there) to decide whether
    whatever it was tracking is still around. Same rule, same
    background, both ends of the same decision.

    Worth knowing what this reduces to in the current garage,
    2026-08-26: background_mm has been None in every log ever taken, so
    the first branch always wins and "is something present" collapses to
    "did the sensor return any number at all." No comparison, no
    discrimination. That is why a person crossing the beam near home
    reads exactly like an arriving car, and why headlights killing the
    return killed detection outright - with no reference value there is
    nothing to fall back on. Not a bug in this function; it is doing the
    right thing with the only information it has. Fixed by giving the
    sensor something to see when the bay is empty, not by changing this
    rule. See design doc Transitions, 2026-08-26."""
    if d_mm is None:
        return False
    if background_mm is None:
        return True
    return (background_mm - d_mm) >= APPROACH_DELTA_MM


def door_opened(d_mm, background_mm):
    """True if d_mm represents something meaningfully FARTHER than the
    learned empty-bay background - the far-direction counterpart to
    is_present() above. New 2026-08-18: in a door-facing mount, a garage
    door opening produces exactly this kind of jump (the beam now
    reaches past the door), often well before a car is anywhere close -
    an earlier, real cue this device wasn't reacting to at all before
    today. A background of None means nothing to compare against yet -
    never counts, same principle as is_present(). Losing the target
    entirely (d_mm is None where background was a real reading) counts
    as a farther-direction change too: going from "sees the door" to
    "sees nothing in range" is the same kind of event as a large numeric
    jump, just one read_distance_mm() can't express as a number.

    Deliberately does not fire on wall-facing mounts with nothing to see
    past - there's no farther-direction event to catch there, so this
    predicate simply never returns True and the mount adapts on its own,
    same as the original brainstorm intended. See design doc
    Transitions, 2026-08-18.

    Status check, 2026-08-26: this has never fired. Across all five logs
    on hand - 15,039 EMPTY_IDLE readings, 30 transitions out of
    EMPTY_IDLE - background_mm was None every single time, so this
    returned False every single time. The current mount sees nothing at
    all when the bay is empty. Keeping it anyway, deliberately: tilting
    the sensor down far enough to catch the floor, or swapping to an
    ultrasonic sensor with a wide beam, would both give a real
    background for the first time and this would start working as
    designed. The code is written to be correct either way, which is the
    point - it costs nothing while there's nothing to see."""
    if background_mm is None:
        return False
    if d_mm is None:
        return True
    return (d_mm - background_mm) >= DOOR_OPEN_DELTA_MM


def classify_from_reading(d_mm, home_mm):
    """Given an already-taken reading and the calibrated home distance,
    decide which close-in state it implies, or None if nothing
    meaningful was read (d_mm is None). Deliberately does NOT have an
    APPROACHING fallback - unlike is_present() above, this has no
    background to compare against, so a far reading here can't be
    distinguished from the bay's normal empty view. Callers that need
    an APPROACHING outcome get there through is_present() once a
    background exists, not through this function. Shared by boot
    classification and PARKED_WRONG's wake-on-movement check."""
    if d_mm is None:
        return None
    if in_tolerance(d_mm, home_mm):
        return STATE_PARKED_IDLE
    if too_close(d_mm, home_mm):
        return STATE_TOO_CLOSE
    if within_near(d_mm, home_mm):
        return STATE_GETTING_CLOSE
    return None


def classify_boot_state(home_mm):
    """Figure out what's actually happening right now instead of assuming
    PARKED_IDLE just because a home distance exists. A reset mid-arrival
    used to boot straight into PARKED_IDLE regardless of where the car
    really was, sending it on a long, unlit detour through PARKED_IDLE's
    exit debounce and LEAVING (deliberately dark) before it stumbled back
    into APPROACHING - up to 30+ seconds of no feedback during a live
    arrival. See design doc Transitions, 2026-08-12, for the real trace
    this was found from. One real reading, taken immediately, is enough
    to start in the right place instead of guessing.

    Deliberately conservative about APPROACHING, 2026-08-15: there's no
    learned background yet this early, so a far reading here can't be
    told apart from the bay's ordinary empty view (e.g. a closed garage
    door). Only classifies the close-in states, where being wrong is
    expensive (the original bug this function exists to fix); anything
    else falls back to EMPTY_IDLE, and the live background-relative
    check in run()'s main loop picks up a real approach within about a
    second regardless. See design doc Transitions, 2026-08-15."""
    if home_mm is None:
        return STATE_EMPTY_IDLE
    d = read_distance_mm()
    debug("boot classification reading: d={}".format(d))
    return classify_from_reading(d, home_mm) or STATE_EMPTY_IDLE


def run():
    # Test file-write access before anything else, and make a failure
    # visible on the LED - not just a silent gap in log.txt discovered
    # after the fact. See check_log_write() above for why this can fail
    # (wrong write-access mode for this boot) and the design doc
    # "On-board logging" for the underlying mechanic. This blink is the
    # only thing that can flag it when nothing's plugged in to watch
    # serial output - the whole reason on-board logging exists in the
    # first place.
    if LOG_TO_FILE and not check_log_write():
        blink(COLOR_LOG_FAIL, 5)

    home_mm = load_home_distance()
    state = classify_boot_state(home_mm)
    parked_wrong_entry_mm = None  # reading that triggered the last PARKED_WRONG entry
    # What the bay looks like with nothing in it - a real distance (the
    # door, a wall) or None (nothing in range). Learned live from
    # EMPTY_IDLE below, not persisted across boots like home_mm: it can
    # legitimately change (door open vs closed) and relearning it costs
    # nothing, so starting fresh each boot is the right call, not a
    # limitation. Starts unknown; is_present() treats an unknown
    # background as "trust anything real," so nothing goes undetected
    # while it's still being learned. See design doc Transitions,
    # 2026-08-15.
    background_mm = None
    reset_reason = microcontroller.cpu.reset_reason
    debug(
        "startup: state={} home_mm={} reset_reason={}".format(
            state, home_mm, reset_reason
        )
    )

    log_health(state, force=True)

    while True:
        feed_watchdog()
        log_health(state)
        # Calibration can happen from any idle moment, regardless of state.
        if button_pressed():
            if try_calibrate():
                home_mm = load_home_distance()
                state = STATE_PARKED_IDLE
                debug("-> PARKED_IDLE (just calibrated)")
            continue

        if state == STATE_EMPTY_IDLE:
            if home_mm is None:
                # Nothing to compare against yet - just wait for calibration.
                show_color(COLOR_SETTING)
                wait(UNSET_BLINK_S)
                show_color(COLOR_OFF)
                light_sleep(UNSET_BLINK_GAP_S)
                continue
            d = read_distance_mm()
            log_reading("EMPTY_IDLE", d)
            record_idle_reading(d)
            if is_present(d, background_mm):
                # Something's meaningfully closer than the learned empty-bay
                # background - classify from the reading itself, same
                # principle as boot classification: a car that's already
                # close by the time it's first detected (e.g. background
                # was learned close because of a nearby obstruction) can
                # land straight in GETTING_CLOSE/TOO_CLOSE instead of
                # forcing everything through APPROACHING first. See design
                # doc Transitions, 2026-08-15.
                #
                # ...but NEVER straight into PARKED_IDLE, 2026-08-26. That
                # is exactly what silently ate the arrival in
                # log-20260825.txt: the first reading after dusk came in at
                # 1497mm - 11mm inside the far edge of the tolerance band -
                # so classify_from_reading() called it PARKED_IDLE and the
                # LED never lit at all. The car was provably absent one
                # poll earlier, so a fresh detection out of EMPTY_IDLE is
                # an ARRIVAL by definition, never a completed park, however
                # close the first reading happens to land. GETTING_CLOSE is
                # the right landing state for it: its live display already
                # shows red on the first in-tolerance sample, and its own
                # transitions cover every way the arrival can go next
                # (settle -> CORRECT, creep in -> TOO_CLOSE, back off ->
                # APPROACHING, stop short -> PARKED_WRONG). See design doc
                # Transitions, 2026-08-26.
                state = classify_from_reading(d, home_mm) or STATE_APPROACHING
                if state == STATE_PARKED_IDLE:
                    state = STATE_GETTING_CLOSE
                debug("-> {} (background was {})".format(state, background_mm))
                dump_idle_trace()
            elif door_opened(d, background_mm):
                # Meaningfully farther than the settled background - likely
                # a garage door opening (door-facing mount) rather than car
                # movement. New 2026-08-18. Deliberately does NOT update
                # background_mm here: keeping the old, pre-door-open value
                # as the reference lets the state machine recognize the
                # actual car later, once it's closer than THAT stable
                # value, exactly like an ordinary approach - the door
                # opening doesn't change what "correct" or "close" mean,
                # it's just an earlier moment to start paying attention.
                # If nothing follows, APPROACHING's own is_present() check
                # (still comparing against the unchanged old background)
                # will see this reading as "not present" and back out via
                # the normal DEPART_DEBOUNCE_S path - a brief, harmless
                # green flash, not a stuck state. See design doc
                # Transitions, 2026-08-18.
                state = STATE_APPROACHING
                debug(
                    "-> APPROACHING (door opened: background was {}, now {})".format(
                        background_mm, d
                    )
                )
                dump_idle_trace()
            else:
                # Confirmed still empty - this reading IS the current
                # background. Updates every idle poll (not just once) so a
                # changed empty-bay view (e.g. the door opening or closing)
                # gets picked up rather than sticking to a stale value.
                background_mm = d
                restart_if_due()
                light_sleep(EMPTY_POLL_S)

        elif state == STATE_PARKED_IDLE:
            d = read_distance_mm()
            log_reading("PARKED_IDLE", d)
            if in_tolerance(d, home_mm):
                restart_if_due()
                light_sleep(IDLE_POLL_S)
            else:
                # A single out-of-tolerance reading isn't enough to call
                # this a real departure. Bench testing after switching to
                # a scratch enclosure showed CORRECT and TOO_CLOSE
                # oscillating with the car sitting completely still -
                # traced to this exact spot reacting to one noisy sample
                # instead of a confirmed change. Require the deviation to
                # hold for PARKED_EXIT_DEBOUNCE_S before committing to
                # LEAVING; a lone blip just falls back to normal parked
                # polling instead.
                debug("PARKED_IDLE out of tolerance, confirming: d={}".format(d))
                leave_start = time.monotonic()
                still_out = True
                while time.monotonic() - leave_start < PARKED_EXIT_DEBOUNCE_S:
                    wait(IDLE_POLL_S)
                    if button_pressed():
                        still_out = False  # undecided; the button comes first
                        break
                    d = read_distance_mm()
                    debug("PARKED_IDLE confirm d={}".format(d))
                    if in_tolerance(d, home_mm):
                        still_out = False
                        break
                if still_out:
                    state = STATE_LEAVING
                    debug("-> LEAVING")
                # else: false alarm, loop back around to normal PARKED_IDLE polling

        elif state == STATE_APPROACHING:
            # Green: "I see you." Far phase of the four-color scheme
            # (green -> yellow -> red -> blinking red), 2026-08-12.
            # Display is live throughout - it shows whatever's actually
            # true of the current reading every poll, not something
            # gated behind a debounce. settle_start / SETTLE_DEBOUNCE_S
            # below still gate the *formal* CORRECT state (its
            # acknowledgment hold, logging, power posture) - a single
            # noisy in-tolerance sample can show red for one poll
            # without spuriously committing a real transition, log line,
            # or wake cycle. See design doc Transitions, 2026-08-12.
            show_color(COLOR_APPROACH)
            settle_start = None
            stall_ref_mm = None
            stall_start = None
            depart_start = None
            while True:
                if button_pressed():
                    break
                d = read_distance_mm()
                debug("APPROACHING d={}".format(describe(d)))
                if not is_present(d, background_mm):
                    # A single noisy or None reading isn't enough to declare
                    # a real departure and go dark. Real-hardware test
                    # 2026-08-15 (first actual drive) showed exactly this
                    # gap: green flashed on, then immediately went dark
                    # again, well before the car had actually backed out -
                    # this check had no debounce at all, unlike almost
                    # every other transition in the state machine. Same
                    # DEPART_DEBOUNCE_S confirmation those all use. See
                    # design doc Transitions, 2026-08-15. Confirmed-gone
                    # case below also re-seeds background_mm, 2026-08-18,
                    # so EMPTY_IDLE doesn't wait an extra poll to learn
                    # what's already known, and a door that stays open
                    # doesn't keep re-triggering door_opened() against a
                    # now-stale background.
                    if depart_start is None:
                        depart_start = time.monotonic()
                    elif time.monotonic() - depart_start >= DEPART_DEBOUNCE_S:
                        state = STATE_EMPTY_IDLE
                        background_mm = d
                        show_color(COLOR_OFF)
                        debug("-> EMPTY_IDLE (backed out before arriving)")
                        break
                    settle_start = None
                else:
                    depart_start = None  # back within range - false alarm
                    if in_stop_zone(d, home_mm):
                        if settle_start is None:
                            settle_start = time.monotonic()
                        elif time.monotonic() - settle_start >= SETTLE_DEBOUNCE_S:
                            state = STATE_CORRECT
                            debug("-> CORRECT")
                            break
                    elif too_close(d, home_mm):
                        state = STATE_TOO_CLOSE
                        debug("-> TOO_CLOSE")
                        break
                    elif within_near(d, home_mm):
                        state = STATE_GETTING_CLOSE
                        debug("-> GETTING_CLOSE")
                        break
                    else:
                        settle_start = None  # bounced back out of the band, reset
                # Parked short and stopped: still within the approach zone,
                # never reaching tolerance or overshooting, and not moving
                # anymore either - a driver who pulled in short of home and
                # walked away. Without this, the loop above has no exit for
                # that case and polls fast, fully awake, forever. See design
                # doc "Transitions", 2026-08-05.
                if stall_ref_mm is None or d is None or abs(d - stall_ref_mm) >= STALL_DELTA_MM:
                    stall_ref_mm = d
                    stall_start = time.monotonic()
                elif time.monotonic() - stall_start >= STALL_TIMEOUT_S:
                    state = STATE_PARKED_WRONG
                    parked_wrong_entry_mm = d
                    show_color(COLOR_OFF)
                    debug("-> PARKED_WRONG (stalled short of home, dark)")
                    break
                show_color(COLOR_CORRECT if in_stop_zone(d, home_mm) else COLOR_APPROACH)
                wait(ACTIVE_POLL_S)

        elif state == STATE_GETTING_CLOSE:
            # Yellow: "you're getting close." Near phase of the four-color
            # scheme - same shape as APPROACHING above (live display,
            # same debounce/stall handling), just a step closer to home.
            # See design doc Transitions, 2026-08-12.
            show_color(COLOR_GETTING_CLOSE)
            settle_start = None
            stall_ref_mm = None
            stall_start = None
            depart_start = None
            while True:
                if button_pressed():
                    break
                d = read_distance_mm()
                debug("GETTING_CLOSE d={}".format(describe(d)))
                if not is_present(d, background_mm):
                    # Same debounce-before-going-dark fix as APPROACHING's,
                    # 2026-08-15 - see design doc Transitions. Also re-seeds
                    # background_mm on confirmed departure, 2026-08-18 -
                    # same rationale as APPROACHING's.
                    if depart_start is None:
                        depart_start = time.monotonic()
                    elif time.monotonic() - depart_start >= DEPART_DEBOUNCE_S:
                        state = STATE_EMPTY_IDLE
                        background_mm = d
                        show_color(COLOR_OFF)
                        debug("-> EMPTY_IDLE (backed out before arriving)")
                        break
                    settle_start = None
                else:
                    depart_start = None
                    if in_stop_zone(d, home_mm):
                        if settle_start is None:
                            settle_start = time.monotonic()
                        elif time.monotonic() - settle_start >= SETTLE_DEBOUNCE_S:
                            state = STATE_CORRECT
                            debug("-> CORRECT")
                            break
                    elif too_close(d, home_mm):
                        state = STATE_TOO_CLOSE
                        debug("-> TOO_CLOSE")
                        break
                    elif not within_near(d, home_mm):
                        # Backed off enough to no longer be "close" - drop
                        # back to the far/green phase rather than staying
                        # yellow all the way out to the approach threshold.
                        state = STATE_APPROACHING
                        debug("-> APPROACHING (backed off from GETTING_CLOSE)")
                        break
                    else:
                        settle_start = None
                # Same stall rationale as APPROACHING's - without this a
                # car that pulls into the "getting close" zone and stops
                # short would poll fast, fully awake, forever.
                if stall_ref_mm is None or d is None or abs(d - stall_ref_mm) >= STALL_DELTA_MM:
                    stall_ref_mm = d
                    stall_start = time.monotonic()
                elif time.monotonic() - stall_start >= STALL_TIMEOUT_S:
                    state = STATE_PARKED_WRONG
                    parked_wrong_entry_mm = d
                    show_color(COLOR_OFF)
                    debug("-> PARKED_WRONG (stalled getting close, dark)")
                    break
                show_color(COLOR_CORRECT if in_stop_zone(d, home_mm) else COLOR_GETTING_CLOSE)
                wait(ACTIVE_POLL_S)

        elif state == STATE_CORRECT:
            # Show red ("stop here") for CORRECT_HOLD_S so the driver has
            # time to actually see it - but keep sensing throughout instead of
            # blindly sleeping. The old version did a flat time.sleep()
            # here with no reads at all, so if the car kept moving (or a
            # noisy reading kept it oscillating) the display just froze
            # for the full hold and only reacted a beat late, from
            # PARKED_IDLE, afterward. Now a confirmed real change (same
            # DEPART_DEBOUNCE_S confirmation used elsewhere) cuts the
            # acknowledgment short and goes straight to what's actually
            # happening, rather than finishing the green flash first.
            show_color(COLOR_CORRECT)
            correct_start = time.monotonic()
            leave_start = None
            next_state = STATE_PARKED_IDLE
            while time.monotonic() - correct_start < CORRECT_HOLD_S:
                if button_pressed():
                    break
                d = read_distance_mm()
                debug("CORRECT d={}".format(describe(d)))
                if in_stop_zone(d, home_mm):
                    leave_start = None  # still settled, keep the hold going
                else:
                    if leave_start is None:
                        leave_start = time.monotonic()
                    elif time.monotonic() - leave_start >= DEPART_DEBOUNCE_S:
                        if not is_present(d, background_mm):
                            next_state = STATE_EMPTY_IDLE
                            background_mm = d
                            debug("-> EMPTY_IDLE (left during acknowledgment)")
                        elif too_close(d, home_mm):
                            next_state = STATE_TOO_CLOSE
                            debug("-> TOO_CLOSE (overshot during acknowledgment)")
                        else:
                            next_state = STATE_LEAVING
                            debug("-> LEAVING (left tolerance during acknowledgment)")
                        break
                wait(IDLE_POLL_S)
            show_color(COLOR_OFF)
            state = next_state
            if next_state == STATE_PARKED_IDLE:
                debug("-> PARKED_IDLE")

        elif state == STATE_TOO_CLOSE:
            # Blinking red: "you've gone too far." Same hue as CORRECT's
            # steady red - the blink is what says "not stopped here,"
            # not a different color. Live display, same principle as
            # APPROACHING/GETTING_CLOSE: shows solid red the instant a
            # sample recovers into tolerance, without waiting on
            # SETTLE_DEBOUNCE_S, which still gates the formal CORRECT
            # transition below it. See design doc Transitions, 2026-08-12.
            show_color(COLOR_TOO_CLOSE)
            settle_start = None
            stall_ref_mm = None
            stall_start = None
            depart_start = None
            blink_on = True
            next_toggle = time.monotonic()
            while True:
                if button_pressed():
                    break
                d = read_distance_mm()
                debug("TOO_CLOSE d={}".format(describe(d)))
                if not is_present(d, background_mm):
                    # Same gap as APPROACHING/GETTING_CLOSE had, and the
                    # exact one already flagged here in the 2026-08-12
                    # trace (Next steps item 8): a single None/noisy
                    # sample was enough to declare a real departure with
                    # zero debounce. Fixed the same way, 2026-08-15 - see
                    # design doc Transitions.
                    if depart_start is None:
                        depart_start = time.monotonic()
                    elif time.monotonic() - depart_start >= DEPART_DEBOUNCE_S:
                        state = STATE_EMPTY_IDLE
                        background_mm = d
                        show_color(COLOR_OFF)
                        debug("-> EMPTY_IDLE (backed all the way out)")
                        break
                    settle_start = None
                else:
                    depart_start = None
                    if in_stop_zone(d, home_mm):
                        # Same settle debounce APPROACHING already uses before
                        # declaring CORRECT - a single good sample amid noisy
                        # readings near the boundary shouldn't be enough to
                        # commit CORRECT, only to have the next bad sample
                        # bounce it right back a second later. The display
                        # below already shows solid red live regardless.
                        if settle_start is None:
                            settle_start = time.monotonic()
                        elif time.monotonic() - settle_start >= SETTLE_DEBOUNCE_S:
                            state = STATE_CORRECT
                            debug("-> CORRECT (corrected from too close)")
                            break
                    else:
                        settle_start = None  # bounced back out, reset
                # Parked too close and stopped: same rationale as
                # APPROACHING's stall check above - without this, a car left
                # sitting too close polls fast and stays fully awake,
                # blinking red, forever. See design doc "Transitions",
                # 2026-08-05.
                if stall_ref_mm is None or d is None or abs(d - stall_ref_mm) >= STALL_DELTA_MM:
                    stall_ref_mm = d
                    stall_start = time.monotonic()
                elif time.monotonic() - stall_start >= STALL_TIMEOUT_S:
                    state = STATE_PARKED_WRONG
                    parked_wrong_entry_mm = d
                    show_color(COLOR_OFF)
                    debug("-> PARKED_WRONG (stalled too close, dark)")
                    break
                poll_until = time.monotonic() + ACTIVE_POLL_S
                if in_stop_zone(d, home_mm):
                    show_color(COLOR_CORRECT)
                    blink_on = True  # next blink (if any) starts "on"
                    while time.monotonic() < poll_until:
                        if button_pressed():
                            break
                        time.sleep(BLINK_TICK_S)
                else:
                    while time.monotonic() < poll_until:
                        if button_pressed():
                            break
                        now = time.monotonic()
                        if now >= next_toggle:
                            blink_on = not blink_on
                            show_color(COLOR_TOO_CLOSE if blink_on else COLOR_OFF)
                            next_toggle = now + TOO_CLOSE_BLINK_PERIOD_S / 2.0
                        time.sleep(BLINK_TICK_S)

        elif state == STATE_PARKED_WRONG:
            # Settled somewhere that isn't home - too close, or short of
            # the tolerance band without ever reaching it - and stopped
            # moving, per the stall checks in APPROACHING/TOO_CLOSE above.
            # Dark and light_sleep at the same cadence as EMPTY_IDLE /
            # PARKED_IDLE, instead of staying fully awake polling fast
            # forever for a settle/overshoot/departure that isn't coming.
            # See design doc "Transitions", 2026-08-05.
            show_color(COLOR_OFF)
            settle_start = None
            while True:
                if button_pressed():
                    break
                d = read_distance_mm()
                log_reading("PARKED_WRONG", d)
                if in_stop_zone(d, home_mm):
                    # Same settle debounce every other path into CORRECT
                    # uses - one good sample isn't enough on its own.
                    if settle_start is None:
                        settle_start = time.monotonic()
                    elif time.monotonic() - settle_start >= SETTLE_DEBOUNCE_S:
                        state = STATE_CORRECT
                        debug("-> CORRECT (from PARKED_WRONG)")
                        break
                elif too_close(d, home_mm) and abs(d - parked_wrong_entry_mm) >= STALL_DELTA_MM:
                    # Too close and moved since going dark. Without the
                    # movement check, something sitting still too close
                    # restarts the red blink on the very next reading and
                    # never stays dark. Fixed 2026-12-26.
                    state = STATE_TOO_CLOSE
                    debug("-> TOO_CLOSE (from PARKED_WRONG)")
                    break
                elif not is_present(d, background_mm):
                    state = STATE_EMPTY_IDLE
                    background_mm = d
                    debug("-> EMPTY_IDLE (from PARKED_WRONG)")
                    break
                elif (
                    parked_wrong_entry_mm is not None
                    and d is not None
                    and abs(d - parked_wrong_entry_mm) >= STALL_DELTA_MM
                ):
                    # Moved enough to be worth live feedback again, but not
                    # enough yet to land in a decisive bucket - resume fast
                    # polling rather than staying dark and silent while
                    # someone is actively repositioning the car. Picks
                    # GETTING_CLOSE over APPROACHING if the current reading
                    # is already in the near zone, same classify-from-a-
                    # real-reading principle as classify_boot_state() -
                    # otherwise a car that stalled close in would wake up
                    # showing green ("far") when it's actually nearby.
                    settle_start = None
                    state = STATE_GETTING_CLOSE if within_near(d, home_mm) else STATE_APPROACHING
                    debug("-> {} (movement resumed from PARKED_WRONG)".format(state))
                    break
                else:
                    settle_start = None
                    # The light comes back on for about 20 seconds after
                    # this one, until the car stalls out as wrong again.
                    restart_if_due()
                light_sleep(IDLE_POLL_S)

        elif state == STATE_LEAVING:
            # Deliberately unlit. A departing car doesn't need approach or
            # overshoot feedback - those only make sense for an arrival.
            show_color(COLOR_OFF)
            depart_start = None
            settle_start = None
            while True:
                if button_pressed():
                    break
                d = read_distance_mm()
                log_reading("LEAVING", d)
                if in_stop_zone(d, home_mm):
                    # Settled back into place - a real departure never got
                    # going, or the car shifted and re-settled. Same
                    # settle debounce as everywhere else that declares
                    # CORRECT, so one good sample amid noise doesn't flash
                    # green only to bounce right back a second later.
                    if settle_start is None:
                        settle_start = time.monotonic()
                    elif time.monotonic() - settle_start >= SETTLE_DEBOUNCE_S:
                        state = STATE_CORRECT
                        debug("-> CORRECT (back in position)")
                        break
                    depart_start = None
                elif too_close(d, home_mm):
                    # Someone nudged an already-parked car closer instead
                    # of driving it out - the same overshoot TOO_CLOSE
                    # already handles when arriving via APPROACHING, just
                    # reached from PARKED_IDLE instead. Without this check
                    # LEAVING has no near-side exit at all: it only knows
                    # "back in tolerance" and "gone past the approach
                    # threshold," so getting closer just sits here unlit
                    # and silent, forever, however close the object gets.
                    settle_start = None
                    state = STATE_TOO_CLOSE
                    debug("-> TOO_CLOSE (nudged closer instead of leaving)")
                    break
                elif not is_present(d, background_mm):
                    settle_start = None
                    if depart_start is None:
                        depart_start = time.monotonic()
                    elif time.monotonic() - depart_start >= DEPART_DEBOUNCE_S:
                        state = STATE_EMPTY_IDLE
                        background_mm = d
                        debug("-> EMPTY_IDLE")
                        break
                else:
                    settle_start = None
                    depart_start = None  # car paused or crept back in, reset
                wait(IDLE_POLL_S)


def log_fatal(e):
    """Write an uncaught exception to log.txt as one line. Before
    2026-12-19 a traceback went only to the serial console, which is
    never connected on the wall."""
    text = None
    if traceback is not None:
        try:
            text = "".join(traceback.format_exception(e))
        except Exception:
            text = None
    if not text:
        text = repr(e)
    debug("FATAL: " + text.strip().replace("\n", " | "))


def main():
    try:
        start_watchdog()
        init_sensor()
        run()
    except KeyboardInterrupt:
        # Ctrl-C at the desk: stop cleanly into the REPL, no reset.
        save_log()  # keep what led up to it
        raise
    except Exception as e:
        # Anything else would otherwise end code.py and leave the device
        # sitting dead until someone power-cycles it - the exact symptom
        # this exists to fix. Log it, show it, start over.
        log_fatal(e)
        debug("resetting in {}s".format(FATAL_RESET_DELAY_S))
        save_log()  # now, in case someone unplugs it while it's blinking
        end = time.monotonic() + FATAL_RESET_DELAY_S
        while time.monotonic() < end:
            feed_watchdog()  # this runs about as long as its timeout
            blink(COLOR_FATAL, 1)
            time.sleep(0.7)
        # GPIO0 is also the chip's bootloader-select pin; resetting while
        # it's held would land in the ROM bootloader instead of
        # CircuitPython. Wait for it to be released first. See boot.py.
        while button_pressed():
            feed_watchdog()
            time.sleep(0.1)
        microcontroller.reset()


main()
