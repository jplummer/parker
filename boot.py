# boot.py - runs once at power-on or hard reset, before code.py.
#
# CircuitPython can't let a connected computer AND the running code both
# write to CIRCUITPY at the same time. By default the computer gets write
# access (so you can edit code.py normally) and the running code's own
# file writes are blocked. This flips that around when appropriate, so
# code.py's on-board logging (see the LOG_TO_FILE bits in code.py) can
# actually write - needed for a run with nothing plugged in to watch the
# serial console.
#
# 2026-08-15: replaced a button-based check that turned out to be unsafe
# on this hardware. board.BUTTON is GPIO0, which on the ESP32-S3 is also
# the chip's own hardware bootloader-select pin: holding it low across
# ANY reset - the physical RESET button or a power-on - tells the chip's
# ROM to drop into its serial download bootloader instead of ever
# starting CircuitPython, before boot.py or anything in this file gets a
# chance to run. That's exactly the documented, intentional way to enter
# that mode ("hold BOOT, press and release RESET, release BOOT" - see
# Adafruit's QT Py ESP32-S3 docs). There was never a safe way to check
# this button from boot.py in the first place: any reset gesture that
# could set it would already have diverted the chip first. Confirmed by
# a real failure the same day: following what was believed to be the
# "get write access back" procedure made the board stop appearing as
# CIRCUITPY at all - it was sitting in the ROM bootloader, not running
# CircuitPython. See design doc "On-board logging" for the full account.
#
# Replaced with a check that has nothing to do with GPIO0: whether a USB
# host is actually present (supervisor.runtime.usb_connected). Plugged
# into a computer -> leave the drive normally computer-writable, same as
# a board with no boot.py at all - no gesture needed to edit code.py.
# Running untethered on the wall adapter (no host) -> hand write access
# to the running code so on-board logging works. Matches the real
# workflow (edit at a desk, run standalone in the garage) with no manual
# step in either direction. Not yet confirmed on hardware whether
# usb_connected reflects reality reliably this early in boot - worth
# watching, see design doc Next steps.

import storage
import supervisor

if not supervisor.runtime.usb_connected:
    # No host present - assume an untethered run. Hand write access to
    # the running code so it can log to a file.
    storage.remount("/", readonly=False)
# USB host present - leave the drive normally computer-writable so
# code.py can be edited as usual. No button, no gesture, no risk of
# tripping the ROM bootloader.
