#!/usr/bin/env python3
"""Update the Parker plugged into this Mac with this folder's code.

    python3 update_parker.py           # back up, update, and check
    python3 update_parker.py --check   # only compare; changes nothing

What an update does, stopping at the first thing that goes wrong:

1. Runs replay_test.py, so broken code never reaches the board.
2. If the drive is read-only, restarts Parker in Safe Mode over USB. No
   buttons: see design doc "On-board logging" for why Parker normally
   keeps the drive to itself, and why the button by the USB port is
   risky to hold during a restart.
3. Copies code.py, boot.py, and the logs (log.txt and log-old.txt) to
   backup/<date-time>/ and checks the copies.
4. Empties log.txt and deletes log-old.txt on Parker, so there's room for
   the new code and the next log starts fresh.
5. Copies code.py and boot.py over.
6. Restarts Parker normally, and gives it time to start up.
7. Stops the program, so nothing is being written when you unplug it, and
   compares the files once more. It starts again when it next gets power.
   Unplugging Parker in the middle of a write can destroy code.py, and
   ejecting the drive doesn't stop Parker's own writing.

Calibration lives in the chip's own memory, not on the drive, so none of
this touches it. Needs macOS and nothing beyond Python's standard library.
"""
import datetime
import glob
import os
import re
import select
import subprocess
import sys
import termios
import time
import tty

HERE = os.path.dirname(os.path.abspath(__file__))
DRIVE = "/Volumes/CIRCUITPY"
BACKUPS = os.path.join(HERE, "backup")
BOARD_ID = "adafruit_qtpy_esp32s3_4mbflash_2mbpsram"
CODE_FILES = ["code.py", "boot.py"]
LOG_FILE = "log.txt"
OLD_LOG_FILE = "log-old.txt"  # code.py renames a full log to this
ALL_FILES = CODE_FILES + [LOG_FILE, OLD_LOG_FILE]

DRIVE_TIMEOUT_S = 60
PROMPT_TIMEOUT_S = 10
STARTUP_S = 8  # from the drive appearing to the program running; about 6 s on 2026-12-26
SPARE_BYTES = 8 * 1024  # room for file-system overhead when checking for space

SAFE_MODE_RESTART = [
    "import microcontroller",
    "microcontroller.on_next_reset(microcontroller.RunMode.SAFE_MODE)",
    "microcontroller.reset()",
]
NORMAL_RESTART = ["import microcontroller", "microcontroller.reset()"]


class UpdateError(Exception):
    """Something went wrong; the message says what and what to do."""


def read(path):
    with open(path, "rb") as f:
        return f.read()


def write(path, data):
    """Write and push it out to the drive, not just to the Mac's cache."""
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def on_drive(name):
    return os.path.join(DRIVE, name)


def is_read_only():
    return bool(os.statvfs(DRIVE).f_flag & os.ST_RDONLY)


def find_parker():
    """Return the serial port of the board that owns the mounted drive.

    Matched by the board's own ID, because other boards may be plugged in.
    """
    if not os.path.ismount(DRIVE):
        raise UpdateError("CIRCUITPY isn't showing up. Plug Parker in with a USB data cable.")
    info = read(on_drive("boot_out.txt")).decode("utf-8", "replace")
    if "Board ID:" + BOARD_ID not in info:
        raise UpdateError("The CIRCUITPY drive belongs to a different kind of board. Unplug it.")
    uid = re.search(r"UID:(\w+)", info)
    ports = glob.glob("/dev/cu.usbmodem{}*".format(uid.group(1))) if uid else []
    if len(ports) != 1:
        raise UpdateError("Can't find Parker's USB connection. Unplug it and plug it back in.")
    return ports[0]


def differing_files():
    return [name for name in CODE_FILES
            if not os.path.exists(on_drive(name))
            or read(on_drive(name)) != read(os.path.join(HERE, name))]


def wait_for_prompt(fd):
    seen = b""
    deadline = time.monotonic() + PROMPT_TIMEOUT_S
    while time.monotonic() < deadline:
        if select.select([fd], [], [], 0.2)[0]:
            seen += os.read(fd, 4096)
            if seen.endswith(b">>> "):
                return
    raise UpdateError("Parker didn't answer over USB. Close any other program connected "
                      "to it (such as screen), or unplug it and plug it back in.")


