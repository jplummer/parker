# Garage Parking Indicator — Design Doc

Status: real-garage testing surfaced a noise-oscillation bug (green/red flicker with no movement) — diagnosed and fixed by reasoning through the code, but not yet re-validated on hardware. On-board logging exists but hasn't actually been deployed to a real test yet. Both need to go on the board together for the next session. See Transitions, Bench validation status, and On-board logging.
Last updated: 2026-07-31

## Project brief

Original idea, verbatim from the project note:

> I'd like to use a TOF sensor and some LEDs and a button to create a parking indicator for the garage. You should be able to set the correct location of the car by holding the button while your car is in the right place – the TOF sensor should be used to note the distance. The device should use power sparingly when the car is in place or gone, and when the car approaches it should indicate that it sees the car approach, when it is in the right place, and when it has gone too far. I'm not sure if it should be powered by a wall wart or by battery, or perhaps rechargeable.
>
> This might be a fun MakerWorld crowdsource project, and simpler than the ISS pointer bot.

Future direction, not built yet: the eventual display is a series of LEDs that converge as the car approaches the right spot, until the whole unit goes solid green. That's the target user experience. Everything below is groundwork for it.

## Decisions log

1. **Microcontroller**: Adafruit QT Py ESP32-C3 (product 5405) was the first pick — small, STEMMA QT connector, deep sleep around 43 µA. It's currently out of stock at Adafruit.
2. Considered QT Py RP2040 (in stock, $9.95, no WiFi/BLE, no true low-microamp deep sleep) as a replacement.
3. **Settled on QT Py S3 with 2MB PSRAM (product 5700, $12.50, in stock)** instead. Reason: Adafruit's own listing documents its GPIO0 button as usable "for entering the ROM bootloader or for user input" — a real, code-readable button after boot. The RP2040's boot-select button is wired into the flash bootloader circuit and isn't reliably readable at runtime. Since we need a calibration button and want to avoid extra hardware for phase 1, the S3's documented dual-use button wins. Deep sleep is about 70 µA — close enough to the C3 for now.
4. **TOF sensor**: Adafruit VL53L1X STEMMA QT breakout (product 3967). Range 30 mm to 4,000 mm over I2C. Connects to the QT Py with a single STEMMA QT cable — no soldering.
5. **LEDs / display**: deferred. Phase 1 uses only the QT Py's onboard NeoPixel as a stand-in for state feedback. The converging-LED-array display is a separate design task, to be scoped once state logic is proven and once we know how the final unit needs to mount and read from a driver's seat.
6. **Button hardware**: deferred, same reasoning as above — using the QT Py S3's onboard GPIO0 button for calibration during bring-up.
7. **Power source** (wall wart vs. battery vs. rechargeable): not yet decided. Deferred until we've measured real current draw from the state machine below. See "Power strategy" for the two paths under consideration.

## Phase 1 bill of materials

- Adafruit QT Py S3 with 2MB PSRAM (5700)
- Adafruit VL53L1X Time of Flight sensor, STEMMA QT breakout (3967)
- STEMMA QT / Qwiic cable, 50mm (4399)
- USB-C cable, for programming and bench power

No breadboard, no external LEDs, no external button. This is the smallest possible rig to prove the state logic.

**Ordered 2026-07-16**: VL53L1X STEMMA QT breakout, 100mm STEMMA QT cable, QT Py S3 with 2MB PSRAM. Once the sensor board is in hand, check whether GPIO1/XSHUT header pins come pre-soldered — resolves the open question under "Power strategy" below.

## State behavior

### States

| State | What's happening | Power posture |
|---|---|---|
| `EMPTY_IDLE` | No car in the bay. | MCU in light sleep, sensor polled on a slow timer. |
| `PARKED_IDLE` | Car is in the bay, in the correct spot. | MCU in light sleep, sensor polled on a slow timer. A single out-of-tolerance reading isn't trusted on its own — see `PARKED_EXIT_DEBOUNCE_S` below; it has to hold for a couple of seconds before this state actually gives up and moves to `LEAVING`. |
| `APPROACHING` | Something has entered the near zone and distance is decreasing toward home. | MCU awake, sensor polled fast, live feedback. |
| `CORRECT` | Distance has settled inside the tolerance band around home. | MCU awake, sensor polled at the idle 1 Hz rate throughout — not a blind sleep. Green LED held for `CORRECT_HOLD_S` (5 seconds) so the driver has time to see it, but a confirmed real departure during that hold cuts it short and moves straight to whichever state actually applies (`EMPTY_IDLE`, `TOO_CLOSE`, or `LEAVING`) instead of finishing the acknowledgment first. If nothing changes, drops to `PARKED_IDLE` once the hold elapses. |
| `TOO_CLOSE` | Distance has passed home and kept closing — car has overshot, sitting closer to the sensor than the calibrated spot. | MCU awake, sensor polled fast, alert feedback, stays awake until resolved. Recovery to `CORRECT` uses the same `SETTLE_DEBOUNCE_S` dwell `APPROACHING` does — one good sample isn't enough on its own. |
| `LEAVING` | Distance has left the tolerance band around home, in either direction. | Awake but polls at the same 1 Hz idle cadence, not the fast 150ms rate — no indication shown, drops to `EMPTY_IDLE`, recovers to `CORRECT` (after the same `SETTLE_DEBOUNCE_S` dwell used everywhere else) if it settles back in tolerance, or moves to `TOO_CLOSE` if it's actually gotten closer instead of leaving. |
| Setting distance | Button long-press while a valid target is in range. Not a peer `state` value in code — it's a function call that runs synchronously from inside whichever state was active, then returns. | MCU awake, brief. Success: saves, 3 green blinks, forces `PARKED_IDLE`. Failure (no valid target): 3 red blinks, no save, returns to whatever state it was already in. |

### State diagram

```mermaid
stateDiagram-v2
    [*] --> EMPTY_IDLE

    EMPTY_IDLE --> APPROACHING: object closer than approach threshold
    APPROACHING --> EMPTY_IDLE: trend reverses, exits approach threshold
    APPROACHING --> CORRECT: settles in tolerance band
    APPROACHING --> TOO_CLOSE: passes home, keeps closing

    CORRECT --> PARKED_IDLE: brief acknowledgment shown

    TOO_CLOSE --> CORRECT: driver corrects position
    TOO_CLOSE --> EMPTY_IDLE: backs out past approach threshold

    PARKED_IDLE --> LEAVING: distance exits tolerance band
    LEAVING --> EMPTY_IDLE: distance exceeds approach threshold
    LEAVING --> CORRECT: distance re-enters tolerance band
    LEAVING --> TOO_CLOSE: distance gets closer instead of farther

    EMPTY_IDLE --> SettingDistance: button long-press
    PARKED_IDLE --> SettingDistance: button long-press
    SettingDistance --> PARKED_IDLE: valid target - saved, 3 green blinks
    SettingDistance --> EMPTY_IDLE: no valid target - not saved, 3 red blinks, unchanged
    SettingDistance --> PARKED_IDLE: no valid target - not saved, 3 red blinks, unchanged
```

