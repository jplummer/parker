# Parker — a garage parking indicator

A TOF sensor, an indicator light, and a button, telling you when your car is in the right spot in the garage — no more tennis ball on a string.

Originally scoped as a possible MakerWorld crowdsource project, and simpler than the ISS pointer bot.

## Status

Parker works in a garage with an actual car, running in a printed case. A second Parker is assembled and still needs its software. Still open: noticing the car from farther away, so green comes on sooner, and whether a battery could power it.

See [`garage-parking-indicator-design.md`](garage-parking-indicator-design.md) for the full design doc: state machine, distance parameters, power strategy trade-offs, and a running bring-up/troubleshooting log. That doc is the source of truth for how and why this thing works the way it does — this README is just the front door.

## How it works

The device sits in the garage watching for a car. With the car parked exactly where you want it, press the button and hold it until the light blinks. It shows blue while Parker measures, for about three seconds. Green blinks mean it saved the distance; red blinks mean it didn't, so try again. Let go early and nothing changes. Until a distance is set, it blinks blue every few seconds. After that, it stays low-power while the bay is empty or the car's correctly parked, and wakes up as a car approaches. Green means Parker sees the car, yellow means it's getting close, steady red means stop, and blinking red means it's too far in. Once the car is parked, the light goes out.

A future version replaces the single status LED with a row of LEDs that converge as the car gets closer, going solid green once it's in the right spot. Not built yet — see the design doc's next-steps section.

## Hardware (phase 1)

- Adafruit QT Py S3, 2MB PSRAM, STEMMA QT (product 5700)
- Adafruit VL53L1X Time of Flight sensor, STEMMA QT breakout (product 3967)
- STEMMA QT / Qwiic cable
- USB-C cable

No breadboard, no soldering, no external LEDs or button yet — everything in phase 1 runs off what's already on the dev board.

To build another one, see [`hardware/BOM.md`](hardware/BOM.md) for the parts list with links and prices, and [`hardware/enclosure/`](hardware/enclosure/) for a printable two-part case.

## Repo contents

- `garage-parking-indicator-design.md` — the design doc. State machine, parameters, power strategy, bring-up notes, troubleshooting log.
- `code.py` — the state machine, written for CircuitPython. Tested in a garage with an actual car.
- `boot.py` — enables on-board logging to `log.txt` for runs with no computer attached. See design doc "On-board logging" for how it works and how to get the log back out. When the log reaches 300 KB it becomes `log-old.txt` and a new one starts.
- `bench_test.py` — minimal hardware smoke test. Confirms the sensor answers over the STEMMA QT bus and prints distance readings, with no state machine logic. Run this before `code.py` on any new board to isolate hardware problems from logic problems.
- `replay_test.py` — replays recorded arrivals through `code.py` on a computer, no board needed. Exits with an error if a check fails.
- `update_parker.py` — puts this folder's code on a Parker that's already set up. See "Updating a Parker" below.
- `logs/` — logs pulled off Parker that the design doc, the code, or a replay test relies on as evidence, named by date. Times are seconds since startup. Routine logs stay in `backup/`, which git ignores.
- `hardware/` — bill of materials and the printable enclosure (parametric CadQuery source, STEP, and STL).
- `.gitignore` — excludes firmware binaries, compiled libraries, `settings.toml`, and the usual OS/editor cruft.

## Getting started

1. Flash CircuitPython onto the QT Py S3 (see the design doc's bring-up notes — there's a known bootloader/partition gotcha on the 4MB flash variant that looks like a USB problem but isn't).
2. `circup install adafruit_vl53l1x neopixel`
3. Connect the VL53L1X over STEMMA QT.
4. Copy `bench_test.py`'s contents to `code.py` on the CIRCUITPY drive and confirm distance readings over serial.
5. Swap in the real `code.py` and start testing against an actual car.

Full detail on each step, plus what to do when something goes wrong, is in the design doc.

## Updating a Parker

Plug Parker into a Mac with a USB data cable, keeping clear of the button beside the USB port, then:

```sh
python3 update_parker.py           # back up, update, check, and stop
python3 update_parker.py --check   # only compare; changes nothing
```

An update tests the code, restarts Parker in Safe Mode if its drive is read-only, saves its code and logs to `backup/<date-time>/`, clears the logs on Parker, copies `code.py` and `boot.py`, then restarts and checks them. It finishes with Parker stopped, so nothing is being written when you unplug it; Parker starts by itself when it next gets power. It stops at the first problem. Calibration isn't affected.

## License

Licensed under [PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/).