def send_commands(port, commands):
    """Stop whatever is running and type commands at the >>> prompt."""
    try:
        fd = os.open(port, os.O_RDWR | os.O_NOCTTY)
    except OSError as e:
        raise UpdateError("Can't open Parker's USB connection: {}".format(e))
    try:
        tty.setraw(fd)
        termios.tcflush(fd, termios.TCIFLUSH)
        os.write(fd, b"\x03")  # Ctrl-C stops the running code
        time.sleep(1)
        os.write(fd, b"\r")  # "press any key to enter the REPL"
        wait_for_prompt(fd)
        for i, command in enumerate(commands):
            os.write(fd, command.encode() + b"\r")
            if i < len(commands) - 1:  # the last one restarts the board
                wait_for_prompt(fd)
        time.sleep(0.5)
    finally:
        try:
            os.close(fd)
        except OSError:
            pass  # the board has already gone away to restart


def restart(port, commands):
    """Unmount the drive, restart Parker, and wait for the drive to return."""
    result = subprocess.run(["diskutil", "unmount", DRIVE], capture_output=True, text=True)
    if result.returncode:
        raise UpdateError("Can't unmount CIRCUITPY; is something using it? {}".format(
            (result.stderr or result.stdout).strip()))
    try:
        send_commands(port, commands)
    except UpdateError as e:
        raise UpdateError("{} The drive is unmounted; replugging brings it back.".format(e))
    deadline = time.monotonic() + DRIVE_TIMEOUT_S
    while time.monotonic() < deadline:
        if os.path.ismount(DRIVE) and os.path.exists(on_drive("boot_out.txt")):
            time.sleep(1)
            return
        time.sleep(0.5)
    raise UpdateError("CIRCUITPY didn't come back after the restart. Unplug Parker and plug it back in.")


def run_tests():
    result = subprocess.run([sys.executable, "replay_test.py"], cwd=HERE,
                            capture_output=True, text=True)
    if result.returncode:
        raise UpdateError("replay_test.py failed, so nothing was changed:\n{}{}".format(
            result.stdout, result.stderr))


def back_up():
    """Copy Parker's files into a new dated folder, and check each copy."""
    folder = os.path.join(BACKUPS, datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S"))
    os.makedirs(folder)
    for name in ALL_FILES:
        if os.path.exists(on_drive(name)):
            data = read(on_drive(name))
            write(os.path.join(folder, name), data)
            if read(os.path.join(folder, name)) != data:
                raise UpdateError("The backup of {} doesn't match. Nothing on Parker was changed.".format(name))
    return folder


def install():
    """Clear the logs, then copy the code. Call back_up() first."""
    replaced = [on_drive(n) for n in ALL_FILES if os.path.exists(on_drive(n))]
    stats = os.statvfs(DRIVE)
    room = stats.f_bavail * stats.f_frsize + sum(os.path.getsize(p) for p in replaced)
    needed = sum(os.path.getsize(os.path.join(HERE, n)) for n in CODE_FILES)
    if room < needed + SPARE_BYTES:
        raise UpdateError("Not enough room on Parker even with the logs cleared. Nothing was changed.")
    write(on_drive(LOG_FILE), b"")
    if os.path.exists(on_drive(OLD_LOG_FILE)):
        os.remove(on_drive(OLD_LOG_FILE))
    for name in CODE_FILES:
        write(on_drive(name), read(os.path.join(HERE, name)))


def check():
    find_parker()
    different = differing_files()
    if different:
        print("Different from this folder: {}".format(", ".join(different)))
        return 1
    print("Parker's code matches this folder.")
    return 0


def update():
    port = find_parker()
    print("Testing the code...")
    run_tests()
    if is_read_only():
        print("Restarting Parker in Safe Mode...")
        restart(port, SAFE_MODE_RESTART)
        port = find_parker()
        if is_read_only():
            raise UpdateError("The drive is still read-only. Nothing was changed; try again.")
    print("Backing up...")
    folder = back_up()
    print("  saved in {}".format(folder))
    print("Clearing the logs and copying the code...")
    try:
        install()
    except OSError as e:
        raise UpdateError("Copying failed partway: {}. Parker's old files are in {}. "
                          "Run this again before unplugging.".format(e, folder))
    print("Restarting Parker normally...")
    restart(port, NORMAL_RESTART)
    time.sleep(STARTUP_S)
    port = find_parker()
    print("Stopping Parker so it's safe to unplug...")
    send_commands(port, [])
    different = differing_files()
    if different:
        raise UpdateError("These didn't copy correctly: {}. Parker's old files are in {}.".format(
            ", ".join(different), folder))
    print("Done. Parker's code matches this folder. It's stopped: eject CIRCUITPY and unplug it. "
          "It starts by itself the next time it gets power.")
    return 0


def main(args):
    if args not in ([], ["--check"]):
        print(__doc__)
        return 2
    try:
        return check() if args else update()
    except (UpdateError, OSError) as e:
        print("STOPPED: {}".format(e), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