("Setting distance" isn't a peer state the way the others are - it's a function call, not a branch of the state variable. Its two "no valid target" arrows above just mean "returns to whichever state it was called from, unchanged"; they aren't really new states to reach.)

Kept as Mermaid rather than draw.io on purpose: it's text, so it lives in this file and changes with the design instead of drifting out of sync in a separate binary. Most markdown viewers (GitHub, VS Code, many note apps) render it inline. If you want a polished version for a presentation later, draw.io is the better tool for that specific job — but for a working doc that changes weekly, text-as-diagram wins.

### Transitions

Starting from `EMPTY_IDLE`: the sensor watches for anything closer than the approach threshold. When it sees one, wake into `APPROACHING`.

From `APPROACHING`: if distance keeps decreasing and settles within the tolerance band around home for the debounce period, move to `CORRECT`, acknowledge, then `PARKED_IDLE`. If distance decreases past the near edge of the tolerance band, move to `TOO_CLOSE` and stay awake — a driver mid-overshoot needs live feedback, not a device that's gone back to sleep. If instead the distance trend reverses and grows back past the approach threshold — someone pulled up, changed their mind, and backed out — drop straight back to `EMPTY_IDLE` with no indication. That's the "ignore a car that's leaving" case: it never reached `CORRECT` or `TOO_CLOSE`, so there's nothing to walk back.

Renamed from `TOO_FAR` to `TOO_CLOSE`: the old name described the driver's frame of reference (pulled too far into the garage), but the state itself is defined purely by the sensor's reading — distance has gotten *closer* to the sensor than the calibrated spot. `TOO_FAR` reads backwards next to a distance value that's shrinking. `TOO_CLOSE` matches what the number is actually doing, and stays correct no matter which way the device ends up mounted.

From `PARKED_IDLE`: the sensor watches for distance leaving the tolerance band. When it does, wake into `LEAVING`. Show nothing — a departing car doesn't need approach or overshoot feedback, those only make sense for an arrival. Stay in `LEAVING`, unlit, until distance exceeds the approach threshold, then drop to `EMPTY_IDLE` — unless distance re-enters the tolerance band first, in which case recover straight to `CORRECT` — or unless distance has actually gotten *closer* instead of farther, in which case go to `TOO_CLOSE`.

Bench-testing caught a real bug in the first draft here: `LEAVING` only checked for the distance exceeding the approach threshold, with no path back to `CORRECT`. A car (or a hand, on the bench) that drifts out of tolerance and settles back into place — without ever crossing the much larger approach threshold — got stuck showing nothing indefinitely, because the only way out of `LEAVING` was a departure that was never actually happening. Fixed by checking `in_tolerance` first, same pattern already used in `TOO_CLOSE`.

A second, related gap surfaced while working out a desk-test protocol: even after that fix, `LEAVING` still had no near-side exit at all. If a car (or a test object) that was already correctly parked gets nudged *closer* instead of driven out — someone bumps it, or the bench equivalent of touching the sensor while `PARKED_IDLE` — `PARKED_IDLE` correctly notices it's out of tolerance and wakes into `LEAVING`, but `LEAVING` only knew how to recognize "back in tolerance" or "gone past the approach threshold." Getting closer satisfies neither, so it just sat there, unlit and silent, no matter how close the object got. This is exactly the same overshoot `TOO_CLOSE` already exists to catch when arriving via `APPROACHING` — it just needed the identical check added to `LEAVING`, so overshoot is caught the same way regardless of which idle state you started from. Fixed by adding the same `d < home_mm - TOLERANCE_MM` check already used in `APPROACHING`.

From `TOO_CLOSE`: if the driver corrects and distance moves back into the tolerance band, go to `CORRECT`. If they give up and back out past the approach threshold, go to `EMPTY_IDLE`, same as any other departure.

The key trick, and the reason this doesn't need velocity sensing or anything fancy: the meaning of a distance reading depends entirely on which idle state we woke from. Waking from `EMPTY_IDLE` means someone's arriving, so we run the approach/correct/too-far logic. Waking from `PARKED_IDLE` means someone's leaving, so we suppress all of that and just wait for the bay to clear. Same sensor, same readings, different interpretation based on context.

**Real-hardware bug, 2026-07-31 — oscillation with no movement.** After switching from taping the board directly to the wall to a scratch enclosure, the device became hard to explain: it didn't reliably show blue on approach, it would flash green then immediately bounce to red and back with the car sitting completely still, and it would sometimes stay red for a long stretch with nothing moving. No logging was running yet to capture a real trace, so this was diagnosed by re-reading the code against the symptom rather than from evidence — worth re-confirming once logging is actually in place (see "On-board logging" below).

The reasoning: `PARKED_IDLE` committed to `LEAVING` on a *single* out-of-tolerance reading, no debounce at all — unlike almost every other transition in this state machine, which all wait out some confirmation period first. A single noisy sample near the tolerance boundary was enough to wake `LEAVING`, and if the very next sample happened to fall back in tolerance, that promoted straight to `CORRECT` (green) — also on a single sample, since neither `TOO_CLOSE`'s nor `LEAVING`'s own paths into `CORRECT` had a settle debounce the way `APPROACHING`'s does. A car sitting still, with the sensor's readings jittering by a few tens of millimeters across that boundary, could cycle `PARKED_IDLE → LEAVING → CORRECT → PARKED_IDLE → LEAVING → TOO_CLOSE → CORRECT → ...` indefinitely without the car ever moving, which matches exactly what was reported.

Ruled out, not just deprioritized: the enclosure itself. First guess was that the scratch enclosure might be contributing crosstalk if it didn't respect the keep-out geometry from "Future considerations: enclosure and cover window." Doesn't apply here — this first scratch enclosure is only a backing plate the boards mount to, insulating them from the mounting surface; nothing sits in front of the sensor at all, so there's no aperture, no wall, no window, nothing for the beam to reflect off that wasn't already true taped straight to the wall.

Confirmed leading candidate, 2026-07-31 — the factory shipping tape over the lens was never removed. During this same test, a brownish piece of tape sitting directly over the ToF sensor was found peeling up and was removed (wouldn't lay flat). Adafruit's own VL53L1X product page confirms exactly what this was: "This breakout ships with a protector over the sensor. It must be removed before use!" with a dedicated "Removing the Protective Tape" section (tweezers, pull-tab, remove before first use). This is a sourced match, not a guess — the breakout's protective shipping tape was apparently still in place. That means it wasn't just this session's test; it was very likely still on for every prior test too — desk testing, wall-taping, all of it — which reframes how much weight any of the earlier "unreliable blue" / range complaints deserve. A semi-opaque film sitting in the sensor's near-field is exactly the kind of thing AN5231 warns about for crosstalk and attenuation, and because it was *peeling*, not flat, it could flex or shift slightly with vibration or airflow, making the interference itself unstable — a strong candidate for readings that jitter unpredictably, independent of anything the car is doing.

This doesn't retract the debounce/CORRECT fixes below — reacting to a single noisy sample is a real gap in the state machine regardless of cause, and worth having regardless. But it does mean this session's flicker, and possibly a good chunk of earlier oddities, may have been mostly or entirely this physical artifact, now removed, rather than confirmation the software fix was strictly necessary. Bears watching on the next test: if flicker is fully gone, either fix (or both together) could be responsible, and that's fine for practical purposes.

**Bring-up note for any future board:** remove the factory protective tape over the VL53L1X lens before first use (see Adafruit's guide). Easy to miss since the sensor still returns *some* reading, just a noisy/degraded one, rather than failing outright. Worth adding to kit assembly instructions once this becomes a kit.

Net: this points at pure software noise-sensitivity as one real, independently-worth-fixing cause, and at the un-removed factory tape as a second, now-confirmed, and probably larger contributor to this session's (and possibly earlier sessions') symptoms.

Fixed by requiring confirmation before committing to a state change in every place that was reacting to a single sample: `PARKED_IDLE` now holds an out-of-tolerance reading for `PARKED_EXIT_DEBOUNCE_S` before actually moving to `LEAVING` (a lone blip just falls back to normal parked polling); `TOO_CLOSE` and `LEAVING` now both require the same `SETTLE_DEBOUNCE_S` dwell in tolerance before declaring `CORRECT` that `APPROACHING` already used. None of this has been re-tested on real hardware yet — it's a reasoned fix, not a confirmed one, pending the next real-garage session with logging running.

**Related design fix, same session — `CORRECT`'s blind sleep.** Separately, `CORRECT` used to just `time.sleep(CORRECT_HOLD_S)` with no sensor reads at all for the entire acknowledgment. That's a real gap on its own even setting the oscillation bug aside: if the car kept moving during those 5 seconds, or if a noisy reading pulled it back out of tolerance moments after settling, the display would freeze on green for the full hold regardless and only react a beat late, from `PARKED_IDLE`, after the fact — exactly what Jon flagged as not making sense ("green for 5s before displaying the next non-idle state does not make sense"). `CORRECT` now keeps polling at the idle rate throughout the hold; a *confirmed* real change (same debounce pattern as everywhere else, not a single sample) cuts the acknowledgment short and routes straight to whatever's actually true (`EMPTY_IDLE`, `TOO_CLOSE`, or `LEAVING`) instead of finishing the green flash first. A genuinely settled car still gets the full 5 seconds, unchanged.

### Distance parameters (starting points, to be tuned on the bench)

- **Home distance** (`D_home`): set by calibration.
- **Tolerance band**: ± 75 mm around `D_home`. This is the `CORRECT` zone.
- **Approach threshold**: `D_home` + 1.5 m. Anything closer than this, when the bay was empty, counts as an arrival in progress. This needs tuning against actual garage depth — a shallow bay may need a smaller margin. (Was temporarily overridden to 800 mm for desk testing, since a real garage-depth 1.5 m reading doesn't fit under an indoor ceiling — reverted to 1500 for tonight's real-garage test.)
- **Settle debounce**: distance must stay inside the tolerance band for 1.5 seconds before declaring `CORRECT`. Avoids flicker from a car still creeping or from sensor noise at the boundary. As of 2026-07-31 this same dwell is required by every path into `CORRECT` — `APPROACHING`, `TOO_CLOSE`, and `LEAVING` alike — not just the original arrival path.
- **Departure debounce**: distance must stay outside the approach threshold for 1 second before declaring `EMPTY_IDLE`. Avoids a false "gone" from a single bad reading.
- **Parked-exit debounce** (`PARKED_EXIT_DEBOUNCE_S`, 2 seconds, new 2026-07-31): distance must stay out of the tolerance band this long before `PARKED_IDLE` actually gives up and moves to `LEAVING`. Added after real-hardware testing (see Transitions section) showed the device oscillating between green and red with the car sitting completely still — traced to this exact transition reacting to a single noisy reading.
- **Calibration hold time**: 2 seconds.
- **Correct acknowledgment hold** (`CORRECT_HOLD_S`): 5 seconds, up from an initial 1 second. A driver glancing over while putting the car in park needs real time to register the green light, not a flash that's already gone by the time they look. 1 second was picked for bench-testing convenience, not for an actual driver — this is one of the few constants tuned from a real judgment call rather than left as a bench-testing placeholder. (2 seconds was tried and felt too short; 5 felt right.)

None of these are validated yet — they're reasonable starting guesses, not measurements. First bench session should log real distance traces for a car pulling in, parking, and pulling out, so these numbers can be set from data instead of intuition.

**Idle poll rate** (`IDLE_POLL_S`, currently 1.0 s): this sets how often the sensor is checked in `EMPTY_IDLE`, `PARKED_IDLE`, and `LEAVING`. A car doesn't appear or finish leaving in under a second, so this could likely slow to 2–3 s without missing anything real, trading a little responsiveness for less time spent awake per hour. Worth revisiting once current-draw measurements are in — the power difference across a whole day of mostly-idle time adds up more than the fast states do.

### Calibration

Button long-press while the car is parked where you want it. On release after the hold threshold, read the current distance, validate it's a real in-range reading, store it as `D_home` in non-volatile memory so it survives power loss, and acknowledge with the NeoPixel — a short green flash sequence for now, standing in for whatever the final acknowledgment looks like on the real display. If the reading is invalid (no target in range), skip the save and flash a different color to signal the calibration didn't take.

What "invalid" actually means, as implemented: purely whether the VL53L1X library itself reports a target (`vl53.distance` returning something) or not (`None`). There's no separate numeric check against the sensor's rated 30 mm–4,000 mm range anywhere in the code — this doc previously implied one existed and that was overstating things. In practice that means the button will happily calibrate against anything solid in the sensor's field of view: the garage door, a parked bike, a wall. That's fine — it's the person's call what "correct" means for their own garage — but it does mean the device trusts the library's own in-range/out-of-range judgment completely, with no independent sanity check on the number it gets back.

Second bug the diagram review caught: the function that runs this used to report success back to the main loop regardless of whether the save actually happened — a failed attempt (no target in range) still forced a jump to `PARKED_IDLE`. On a first-ever calibration attempt that failed, that meant landing in `PARKED_IDLE` with `D_home` still unset, and the very next distance comparison would have crashed. Fixed: it now only reports success when a distance was actually saved; a failed attempt returns to whatever state it was called from, unchanged.

### Desk test protocol

The default distance parameters (75 mm tolerance, a 1.5 m approach margin) are sized for a real garage bay, not a desk. Two things trip people up if you skip straight to poking the sensor with a finger: touching the lens directly usually falls inside the VL53L1X's own optical crosstalk zone (roughly the first 40 mm), where it's prone to reporting no target at all rather than a small valid number — so "touching the sensor" can look identical to "nothing there" from the code's point of view. And whichever idle state you happen to boot into determines what a sudden close reading even means: from `PARKED_IDLE` it reads as leaving, not overshooting, and — before the `LEAVING` → `TOO_CLOSE` fix above — had no way to show anything for it at all.

A repeatable sequence that exercises every state on a desk or in a hallway:

1. Use a flat, rigid target — a book or a piece of cardboard held perpendicular to the beam — instead of a finger. More consistent return signal, and it won't drift into the crosstalk zone by accident.
2. Confirm `DEBUG = True` in `code.py` and watch the serial console throughout. Every transition should print a `-> STATE` line; if nothing prints, nothing changed, regardless of what the LED is doing.
3. Calibrate at a desk-friendly distance rather than reusing whatever `D_home` is already saved. Hold the target steady around 250–300 mm from the sensor, long-press the button, confirm the three green blinks and a `calibrated: home_mm=...` line in the log.
4. Move the target away — comfortably past `home_mm + APPROACH_MARGIN_MM` (past roughly 1.8–1.9 m, with the default margin) — and confirm the log shows `EMPTY_IDLE` with readings outside approach range. A hallway or open room helps here; the stock approach margin doesn't fit on top of most desks. Temporarily shrinking `APPROACH_MARGIN_MM` (to, say, 300 mm) for bench purposes is a reasonable shortcut if you don't have the throw distance and don't mind editing constants back afterward.
5. Move the target inward in one continuous motion, watching the log the whole time. Confirm `-> APPROACHING` fires once you cross the approach threshold.
6. Keep moving inward through the tolerance band without pausing there long enough to settle (faster than `SETTLE_DEBOUNCE_S`, 1.5 s by default) and on past `TOLERANCE_MM` beyond home on the near side. Confirm `-> TOO_CLOSE` and a red LED. This is the only route into `TOO_CLOSE` that existed before today's fix — reachable only by arriving via `APPROACHING`, never by starting from `PARKED_IDLE` and simply pushing closer.
7. Move the target back into the tolerance band and hold. Confirm `-> CORRECT (corrected from too close)`, green LED, then automatic drop to `PARKED_IDLE` about 5 seconds later.
8. Now test the fix from the other direction: with `home_mm` still set from step 3 and the device sitting in `PARKED_IDLE`, push the target closer than `TOLERANCE_MM` past home without ever backing it away first. Confirm the log shows `-> LEAVING` immediately followed by `-> TOO_CLOSE (nudged closer instead of leaving)`, and the LED goes red. Before the fix in this session, this step showed nothing at all — no color, and the log would just sit in `LEAVING` no matter how close the target got.
9. Finally, confirm the ordinary departure path still works: from `PARKED_IDLE`, move the target away steadily, past the approach threshold, and hold it there past `DEPART_DEBOUNCE_S` (1 s). Confirm `-> LEAVING` then `-> EMPTY_IDLE`, unlit throughout.

### Power strategy — open question

Two ways to keep this low-power, and they trade off differently:

**Option A — sensor-driven interrupt wake.** The VL53L1X can run fully autonomously: it takes its own readings on a timer (as slow as 1 Hz), compares against a programmed threshold window, and only pulls its interrupt pin (GPIO1) low when the target crosses that threshold. The host MCU can be in deep sleep the entire time and only wake on that interrupt. ST's own numbers put this around 65 µA at 1 Hz. Combined with the QT Py S3's own ~70 µA deep sleep, total idle draw would land somewhere near 150 µA — good battery life. The catch: GPIO1 (and XSHUT, for controlling sensor power) aren't part of the STEMMA QT connector, which only carries I2C and power. Using this mode needs a wire from the sensor board's GPIO1 pin to a QT Py GPIO pin — meaning either the breakout ships with header pins pre-installed (needs checking on the product page before ordering) or it needs soldering. That conflicts with the no-solder goal for a future kit.

**Option B — timer-driven polling, I2C only.** Skip the interrupt pin entirely. The MCU wakes itself on an internal timer (once a second while idle), takes a single distance reading over I2C — the same STEMMA QT cable already in use — decides what state that implies, and goes back to sleep. Simpler, works with the plug-and-play cable alone, no extra wiring ever.

Correction to the first draft of this doc: this needs CircuitPython's **light sleep**, not deep sleep. Deep sleep shuts down the CPU and RAM entirely — `code.py` restarts from the top on every wake, which means the running state machine would need to be reconstructed from scratch every single second. Light sleep pauses execution and resumes exactly where it left off, so the in-memory state (which state we're in, current readings) survives naturally. It costs more than deep sleep — light sleep on the S3 draws roughly 2–4 mA versus deep sleep's ~70 µA — but at a once-a-second wake cadence, deep sleep's reboot overhead would dominate anyway. Deep sleep only starts to make sense if Option A's multi-second-or-longer, interrupt-driven wake pattern is adopted later. `D_home` is still written to non-volatile memory regardless, since that needs to survive a full power cycle, not just a sleep cycle.

Recommendation: **build phase 1 on Option B.** It matches the "STEMMA QT cable only, no soldering" constraint that a kit will need anyway, and it's simpler to get right first. If bench testing shows the battery life isn't good enough, revisit Option A as a deliberate power upgrade, and decide then whether the extra wire is worth it or whether a different sensor breakout with GPIO1 broken out to a second STEMMA QT connector exists.

That "if" arrived sooner than expected — see the power budget below, worked out ahead of a stated target of 10 arrival/departure pairs a day for a quarter on 2xAAA.

### Power budget: does a quarter on 2xAAA hold up?

Ran the actual numbers rather than assume. Two problems, one much bigger than the other.

**This board isn't really built for 2xAAA in the first place.** The QT Py S3 (2MB PSRAM, product 5700) has no onboard battery connector — Adafruit's docs point to soldering pads on the back, or adding their LiIon/LiPoly Charger BFF, and that add-on is built for a 3.7V/4.2V lithium cell, not a pair of AAAs sitting at 3V nominal and sinking toward 1.6V total as they discharge. Running raw AAAs into a LiPo-oriented charge path isn't something to assume just works. Worth checking the charger BFF's actual input spec, planning for a small boost converter, or reconsidering the cell chemistry, before this goes any further.

**The bigger problem: the code never turns the sensor off.** `vl53.start_ranging()` is called once at the top of `code.py` and never stopped — the VL53L1X keeps actively ranging in the background continuously, no matter how rarely the code actually reads a result. ST's own datasheet puts active ranging current at 16–18 mA continuous, peaking to 40 mA. Left running around the clock, that alone comes to:

16 mA × 24 h × 90 days ≈ 34,560 mAh

A pair of AAA cells holds roughly 1,000–1,200 mAh. At that draw, two AAAs go flat in about two and a half to three days, not a quarter — regardless of anything the MCU is doing. This is the dominant cost by a wide margin, a direct consequence of never calling `stop_ranging()` between polls, and it would need fixing before any of the rest of this matters.

Fixing that — ranging only for the ~100–150 ms needed for one valid reading, sensor off between polls — still doesn't get there alone. The MCU side is also too hungry for this budget: light sleep on this chip family runs around 2 mA continuously (measured on the closely-related Metro ESP32-S3; QT Py S3-specific numbers aren't published, but the same SoC should land in the same range). Over 90 days:

