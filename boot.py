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
# step in either direction.
#
# 2026-08-17: confirmed on hardware that a single check here isn't
# enough. A computer was plugged in and CIRCUITPY still came up
# read-only from the computer's side. Root cause, per Adafruit's own
# docs: usb_connected "Returns the USB enumeration status" - not just
# whether a cable is physically connected. Enumeration is a real
# handshake with the host that takes measurable time, and boot.py runs
# right at the start of boot, before that handshake necessarily
# finishes - checking once, immediately, can read False with a computer
# sitting right there. Fixed by polling for up to USB_ENUM_TIMEOUT_S
# instead of checking once: breaks out the moment enumeration completes,
# so a genuinely connected computer sees close to zero extra delay. A
# truly standalone run (no host at all) has no way to detect its own
# absence early, so it pays the full timeout once, at boot - a
# one-time, once-per-hard-reset cost, worth it against getting
# write-access mode wrong. USB_ENUM_TIMEOUT_S is a starting guess, same
# status as the rest of this project's timing constants - see design
# doc "On-board logging", 2026-08-17, and Next steps.

import time
import storage
import supervisor

USB_ENUM_TIMEOUT_S = 3.0
USB_POLL_INTERVAL_S = 0.1

host_present = False
elapsed = 0.0
while elapsed < USB_ENUM_TIMEOUT_S:
    if supervisor.runtime.usb_connected:
        host_present = True
        break
    time.sleep(USB_POLL_INTERVAL_S)
    elapsed += USB_POLL_INTERVAL_S

if not host_present:
    # No host detected within the timeout - assume an untethered run.
    # Hand write access to the running code so it can log to a file.
    storage.remount("/", readonly=False)
# Host detected - leave the drive normally computer-writable so code.py
# can be edited as usual. No button, no gesture, no risk of tripping the
# ROM bootloader.
