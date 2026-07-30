# boot.py - runs once at power-on or hard reset, before code.py.
#
# CircuitPython can't let a connected computer AND the running code both
# write to CIRCUITPY at the same time. By default the computer gets write
# access (so you can edit code.py normally) and the running code's own
# file writes are blocked. This flips that around, so code.py's on-board
# logging (see the LOG_TO_FILE bits in code.py) can actually write - needed
# for a run with nothing plugged in to watch the serial console.
#
# Hold the calibration button down while powering on or resetting to skip
# this and keep the normal, computer-writable mode for editing code.py.
# Release it - the ordinary case for an untethered test run - and the
# filesystem switches over so logging works.
#
# See design doc "On-board logging" for the full explanation, including
# how to get the log back out afterward (short version: just plugging the
# board into a computer is enough to read log.txt; the button trick above
# is only needed to go back to editing code.py).

import board
import digitalio
import storage

button = digitalio.DigitalInOut(board.BUTTON)
button.switch_to_input(pull=digitalio.Pull.UP)

if button.value:
    # Not held down at boot: assume an untethered run. Hand write access
    # to the running code so it can log to a file.
    storage.remount("/", readonly=False)
# Held down at boot: do nothing, leave the drive computer-writable so
# code.py can still be edited normally.