2 mA × 2,160 h = 4,320 mAh

— several times a 2xAAA budget on its own, before the sensor or the LED or any active tracking time is added in. Hitting a 90-day-on-2xAAA target needs the average draw across a full day under roughly 400–500 µA; light sleep's own baseline alone runs four to five times that.

That points back to Option A — the sensor's own autonomous interrupt mode, MCU in true deep sleep throughout — as close to a requirement if 2xAAA and a quarter are both hard constraints, not just a nice-to-have upgrade. Option A's combined idle draw was estimated earlier in this section at roughly 150 µA, comfortably inside budget, but it needs the extra wire from the sensor's GPIO1 pin this doc has been deferring specifically to keep the no-solder goal.

Worth being honest about the active-time cost too, not just the idle baseline: at 10 arrival/departure pairs a day (20 transition events), even a generous minute of fully-awake active time per event — sensor ranging, MCU polling every 150 ms, LED lit — at something like 20–25 mA works out to roughly 8 mAh a day, or about 750 mAh over a quarter. That's most of a 2xAAA budget from the visible parts of the day alone, independent of whatever the idle baseline turns out to be. Worth measuring for real once there's a way to isolate it, rather than assuming it's a rounding error next to idle cost.

**Bottom line: ten arrival/departure pairs a day for a quarter on 2xAAA isn't doable as this is currently built — not by a small margin, by one to two orders of magnitude, and the sensor's always-on ranging is the single biggest reason why.** Getting there for real means picking one of: Option A's interrupt-driven autonomous mode (accepting the extra wire), a rechargeable LiPo through the Charger BFF (what the board is actually designed around), wall power for anything that isn't meant to be battery-portable, or relaxing the quarter/2xAAA target itself. None of this blocks tonight's test — tonight validates the state machine on (presumably) USB power, not the power budget. This is a decision for before phase 2, not tonight.

