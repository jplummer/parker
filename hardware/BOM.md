# Parker bill of materials

What it takes to build one more Parker, matching the unit running in Jon's garage. Built for Matt Sayre's copy, December 2026.

Prices checked 2026-12-19 (retailer pages, some served from copies cached in October through December). Check again at checkout, and add shipping.

## Electronics

| Qty | Part | Where | Price | Notes |
|---|---|---|---|---|
| 1 | Adafruit QT Py S3 with 2MB PSRAM, STEMMA QT (5700) | [Adafruit](https://www.adafruit.com/product/5700) | $12.50 | Adafruit showed 25 in stock. DigiKey ([US](https://www.digikey.com/en/products/detail/adafruit-industries-llc/5700/21283799)) is out until March 2027, and Micro Center shows sold out, so order this one first. Must be the 2MB PSRAM / 4MB flash version; the code and the bootloader notes in the design doc assume it. |
| 1 | Adafruit VL53L1X Time of Flight sensor, STEMMA QT (3967) | [Mouser 485-3967](https://www.mouser.com/ProductDetail/485-3967) | $14.95 | Out of stock at [Adafruit](https://www.adafruit.com/products/3967) right now. Mouser showed 152 on hand. Don't swap in the SparkFun or Pololu VL53L1X boards: different hole pattern, so the enclosure won't fit. |
| 1 | STEMMA QT / Qwiic cable, 100 mm (4210) | [Adafruit](https://www.adafruit.com/product/4210) | $0.95 | Same cable as Jon's unit. The [50 mm version (4399)](https://www.adafruit.com/products/4399) would fold more neatly but is out of stock. |
| 1 | USB-C to USB-A cable, 2 m (6324) | [Adafruit](https://www.adafruit.com/product/6324) | $2.95 | Power only in normal use. Pick the length that reaches Matt's outlet. Any USB-C cable that carries data also works for flashing. |
| 1 | 5V 1A USB wall adapter, UL listed (501) | [Adafruit](https://www.adafruit.com/product/501) | $5.95 | Any phone charger works. Parker runs on USB power for now; battery power is still an open question in the design doc. |

Electronics total: about $37, plus shipping from two vendors.

## Hardware

| Qty | Part | Used for |
|---|---|---|
| 2 | #6 × 1 in pan head wood screw (or M3 pan head), plus drywall anchors if needed | Hanging the case on the garage wall through the keyholes in the back; head up to 7 mm across and 2.5 mm tall |
| 2 | 8 × 2 mm neodymium disc magnet (optional) | Mounting on steel instead of screws; dropped into the back during a print pause and held by a printed ring |

The boards and the case snap together, so no other screws are needed.

## Printed parts

| Qty | Part | File | Material |
|---|---|---|---|
| 1 | Front | [`enclosure/parker-front.stl`](enclosure/parker-front.stl) | PETG or PCTG in grey, white or natural, so the LED shows |
| 1 | Back | [`enclosure/parker-back.stl`](enclosure/parker-back.stl) | PETG or PCTG: the latch flexes, and PLA creeps in a warm garage |
| 1 | Button cap | [`enclosure/parker-button.stl`](enclosure/parker-button.stl) | PETG or PCTG, any color |

Under 15 g of filament for all three. See [`enclosure/README.md`](enclosure/README.md) for print settings and assembly.

## Bring-up checklist for a new unit

These come straight from problems Jon hit on the first unit; the design doc has the details.

1. Peel the protective film off the VL53L1X lens before anything else. The sensor still returns readings with it on, just noisy ones.
2. Update the QT Py S3 bootloader at circuitpython.org (Chrome or Firefox) before loading CircuitPython 10.x. Skipping this looks like a USB or cable failure.
3. `circup install adafruit_vl53l1x neopixel`, then copy `boot.py` and `code.py`.
4. Run `bench_test.py` first to confirm the sensor answers.
5. Calibrate in Matt's garage, with his car parked where he wants it. The saved distance from Jon's garage means nothing in his.