**In days, as literally coded right now:** combining the sensor's continuous 16–18 mA with the MCU's ~2 mA light-sleep baseline gives roughly 19–20 mA average, nearly all day, every day — the 10-pairs-a-day figure barely moves this number, since the sensor draws the same whether a car shows up once a day or fifty times, it never stops ranging either way. Against 1,000–1,200 mAh of AAA capacity (and real alkaline cells typically deliver somewhat less than nameplate at a sustained ~20 mA draw, not more), that's roughly **two to two and a half days** — not weeks, not a quarter.

If the sensor duty-cycling gets fixed — stop `stop_ranging()`/`start_ranging()` around each poll instead of leaving it running — the MCU's own ~2 mA light-sleep baseline becomes the limit instead, which back-of-envelope suggests somewhere in the range of one to a few weeks rather than days. That estimate leans on numbers this doc hasn't sourced yet (the VL53L1X's standby current when not ranging, and the MCU's fully-awake current during each active poll), so treat it as directional, not a real answer the way the two-to-three-day figure above is. Still nowhere near a quarter — that gap is what makes Option A close to a requirement rather than an optional upgrade, per the bottom line above.

**In days, for Option A:** the idle side alone — roughly 150 µA, from ST's own interrupt-mode current figure plus the QT Py S3's deep sleep — would stretch 1,000–1,200 mAh of AAA capacity to about 280–330 days (nine to eleven months), comfortably past a quarter, if idle were the whole story. It isn't. At 10 pairs a day (20 events), even a generous minute of fully-awake tracking time per event at something like 20–25 mA adds roughly 6.7–8.3 mAh a day on top of idle's ~3.6 mAh/day — active time becomes the bigger of the two contributors once idle is cut this far, not the other way around. Combined, that's somewhere around 10–12 mAh/day total, working out to roughly **85 to 115 days — landing right around a quarter**, possibly a bit over, possibly a bit under.

That range is wide because the swing factor is the active-time estimate, not the idle figure — the 150 µA idle number rests on ST's and Adafruit's own published specs, but the 20–25 mA / one-minute-per-event active estimate is a guess, not a measurement: no real timing data yet on how long an actual arrival or departure takes at driving speed, and no sourced figure for the MCU's fully-awake (not sleeping, not deep-sleeping) current. With idle solved by Option A, the active-time cost is what actually decides whether this clears a quarter or falls a little short — worth measuring for real (a USB power meter inline, or a multimeter across the battery leads) once there's hardware set up for it, rather than tuning the idle side further.

Sources:
- VL53L1X active ranging current (16–18 mA typical, ~40 mA peak): [Pololu VL53L1X datasheet](https://www.pololu.com/file/0J1506/vl53l1x.pdf); also summarized in the [Soldered VL53L1X datasheet](https://www.mouser.com/catalog/specsheets/Soldered_11-24-2025_vl53l1x-tof-laser-distance-sensor.pdf).
- QT Py S3 has no onboard battery connector; the LiIon/LiPoly Charger BFF add-on is built for 3.7V/4.2V LiPo cells: [Adafruit LiIon or LiPoly Charger BFF for QT Py, Overview](https://learn.adafruit.com/adafruit-qt-py-charger-bff/overview), [product page](https://www.adafruit.com/product/5397).
- ESP32-S3-family light/deep sleep current: [Adafruit Metro ESP32-S3, Low Power Usage](https://learn.adafruit.com/adafruit-metro-esp32-s3/low-power-usage) (~2 mA light sleep, <500 µA deep sleep); other QT Py boards on related ESP32 silicon ranged 290 µA–2 mA light sleep, 8–500 µA deep sleep, per [Adafruit QT Py ESP32-C3, Low Power Usage](https://learn.adafruit.com/adafruit-qt-py-esp32-c3-wifi-dev-board/low-power-usage) and [Adafruit QT Py ESP32 Pico, Low Power Usage](https://learn.adafruit.com/adafruit-qt-py-esp32-pico/low-power-usage).

## Open questions

- Real garage bay depth and sensor mount position — needed to set the approach threshold sensibly, and to pick the VL53L1X distance mode (short/medium/long) and timing budget that covers the actual range needed without wasting power on unnecessary accuracy.
- Whether the VL53L1X STEMMA QT breakout ships with GPIO1/XSHUT header pins pre-soldered, in case Option A becomes necessary later.
- Confirmed, not open anymore: a false target — a person walking through, a bicycle leaned against the wall — needs no special handling. See "Future considerations" below.
- Power source decision (wall wart / battery / rechargeable): the datasheet-based estimate in "Power budget" above says 2xAAA can't hit a 10-pairs-a-day, one-quarter target as currently built — needs either Option A (autonomous sensor + deep sleep), a rechargeable LiPo via the Charger BFF, or a relaxed target. Still needs real measured current draw to replace the datasheet estimates before committing either way.
- Sensor mount orientation (facing the door vs. facing something else) — see "Future considerations" below.

## Future considerations: sensor mount orientation

Raised as a brainstorm 2026-07-30, not designed or coded yet. Two likely mounting positions:

- **Facing the garage door.** The sensor's empty-bay baseline reading is the closed door. When the door opens, that baseline usually jumps to a much longer reading first — the beam now reaches past the door to the driveway or street — before the car itself ever comes into view. That's a second, earlier signal than "car approaching."
- **Facing something else** (a wall, a shelf, the far end of the bay). The sensor never sees the door at all. The baseline is just whatever's in front of it, and the only signal available is the car breaking that baseline by getting closer — the logic already built for phase 1.

Rather than build two modes and make the person choose one during setup, the design should adapt on its own. The idea: instead of only watching for the reading to get closer than the approach threshold (today's logic), also watch the same reading for it getting *farther* than the idle-state baseline, beyond ordinary sensor noise, and treat that as a reason to poll faster and pay closer attention. In the door-facing case, that catches the door opening as an early signal, well before the car is close enough to trip the existing approach logic. In the wall-facing case there's no farther-direction event to catch, so the existing closer-direction logic does all the work — the code doesn't need to know or be told which mount case it's in.

Correcting my own first pass at this: I originally described watching for a baseline deviation in *either* direction. That's wrong, and it's exactly what would mishandle the door closing. Picture a departure: the car leaves, `LEAVING` correctly drops to `EMPTY_IDLE`, and the door is still open behind it — the reading is long, showing the driveway beyond. Later, with no car ever having come back, the door closes, and the reading shrinks back down to the closed-door distance. That's a closer-direction deviation from whatever the reading was a moment ago, and if the design reacted to deviation in either direction, it would burn a wake-and-poll-fast cycle on *every single door-close event*, forever, for zero benefit — nothing is approaching, there's nothing to catch. The fix is to make the reaction asymmetric: only a *farther* deviation from baseline is worth reacting to, because only that direction can mean "the door just opened, a car might follow." A closer-direction change is already fully covered by the existing home-anchored approach-threshold check; there's no reason to add extra reactivity to it.

That still leaves the question of how to fall out of the elevated-attention window itself cheaply once it's entered — the door opening triggers it, but if no car follows, staying alert until some fixed timer expires burns power for however long the door happens to sit open (someone unloading groceries, chatting on the driveway). Better: exit immediately, before any timeout, the moment the reading comes back down near the baseline it deviated from — that's the door closing again with nothing having come through, and it's a cheap, direct way to recognize "false alarm, stand down now" rather than waiting it out. Keep a generous fixed ceiling as a backstop in case the reading does something else entirely, but the expected exit is "back near baseline, stand down," not the ceiling. Net effect: the elevated window costs extra polling only for the actual span the door is open, whichever way it resolves — car arrives (hand off to existing `APPROACHING` logic once it crosses the approach threshold, same as today) or door closes with nothing having come (drop straight back to slow idle, no extra cost beyond that one open-to-closed span).

Caveat, still true: door-opening jumps aren't reliably large. Usually the driveway or street beyond is much farther than the closed door, so the jump is big and easy to catch. But if a car is already idling close behind the door, waiting for it to open, the reading only grows by roughly the door's own thickness — a small jump, easy to miss or mistake for noise. Whatever deviation threshold gets picked needs to tolerate that case without false-triggering on ordinary jitter, and the same threshold governs how precisely "back near baseline" can be detected on the way down.

This dovetails with the `IDLE_POLL_S` tuning note above: stay at the slow idle rate right up until a farther deviation is detected, step polling up only for that span, then drop straight back down the moment it resolves either way.

Confirmed, not a concern: people or objects passing through the bay, with or without a car present, don't need special handling either way. They look like any other approach — the state machine wakes, doesn't settle within tolerance, and times back out to `EMPTY_IDLE`. Costs a wake cycle, not correctness. A person or object triggering the farther-deviation watch behaves the same way — worst case, one bounded span of elevated polling that resolves to "nothing came" and drops back to idle.

Not designed further than this — no new state, no tuned threshold, no code — until phase 1's core car-facing logic is validated on the bench. How the idle baseline itself gets established and kept current (a fixed value learned once vs. something that adapts if, say, a car ends up parked outside a window in the sensor's view) is itself an open question once this gets built, and so is exactly how close "back near baseline" needs to be to count as resolved.

## Future considerations: enclosure and cover window

Not designed yet in any final sense — as of 2026-07-31 there's a scratch enclosure standing in for taping the board directly to the wall, which was hard to keep in place — but worth capturing what ST's own documentation says before a real enclosure gets designed, rather than guessing at the geometry later. This first scratch enclosure is just a backing plate the boards mount to, insulating them from the mounting surface — nothing sits in front of the sensor, so none of the keep-out/window guidance below actually applies to it yet. That guidance becomes relevant once an enclosure adds anything in front of the sensor face (an aperture wall, a window, an eyebrow) — worth returning to at that point, not before.

**It's two keep-out cones, not one.** The VL53L1X module's own mechanical drawing labels them separately — an "EMT" (emitter) keep-out cone and an "RTN" (return/receiver) keep-out cone, each measured from its own optical port, not a single cone from the module's center. The drawing states outright that these are the bare minimum mechanical clearance to avoid physically obstructing the module — explicitly *not* the same as the clearance needed for good ranging performance through a window. I pulled the actual datasheet PDF to get the precise angle numbers and the mechanical drawing's dimensions didn't extract cleanly as text (CAD leader-line dimensions, not plain text) — worth opening it directly and reading the drawing (VL53L1X datasheet, "Outline drawing" section, Figures 18–20) if exact numbers are needed for a model. The one clean, sourced angle: the receiver's field of view is a diagonal 27° full angle typical, programmable down to 15° if the region of interest gets narrowed in software — related to the keep-out cone but not the same measurement.

**The window matters as much as the empty space.** ST's cover-glass application note (AN5231) is the actually decision-relevant document here, not just the keep-out geometry:

- Material: PMMA or acrylic (94%/92% transmission at the sensor's 940 nm band) is preferred. Tempered glass or polycarbonate is acceptable (85–88%). PET is explicitly *not* recommended (80%, too lossy).
- Keep the window nearly parallel to the sensor's face — under about 10° of tilt for best results; ST's summary table recommends under 5° including assembly tolerance.
- Minimize the air gap between the sensor and the inside of the window. For long-range use (over 2 m, which covers a garage), ST's own rule of thumb: total air gap plus window thickness under 1 mm, window itself under 0.6 mm, air gap under 0.4 mm, gasket recommended to actually hit that reliably.
- A gasket is worth planning for regardless — hitting a sub-0.4 mm air gap through FDM printing tolerances alone is optimistic; a soft gasket (foam, silicone, or a printed TPU part) closes the gap without needing machinist-grade precision from the print.
- ST's own "ideal" solution is a two-glass adapter — physically separate windows for the emitter and receiver, with a light-blocking wall between them — which cuts crosstalk substantially and reduces calibration needs. A single continuous plain window over both is simpler to design and print (more realistic for a no-solder kit) but does introduce some crosstalk from the window's own reflections.
- Reassuring point specific to this project: ST's driver has dedicated crosstalk/offset calibration steps meant to run whenever a cover glass is added, and the CircuitPython library's support for that hasn't been checked yet. But because this device calibrates `D_home` fresh, in place, with the window already installed, much of that offset error should get absorbed into the calibration step automatically — the "correct" distance is *defined* as whatever the sensor reads through its own window when the car is parked right, not some absolute factory-zeroed number. Window quality still matters for range and noise, just not for that specific offset.

Sources: [VL53L1X datasheet](https://www.pololu.com/file/0J1506/vl53l1x.pdf) (field of view, keep-out cone labeling, calibration description); [AN5231 — Cover glass guidelines for the single-zone Time-of-Flight sensor](https://www.st.com/resource/en/application_note/an5231-cover-window-guidelines-for-the-vl53l1x-longdistance-ranging-timeofflight-sensor-stmicroelectronics.pdf).

**No-cover-glass alternative, currently the leading idea (2026-07-30):** rather than a bonded window, leave a bare aperture in the enclosure — close-fitting near the module, walls flaring outward at 40° or more so they clear the beam paths. This sidesteps the entire cover-glass problem above: no crosstalk from window reflections, no material/thickness/air-gap tolerances to hit, no calibration nuance. Reasonable relative to the one confirmed number (27° full / 13.5° half-angle receiver FOV) — 40° clears that with real margin — though it isn't confirmed against ST's actual keep-out cone dimensions, which didn't extract cleanly from the datasheet PDF as noted above; worth a quick visual check against the drawing (particularly the emitter cone, which isn't published as a clean separate number anywhere else) before finalizing.

What this trades away: ST lists dust ingress prevention as a cover glass's *first* stated purpose, ahead of optical filtering. An exposed lens sitting in a garage for months of unattended operation (matching the quarter-long battery target this doc is already built around) will accumulate dust and cobwebs directly on the optics, with nothing removable to clean short of reaching into the aperture itself. A lightweight middle ground, if that turns out to matter: a simple non-optical insect/dust screen behind the aperture — no precision material or tolerance requirements, just something coarse and serviceable, unlike a bonded optical cover glass.

An "eyebrow" to shade the receiver from overhead light is a genuinely well-targeted idea, backed by the datasheet's own numbers: max ranging distance in long mode collapses from 360 cm in the dark to 73 cm under strong ambient light (the datasheet's "sunny day through a window, direct illumination on the sensor" test condition) — a big enough swing to matter at garage-scale distances. Worth knowing the shape of the threat, though: that strong-ambient-light condition is specifically direct/bright light hitting the receiver, not typical ceiling lighting (ST's own reference point for ordinary office lighting is close to the dark-condition numbers). An eyebrow overhead blocks steep top-down light — ceiling fixtures, a skylight — well. It won't do anything about bright light arriving from roughly the same direction the sensor is looking, e.g. direct sun through an open garage door along the beam's own axis. Worth knowing which of those is the actual local risk before relying on the eyebrow alone. Matte, non-reflective interior surfaces on the aperture walls (beyond the keep-out zone) are a cheap complementary step, reducing stray reflections feeding back into the receiver independent of the ambient-light question.

## Bring-up notes (confirmed against Adafruit's QT Py S3 pinout guide)

- **macOS + UF2 drag-and-drop**: Finder can fail with "the device disappeared" when dragging a `.uf2` file onto `QTPYS3BOOT`. Sometimes this is a benign Finder/extended-attributes race (check if `CIRCUITPY` appeared anyway; if not, `cp -X path/to/firmware.uf2 /Volumes/QTPYS3BOOT/` from Terminal is the fix). **But if the write drops consistently, even direct-connected and even via `cp -X`, the real cause on this board is something else entirely — see next point.**
- **4MB board + CircuitPython 10.x bootloader mismatch**: our board is the 4MB Flash / 2MB PSRAM variant. CircuitPython 10.0.0 and later use a new single 2.8MB firmware partition layout on 4MB Espressif boards; the factory-shipped bootloader still expects the old two-partition layout. Loading a CircuitPython 10.x `.uf2` onto the old bootloader causes the write to fail partway through (macOS reports `fcopyfile failed: Input/output error` and/or "the device disappeared") — this looks identical to a cable/hub/Finder problem but isn't one. Fix: update the bootloader first via the OPEN INSTALLER button on the board's page at circuitpython.org (Chrome or Firefox only, not Safari — needs WebSerial). This erases the board and installs bootloader 0.33.0+ with the new partition layout. After that, double-tap reset, confirm `INFO_UF2.TXT` on `QTPYS3BOOT` shows 0.33.0 or later, then load CircuitPython normally.

- `board.STEMMA_I2C()` and `board.NEOPIXEL` are correct as used in `code.py` — confirmed against the official pinout page.
- Important gotcha: the STEMMA QT connector is a **second, separate I2C bus** (`SCL1`/`SDA1`), not the same as the `board.SCL`/`board.SDA` header pins. `board.STEMMA_I2C()` addresses the right one. Don't wire anything to the SCL/SDA header pads expecting it to talk to the STEMMA QT sensor — it won't.
- **Mounting hardware:** the VL53L1X STEMMA QT breakout (product 3967) has corner mounting holes sized for **M2.5** screws — standard across Adafruit's STEMMA QT line. The QT Py S3 (product 5700) has **no mounting holes at all** — Xiao-form-factor board, castellated edge pads only, meant to be soldered flat to a carrier PCB or otherwise held down (standoff bracket, adhesive). M2.5 screws alone will mount the sensor breakout but not the QT Py — decide how the QT Py sits in the enclosure separately (a friction-fit slot or a printed bracket that clamps the edges are the usual no-solder options).
- The GPIO0 "boot" button is confirmed reusable as a plain input-with-pullup after boot. Confirmed via REPL (`import board; print(dir(board))`) that the correct constant on this board is `board.BUTTON` — `code.py` already uses it.

## Bench validation status

As of 2026-07-30, every state and every edge in the diagram has been exercised on real hardware and matched expected behavior, cross-checked against serial logs line by line:

- `EMPTY_IDLE → APPROACHING`, and `APPROACHING → EMPTY_IDLE` (backing out before arriving, no indication)
- `APPROACHING → CORRECT` by settling directly in the tolerance band — timed at roughly 1.65 s of continuous in-band readings before firing, consistent with `SETTLE_DEBOUNCE_S` (1.5 s)
- `APPROACHING → TOO_CLOSE`, and both recoveries out of it (`TOO_CLOSE → CORRECT`, `TOO_CLOSE → EMPTY_IDLE`)
- `PARKED_IDLE → LEAVING`, `LEAVING → CORRECT` (settled back into place), `LEAVING → EMPTY_IDLE` (real departure, timed at the `DEPART_DEBOUNCE_S` 1 s mark), and `LEAVING → TOO_CLOSE` (nudged closer instead of driven out — the fix from this session)
- `CORRECT → PARKED_IDLE` acknowledgment and drop to idle

The one edge not yet exercised on hardware: calibrating with no valid target in range (the 3-red-blinks failure path). Low risk — the logic is simple and was already checked line by line during the diagram review — but not empirically confirmed the way everything else above now is.

**Superseded 2026-07-31, needs re-validation.** The 2026-07-30 validation above was against the code as it stood *before* this session's debounce fixes and the `CORRECT` rework. Real-hardware testing with a scratch enclosure surfaced the oscillation bug described in Transitions, and the fixes for it changed `PARKED_IDLE`, `TOO_CLOSE`, `LEAVING`, and `CORRECT` all at once. None of the four states above have been re-run against hardware since. The behavior *should* be a strict improvement — the only thing that changed is confirmation before a transition, not the transitions themselves — but "should be" isn't "confirmed," and this is exactly what the logging work below is for.

## On-board logging

Real-garage testing means the device is taped to a wall with nothing plugged in to watch — `print()` debug output over serial is useless if there's no serial connection. Added `boot.py` and a small change to `code.py`'s existing `debug()` function so every debug line also gets written to a file on the board itself (`/log.txt`), not just printed.

The mechanic here is a CircuitPython quirk worth understanding, not just copying: a connected computer and the running code can't both have write access to the CIRCUITPY drive at once. Normally the computer has it (so you can edit `code.py` by saving over USB) and the code itself can't write anything — trying to `open()` a file for writing from `code.py` without this in place raises a read-only filesystem error. `boot.py` runs once, before `code.py`, on every hard reset or power-up, and flips that: `storage.remount("/", readonly=False)` hands write access to the running code instead, so `debug()`'s file writes actually work. This makes the drive read-only *from the computer's side* while active — you can still see and copy files off it, you just can't edit or delete them until this is undone.

To avoid getting permanently locked out of editing `code.py`, `boot.py` checks the calibration button at boot: held down at power-on or reset, it skips the remount and leaves the drive normally computer-writable. Not held — the ordinary case for an unattended test run — it hands write access to the code instead.

**Getting the log back afterward is simpler than it sounds — for just reading it, no button trick needed.** Plug the board into a computer as usual. CIRCUITPY will mount read-only (from the computer's side) with `log.txt` sitting right on it — read-only doesn't mean invisible, you can open it or copy it off the drive normally, just not edit or delete it in that state. Drop the copy into this project folder and it's there for review.

**Only if you also want to go back to editing `code.py`** does the button matter: with the board already connected to a computer, hold the calibration button down and, while still holding it, press the physical RESET button once, then release the calibration button after a second or two. That forces a hard reset with the button held, so `boot.py` takes the other branch and hands write access back to the computer.

Two things worth knowing before leaving this running for anything longer than an evening: timestamps in `log.txt` are seconds since boot (`time.monotonic()`), not wall-clock time, since this board has no battery-backed real-time clock — fine for reading one session's relative timeline, useless for correlating across power cycles or days. And nothing here rotates or caps `log.txt` — it just keeps appending, across resets, until manually cleared. Fine for one evening's worth of arrivals and departures; would need real handling (size cap, rotation, or an explicit clear-on-boot) before this became a permanently-on feature.

**Not actually deployed yet, as of 2026-07-31.** This mechanism was built the same session it's described here, but the real-garage test that followed (taped to the wall, then the scratch enclosure) went ahead without it — hence no log to look at when the oscillation bug showed up. `boot.py` and the current `code.py` both need to be on the board before the next test for this to actually capture anything.

**Collapsing long idle stretches.** The actual usage pattern is now clearer than when logging was first built: the device lives in the garage for days at a stretch and only comes back to a bench occasionally for retrieval. Logging every single 1 Hz reading the whole time `PARKED_IDLE` or `EMPTY_IDLE` sit doing nothing would fill `log.txt` with thousands of near-identical lines — a real problem at that timescale, not just a cosmetic one. Added `log_reading()`, used in place of a plain `debug()` call for the per-reading lines in `EMPTY_IDLE`, `PARKED_IDLE`, and `LEAVING` (the three potentially long-lived, slow-cadence states). It throttles by *value*, not just by a clock: a reading gets logged immediately if it moved by at least `READING_LOG_DELTA_MM` (20 mm) since the last logged sample, or at least every `READING_LOG_INTERVAL_S` (30 seconds) regardless, as a heartbeat. State transitions — every `debug("-> STATE...")` call — are never throttled; those are the rare, always-worth-keeping events, and there's no risk of them getting lost in the noise since they're already infrequent. The important property: because throttling is value-based, not just time-based, an actual oscillation or noise excursion — exactly the kind of thing that needs diagnosing — still logs every step, since by definition it's a reading that keeps changing. Only a genuinely static, boring stretch gets collapsed down to occasional heartbeats. `APPROACHING` and `TOO_CLOSE`, the fast 150 ms states, deliberately keep logging every sample unthrottled — those bursts are short and the detail is valuable, so there's little to gain by throttling them.

Even with throttling, a heartbeat every 30 seconds across every idle state adds up over many days between bench visits (order of a few thousand lines a day) — bounded and fine for a few days' round trip, but would want a longer interval or real rotation before treating this as permanently-on for weeks at a stretch.

## Next steps

1. Copy both `code.py` and `boot.py` to the board before the next real-garage session, so logging actually captures the run this time.
2. Re-validate `PARKED_IDLE`, `TOO_CLOSE`, `LEAVING`, and `CORRECT` against real hardware with logging running — the debounce fixes and `CORRECT` rework from 2026-07-31 are reasoned, not confirmed. Specifically watch for whether the oscillation is actually gone, and pull the log afterward to see real distance traces instead of guessing at the cause.
3. Bench-test with an actual car (or a stand-in object on a cart, moving at realistic speed) to validate the distance parameters and debounce timings in the doc above. `TOLERANCE_MM`, `APPROACH_MARGIN_MM`, and all four debounce timers are still starting guesses, not measurements.
4. Measure real current draw in each state to inform the power source decision.
5. Scope the converging-LED-array display as its own design task.
6. Apply the keep-out/window guidance in "Future considerations: enclosure and cover window" once a real enclosure design puts anything in front of the sensor — not needed for the current backing-plate-only scratch enclosure, which has nothing in the sensor's field of view to worry about.
