# INDX auto PA

> Pressure advance and max flow measured with the load cell of the Bondtech INDX, for Kalico (and Klipper), with a web interface to start, follow and compare the measurements.

*Français : [README.md](README.md)*

---

## Table of contents

**Part 1: Overview**

1. [What is INDX auto PA?](#what-is-indx-auto-pa)
2. [Quick start](#quick-start)

**Part 2: Installation**

3. [Installation](#installation)
   - [Requirements](#requirements)
   - [Install](#install)
   - [What install.sh does](#what-installsh-does)
   - [Enable in printer.cfg](#enable-in-printercfg)
   - [Update](#update)
   - [Uninstall](#uninstall)

**Part 3: Measurements**

4. [Pressure advance (INDX_AUTO_PA)](#pressure-advance-indx_auto_pa)
   - [How pressure advance is measured](#how-pressure-advance-is-measured)
   - [The six estimators](#the-six-estimators)
   - [Searching K instead of sweeping everything](#searching-k-instead-of-sweeping-everything)
   - [What is specific to the INDX](#what-is-specific-to-the-indx)
   - [Running a PA measurement](#running-a-pa-measurement)
   - [INDX_AUTO_PA parameters](#indx_auto_pa-parameters)
   - [After the PA measurement](#after-the-pa-measurement)
   - [K validated on a print and calibration](#k-validated-on-a-print-and-calibration)
   - [PA against flow (INDX_PA_MODEL)](#pa-against-flow-indx_pa_model)
5. [Max flow (INDX_MAX_FLOW)](#max-flow-indx_max_flow)
   - [How max flow is measured](#how-max-flow-is-measured)
   - [The four limit signs](#the-four-limit-signs)
   - [Running a max flow measurement](#running-a-max-flow-measurement)
   - [INDX_MAX_FLOW parameters](#indx_max_flow-parameters)
   - [Good to know about max flow](#good-to-know-about-max-flow)
   - [Filament heat (INDX_FILAMENT_HEAT)](#filament-heat-indx_filament_heat)
6. [Temperature and retraction](#temperature-and-retraction)
   - [Testing temperatures (INDX_FLOW_TEMPS)](#testing-temperatures-indx_flow_temps)
   - [Measuring retraction (INDX_RETRACT_TEST)](#measuring-retraction-indx_retract_test)
   - [What these two measurements do not tell you](#what-these-two-measurements-do-not-tell-you)
7. [Filament profiles](#filament-profiles)
   - [What the INDX provides](#what-the-indx-provides)
   - [Profiles fill themselves](#profiles-fill-themselves)
   - [Filament and temperature of a measurement](#filament-and-temperature-of-a-measurement)
   - [Applying a profile's K](#applying-a-profiles-k)
   - [Steps of a filament](#steps-of-a-filament)
   - [Printed flow ratio test (INDX_FLOW_RATIO_TEST)](#printed-flow-ratio-test-indx_flow_ratio_test)
   - [Managing profiles](#managing-profiles)
   - [Filament brand (Open Filament Database)](#filament-brand-open-filament-database)
   - [OrcaSlicer profile](#orcaslicer-profile)
   - [Checking Orca's settings](#checking-orcas-settings)

**Part 4: Interface**

8. [Web interface](#web-interface)
   - [Opening the interface](#opening-the-interface)
   - [Home](#home)
   - [Filaments](#filaments)
   - [Measurements](#measurements)
   - [Printer](#printer)
   - [Orca](#orca)
   - [Settings](#settings)
   - [Light or dark theme](#light-or-dark-theme)
   - [How it works](#how-it-works)
   - [French or English](#french-or-english)
9. [With the INDX Suite](#with-the-indx-suite)

**Part 5: Tools for the INDX head**

10. [Tool fan (indx_heatsink_speed)](#tool-fan-indx_heatsink_speed)
    - [What Kalico does](#what-kalico-does)
    - [Enabling the plugin](#enabling-the-plugin)
    - [Lowering the speed](#lowering-the-speed)
    - [Changing the temperature threshold](#changing-the-temperature-threshold)
    - [What does not change](#what-does-not-change)
    - [Precautions](#precautions)
    - [Head board protection](#head-board-protection)
11. [Checking the scanner (indx_eddy_check)](#checking-the-scanner-indx_eddy_check)
    - [When to use it](#when-to-use-it)
    - [Running the check](#running-the-check)
    - [Reading the result](#reading-the-result)
    - [Calibrating the scanner with it (SAVE=1)](#calibrating-the-scanner-with-it-save1)
12. [Chamber soak (indx_chamber_soak)](#chamber-soak-indx_chamber_soak)
    - [Why wait for the chamber](#why-wait-for-the-chamber)
    - [Wiring the sensor](#wiring-the-sensor)
    - [Enabling the wait](#enabling-the-wait)
    - [What ends the wait](#what-ends-the-wait)

**Part 6: Reference**

13. [Reference](#reference)
    - [Commands](#commands)
    - [Section [indx_auto_pa]](#section-indx_auto_pa)
    - [Section [indx_heatsink_speed]](#section-indx_heatsink_speed)
    - [Section [indx_chamber_soak]](#section-indx_chamber_soak)
    - [Order of precedence](#order-of-precedence)
    - [Moonraker](#moonraker)
    - [State readable in macros](#state-readable-in-macros)
14. [Results and files](#results-and-files)
    - [Where the results are](#where-the-results-are)
    - [Files of a measurement](#files-of-a-measurement)
    - [Reading a pressure advance result](#reading-a-pressure-advance-result)
    - [Reading a max flow result](#reading-a-max-flow-result)
    - [Re-analysing a capture](#re-analysing-a-capture)

**Part 7: Troubleshooting and development**

15. [Troubleshooting](#troubleshooting)
    - [Unknown command](#unknown-command)
    - [The interface shows a 404 error](#the-interface-shows-a-404-error)
    - [Klipper no longer starts after installing](#klipper-no-longer-starts-after-installing)
    - [The measurement refuses to start](#the-measurement-refuses-to-start)
    - [Orca and the brand search](#orca-and-the-brand-search)
    - [INDX Heatsink fan block detected](#indx-heatsink-fan-block-detected)
16. [Known limitations](#known-limitations)
    - [To check on the first runs](#to-check-on-the-first-runs)
17. [Development and tests](#development-and-tests)
    - [Repository layout](#repository-layout)
    - [Running the tests](#running-the-tests)
    - [What the tests check](#what-the-tests-check)
    - [Trying the interface without a printer](#trying-the-interface-without-a-printer)
18. [License and credits](#license-and-credits)

---

**Part 1: Overview**

---

## What is INDX auto PA?

INDX auto PA adds to Kalico calibrations made with the load cell of the
**Bondtech INDX** Smart Head:

* **pressure advance**: `INDX_AUTO_PA` measures K in the air and applies
  it;
* **max volumetric flow**: `INDX_MAX_FLOW` finds the flow at which the
  hotend no longer melts fast enough;
* **temperature and retraction**: `INDX_FLOW_TEMPS` measures the max flow
  at several temperatures and proposes the lowest one that is enough;
  `INDX_RETRACT_TEST` finds the retraction that relieves the pressure in
  the nozzle;
* **filament profiles**: K, max flow, temperature, retraction and flow
  ratio of each filament, saved after each measurement, under the INDX
  material names, with the brand and the manufacturer's range from the
  Open Filament Database; `INDX_AUTO_PA_USE` applies the K of the loaded
  filament;
* **OrcaSlicer**: a filament profile ready to import, with the part fan
  converted for your `[fan]`, and `INDX_AUTO_PA_CHECK`, which compares
  Orca's settings in a G-code or a profile with the measurements;
* a **web interface**, "Auto PA" in Mainsail, to start the measurements,
  follow them, browse and compare the curves, manage the profiles and see
  what is left to calibrate;
* optional **tools for the head and the printer**: speed and threshold of
  the tool fan (`indx_heatsink_speed`), scanner diagnosis and calibration
  (`indx_eddy_check`), waiting for the chamber on a temperature sensor
  (`indx_chamber_soak`).

It is the INDX port of Stefan Hermann's (CNC Kitchen) tool,
[PrusaPATuner](https://github.com/CNCKitchen/PrusaPATuner), which makes
these measurements on load-cell Prusa printers. The measurement inside
Klippy follows the method of [KAPAT](https://github.com/vzagranichnyy/KAPAT).

> **Status: experimental.** Pressure advance, max flow and the scanner
> calibration have run on a real INDX (Voron Trident, Kalico). The rest
> (temperatures, retraction, chamber soak, Orca check) has only been tested
> off the machine: simulator, fake Klippy, fake Moonraker and a browser.
> Stay at the printer during the first measurements, and compare the result
> with a printed test.

This project is not a Bondtech module.

---

## Quick start

On the CM4 (or the Pi), over SSH:

```bash
cd ~ && git clone https://github.com/oliv2776/INDX_auto_PA.git
cd INDX_auto_PA && ./install.sh
```

In `printer.cfg`, after the INDX Suite includes:

```ini
[include indx_auto_pa.cfg]
[include indx_auto_pa_suite.cfg]    # with the INDX Suite (full install)
#[include indx_heatsink_speed.cfg]  # optional: tool fan
#[include indx_chamber_soak.cfg]    # optional: chamber soak (sensor)
```

Then `sudo systemctl restart klipper moonraker`. Open **Auto PA** in the
Mainsail sidebar, or type in the console:

```
INDX_AUTO_PA TEMP=215 FILAMENT=PLA
INDX_MAX_FLOW TEMP=215 FILAMENT=PLA
```

For a new filament, **+ New** in the **Filaments** page of the interface
creates its profile, then its page gives the steps in order (see
[Steps of a filament](#steps-of-a-filament)):
temperature, max flow, K, retraction, printed flow ratio test (prepared by
the tool, see [Printed flow ratio test](#printed-flow-ratio-test-indx_flow_ratio_test)),
final Orca profile. As the first line of Orca's start G-code,
`INDX_AUTO_PA_CHECK QUIET=1` flags every print whose settings do not follow
the measurements.

The interface and the console messages are in French by default: the
**EN** button at the top of the page switches both to English (see
[French or English](#french-or-english)).

---

**Part 2: Installation**

---

## Installation

### Requirements

* **Kalico** (or Klipper) with the INDX load cell set up as
  `[load_cell_probe]`. Calibrated if possible: the measurement then reads
  the force in grams, otherwise it works on raw sensor values.
* The **INDX module of Kalico** (`[indx]` section), for the tool fan.
* **numpy** in the Klippy environment (`~/klippy-env`). Kalico already has
  it, `install.sh` installs it otherwise.
* **Moonraker** for the web interface, with Mainsail or Fluidd.
* The **INDX Suite** is not required. With its full install,
  `indx_auto_pa_suite.cfg` adds settings to the Suite's interface (see
  [With the INDX Suite](#with-the-indx-suite)).

### Install

Over SSH, as your user (not `sudo`):

```bash
cd ~
git clone https://github.com/oliv2776/INDX_auto_PA.git
cd INDX_auto_PA
./install.sh
```

Other folders are passed as variables:
`KLIPPER_DIR=… MOONRAKER_DIR=… CONFIG_DIR=… KLIPPY_ENV=… ./install.sh`
(defaults `~/klipper`, `~/moonraker`, `~/printer_data/config`,
`~/klippy-env`).

### What install.sh does

It only redoes what is missing, and can be run again as often as needed.

| what | where |
|---|---|
| link to the measurement module | `~/klipper/klippy/plugins/indx_auto_pa` (Klipper: `klippy/extras`, excluded from its git repository) |
| links to the optional plugins | `indx_heatsink_speed.py`, `indx_eddy_check.py`, `indx_chamber_soak.py`, in the same place |
| numpy | checked, installed in `~/klippy-env` if missing |
| `indx_auto_pa.cfg`, `indx_heatsink_speed.cfg`, `indx_chamber_soak.cfg` | copied to `~/printer_data/config/` if not there (never overwritten) |
| `indx_auto_pa_suite.cfg` | copied, and **updated** when it changed (the old one kept as `.bak`): it is not meant to be edited by hand |
| link to the Moonraker component (interface) | `~/moonraker/moonraker/components/indx_auto_pa.py`, excluded from Moonraker's git repository |
| `[indx_auto_pa]` and `[update_manager indx_auto_pa]` | added to `moonraker.conf` if missing |
| **Auto PA** sidebar entry | added to `~/printer_data/config/.theme/navi.json`, keeping your entries |
| results folder | `~/printer_data/config/indx_auto_pa/` |

With Kalico, the `klippy/plugins/` folder is ignored by its git repository:
Moonraker does not see Kalico as modified.

### Enable in printer.cfg

After the INDX Suite includes:

```ini
[include indx_auto_pa.cfg]           # measurements, AUTO_PA and MAX_FLOW macros
[include indx_auto_pa_suite.cfg]     # only with the INDX Suite (full install)
[include indx_heatsink_speed.cfg]    # optional: tool fan
[include indx_chamber_soak.cfg]      # optional: chamber soak, with a sensor
```

`[indx_eddy_check]` (scanner diagnosis) is added by hand, see
[Checking the scanner](#checking-the-scanner-indx_eddy_check).

`indx_auto_pa_suite.cfg` holds an `[indx_extension]` section that only the
INDX Suite knows: without the Suite, Klipper would refuse to start.

Then restart both services. `RESTART` only restarts Klipper, and Moonraker
loads its components only when it starts:

```bash
sudo systemctl restart klipper moonraker
```

### Update

* From Mainsail: Machine, Update, **indx_auto_pa**. Moonraker runs the
  `git pull` and restarts Klipper and Moonraker.
* Or over SSH: `cd ~/INDX_auto_PA && git pull`, then
  `sudo systemctl restart klipper moonraker`.

After an update that adds files (a new config, a new plugin), run
`./install.sh` once. It does not rewrite your `indx_auto_pa.cfg` and
`indx_heatsink_speed.cfg`: a new option is added by hand, from the files in
the repository's `config/` folder.

If you added `[update_manager indx_auto_pa]` by hand before `install.sh`,
check that its `managed_services` line holds `klipper moonraker`.

### Uninstall

```bash
cd ~/INDX_auto_PA && ./uninstall.sh
```

It removes the links, the sidebar entry and `[indx_auto_pa]` from
`moonraker.conf`. Then remove the includes from `printer.cfg` yourself (and
`[update_manager indx_auto_pa]` if you want), then
`sudo systemctl restart klipper moonraker`. The results stay in
`~/printer_data/config/indx_auto_pa/`.

---

**Part 3: Measurements**

---

## Pressure advance (INDX_AUTO_PA)

### How pressure advance is measured

The heated nozzle extrudes **into the air**, Z 50 above the centre of the
bed. It alternates a slow flow (1.92 mm³/s, one second) and a fast flow
(19.24 mm³/s, a quarter of a second), and repeats this cycle for a series
of K values: from 0 to 0.08 in steps of 0.005, 8 cycles each. Meanwhile the
Smart Head load cell measures how hard the filament pushes in the nozzle:

* **K too low**: the force rises and falls slowly, the pressure lags;
* **K too high**: a spike at the start, a dip at the stop;
* **right K**: the force follows the square wave of the command.

A small Y move ("wobble", about 0.2 mm) goes with each extrusion: Klipper
only applies pressure advance to moves that have XY.

With the default settings, a measurement takes about 3 minutes and 400 mm
of filament.

Compared with PrusaPATuner:
* the measurement runs inside Klippy: no G-code to print, no network
  telemetry;
* no scipy: the correlation uses a numpy FFT;
* the areas are measured against the ideal response **smoothed** by
  Klipper's `pressure_advance_smooth_time` (centred triangular window).
  Without this correction, the result would be too high by about
  smooth_time/2;
* the load cell filter delay is compensated (`sensor_delay`, 3 ms by
  default).

### The six estimators

| estimator | what it measures | right K |
|---|---|---|
| `bd` | bd_pressure composite cost: overshoot, delays, settling… | the minimum |
| `fall` | signed area of the fall, against the ideal response | zero crossing |
| `segments` | K + fall area / amplitude, cycle by cycle | median |
| `integral` | U1 integral area | zero crossing |
| `phase` | force/command phase lag, by cross-correlation | zero crossing |
| `exp` | time constant of the response to each flow change | median of the edges |

The `exp` estimator comes from the work on load cell PA in Klipper (Klipper
forum, "Automatic PA calibration using hotend loadcells"): after each slow →
fast or fast → slow switch, the force follows A + B·exp(−t/τ) + D·t (D
absorbs the sensor drift), and the nozzle's time constant τ is K. The K set
during the measurement only changes the amplitude B, not τ: every edge of
every K gives a value. The fit starts half a `smooth_time` after the edge,
where the smoothed command is steady, and badly fitted edges (R² under 0.6,
amplitude too small, τ at the edge of the range) are left out. The result
is the median, with a **90 % confidence interval** (console, report,
interface).

The K kept is the **median** of the estimators that fall inside the swept
range. `ESTIMATOR=` picks a single one. The spread between estimators is
shown: more than three K steps apart means you should look at the curves
before trusting the result.

### Searching K instead of sweeping everything

By default (`MODE=SECANT`, option `mode: secant`), the measurement does not
go through every K value of the range (like KAPAT's Bisection and Secant
modes):

1. it measures both ends of the range, `KSTART` and `KEND`;
2. the integral area (the `integral` estimator) changes sign at the right
   K: when it changes sign between the two ends, the next value is picked
   by the secant method, on the `KSTEP` grid, narrowing the bracket by at
   least a quarter each time;
3. once the bracket is down to one K step, it measures one or two more
   values on each side, for the other estimators.

On the default range (17 values), it usually measures 6 to 8: about half
the time and filament. Without a sign change between the two ends (range
badly chosen, failed measurement), it measures the whole grid and says so.
Each K is measured on its own, after two slow legs (the move queue empties
between two values, for the analysis).

`MODE=GRID` (or `mode: grid`) measures every value, as before: useful to
look at all the curves, or when the search goes wrong.

### What is specific to the INDX

* **Load cell**: the one of `[load_cell_probe]`, which Kalico keeps in
  that object. On the INDX, extrusion makes the measured force **drop**:
  the sign is detected automatically.
* **INDX Suite and PA**: the Suite only applies PA while a file prints,
  and keeps it at 0 the rest of the time. During the measurement, the
  module therefore sets K directly on the extruder, then puts back the
  previous value. The result goes through `SET_PRESSURE_ADVANCE ADVANCE=…`
  (without `EXTRUDER=`), which the Suite keeps as the wanted value for
  prints.
* **Never K = 0 during the sweep** (minimum `k_floor`, 0.001): switching
  from 0 to a K in the middle of an extrusion forces Kalico to flush the
  whole step generation. This switch only happens at the start, machine
  at rest.
* **A tool must be on the head.** In single-tool mode without a dock, put
  it there with `INDX_SEAT_TOOL_BY_HAND TOOL=0`.
* The Suite's **`max_extrude_cross_section: 50`** can stay: the wobble is
  computed to respect this limit.
* The **part fan** is switched off during the measurement, then set back
  to its speed.
* **Run it from the console or the interface**, never inside a print file:
  the command refuses to start during a print.

### Running a PA measurement

1. Load the filament. The tool is on the head, and nothing lies on the bed
   under the nozzle.
2. Start the measurement from the **Pressure advance** step of the
   filament's page in the [web interface](#web-interface) (or **Free
   measurement** in the **Measurements** page), or in the console:

   ```
   INDX_AUTO_PA TEMP=215 FILAMENT=PLA
   ```

   The `AUTO_PA` macro does the same from Mainsail's macro panel.
3. The machine homes if needed, moves to Z 50 at the centre, heats, then
   extrudes. The filament falls on the bed: remove it afterwards.
4. The result shows in the console, K is applied and the measurement is
   saved (see [Results and files](#results-and-files)).

Examples:

* PETG: `INDX_AUTO_PA TEMP=240 FILAMENT=PETG`
* TPU, higher range and lower flows:
  `INDX_AUTO_PA TEMP=225 FILAMENT=TPU KEND=0.3 KSTEP=0.02 VFR=6 VFR_LOW=0.8`
* faster, less precise: `INDX_AUTO_PA TEMP=215 CYCLES=5 KSTEP=0.01`
* without applying the result: `INDX_AUTO_PA TEMP=215 APPLY=0`

### INDX_AUTO_PA parameters

All optional. Without a parameter, the command takes the INDX Suite's
settings if any, otherwise those of `[indx_auto_pa]` (see [Order of
precedence](#order-of-precedence)).

| parameter | default | role |
|---|---|---|
| `FILAMENT=` | the loaded filament (INDX) | filament name: the profile and the result files |
| `TEMP=` | see [Filament and temperature of a measurement](#filament-and-temperature-of-a-measurement) | nozzle temperature (M109) |
| `PROFILE=` | `FILAMENT` | profile the result is saved to |
| `SAVE_PROFILE=` | 1 | 0: do not save to the profile |
| `KSTART=` `KEND=` `KSTEP=` | 0 / 0.08 / 0.005 | swept K range |
| `CYCLES=` | 8 | slow/fast cycles per K value |
| `VFR=` `VFR_LOW=` | 19.24 / 1.92 | fast / slow flow (mm³/s) |
| `TSLOW=` `TFAST=` | 1.0 / 0.25 | length of a slow / fast step (s) |
| `WARMUP=` | 4 | length of the first slow step, in steps |
| `APPLY=` | 1 | 0: do not apply the result |
| `ESTIMATOR=` | median | `median`, `bd`, `fall`, `segments`, `integral`, `phase` or `exp` |
| `MODE=` | SECANT | `SECANT`: K search ([details](#searching-k-instead-of-sweeping-everything)); `GRID`: the whole range |
| `MAXFILAMENT=` | 600 | refuses a longer sweep (mm of filament, counted on the whole range) |

The right K depends on the flow: it goes down when the flow goes up. To get
closer to your prints, put your profile's volumetric flow in `VFR=`.

### After the PA measurement

* K is saved in the [filament profile](#filament-profiles). Also put it in
  the **slicer's filament profile**, or call `INDX_AUTO_PA_USE` after the
  slicer's G-code: the slicer replaces the value at each print.
* `INDX_AUTO_PA_APPLY` applies the last result again, or another value
  with `K=0.045`.
* `INDX_AUTO_PA_RESULT` shows the last results.
* The measurement is made in the air: it does not see the back pressure of
  the previous layer. It is a good starting value, to confirm on a print.
* It holds for the tool on the head and this filament: redo it for each
  tool and each filament.
* During the measurement, the interface shows the **live force** (the last
  12 seconds, at 40 Hz).

### K validated on a print and calibration

The measurement is made in the air, without the back pressure of the layer
below. If a print gives a better K (Orca's pressure advance test, a part
with sharp corners…), give it to the tool:

```
INDX_AUTO_PA_PROFILE NAME=PETG KNOWN_K=0.045
```

or, in the interface, **K validated on a print** in the filament's
**Pressure advance** step. This K becomes the profile's (source
"validated on a print"), and it is kept with the profile's last
measurement (its median K and each of its estimators): a pair that says how
far the measurement is off on your printer. `CLEAR=KNOWN_K` clears it.

The **calibration** uses these pairs to correct the next measurements (an
idea from PrusaPATuner, which fits its weights to a known K):

* with **one** validated K, a factor: validated K / measured K, applied to
  the median;
* from **two** on, each estimator gets its own factor and a weight from its
  error (computed leaving the tested pair out from three pairs on): the
  calibrated K is the weighted mean of the corrected estimators. Those that
  follow your prints best count most.

It is off by default:

```
INDX_AUTO_PA_CALIBRATE            # the state, the pairs, the error before and after
INDX_AUTO_PA_CALIBRATE ENABLE=1   # the next measurements are calibrated
INDX_AUTO_PA_CALIBRATE ENABLE=0
```

or **Settings**, **K calibration** in the interface. A calibrated
measurement keeps the measured K next to it (`k_measured`), and its source
says so ("calibrated on 2 print(s): measured 0.0380"). The calibration only
applies with `ESTIMATOR=median`.

**Re-analysing**: the raw capture of each measurement is kept (`.npz`).
`INDX_AUTO_PA_REANALYSE ID=<measurement>` runs the analysis again without
extruding anything, with the current estimators and the calibration if it
is on; `ALL=1` takes them all, and `PROFILES=1` also updates the K of the
profiles that come from these measurements (not a K typed in or validated
by hand). In the interface: **Re-analyse** on a measurement, or
**Re-analyse every measurement** in **Settings**.

### PA against flow (INDX_PA_MODEL)

The right K usually drops as the flow rises. Orca can take that into
account (**adaptive pressure advance**): it picks the K of each line from
its flow, from measurements made at several flows.

```
INDX_PA_MODEL FILAMENT=PLA TEMP=215 FLOWS=5,10,15,20
```

runs one K search (see [Searching K](#searching-k-instead-of-sweeping-everything))
per fast flow, about 1 min 30 and 150 to 250 mm of filament each. Without
`FLOWS=`, four flows: a quarter, half, three quarters and all of the
profile's max flow (20 mm³/s without a max flow). The other parameters are
those of `INDX_AUTO_PA` (`MODE=`, `KSTART=`, `KEND=`, `KSTEP=`, `CYCLES=`).

Each flow is a normal measurement, listed in **Measurements**. The profile's
K does not change; the points (flow, K) go into the profile (`pa_model`),
then into the Orca export: `adaptive_pressure_advance` on and one
`K,flow,acceleration` line per point. The acceleration is the measurement's
(`accel`, 1000): in the air, only the flow changes, and Orca keeps the same
K for every acceleration when it has a single one. The profile's K stays
Orca's fallback (tool changes).

If K **rises** with the flow, the opposite of what Orca expects, the
console and the interface say so: check the extruder before turning the
adaptive mode on. In the interface: **Measure at several flows**, in the
filament's **Pressure advance** step. `CLEAR=PA_MODEL` clears the points.

---

## Max flow (INDX_MAX_FLOW)

### How max flow is measured

The nozzle extrudes in the air, without XY moves, in **rising flow steps**:
from 5 to 35 mm³/s in steps of 1.5, two seconds per step. The test lasts
about 45 s and uses about 350 mm of filament. For each step, the module
reads the push force once it has settled, along with the nozzle
temperature and the heater power.

As long as the hotend melts fast enough, the force follows a smooth curve
that rises less and less steeply (F = a·Qᵇ + c, with b < 1: molten plastic
thins out when pushed harder). When melting no longer keeps up, the core
of the filament stays half solid and the force breaks away upwards.

This is PrusaPATuner's Max Flow module, ported without scipy. The heater
sign is an addition.

### The four limit signs

| sign | what happens |
|---|---|
| force above the curve | the force clearly exceeds the curve fitted on the low flows: the core of the filament no longer melts |
| unstable force | the standard deviation of the force exceeds 3 times that of the low flows, often before the break |
| heater | the nozzle drops 3 °C under its target, or the heater is at full power: it no longer keeps up |
| collapse | the force drops after its maximum: the extruder skips steps |

The **limit** is the first of the first three signs. Collapse only counts
when no other sign appeared. The **advised max flow** is the limit minus
15 %, as PrusaPATuner does. For the slicer profile, the
[Orca export](#orcaslicer-profile) takes a larger margin: 70 % of the
limit, for walls printed for a long time at a steady flow.

### Running a max flow measurement

From the **Max flow** step of the filament's page in the interface (or
**Free measurement**), or in the console:

```
INDX_MAX_FLOW TEMP=230 FILAMENT=PETG
```

The `MAX_FLOW` macro does the same from Mainsail. If your
`indx_auto_pa.cfg` is older than this test, copy the `MAX_FLOW` macro from
the repository's `config/indx_auto_pa.cfg`: `install.sh` does not overwrite
your copy.

Examples:

* hotend that still keeps up at 35 mm³/s: `INDX_MAX_FLOW TEMP=230 MAX=50 STEP=2`
* with the part fan at 60 %, closer to printing:
  `INDX_MAX_FLOW TEMP=230 FAN=60`

### INDX_MAX_FLOW parameters

| parameter | default | role |
|---|---|---|
| `FILAMENT=` | the loaded filament (INDX) | filament name: the profile and the result files |
| `TEMP=` | see [Filament and temperature of a measurement](#filament-and-temperature-of-a-measurement) | nozzle temperature |
| `PROFILE=` | `FILAMENT` | profile the result is saved to |
| `SAVE_PROFILE=` | 1 | 0: do not save to the profile |
| `MIN=` `MAX=` `STEP=` | 5 / 35 / 1.5 | flow steps (mm³/s) |
| `DWELL=` | 2 | length of a step (s) |
| `SETTLE=` | 0.5 | part of the start of each step that is ignored (pressure build-up) |
| `WARMUP=` | 3 | extrusion at the lowest flow before measuring (s) |
| `DERATE=` | 0.15 | margin taken off the limit |
| `FAN=` | 0 | part fan during the test (%) |
| `MAXFILAMENT=` | 600 | refuses a longer test (mm of filament) |

### Good to know about max flow

* **The last steps may make the extruder skip.** This is intended: it is
  the latest sign. The test stops by itself if the nozzle drops 15 °C under
  its target (`flow_abort_drop`), if the heater cuts out (power at 0 with
  the nozzle under its target), if the target goes to 0, or if Kalico's
  heater model drifts too far from the reading (see below). Before each
  step, the test lets the move queue run down to 0.6 s (Kalico otherwise
  keeps up to 4 s ahead, two steps): it stops at most one step after the
  problem. The extruder therefore pauses very briefly between two steps,
  which the measurement ignores.
* **`max_extrude_only_velocity`** of `[extruder]` must allow the highest
  step: 35 mm³/s is 14.6 mm/s of 1.75 filament. Otherwise the command
  refuses to start and gives the possible MAX.
* **"No limit reached"**: the hotend still keeps up at the last step. Run
  again with a higher MAX.
* **Fan**: off by default. A blowing fan cools the nozzle and gives a lower
  limit, closer to printing.
* The INDX clog detection (`indx_clog`) does not count extrusions without
  XY moves: it does not trigger during this test.
* The figure is the **melting** limit in the air. When printing, quality
  (layer cooling, back pressure) may call for less.
* The thresholds come from PrusaPATuner, which its author presents as a
  first version to tune on real data.
* Redo it for each tool, filament and temperature: the limit rises with
  temperature.
* **Outer walls**: Orca tells gloss loss, which gives the outer walls' max
  flow, from walls deforming, which gives the max flow. The measurement
  therefore also looks for the **first signs**, with thresholds twice as
  gentle (force 2 σ or 5 % above the curve, doubled standard deviation,
  nozzle 1.5 °C under the target), less the same margin. The result is shown
  ("Outer walls: 14.0 mm³/s recommended") and goes into the profile. The
  Orca export does not write it: the **Max external volumetric speed**
  setting only exists in recent Orca versions. The export's notes give it,
  with the matching outer wall speed at 0.2 × nozzle width.

---

### Filament heat (INDX_FILAMENT_HEAT)

Kalico works out the temperature the INDX nozzle should have from the power
it gives and the heat the filament carries away. A load by INDX sets the
value of the material's preset. If your filament takes more, the calculation
runs away at high flow: `INDX heat watch ... the heater model expects it
40 C hotter`, a paused print, and a max flow test that finds the
calculation's limit instead of melting's.

```
INDX_FILAMENT_HEAT FILAMENT=ESUN_ABS TEMP=250
```

measures that heat on the tool on the head, with the filament loaded or not:
it runs the INDX Suite's `LOAD_FILAMENT TOOL=<n> TYPE=<material> TEMP=<°C>
MEASURE=1` (which refuses without `TYPE=` or `TEMP=`), keeps the recorded
material and colour, switches the heaters off at the end (`COOL=`), and
saves the value in the profile. Do it before the max flow test.

Every new load puts the preset back. `INDX_FILAMENT_HEAT RESTORE=1
FILAMENT=<name>` puts the profile's value back, without heating or moving.
In the interface, the **Load the filament**, **Choose the temperature** and
**Max flow** steps say so, with the **Measure the filament heat** and **Put
the measured value back** buttons. Refused during a print, paused included.

## Temperature and retraction

Two more measurements with the load cell, for what is usually tuned with
test prints: the filament temperature and the retraction length. The
results go into the filament profile, and the filament's page shows them,
each in its step, with its form.

### Testing temperatures (INDX_FLOW_TEMPS)

The hotter the nozzle, the faster the plastic melts: the max flow rises,
but less and less. Beyond that, the extra heat costs detail, overhangs and
oozing. `INDX_FLOW_TEMPS` measures the max flow at several temperatures (a
full `INDX_MAX_FLOW` at each one, from the coldest to the hottest) and
keeps one:

* with `TARGET=` (mm³/s): the lowest one that gives this flow;
* without: the lowest one within 10 % of the best measured flow.

At the end it also proposes three temperatures, so you can choose by what
matters for the part (the test only sees melting: cooler gives sharper
detail and less stringing; hotter gives stronger bonds between layers,
which the load cell does not measure):

| Proposal | Temperature |
|---|---|
| **Max flow** | the one with the highest flow (the coolest on a tie) |
| **Balance** | the lowest one within 10 % of the best flow |
| **Quality** | with `TARGET=`, the lowest one that gives this flow; without, the lowest one within 20 % of the best flow |

When several proposals land on the same temperature, they become one.

```
INDX_FLOW_TEMPS                                   # TEMP-10 to TEMP+10 in 5 °C steps
INDX_FLOW_TEMPS FILAMENT=ABS TEMPS=240,245,250,255 TARGET=25
INDX_FLOW_TEMPS FILAMENT=ABS PA=1                 # then K at the chosen temperature
```

| Parameter | Default | Role |
|---|---|---|
| `TEMPS=` | the filament temperature −10, −5, 0, +5, +10 °C, kept inside the manufacturer's range when the profile has a brand: the window slides inside the range (a temperature at its edge, like the one picked last time, keeps its five tries) and only gets shorter when the range is under 20 °C | 2 to 8 temperatures |
| `TARGET=` | – | wanted flow (mm³/s) |
| `APPLY=` | 1 | 1: the chosen temperature becomes the profile's, with its max flow; 0: only record the measurements |
| `PA=` | 0 | 1: then measures K at the chosen temperature (`INDX_AUTO_PA`) |
| `CHOICE=` | – | `flow`, `balance` or `quality`: the chosen temperature is that proposal (otherwise the rule above) |
| `SPACING=` | `temps_spacing` (40) | distance in mm between the spots the head goes to for each temperature; 0: all at the same spot |
| `SAVE_PROFILE=` | 1 | 0: nothing in the profile |

The other `INDX_MAX_FLOW` parameters (`MIN=`, `MAX=`, `STEP=`...) are passed
to each measurement. Count about one minute per temperature, plus heating,
and as much filament as `INDX_MAX_FLOW` each time.

**One spot per temperature**: the filament extruded in the air piles up on
the bed. So that one temperature's pile does not get in the way of the
next, the head moves `SPACING=` mm from the previous spot each time, on a
grid around the measuring spot (right, left, front, back, then diagonals),
always at least 20 mm from the edges. The measuring spot itself stays free
for the K measurement that follows. The console says where each
temperature goes.

**In the interface**, the test chooses nothing by itself: the page runs
`INDX_FLOW_TEMPS ... APPLY=0`, then, at the end, opens **Choose the
temperature** with every temperature measured, the proposals marked on theirs; the series table also has **use** on each row. **Use this temperature** puts it into the
profile with its max flow (`INDX_FLOW_TEMPS_USE`). If **Then measure K at
the chosen temperature** was ticked, the button becomes **Use it and measure
K** and runs `INDX_AUTO_PA` at that temperature. **Later** leaves the
profile as it is; the filament's **Choose the temperature** step then shows
as to do, with a button to reopen the choice. The choice comes after the
last temperature: each temperature is first a full max flow measurement.
If the page was closed or reloaded during the series, or lost Moonraker, it
asks at the next load, once the printer is idle; the same for a series run
elsewhere (another browser, the console with `APPLY=0`) whose profile still
waits for its choice, unless you already answered **Later** in this
browser. Run from the console with
`APPLY=0`, the series ends with the `INDX_FLOW_TEMPS_USE` command to fill
in.

**One report for the whole series**: `temps_<filament>_<date>` (`.html`,
`.csv`, `.json`), on top of each temperature's own report. It gives the
three proposals, the table of temperatures (recommended flow, limit and the
sign that gave it, outer walls, any heater cut, a link to each measurement),
the force against flow for every temperature on one chart, the recommended
flow against temperature, the standard deviation, the heater power and the
notes of each measurement. A level during which the heater cut out (or from
which it stayed off) is left out of the curves: the force there comes from
the nozzle cooling down, not from melting. The `.csv` holds every level of
every temperature, with a `used` column (0 for those left-out levels).

To put another proposal into the profile without running the test again:

```
INDX_FLOW_TEMPS_USE ID=temps_ABS_20261216-210931 TEMP=250
```

That temperature becomes the profile's, with the max flow and the outer
wall limit measured at it. In the interface, it is the proposal's **Put into
the profile** button.

K depends on the temperature: after a change, measure it again (`PA=1`,
or the filament's **Pressure advance** step).

### Measuring retraction (INDX_RETRACT_TEST)

While extruding, the load cell reads the pressure in the nozzle. When the
extruder stops, this pressure falls only slowly: it is what makes the
plastic ooze, then string. A retraction pulls the filament back and makes
it drop at once.

`INDX_RETRACT_TEST` extrudes at a steady flow, stops with a retraction of
length R, waits, puts the filament back, and starts again for each R. For
each one, it compares the pressure just after the retraction (0.05 to
0.35 s) with the extrusion pressure. The advised retraction is the shortest
one that brings it under the threshold (5 %) and keeps it there for the
following lengths.

```
INDX_RETRACT_TEST                                 # the loaded filament, at its temperature
INDX_RETRACT_TEST FILAMENT=ABS SPEED=40 LENGTHS=0,0.2,0.4,0.6,0.8,1
```

For each length, the console gives the pressure left just after the
retraction and at the end of the pause (in % of the extrusion pressure;
negative: the retraction sucks back), and the recovery time: how many
milliseconds the next extrusion takes to get back to 90 % of its pressure.

| Parameter | Default | Role |
|---|---|---|
| `LENGTHS=` | 0, 0.2, 0.4, 0.6, 0.8, 1, 1.2, 1.6, 2 | tested lengths (mm, at least 3, up to 8) |
| `SPEED=` | 35 | retraction speed (mm/s) |
| `FLOW=` | 10 | extrusion flow before each retraction (mm³/s) |
| `HOLD=` | 1 | pause after the retraction (s) |
| `EXTRUDE=` | 2.5 | extrusion before each retraction (s) |
| `THRESHOLD=` | 5 | threshold of remaining pressure (% of the extrusion pressure) |
| `SAVE_PROFILE=` | 1 | 0: nothing in the profile |

The test lasts about 40 s and uses about ten centimetres of filament. The
details are in `indx_auto_pa/retract_<filament>_<temp>C_<date>.csv`.

Tune pressure advance first: it reduces the retraction needed.

### What these two measurements do not tell you

* The temperature is chosen on melting alone. Layer bonding, overhangs and
  gloss are judged on a part.
* Retraction is measured in the air, nozzle still. When printing, travel
  moves, Z hop and wipe change things: it is a starting point, to confirm
  with Orca's retraction test (strings between towers). A longer retraction
  than needed only sucks back and slows the restarts.
* Neither one sets the flow ratio: the amount of plastic per millimetre of
  line, which depends on the real filament diameter and the extruder. The
  force sensor does not see it: see the
  [printed flow ratio test](#printed-flow-ratio-test-indx_flow_ratio_test).

---

## Filament profiles

A profile keeps, for one filament, the **K**, the **max flow**, the chosen
**temperature** and the **retraction** measured (or typed in), the **flow
ratio** picked on the printed test (or typed in), the **brand** and the manufacturer's
range, with the temperature and nozzle of each measurement. The profiles
are in `~/printer_data/config/indx_auto_pa/profiles.json`.

### What the INDX provides

Auto PA uses what the INDX Suite already knows:

* **the material names**: those of the INDX presets (`filament_presets` of
  `LOAD_FILAMENT`: PLA, PETG, ABS, ASA, PA, PC, TPU, and the ones you
  added), with their load temperature;
* **the filament loaded** in the tool on the head: its material, load
  temperature, nozzle and name (`t<n>_material`, `t<n>_temp`,
  `t<n>_nozzle`, `t<n>_name`, saved by `LOAD_FILAMENT` and
  `INDX_SET_MATERIAL`).

K and max flow are not stored in the INDX presets: when a preset is edited,
`INDX_FILAMENT_PRESET` rebuilds it from its own fields only, and an added
value would be lost. Kalico has no filament profiles.

Without the INDX Suite, everything works too: just give `FILAMENT=` and
`TEMP=`.

### Profiles fill themselves

Each measurement saves its result in the filament profile (the name of
`FILAMENT=`, or `PROFILE=`), and creates it if it does not exist:

* `INDX_AUTO_PA` stores K, with the temperature, the fast flow, the date
  and the measurement it comes from;
* `INDX_MAX_FLOW` stores the advised max flow, with the limit found, the
  temperature and the fan;
* `INDX_FLOW_TEMPS` stores the tested temperatures and, with `APPLY=1`, the
  chosen one and its max flow;
* `INDX_RETRACT_TEST` stores the advised retraction and its speed;
* the first measurement also gives the profile its temperature; each
  measurement records the tool's nozzle with its result, when the INDX
  knows it.

**A profile holds for one nozzle.** Its nozzle is chosen when it is
created (the dialog offers the tool's, else 0.4) or in its page's header;
without one, the first measurement gives it the tool's. A measurement made
with another nozzle does not change it: it is saved with its own nozzle,
the console warns, and the step is marked **to redo**. For the same filament
on another nozzle, create another profile (`ABS_06` for ABS on 0.6).

The profile is **not** updated when the result is not reliable: K at the
edge of the swept range, no flow limit reached. `SAVE_PROFILE=0` (or the
interface checkbox) measures without touching the profile.

Names are upper case, one word: `pla silk` becomes `PLA_SILK`. A profile
may have another name than its material (`PETG_CF` in PETG): it then keeps
the INDX material separately.

### Filament and temperature of a measurement

Without `FILAMENT=`, the measurement takes the **loaded filament** of the
tool on the head, if the INDX knows it. Without `TEMP=`, and if the nozzle
does not already have a target, it heats to the first temperature found in
this order:

1. the **profile** temperature;
2. the tool's load temperature, if this filament is the one loaded;
3. the temperature of the material's **INDX preset**.

The console says what was taken: "filament loaded in T0: ABS",
"TEMP=245 (INDX preset ABS)". With a nozzle already heating, the
measurement keeps its target. Otherwise, with none of these, `TEMP=` is
required. A temperature outside the range of the profile's brand is
flagged.

```
INDX_AUTO_PA                      # the loaded filament, at its temperature
INDX_MAX_FLOW FILAMENT=PETG       # 240 °C, the INDX preset's
INDX_AUTO_PA FILAMENT=PLA_SILK    # its profile's temperature
```

### Applying a profile's K

```
INDX_AUTO_PA_USE                  # the profile of the loaded filament
INDX_AUTO_PA_USE NAME=PETG_CF     # a given profile
INDX_AUTO_PA_USE QUIET=1          # no profile: change nothing, no error
```

Without `NAME=`, the command looks for the profile named after the loaded
filament, then a profile of that material. It goes through
`SET_PRESSURE_ADVANCE ADVANCE=…`, which the INDX Suite keeps as the wanted
value for prints.

The slicer often sends its own `SET_PRESSURE_ADVANCE` at the start of a
print or at each filament change. For the profile to win, call
`INDX_AUTO_PA_USE QUIET=1` **after** it: at the end of your `PRINT_START`,
or in the slicer's filament start G-code.

Max flow is not applied in Klipper: it is a slicer setting (max volumetric
speed of the filament profile).

### Steps of a filament

The **Calibration** tab of a filament's page (**Filaments** page) gives its
steps in the order in which the measurements agree with each other. Each
step shows its state and value; the current one is open, with what it does,
its form and the button to run it. Nothing forces you to follow them: each
can be run, redone or skipped.

Before the steps, the profile: **+ New** opens the **New profile** dialog
(name, INDX material, nozzle, brand in the Open Filament Database,
temperature). A profile without a nozzle or a temperature says so in its
page's header; the nozzle is picked in its **Nozzle** list.

| # | Step | What it runs | Done when |
|---|---|---|---|
| 1 | Load the filament | nothing: load it with the INDX macro, then **It is loaded** | the INDX reports this filament in a tool with the profile's nozzle, or you confirmed it |
| 2 | Choose the temperature (optional) | `INDX_FLOW_TEMPS` | a temperature is chosen |
| 3 | Max flow | `INDX_MAX_FLOW` | measured at the profile temperature |
| 4 | Pressure advance | `INDX_AUTO_PA` | K measured at the profile temperature |
| 5 | Retraction (optional) | `INDX_RETRACT_TEST` | measured |
| 6 | Flow ratio (optional) | `INDX_FLOW_RATIO_TEST`: prepare, print, pick the smoothest block (see [Printed flow ratio test](#printed-flow-ratio-test-indx_flow_ratio_test)); or typed in by hand | picked or typed in |
| 7 | Final Orca profile | the Orca profile, to import again (same name), and `INDX_AUTO_PA_CHECK QUIET=1` to put at the top of Orca's start G-code | downloaded since the last measurement |
| 8 | Check a print (optional) | `INDX_AUTO_PA_CHECK FILE=... FILAMENT=...` on a G-code sliced with this profile | Orca follows the measurements (differences: **to fix**) |

Good to know:

* **The state comes from the profile**, so measurements made elsewhere
  (**Free measurement**, console) count too. If the profile temperature changes, the
  max flow and K go back to **to redo**, and so does the final Orca profile.
  A measurement made with another nozzle than the profile's is **to redo**
  too.
* **Why this order**: K depends on the temperature, so it is measured once
  that is chosen; retraction comes after K, which lowers the retraction
  needed. The flow ratio comes after both, while Orca puts it first among
  its calibrations: in Orca, K and retraction are tuned on printed parts,
  which the flow ratio changes; here they are measured in the air and the
  flow ratio changes nothing in them, while the printed flow ratio test
  uses K and retraction (line starts and ends, travels between the
  blocks).
* Each measurement gets `TEMP=` (the profile temperature): a nozzle already
  hot at another temperature does not change it.
* Before starting, the confirmation shows the command and warns when the
  INDX reports another filament or another nozzle in the tool.
* The measurement is followed in the card at the top of the page, whatever
  the page; the emergency stop is in the top bar.
* **Skip** jumps over a step, **Resume** brings it back; a done step can be
  redone.
* The profile is **ready** once steps 1 to 7 are done or skipped: checking
  a print stays optional.
* **Resuming a filament already created**: its row in the **Filaments**
  page's list, or **Continue the calibration** on **Home** for the one on
  the head.
* What the printer cannot know (filament confirmed, steps skipped, Orca
  profile downloaded) is kept in the browser.
* `INDX_FLOW_TEMPS` saves the max flow too: after step 2, step 3 is usually
  already done.

### Printed flow ratio test (INDX_FLOW_RATIO_TEST)

The flow ratio (the amount of plastic per millimetre of line) only shows in
a print. `INDX_FLOW_RATIO_TEST` prepares Orca's flow ratio test without
going through Orca: a row of flat 28 mm blocks, each printed with its own
flow ratio. The one whose top is the smoothest gives the filament's value.

The G-code is written to the printer's G-code folder
(`indx_flow_ratio_<FILAMENT>.gcode`), with:

* **Orca's extrusion rule**: E per mm = (width − height × (1 − π/4)) ×
  height / filament section × flow ratio, checked line by line against
  Orca 2.5 files. The value picked is therefore the one to put in Orca's
  filament profile (with Orca's process flow ratio at 1, which the command
  checks);
* the **line widths, layer heights, speeds and accelerations** of the
  newest Orca G-code in the folder (or of `FROM=`), preferably one sliced
  for the profile's nozzle. When there are only some for another nozzle,
  their speeds and start are used, with Orca's default widths and heights
  for the profile's nozzle, and the console says so;
* the **profile's measurements**: temperature (`TEMP=`, else the
  profile's), K, retraction, and speeds capped at the max volumetric speed
  Orca would use (70 % of the melting limit);
* the **bed** of the Orca file when it is of the same material, else the
  middle of the manufacturer's range, else a value per material (`BED=` to
  give it);
* **one object per block** (`EXCLUDE_OBJECT_DEFINE`) before the start: the
  adaptive mesh only covers the blocks, and a failed block can be cancelled
  from Mainsail.

Each block has 5 layers: the first, 3 solid layers, then the top in
parallel lines. Block 1 has a tab and sits at the lowest X and Y; the next
ones go towards higher X, row by row towards higher Y. The page's plan
draws it with X0 on the left and Y0 at the front, as on a Voron; if your
bed, seen from the front, does not look like it (look for the tab), **swap
front / back** and **swap left / right** under the plan turn it over. The
choice is kept in Moonraker's database (`indx_auto_pa`, `ft_view`), for
every browser.

**The start and end G-code** are Orca's, with their variables
(`[bed_temperature_initial_layer_single]`,
`{nozzle_temperature_initial_layer[0]}`, `{if ...}{endif}`...) replaced by
the test's values. They come, in this order:

1. from the `flow_test_start:` and `flow_test_end:` options of
   `[indx_auto_pa]`;
2. from what was **pasted in the page**: the **Prepare the test** dialog
   shows them and lets you paste Orca's (Printer settings, Machine G-code).
   They are kept in `config/indx_auto_pa/orca_start.gcode` and
   `orca_end.gcode`;
3. from the newest Orca G-code sent to the printer.

An `INDX_AUTO_PA_CHECK` line of the start is removed (the test has no Orca
settings to compare). An expression the test cannot replace (a sum like
`{nozzle_temperature[0] + 5}`) stops the preparation with a message: paste
a start without it, or set the option.

In the page, the **Flow ratio (printed test)** step of the
[filament](#steps-of-a-filament), or **Free measurement**, **Flow ratio**:

1. **Prepare the test**: normal (±0.05 by 0.01, 11 blocks) or fine (±0.02
   by 0.005, 9 blocks), around the profile's flow ratio (else that of the
   newest Orca file of this material, else 1). The next dialog shows the
   file, the time, the filament, the start line and the plan of the
   blocks.
2. **Print now**: the print starts through Moonraker, as from Mainsail
   (bed clean and empty).
3. **Pick the best block**: the plan of the bed, seen from above, front at
   the bottom; click the smoothest block, then **Save**. Too little flow:
   grooves between the top lines; too much: ridges, a rough surface.
   Between two equally good blocks, the lower one.
4. After a normal test, **Refine** runs a fine test around the value
   picked. A block at the edge is flagged: the best one may lie beyond.

In the console:

```
INDX_FLOW_RATIO_TEST FILAMENT=PLA                     # prepares the test
INDX_FLOW_RATIO_TEST FILAMENT=PLA PRINT=1             # prepares it and starts the print
INDX_FLOW_RATIO_TEST FILAMENT=PLA PICK=7              # block 7: its flow ratio goes into the profile
INDX_FLOW_RATIO_TEST FILAMENT=PLA CENTER=0.97 STEP=0.005 COUNT=9   # fine test
```

| Parameter | Default | Role |
|---|---|---|
| `FILAMENT=` | the loaded filament | the filament's profile |
| `TEMP=` | the profile's, else the load temperature, else the INDX preset | nozzle (°C) |
| `BED=` | see above | bed (°C) |
| `CENTER=` | the profile's flow ratio, else the Orca file's of the same material, else 1 | flow ratio of the middle block |
| `STEP=` | 0.01 | between two blocks |
| `COUNT=` | 11 | number of blocks (3 to 15) |
| `FROM=` | the newest Orca G-code | Orca G-code whose settings to use |
| `PRINT=` | 0 | 1: starts the print |
| `PICK=` | – | saves the flow ratio of block n into the profile |
| `INFO=` | 0 | 1: only tells where the start and end would come from (for the page) |

The flow ratio picked is marked "test" in the profile (with the block
number). The Orca export uses it and `INDX_AUTO_PA_CHECK` flags a
difference of more than 0.005.

### Managing profiles

In the **Filaments** page of the interface, or in the console:

```
INDX_AUTO_PA_PROFILE                                  # the list
INDX_AUTO_PA_PROFILE NAME=PETG_CF MATERIAL=PETG TEMP=250 NOTE="black, 1 kg"
INDX_AUTO_PA_PROFILE NAME=PLA K=0.045 MAX_FLOW=18     # typed in
INDX_AUTO_PA_PROFILE NAME=PLA FLOW_RATIO=0.973        # result of Orca's flow ratio test
INDX_AUTO_PA_PROFILE NAME=PLA RETRACT=0.6 RETRACT_SPEED=40   # retraction typed in
INDX_AUTO_PA_PROFILE NAME=PLA NOZZLE=0.6              # the profile's nozzle
INDX_AUTO_PA_PROFILE NAME=PLA CLEAR=FLOW              # clears the max flow (PA, FLOW, FLOW_RATIO, RETRACT, BRAND or ALL)
INDX_AUTO_PA_PROFILE NAME=PLA DELETE=1                # deletes the profile
```

A typed-in value is marked "manuel"; a later measurement replaces it. The
flow ratio cannot be measured with the load cell (it sees a pressure, not
the volume laid down): it is picked on the
[printed test](#printed-flow-ratio-test-indx_flow_ratio_test), or typed in
after Orca's test (`FLOW_RATIO=`, or the field of the edit dialog).
The Orca export uses it and `INDX_AUTO_PA_CHECK` flags a difference of more
than 0.005. In the Measurements page, **Put into the profile** replaces the profile's value with that of an older measurement.

In a macro: `printer.indx_auto_pa.profiles["PLA"].pa.k`,
`printer.indx_auto_pa.profiles["PLA"].flow.max_flow`,
`printer.indx_auto_pa.loaded.material`.

### Filament brand (Open Filament Database)

In the **New profile** or **Edit** dialog, the
**Brand and filament** field searches the
[Open Filament Database](https://openfilamentdatabase.org) (an open
database of filaments by brand, MIT licence): type for example
`sunlu pla+` or `amazon basics petg` and pick the line. The profile keeps:

* the brand and the product;
* the manufacturer's nozzle and bed temperature ranges, and the density;
* the brand's profile in Orca's filament library, if there is one (for
  example `SUNLU PLA+ 2.0 @System`);
* and it proposes the name, material and manufacturer's temperature when
  they are empty.

The browser reads the database, not the printer: the printer needs no
Internet. The list of Orca brand profiles is that of OrcaSlicer 2.5.4
(`web/orca_library.json`, rebuilt with `scripts/orca_library.py`).

Your measurements come before the manufacturer's values. The
manufacturer's range is used for:

* `INDX_FLOW_TEMPS` without `TEMPS=`: the tested temperatures stay inside
  the range;
* a warning when a measurement or the profile's temperature goes outside
  it (console, **hors plage** badge in the table, Orca dialog).

In the console: `INDX_AUTO_PA_PROFILE NAME=SUNLU_PLA+ BRAND=SUNLU
PRODUCT="PLA+ 2.0" TEMP_MIN=205 TEMP_MAX=235 DENSITY=1.23`, and
`CLEAR=BRAND` to remove it.

### OrcaSlicer profile

In a filament's page, the **Orca** tab shows the settings
to put in Orca, with where each value comes from, and **Download the .json** downloads a filament
profile ready to import (File, Import, Import Configs). Orca cannot read
profiles from the printer: you import the file, or copy the values by hand.

| Orca setting | Value |
|---|---|
| Parent profile | the brand's profile in Orca if it exists, otherwise the one the Open Filament Database picks (for example `Generic PLA Matte @System`), otherwise `Generic <material> @System`; a menu in the dialog lets you change it |
| Vendor, density, bed, chamber | the manufacturer's (Open Filament Database), when the profile has a brand |
| Nozzle temperature | the profile's (chosen by `INDX_FLOW_TEMPS`, or the measurement's) |
| Pressure advance | the profile's K |
| Max volumetric speed | 70 % of the measured melting limit (the plastic comes out cooler near the limit) |
| Retraction (filament overrides) | length and speed from `INDX_RETRACT_TEST` |
| Flow ratio | the profile's (printed test, or typed in) |
| Part fan | the material's real powers, converted for Klipper's `[fan]` |

The fan follows your config: with `min_power` (Kalico), a non-zero Orca
value gives `min_power + value × (max_power - min_power)`; with
`off_below` (Klipper), `value × max_power`, and nothing under the
threshold. With `min_power: 0.2`, Orca's 10 % is 28 % real. ABS, ASA, PC
and PA: fan off on normal layers (layer bonding), only on short layers,
overhangs, bridges and support interfaces.

The profile is named `<NAME> INDX Auto PA` (with the nozzle if it is not
0.4): a new import replaces the old one. It is written as a user preset the
way Orca writes its own. The dialog points out what is missing or does not
match (K measured at another temperature, temperature outside the
manufacturer's range, no max flow, flow ratio to calibrate in Orca).

If the import fails with a brand profile as parent ("0 imported"), your
Orca is older than the list: update it or pick the generic parent in the
menu.

### Checking Orca's settings

Orca cannot be read from the printer, but it writes all its settings at the
end of each G-code. `INDX_AUTO_PA_CHECK` reads them and compares them with
the filament's Auto PA profile:

| setting | "to change" when |
|---|---|
| filament | the file is sliced for another material than the one loaded in the tool (G-code only) |
| nozzle temperature | more than 2.5 °C away from the profile's |
| pressure advance | off in Orca, or K more than 8 % (0.002 at least) away from the measured K |
| max volumetric speed | above 70 % of the measured melting limit ("margin" when it is well below) |
| retraction | more than 0.1 mm away from `INDX_RETRACT_TEST`'s |
| flow ratio | more than 0.005 away from the profile's |
| manufacturer's range | Orca's temperature is outside it (profile with a brand) |

The profile compared: the one named in the Orca profile
(`<NAME> INDX Auto PA`), otherwise the loaded filament's if it is the same
material, otherwise the one of the file's filament type; or `FILAMENT=`.

```
INDX_AUTO_PA_CHECK FILE=benchy.gcode     # a G-code from the printer's folder
INDX_AUTO_PA_CHECK QUIET=1               # the file being printed; nothing if all is fine
INDX_AUTO_PA_CHECK STOP=1                # stops the print if something differs
```

As the first line of Orca's start G-code, `INDX_AUTO_PA_CHECK QUIET=1`
warns in the console at each print whose Orca profile does not follow the
measurements.

In the **Orca** page, the **Check Orca's settings** card lists
the latest G-code files on the printer (**Compare** button) and accepts
Orca filament profiles dropped from the computer (on a Mac:
`~/Library/Application Support/OrcaSlicer/user/default/filament/`, reached
with Cmd+Shift+G in the Finder; on Windows:
`%APPDATA%\OrcaSlicer\user\default\filament`; on Linux:
`~/.config/OrcaSlicer/user/default/filament`). A dropped profile is copied
to `config/indx_auto_pa/orca/` for the comparison; **Correct**
downloads that same profile, under its own name, with the measured values
and the fan converted for your printer: imported again into Orca, it
replaces the old one and keeps all its other settings.

---

**Part 4: Interface**

---

## Web interface

### Opening the interface

* **Auto PA** in the Mainsail sidebar, next to "INDX";
* or `http://<printer-address>/server/indx_auto_pa/web/`, which also works
  with Fluidd and on a phone.

The page looks like Mainsail: a menu on the left, cards with a title bar,
uppercase buttons, dark by default (see
[Light or dark theme](#light-or-dark-theme)). The top bar shows Klipper's
state, the nozzle temperature, the chamber temperature (with
`[indx_chamber_soak]`), the theme button, the **EN**/**FR** button, the way
back to Mainsail and the **emergency stop** (M112, after a confirmation),
always visible.

Above every page:
* a yellow message when Klipper is not ready, when `[indx_auto_pa]` is
  missing from `printer.cfg` or when a print is running;
* during the chamber soak, its progress with the **Skip the wait** button;
* during a measurement, a card with the stage (homing, heating, sweep,
  analysis), a progress bar, the load cell's **live force** and, folded,
  Klipper's console.

On a phone, the menu becomes a bar at the bottom of the screen; the list of
filaments and a filament's page show one after the other.

The menu has six pages; the address keeps the page (`#filaments/PLA`,
`#results`...), so the browser's Back button and bookmarks work.

| Page | What it shows |
|---|---|
| **Home** | the filament on the head and how far its calibration is, what is left to do, the latest measurements, the latest Orca check |
| **Filaments** | one profile per filament: its steps in order, each with its form, its values, its measurements and its Orca profile |
| **Measurements** | every saved measurement, its curves, and the **Free measurement** |
| **Printer** | what holds for every filament: INDX setup, scanner, motion, chamber and fans |
| **Orca** | the check of Orca's settings, and the start and end G-code of the flow ratio test |
| **Settings** | the language, the theme, the measurements' defaults |

### Home

* **Filament on the head**: the one the INDX reports in the tool on the
  head, with a ring of the steps done (5/8, say), the next step, its values
  (K, max flow, retraction, flow ratio) and **Continue the calibration**,
  which opens its page. Without a profile: **Create the profile**, its name
  already filled in.
* **To do**: the printer calibrations that are missing (a pending
  `SAVE_CONFIG` among them) and, for each filament, its next step to do or
  redo. Loading the filament is left out: it is a reminder, not a task.
* **Latest measurements**: the five newest; a click opens the measurement.
* **Orca**: the result of the latest comparison, or a button to compare the
  latest G-code sent to the printer.

### Filaments

On the left, the profiles with how far they are (the filament on the head
first, marked **on T0**) and a search; **+ New** creates a profile (see
[Filament brand](#filament-brand-open-filament-database)). The loaded
filament that has no profile yet is listed too: a click creates it.

On the right, the filament's page:
* the header: material, **Nozzle** (a list: changing it updates the
  profile), temperature (**out of range** when it is outside the
  manufacturer's), brand, note; **Apply K**, **Edit**, **Delete**;
* **Calibration**: the [steps of the filament](#steps-of-a-filament), with
  their state. The current step is open; a click on another's title opens
  it. A measurement step holds its form (temperature filled in with the
  profile's, advanced settings folded, an estimate of the time and
  filament) and **Start the measurement**. The **Pressure advance** step
  also has **K validated on a print** and **PA against flow (Orca's
  adaptive)**; the **Max flow** step gives the outer walls' limit;
* **Measurements**: the profile's values with where they come from
  (measured or typed in, temperature, date) and this filament's
  measurements; a click opens the measurement;
* **Orca**: the settings of the Orca filament profile with where each value
  comes from, **Download the .json** (see
  [OrcaSlicer profile](#orcaslicer-profile)), and the comparison of
  a G-code sliced with this profile.

After a measurement started from a step, the page stays on the filament and
a message offers **View the measurement**.

### Measurements

On the left, all saved measurements, newest at the top. On the right, the
chosen measurement: the result in large type, the main chart, then
**Technical details**, folded.

**Filters**, above the list: the kind (**All**, **PA**, **Flow**,
**Retraction**, with their count) and, when there are several, the
filament. The browser remembers them.

**Pressure advance:**
* the K, **reliable** or **to check** with how many estimators agree
  (within 1.5 K steps), where it comes from and the warnings (K at the edge
  of the range, estimators that disagree);
* the 90 % interval of the exponential estimator and, for a search, how many
  K were measured out of the grid;
* the **median cycle**, with a slider to go through the K values (starting
  on the K kept) and the "all K" box to show them all in grey;
* **Re-analyse** runs the analysis again on the saved capture (see
  [K validated on a print and calibration](#k-validated-on-a-print-and-calibration));
* in the details: the six estimators, each with an **apply** button, their
  curves and the per-K table.

**Max flow:**
* the recommended flow, the limit and the sign that gave it, the force
  against flow with the low-flow curve;
* in the details: the limit signs, the standard deviation, the temperature
  and the heater power, the full capture and the per-step table.

**Temperatures** (an `INDX_FLOW_TEMPS` series):
* the three proposals (**Max flow**, **Balance**, **Quality**), with their
  flow, their outer walls and why they were picked. The one in the profile
  is outlined; the others have a **Put into the profile** button;
* the force against flow, one curve per temperature, and the table of
  temperatures, with **view** to open each one's measurement;
* in the details: the recommended flow against temperature (with the heater
  cuts), the standard deviation, the heater power, the nozzle's offset from
  its target and the notes of each temperature.

A filament's **Choose the temperature** step has a **View the series and its
proposals** button.

**Retraction:**
* the recommended retraction, the flow and speed of the measurement, the
  pressure left against the length (right after the stop and at the end of
  the pause);
* in the details: the recovery after the retraction and the per-length
  table.

**Everywhere:**
* on hover, a tooltip gives the values;
* a click on a legend series hides it;
* **compare**: tick one or two other measurements of the same kind to
  overlay their curves (two filaments, two temperatures…);
* buttons: apply the K, **put into the profile** (replaces the profile's
  value with this measurement's), download the HTML report or the CSV,
  delete the measurement.

**Free measurement** starts a measurement outside a filament's steps, for a
trial or a filament without a profile: **Temperatures**
(`INDX_FLOW_TEMPS`), **Max flow**, **PA**, **Retraction**
(`INDX_RETRACT_TEST`) or **Flow ratio** (the preparation of the
[printed test](#printed-flow-ratio-test-indx_flow_ratio_test)):
* **Filament**: the field offers the profiles and the INDX presets. Empty,
  it is the loaded filament. A line tells which filament and temperature
  the measurement will use, and what its profile already holds. The **Save to
  the filament profile** box is ticked by default.
* Empty fields take the defaults, shown in grey (those of the INDX Suite or
  of `[indx_auto_pa]`).
* **Continue** shows the exact command before starting; at the end, the
  page opens the new measurement (for a temperature test: the series
  report).

The buttons that start something are greyed out while a measurement or a
print is running.

### Printer

What is calibrated on the printer and what is missing, one card per part.
Nothing is measured to show it: the page reads what Klipper and the INDX
Suite already know. **Refresh** reads everything again, and has the INDX
Suite recompute its setup state (`INDX_STATUS QUIET=1`, which moves
nothing). The menu shows how many calibrations are to do.

| Part | Where it comes from | What counts as done |
|---|---|---|
| INDX setup | `_INDX_STATE` of the INDX Suite | each setup step; **Resume the setup** runs `INDX_SETUP` at the next step. The bed soak time (INDX's optional step) is marked optional |
| Scanner | `[probe_eddy_current]` in the config | coil drive current (`reg_drive_current` other than 0), height calibration (`calibrate`), twist map (`[axis_twist_compensation <scanner>]` measured), print-start mesh with the scanner (`INDX_PRINT_SETUP MESH=scanner`, optional) |
| Motion | `[input_shaper]`, `[skew_correction]`, `bed_mesh`, `phase_correction` | input shaper frequencies saved; skew profiles (optional); saved meshes (for information); with [klipper-phase-correction](https://github.com/tetsu97/klipper-phase-correction): profile measured, up to date with the driver settings, enabled and applied to each motor; stepper drivers (`tmc…`): type, current, stealthChop, tuned or not by [klipper_tmc_autotune](https://github.com/andrewmcgr/klipper_tmc_autotune) (`autotune_tmc`), and their temperature when the driver reports it (TMC2240, TMC5160), to do from 100 °C; `max_velocity` and `max_accel`, with a **Measure** button when [klipper_auto_speed](https://github.com/Anonoei/klipper_auto_speed) is installed (`AUTO_SPEED`) or **Test** when the `TEST_SPEED` macro of [Ellis' guide](https://ellis3dp.com/Print-Tuning-Guide/articles/determining_max_speeds_accels.html) is; the vibrations against speed with [Shake&Tune](https://github.com/Frix-x/klippain-shaketune) (`CREATE_VIBRATIONS_PROFILE`). These tools are installed separately: the page only says whether they are there and runs them |
| Chamber and fans | `[indx_chamber_soak]`, `[fan]`, `[indx_heatsink_speed]` | for information: the chamber temperature and its sensor, the part fan's `min_power` or `off_below` (used by the Orca export), the heatsink fan speed |

A button runs the missing command (scanner calibration,
`SHAPER_CALIBRATE`, twist map...), after a confirmation that shows it.
These commands move or heat the printer and some ask questions in
Mainsail: follow them in its console.

When values wait for `SAVE_CONFIG`, a banner says so, with the button
(Klipper restarts).

The filaments are no longer here: each has its page in **Filaments**.

### Orca

* **Check Orca's settings**: the latest G-code files on the printer and the
  Orca profiles dropped from the computer, compared with the measurements
  (see [Checking Orca's settings](#checking-orcas-settings)). The **Auto PA
  profile** list forces the profile compared with.
* **Start and end G-code of the flow ratio test**: what the
  [printed test](#printed-flow-ratio-test-indx_flow_ratio_test) will use,
  and where it comes from (latest Orca file, pasted text, or options of
  `[indx_auto_pa]`). **Save** keeps what is pasted; **Use Orca's latest
  G-code again** forgets it. The page asks the printer with
  `INDX_FLOW_RATIO_TEST INFO=1`, which moves nothing.

### Settings

* **Language**: French or English (see [French or English](#french-or-english)).
* **Theme**: **Like Mainsail**, **Dark** or **Light** (see
  [Light or dark theme](#light-or-dark-theme)).
* **K calibration**: the K validated on prints, the difference with the
  measurement before and after calibration, the **On** / **Off** button and
  **Re-analyse every measurement** (see
  [K validated on a print and calibration](#k-validated-on-a-print-and-calibration)).
* **Measurements**: the defaults of `[indx_auto_pa]` (K range, search, flows,
  steps, margin...), used when a field is left empty. They are changed in
  `indx_auto_pa.cfg`, then when Klipper restarts.

### Light or dark theme

Three choices, in **Settings**:
* **Like Mainsail** (the default): the light or dark mode and the primary
  colour chosen in Mainsail's settings, which the page reads from
  Moonraker's database (`mainsail` / `uiSettings`). With nothing set in
  Mainsail: dark and blue, like Mainsail;
* **Dark** or **Light**, for this browser, whatever Mainsail uses.

The sun or moon button of the top bar switches straight from one to the
other. The choice is kept in the browser and applied before the page is
drawn.

Mainsail's primary colour is used for the accents (menu, tabs, curves); for
filled buttons and links, the page darkens or lightens it just enough for
the text to stay readable (a contrast of at least 4.5:1).

### How it works

Like the INDX Suite's, the page is served by Moonraker, at
`/server/indx_auto_pa/web/`. The standard nginx configs of Mainsail and
Fluidd already pass `/server/` to it: nginx does not need to be changed.

The Moonraker component (`moonraker_extras/indx_auto_pa.py`, loaded by the
`[indx_auto_pa]` section of `moonraker.conf`) only serves the files of the
`web/` folder. The page then only uses Moonraker's standard API:
* the websocket, to run the commands, follow Klipper's state and receive
  its messages;
* the file manager, to read and delete the results in
  `config/indx_auto_pa/`, upload there the Orca profiles to compare and the
  file that skips the chamber soak, and list the G-code files.

No external library: it works without Internet access, except the brand
search (the Open Filament Database, read by the browser).

### French or English

The interface and the console messages are in French by default. The
**EN** button of the top bar (or **Settings**, **Language**) switches the page to English (it becomes
**FR** to switch back):

* the choice is kept in the browser;
* it is sent to the printer (`INDX_AUTO_PA_LANGUAGE`), so the console
  messages, the HTML reports and the messages of the plugins
  (`INDX_CHAMBER_SOAK`, `INDX_EDDY_CHECK`, `SET_INDX_HEATSINK_SPEED`) switch
  to English too;
* a browser that has not chosen yet takes the printer's language.

Without the page:

```
INDX_AUTO_PA_LANGUAGE LANG=en     # messages in English
INDX_AUTO_PA_LANGUAGE LANG=fr     # back to French
INDX_AUTO_PA_LANGUAGE             # current language
```

The choice is saved in `config/indx_auto_pa/settings.json` and kept after
a restart. Without that file, the `language:` option of `[indx_auto_pa]`
decides (`fr` by default). To have English from the first start:

```ini
[indx_auto_pa]
language: en
```

The names of the commands and of their parameters do not change. A
measurement made in French keeps its French notes in its HTML report; the
page translates those it recognises.

The English texts are in `web/i18n_en.js`: a single list "French text →
English text", read by the page and by the plugins. To fix a translation,
change the English value; the `tests/test_i18n.py` test checks that every
text of the code is there, with the same `%s` / `%d` in the same order.

## With the INDX Suite

With the full install of the INDX Suite, add
`[include indx_auto_pa_suite.cfg]`. The module is then declared as an INDX
extension:

* it shows in `INDX_STATUS` and in the support log;
* its main settings are in the Suite's interface, under Settings,
  Extensions, **Auto PA**:

| setting | default |
|---|---|
| highest K of the PA sweep | 0.08 |
| K step | 0.005 |
| cycles per K | 8 |
| load cell filter delay | 3 ms |
| highest flow of the max flow test | 35 mm³/s |
| flow step | 1.5 mm³/s |
| margin taken off the max flow | 15 % |
| part fan during the flow test | 0 % |

The values set there come before those of `[indx_auto_pa]`, and a
parameter typed in the command comes before both. They are kept by the
Suite, like its own settings.

The chamber soak plugs into the Suite's print start with
`INDX_PRINT_SETUP BEFORE_HOME=INDX_CHAMBER_SOAK` (see
[Chamber soak](#chamber-soak-indx_chamber_soak)).

---

**Part 5: Tools for the INDX head**

---

## Tool fan (indx_heatsink_speed)

### What Kalico does

The fan that cools the tool heatsink has no section in `printer.cfg`. The
INDX module of Kalico creates and drives it itself
(`klippy/extras/indx/heatsink_fan.py`), and Mainsail shows it as "Indx
Heatsink". It runs **at 100 %** as soon as:

* a heater of the INDX board has a target, even a low one;
* or the nozzle is at **40 °C** or more;
* or a motor of the INDX board, the extruder's, is enabled, even with a
  cold nozzle. `M84` stops it.

The speed and threshold are hard-coded in Kalico: no option changes them.
The `indx_heatsink_speed` plugin makes them adjustable without modifying
Kalico.

### Enabling the plugin

`install.sh` sets it up and copies `indx_heatsink_speed.cfg` to
`~/printer_data/config/`. In `printer.cfg`:

```ini
[include indx_heatsink_speed.cfg]
```

then `RESTART`. The file holds:

```ini
[indx_heatsink_speed]
speed: 0.7
#min_speed: 0.4
#on_temp: 40
```

If `SET_INDX_HEATSINK_SPEED` answers "Unknown command", see [Unknown
command](#unknown-command).

### Lowering the speed

`speed:` caps the speed when the fan runs (1.0 = 100 %). To try it without
restarting:

```
SET_INDX_HEATSINK_SPEED SPEED=0.6
```

The command applies at once and shows the RPM. Without a parameter, it
just shows the state. The value holds until the next restart: put the one
you keep in `speed:`.

The floor is 0.4 (`min_speed`): under 1000 RPM for 5 s, Kalico believes
the fan is stuck and stops the printer. At full speed, the INDX fan runs
above 19,000 RPM, which leaves margin.

### Changing the temperature threshold

`on_temp:` (25 to 60 °C) replaces the 40 °C threshold: the fan starts when
the nozzle reaches it, and stops when it falls back under it. It mostly
affects the cool-down after a print.

```ini
[indx_heatsink_speed]
speed: 0.7
on_temp: 45
```

With `on_temp:` in the config, `SET_INDX_HEATSINK_SPEED ON_TEMP=50` tries
it live. Without `on_temp:`, Kalico's own check runs, at 40 °C, and
`ON_TEMP=` is refused.

### What does not change

* A heater target or the enabled extruder motor always switch the fan on,
  as in Kalico.
* It goes back to 100 % if Klipper stops (shutdown speed set on the
  board).
* Kalico's stuck-fan detection stays active.

With `on_temp:`, the plugin runs Kalico's check itself, with the same
rules and this threshold.

### Precautions

* **Heat creep**: less air on the heatsink means more risk of clogs,
  especially with PLA in a warm enclosure. Lower the speed in steps of
  0.1, and validate each step with a long print (over an hour). The signs:
  under-extrusion that appears after a while, a clicking extruder,
  filament hard to pull out.
* **High threshold**: above 40 °C, the nozzle heat creeps up into the
  heatsink after a print stops. With PLA loaded, stay around 45–50 °C at
  most.
* **Kalico updates**: the plugin relies on the internals of the INDX
  module. After a Kalico update, check the RPM in Mainsail. If the module
  changed, either `RESTART` shows an error that says so, or the cap no
  longer applies. In both cases, remove the include.

### Head board protection

This fan also cools the Smart Head board. Kalico stops the printer when
the board goes above 100 °C:

```
MCU 'indxmcu' shutdown: ADC out of range
Sensor 'temperature_sensor indx_board' temperature 100.009 not in range -273.150:100.000
```

A capped fan, in a hot enclosure (ABS, bed at 110 °C), can lead there. The
plugin therefore watches the board: at `board_temp` (70 °C by default), it
lifts the cap and sets the fan to 100 %, even when Kalico has stopped it
(head at rest in a hot enclosure), until the board is back 5 °C lower. The
console says so, and `SET_INDX_HEATSINK_SPEED` without a parameter gives
the board temperature. `board_temp: 0` disables the protection.

---

## Checking the scanner (indx_eddy_check)

### When to use it

`PROBE_EDDY_CURRENT_CALIBRATE` reads the scanner every 0.04 mm, from 0 to
4 mm above the accepted height. The frequency must rise at each step
towards the bed. Otherwise Kalico stops with "Failed calibration -
frequency not increasing each step", without saying where.

`INDX_EDDY_CHECK` makes the same moves and readings, from the height you
choose and with nothing to accept. It says at which heights the frequency
does not rise, and the likely reason.

### Running the check

Enable the plugin in `printer.cfg` (`install.sh` creates the link), then
restart Klipper:

```ini
[indx_eddy_check]
```

Cold nozzle, target at 0 (induction heating disturbs the scanner):

```
G28
INDX_EDDY_CHECK CHIP=scanner
```

| Parameter | Role | Default |
|---|---|---|
| `CHIP=` | the scanner, as in `[probe_eddy_current <name>]` | `scanner` |
| `X=` `Y=` | the point read: the head moves so that the **scanner**, not the nozzle, is above it | 175, 175 |
| `START=` | nozzle height at the lowest step, above the Z0 of `G28` | 0.3 mm |
| `SPEED=` | speed of the Z moves (mm/s) | 5 |

The nozzle is next to the scanner: keep `START` above 0 so that it does not
touch the bed. The check lasts about 2 min.

### Reading the result

The console gives the noise per step, the frequency and its change per
step at a few heights, the failing steps and a diagnosis:

| Failing steps | Likely cause |
|---|---|
| none | the scanner responds well. If the calibration still fails, the nozzle touches the bed at its first steps: accept higher, with thick paper (Z zero comes from the load cell) |
| all at the bottom | the nozzle touches or rubs the bed: run again with a higher `START` |
| one or two steps, with a signal that changes much more than the noise around | the reading jumped at once: a passing disturbance. Run again: if the failing steps move to other heights, it is interference over time (bed heater, fan, motor); if they stay at the same height, it is mechanical |
| all at the top, with a signal that changes less than the noise | far from the bed, the signal is too weak at this distance |
| spread everywhere | noisy measurement: nozzle heater active, fans or motors near the cable, cable or connector |
| heights without readings | the scanner no longer sends data: cable, connector |

Each step is written to `config/indx_auto_pa/eddy_check_<chip>_<date>.csv`
(height, number of readings, frequency, noise, change, failure).

### Calibrating the scanner with it (SAVE=1)

When a passing disturbance spoils a step now and then,
`PROBE_EDDY_CURRENT_CALIBRATE` fails nearly every time: it needs 101 steps
without a hitch. `SAVE=1` calibrates in its place from the same readings:

```
G28
INDX_EDDY_CHECK CHIP=scanner SAVE=1 X=<probe_x> Y=<probe_y>
SAVE_CONFIG
```

* A failing step is read again, with the one above it (one of the two
  jumped), up to `RETRIES=` times (3). When every step rises, the table is
  applied at once and set for `SAVE_CONFIG`, in Kalico's format
  (`calibrate` of `[probe_eddy_current <chip>]`).
* The table heights count from the Z0 of `G28`, the load cell's: no paper
  to slide. Put the scanner above the point where `G28` probes Z
  (`probe_x`, `probe_y` of `indx.cfg`, otherwise the bed centre) so that
  this Z0 is measured at the same place.
* `START=` (0.2 mm by default with `SAVE=1`, 0.5 at most) is the bottom of
  the table. It covers `START` to `START` + 4 mm: the probing height
  (`z_offset`) and the scan height (`horizontal_move_z`) must be inside.
* If steps still fail, nothing is saved.

---

## Chamber soak (indx_chamber_soak)

### Why wait for the chamber

ABS, ASA, PC and PA bond well between layers when the air around the part
is warm (45 to 55 °C). A fixed preheat time is too short on a cold day and
too long on a warm one. `INDX_CHAMBER_SOAK` waits until a sensor in the
enclosure reaches the material's temperature.

It is a wait on top of the INDX Suite's bed soak (`SOAK=`), which serves
another purpose: letting the bed finish expanding before Z homing. The two
follow each other: bed hot, bed soak time, then the chamber.

### Wiring the sensor

Any sensor that Klipper reads as a `[temperature_sensor]`: a 100K
thermistor on a free input of the mainboard, an I2C sensor (BME280,
AHT10...), or a DS18B20 on the host. On a Manta M8P V2 with an INDX head,
the TH0 input is free (the nozzle is read by the head):

```
[temperature_sensor chamber]
sensor_type: Generic 3950      # or ATC Semitec 104GT-2: the one of your thermistor
sensor_pin: PB0                # TH0 of the Manta M8P V2 (check BTT's pinout)
min_temp: 0
max_temp: 100
```

With a DS18B20 (1-wire), Klipper reads it only from the host MCU (the Pi
or CM4, with the `w1-gpio` overlay): `sensor_type: DS18B20`,
`serial_no: 28-…` (from `ls /sys/bus/w1/devices/`), `sensor_mcu: host`. Power
it from 3.3 V, not 5 V, when it is wired to the CM4's GPIO.

Place it at mid-height, away from the bed, the part fan's airflow and the
filter outlet, without touching a wall: it must read the air around the
part.

### Enabling the wait

In `printer.cfg`:

```
[include indx_chamber_soak.cfg]
```

(`install.sh` copies this file to the config folder; its
`[indx_chamber_soak]` section gives the sensor, the temperatures per
material, the time limit and the rest.) Then, once, in the console, so that
the INDX Suite's print start calls it before homing:

```
INDX_PRINT_SETUP BEFORE_HOME=INDX_CHAMBER_SOAK
```

The material is the one the INDX recorded for the tool on the head. By
default: ABS, ASA, PA and HIPS 45 °C, PC 50 °C; `ABS_CF` takes ABS's. A
material without a temperature (PLA, PETG...) does not wait. By hand:

```
INDX_CHAMBER_SOAK                          # material of the tool on the head
INDX_CHAMBER_SOAK MATERIAL=ASA TARGET=50 TIMEOUT=45 FAN=30
```

The bed must be heating: it is what heats the enclosure. With the bed off,
the command says so. `FAN=` runs the part fan during the wait to stir the
air.

With the wait on the sensor, remove `SOAK=` from the slicer's start
G-code: the bed goes back to the time measured by `INDX_CAL_SOAK`.

### What ends the wait

| end | when | the print |
|---|---|---|
| reached | the sensor reaches the material's temperature | starts |
| plateau | the chamber gains less than `plateau` °C (0.3) in `plateau_time` minutes (5): it will not get warmer with this bed and this room | starts, with a message |
| limit | `timeout` minutes (30) | starts (`on_timeout: continue`) or stops with an error (`on_timeout: stop`) |
| skipped | **Passer l'attente** button of the Auto PA page | starts |
| cancelled | print cancelled from Mainsail | stops |

Every minute, the console gives the temperature, the rise in °C/min and
the estimated time left. The Auto PA page shows the chamber temperature in
its band and, during the wait, its progress and the button to skip it. A
typed command would wait for the print start to finish: the button writes
a file (`config/indx_auto_pa/chamber_skip`) that the wait watches.

---

**Part 6: Reference**

---

## Reference

### Commands

| command | role |
|---|---|
| `INDX_AUTO_PA` | measures pressure advance ([parameters](#indx_auto_pa-parameters)) |
| `INDX_AUTO_PA_APPLY [K=]` | applies the last measured K, or the one given, with `SET_PRESSURE_ADVANCE` |
| `INDX_AUTO_PA_RESULT` | shows the last results (PA and max flow) |
| `INDX_MAX_FLOW` | measures the max volumetric flow ([parameters](#indx_max_flow-parameters)) |
| `INDX_AUTO_PA_USE [NAME=] [QUIET=1]` | applies the K of the loaded filament's profile, or of `NAME=` ([details](#applying-a-profiles-k)) |
| `INDX_AUTO_PA_CALIBRATE [ENABLE=0\|1]` | calibration of the measured K on the K validated on prints ([details](#k-validated-on-a-print-and-calibration)) |
| `INDX_AUTO_PA_REANALYSE ID=\|ALL=1 [PROFILES=1]` | runs the analysis of saved measurements again, without extruding ([details](#k-validated-on-a-print-and-calibration)) |
| `INDX_PA_MODEL [FLOWS=] ...` | K at several flows, for Orca's adaptive pressure advance ([details](#pa-against-flow-indx_pa_model)) |
| `INDX_AUTO_PA_PROFILE [NAME=] [K=] [KNOWN_K=] [MAX_FLOW=] [FLOW_RATIO=] [RETRACT=] [RETRACT_SPEED=] [TEMP=] [MATERIAL=] [NOZZLE=] [NOTE=] [BRAND=] [PRODUCT=] [TEMP_MIN=] [TEMP_MAX=] [BED_MIN=] [BED_MAX=] [DENSITY=] [OFD=] [ORCA=] [CLEAR=] [DELETE=1]` | lists, creates, edits or deletes a profile ([details](#managing-profiles), [brand](#filament-brand-open-filament-database)) |
| `INDX_AUTO_PA_CHECK [FILE=] [FILAMENT=] [QUIET=1] [STOP=1]` | compares Orca's settings of a G-code or an Orca profile with the measurements ([details](#checking-orcas-settings)) |
| `INDX_FLOW_TEMPS [TEMPS=] [TARGET=] [APPLY=] [PA=1] ...` | max flow at several temperatures, one report for the series and three proposals ([details](#testing-temperatures-indx_flow_temps)) |
| `INDX_FILAMENT_HEAT [FILAMENT=] [TEMP=] [RESTORE=1]` | measures the heat the loaded filament takes, for Kalico's heater model, or puts the profile's back ([details](#filament-heat-indx_filament_heat)) |
| `INDX_FLOW_TEMPS_USE ID= TEMP=` | puts a temperature from a series into the profile, with its max flow |
| `INDX_RETRACT_TEST [LENGTHS=] [SPEED=] [FLOW=] [THRESHOLD=] ...` | the retraction that relieves the pressure in the nozzle ([details](#measuring-retraction-indx_retract_test)) |
| `INDX_EDDY_CHECK [CHIP=] [X=] [Y=] [START=] [SPEED=] [SAVE=1] [RETRIES=]` | says why the scanner calibration fails; with `SAVE=1`, does it, reading spoiled steps again ([details](#checking-the-scanner-indx_eddy_check)), with `[indx_eddy_check]` |
| `INDX_CHAMBER_SOAK [MATERIAL=] [TARGET=] [TIMEOUT=] [FAN=]` | waits until the chamber reaches the material's temperature ([details](#chamber-soak-indx_chamber_soak)), with `[indx_chamber_soak]` |
| `SET_INDX_HEATSINK_SPEED [SPEED=] [ON_TEMP=]` | tool fan, until the next restart ([details](#tool-fan-indx_heatsink_speed)) |
| `INDX_FLOW_RATIO_TEST [FILAMENT=] [TEMP=] [BED=] [CENTER=] [STEP=] [COUNT=] [FROM=] [PRINT=1] [PICK=]` | prepares the flow ratio test to print, or saves the block picked ([details](#printed-flow-ratio-test-indx_flow_ratio_test)) |
| `INDX_AUTO_PA_LANGUAGE [LANG=fr\|en]` | language of the console messages and reports ([details](#french-or-english)) |

Macros of `indx_auto_pa.cfg`, shown in Mainsail's macro panel: `AUTO_PA`
(= `INDX_AUTO_PA`) and `MAX_FLOW` (= `INDX_MAX_FLOW`), with the same
parameters.

The console messages are in French by default; `INDX_AUTO_PA_LANGUAGE
LANG=en`, the `language:` option or the page's **EN** button switch them to
English.

### Section [indx_auto_pa]

All options are optional. The values shown are the defaults.

**Pressure advance**

| option | default | role |
|---|---|---|
| `vfr` | 19.24 | fast flow (mm³/s) |
| `vfr_low` | 1.92 | slow flow (mm³/s) |
| `tslow` / `tfast` | 1.0 / 0.25 | length of a slow / fast step (s) |
| `cycles` | 8 | slow/fast cycles per K value |
| `kstart` / `kend` / `kstep` | 0.0 / 0.08 / 0.005 | K range |
| `k_floor` | 0.001 | minimum K during the sweep (never 0) |
| `warmup` | 4 | first slow step, in steps |
| `maxfilament` | 600 | refuses a longer measurement (mm of filament) |
| `wobble` | auto | XY move per segment (mm). `auto`: the smallest that `max_extrude_cross_section` accepts |
| `wobble_axis` | Y | wobble axis (X or Y) |
| `accel` | 1000 | acceleration during the measurement (mm/s²) |
| `apply` | True | apply the result |
| `fan_off` | True | switch the part fan off during the measurement |
| `sensor_delay` | 0.003 | load cell filter delay (s) |
| `estimator` | median | `median`, `bd`, `fall`, `segments`, `integral`, `phase` or `exp` |
| `mode` | secant | `secant`: K search; `grid`: the whole range |

**Max flow**

| option | default | role |
|---|---|---|
| `flow_min` / `flow_max` / `flow_step` | 5 / 35 / 1.5 | flow steps (mm³/s) |
| `flow_dwell` | 2.0 | length of a step (s) |
| `flow_settle` | 0.5 | part of the start of a step that is ignored |
| `flow_warmup` | 3.0 | extrusion at the lowest flow before measuring (s) |
| `flow_derate` | 0.15 | margin taken off the limit |
| `flow_temp_drop` | 3.0 | nozzle this many °C under its target: heater sign |
| `flow_abort_drop` | 15.0 | nozzle this many °C under its target: the test stops |

**Common**

| option | default | role |
|---|---|---|
| `park_x` / `park_y` | bed centre | position of the measurement |
| `park_z` | 50 | height of the measurement (mm) |
| `temps_spacing` | 40 | `INDX_FLOW_TEMPS`: distance (mm) between the spots of each temperature; 0: same spot |
| `cool_down` | all | heating switched off at the end of each measurement (`INDX_AUTO_PA`, `INDX_MAX_FLOW`, `INDX_FLOW_TEMPS`, `INDX_RETRACT_TEST`, `INDX_PA_MODEL`, `INDX_FILAMENT_HEAT`), an error included, never during a print (paused included): `all` nozzle and bed, `nozzle` nozzle only, `none` nothing. `COOL=` on the command (`COOL=0` keeps everything hot). An `INDX_FLOW_TEMPS` series only switches off at its end; the printed flow ratio test ends with `TURN_OFF_HEATERS` |
| `results_dir` | `~/printer_data/config/indx_auto_pa` | results folder. The interface only sees it inside the config folder |
| `keep_results` | 10 | number of results kept, PA and max flow together |
| `flow_test_start` / `flow_test_end` | – | start and end G-code of the flow ratio test, with Orca's variables. Empty: those pasted in the page, else those of the newest Orca G-code ([details](#printed-flow-ratio-test-indx_flow_ratio_test)) |
| `language` | fr | language of the messages and reports, `fr` or `en`. The page's button and `INDX_AUTO_PA_LANGUAGE` come first ([details](#french-or-english)) |

### Section [indx_heatsink_speed]

| option | default | role |
|---|---|---|
| `speed` | 1.0 | maximum speed of the tool fan (0.4 to 1.0) |
| `min_speed` | 0.4 | floor of `speed` and `SPEED=` (0.2 to 1.0) |
| `on_temp` | – (Kalico: 40) | start threshold, 25 to 60 °C |
| `board_temp` | 70 | head board temperature at which the fan goes to 100 % despite the cap (40 to 95 °C, 0: never) |

### Section [indx_chamber_soak]

| option | default | role |
|---|---|---|
| `sensor` | – (required) | the Klipper object of the sensor, for example `temperature_sensor chamber` |
| `targets` | `ABS:45, ASA:45, PC:50, PA:45, HIPS:45` | chamber temperature per INDX material (`ABS_CF` takes `ABS`'s) |
| `timeout` | 30 | maximum wait in minutes (0: none) |
| `on_timeout` | `continue` | `continue` or `stop` (the print start stops with an error) |
| `plateau`, `plateau_time` | 0.3, 5 | the wait ends if the chamber gains less than `plateau` °C in `plateau_time` minutes |
| `fan` | 0 | part fan during the wait (%) |

### Order of precedence

For a measurement value, from strongest to weakest:

1. the command parameter (`KEND=0.1`), or the field filled in the
   interface;
2. the INDX Suite setting (Settings, Extensions, Auto PA), with
   `indx_auto_pa_suite.cfg`;
3. the `[indx_auto_pa]` option;
4. the module's default value.

### Moonraker

| `moonraker.conf` section | role |
|---|---|
| `[indx_auto_pa]` | loads the component that serves the interface. Option: `web_path` (by default the repository's `web/` folder) |
| `[update_manager indx_auto_pa]` | updates from Mainsail |

### State readable in macros

`printer.indx_auto_pa`:

| field | content |
|---|---|
| `last` | last PA: `k_opt`, `estimates`, `filament`, `temp`, `tool`, `applied`, `notes`… |
| `last_flow` | last max flow: `max_flow`, `limit_flow`, `limit_source`, `above_range`, `markers`… |
| `last_temps`, `last_retract` | last `INDX_FLOW_TEMPS` (temperatures, flows, choice) and `INDX_RETRACT_TEST` |
| `flow_info` | answer of `INDX_FLOW_RATIO_TEST INFO=1`: `start`, `end`, `start_source`, `end_source` (`option`, `pasted` or the G-code's name), `pasted` |
| `last_check` | last `INDX_AUTO_PA_CHECK`: `file`, `orca_profile`, `profile`, `rows` (`key`, `orca`, `measured`, `state`, `advice`), `differences` |
| `activity` | `state` (`idle`, `homing`, `heating`, `sweep`, `flow`, `analysis`…), `eta_s`, `elapsed_s` |
| `defaults` | values used when a parameter is missing |
| `has_load_cell` | load cell found |
| `results_path` | results folder, relative to the config folder |
| `language` | language of the messages: `fr` or `en` |
| `profiles` | the profiles, by name: `material`, `temp`, `nozzle`, `note`, `pa` (`k`, `temp`, `nozzle`, `date`, `source`…), `flow` (`max_flow`, `limit`, `temp`, `nozzle`…), `temps`, `retract` (`length`, `speed`…), `flow_ratio` (`value`, `source`: `manuel` or `test`, `block`), `flow_test` (`file`, `ratios`, `blocks`, `temp`, `bed`, `start`, `picked`…), `brand` (`brand`, `product`, `temp_min`, `temp_max`, `bed_min`, `bed_max`, `density`, `ofd`, `orca`) |
| `loaded` | the filament loaded in the tool on the head, according to the INDX: `tool`, `material`, `temp`, `nozzle`, `name` |
| `presets` | the INDX presets: name and temperature |

`printer.indx_heatsink_speed`: `speed`, `min_speed`, `on_temp`, `fans`,
`board_temp`, `boosted`.

`printer.indx_chamber_soak`: `active`, `temperature_now`, `targets`,
`last` (`material`, `target`, `start`, `end`, `minutes`, `result`) and,
during the wait, `material`, `target`, `temperature`, `rate`, `eta_min`,
`elapsed_min`.

Example, in a macro:

```
{% set k = printer.indx_auto_pa.last.k_opt %}
{% if k %}RESPOND MSG="Last measured K: {k}"{% endif %}
{% set p = printer.indx_auto_pa.profiles["PLA"] %}
{% if p and p.flow %}RESPOND MSG="PLA max flow: {p.flow.max_flow} mm3/s"{% endif %}
```

---

## Results and files

### Where the results are

In `~/printer_data/config/indx_auto_pa/`, so also visible in Mainsail's
*Machine* tab. The easiest is to browse them in the **Measurements** page of the
[web interface](#web-interface).

The last 10 results are kept, PA and max flow together (`keep_results`).

### Files of a measurement

The name holds the filament, the temperature and the date:
`PLA_215C_20261211-162242` for a PA, `flow_PETG_230C_20261211-164415` for
a max flow.

| file | content |
|---|---|
| `.html` | standalone report with its charts, readable in a browser |
| `.csv` | measurements per K (PA) or per step (max flow), separated by `;` |
| `.json` | summary, measurement settings and curves, read by the interface |
| `.npz` | raw load cell capture (numpy), to re-analyse |

The other commands also write their measurements in this folder:
`retract_<filament>_<T>C_<date>` (`.json`, `.csv`, `.npz`) for retraction,
`temps_<filament>_<date>` (`.json`, `.csv`, `.html`) for an `INDX_FLOW_TEMPS`
series, `eddy_check_<date>.csv` for the scanner. The `orca/` subfolder keeps the
Orca profiles dropped in the interface to be compared; `orca_start.gcode`
and `orca_end.gcode`, the start and end pasted for the flow ratio test. The
test itself is in the G-code folder: `indx_flow_ratio_<filament>.gcode`.

`profiles.json`, in the same folder, holds the [filament
profiles](#filament-profiles). It is never deleted with old measurements.
If it becomes unreadable, it is set aside as `profiles.json.bad` and the
profiles start from scratch.

### Reading a pressure advance result

* **K at the edge of the range** (ATTENTION message): the real K may be
  outside. Run again with the proposed range.
* **Large spread between estimators** (more than 3 K steps): look at the
  median cycle and the curves. Possible causes: signal too weak, cables
  pulling on the head, filament touching the bed.
* **Weak signal** (less than ~100 g between slow and fast flow): raise
  `VFR`.
* **Median cycle**: at the right K, the force follows the square wave.
  Lower, it lags. Higher, it spikes at the start and dips at the stop.

### Reading a max flow result

* **Force against flow**: as long as the points follow the low-flow curve,
  the hotend keeps up. The limit is where they break away upwards.
* **Standard deviation**: a clear rise before the break is often the first
  sign.
* **Temperature and heater**: a nozzle falling under its target, or a
  heater at 100 %, means the heater no longer keeps up.
* **"gap to the heater model (Kalico)"**: from the power it gives, the fan
  and the filament (density, heat capacity), Kalico works out the
  temperature the nozzle should have. The test extrudes a lot of filament
  in the air: if the model underestimates the heat it carries away, it
  expects the nozzle much hotter than it is, while it holds its target. At
  a gap of 40 °C the INDX Suite heat watch sets the target to 0; at 50 °C
  (`max_model_error`) Kalico shuts the printer down. The test follows that
  gap before each step and stops first: at 35 °C, or when the next step
  could reach 38 °C at the rate the gap is rising. The last measured step
  becomes the limit (sign **gap to the heater model**): it holds for prints
  too, where the heat watch would pause the print. To push it back, measure
  the filament: `INDX_FILAMENT_HEAT FILAMENT=<name> TEMP=<°C>` (its heat capacity, saved
  for the tool), then measure again. Each step's gap is in the report, the
  per-step table and the `.csv` (`model_gap_c`). Without the INDX heater
  model (another head, model not measured yet), nothing changes.
* **"heater cut out"**: the power drops to 0 while the nozzle
  is under its target. The heater is not at its limit, it stopped: the
  INDX Suite heat watch (see just above), a macro that set the target back
  to 0... Look in `klippy.log` at the time of the measurement (`INDX heat
  watch`). The following steps do not count.
* **"Surtension de sa bobine de chauffe" (coil overvoltage)**: at each
  temperature report, the INDX head sends a coil overvoltage flag that
  Kalico does not use. The test watches it and says when it changes. The
  coil cuts out when it no longer "sees" the nozzle as usual (the coil
  settings call it "target removed"): a nozzle moving in the head, for
  example a tool pulled out of its seat by the extrusion force. The
  changes are also logged in `klippy.log` (`INDX coil overvoltage flag`)
  and in the `.json` (`overvoltage_events`).
* **"Aucune limite atteinte" (no limit reached)**: run again with a higher
  MAX.

### Re-analysing a capture

On the printer, `INDX_AUTO_PA_REANALYSE ID=<measurement>` (or **Re-analyse**
in the interface) runs the analysis again with the measurement's settings
(see [K validated on a print and calibration](#k-validated-on-a-print-and-calibration)).

`scripts/replay.py` redoes the analysis of a saved measurement on a PC,
for example with another sensor delay, another estimator or another
margin, and writes a new HTML report. It needs the measurement's `.json`
and `.npz`, side by side.

```bash
pip install numpy
python3 scripts/replay.py PLA_215C_20261211-162242.json --sensor-delay 0.002
python3 scripts/replay.py PLA_215C_20261211-162242.json --estimator fall
python3 scripts/replay.py flow_PETG_230C_20261211-164415.json --derate 0.10
```

---

**Part 7: Troubleshooting and development**

---

## Troubleshooting

### Unknown command

Klipper did not load the command's section. If the section were in the
config but its module were missing, Klipper would refuse to start
altogether. Check in this order:

1. the code is up to date and installed:
   `cd ~/INDX_auto_PA && git pull && ./install.sh`;
2. the link exists: `ls -l ~/klipper/klippy/plugins/` must show
   `indx_auto_pa`, `indx_heatsink_speed.py`, `indx_eddy_check.py` and
   `indx_chamber_soak.py`;
3. the include is in `printer.cfg`, and not commented out:
   `indx_auto_pa.cfg` for the `INDX_AUTO_PA...`, `INDX_MAX_FLOW`,
   `INDX_FLOW_TEMPS` and `INDX_RETRACT_TEST` commands,
   `indx_heatsink_speed.cfg` for `SET_INDX_HEATSINK_SPEED`,
   `indx_chamber_soak.cfg` for `INDX_CHAMBER_SOAK`, the `[indx_eddy_check]`
   section for `INDX_EDDY_CHECK`;
4. Klipper restarted (`RESTART`) after the include was added.

### The interface shows a 404 error

A 404 from Moonraker (`"code":404,"message":"Not Found"`) means the page is
not registered with it:

1. restart Moonraker: `sudo systemctl restart moonraker`. `RESTART` only
   restarts Klipper;
2. `ls -l ~/moonraker/moonraker/components/indx_auto_pa.py` must show a
   link to the repository (otherwise run `./install.sh` again);
3. `grep -n "indx_auto_pa" ~/printer_data/config/moonraker.conf` must find
   an `[indx_auto_pa]` line on its own;
4. `grep -n "indx_auto_pa" ~/printer_data/logs/moonraker.log | tail -20`
   must show `indx_auto_pa: interface at /server/indx_auto_pa/web/`. An
   `Unable to load component` or `could not serve the interface` is
   followed by the reason.

### Klipper no longer starts after installing

* **`Section 'indx_extension indx_auto_pa' is not a valid config section`**:
  `indx_auto_pa_suite.cfg` is included without the INDX Suite. Remove its
  include.
* **`Error loading template 'gcode_macro _INDX_AUTO_PA:gcode'`**: old
  version of `indx_auto_pa_suite.cfg` (before 11 December 2026). `git pull`
  then `./install.sh`, which replaces it, then `RESTART`.
* **`Option '…' is not valid in section 'indx_auto_pa'`**: a misspelled
  option. Compare with the [[indx_auto_pa] section](#section-indx_auto_pa).
* Meanwhile, removing the faulty include is enough for Klipper to start
  again.

### The measurement refuses to start

| message | what to do |
|---|---|
| no tool on the head | pick up a tool, or `INDX_SEAT_TOOL_BY_HAND TOOL=0` in single-tool mode |
| nozzle too cold | add `TEMP=`, or a `FILAMENT=` that has a profile or an INDX preset |
| FILAMENT=…: one word, letters, digits… | a single word: `PLA_SILK` rather than `PLA silk` |
| not possible during a print | wait for the print to end |
| no load cell found | check `[load_cell_probe]` |
| would extrude … mm of filament (> MAXFILAMENT) | narrow the range, the cycles or the flow, or raise `MAXFILAMENT=` |
| more than max_extrude_only_velocity | raise `max_extrude_only_velocity` in `[extruder]`, or lower `MAX=` |
| max_extrude_cross_section too low | lower `VFR` or `WARMUP`, or raise `max_extrude_cross_section` |
| almost no load cell samples | the load cell sends nothing during the measurement: check that a `PROBE` works |

### Orca and the brand search

| symptom | what to do |
|---|---|
| "Open Filament Database unreachable" | the computer (not the printer) needs Internet; a content blocker may also refuse `api.openfilamentdatabase.org` |
| Orca: "0 imported" | the profile inherits from a brand profile your Orca does not have: update Orca, or pick the generic parent in the Orca dialog |
| `INDX_AUTO_PA_CHECK`: no slicer settings found | the G-code has no settings block: binary G-code (turn off binary G-code in Orca), or another slicer |
| `INDX_AUTO_PA_CHECK`: no Auto PA profile for this filament | measure the filament, or choose the profile to compare with (`FILAMENT=`, or the card's list) |

### INDX Heatsink fan block detected

This is Kalico's detection: the tool fan stayed under 1000 RPM for 5 s
while it should have been running. Check that it is not blocked. With
`indx_heatsink_speed`, raise `speed:`: at low speed, some fans do not
start.

---

## Known limitations

* **Tested on a single machine**: pressure advance, max flow and the
  scanner check on a Voron Trident 350 with Kalico. Temperatures,
  retraction, the chamber soak and the Orca check only on the simulator,
  fake Klippy, fake Moonraker and a browser.
* The **flow ratio** cannot be measured with the load cell (it sees a
  pressure, not the volume laid down): it is picked by eye on the printed
  test. The test itself (rendered start, blocks, print) has only been
  checked on files and the fake Moonraker, not printed yet.
* The brand search reads the Open Filament Database **from the browser**:
  without Internet on the computer, it does not answer.
* The English translation is new: a message may still appear in French
  (an old result's note, for example). Results measured in French keep
  their French notes in the HTML report.
* The load cell **filter delay** (`sensor_delay: 0.003`) is estimated, not
  measured. An uncompensated delay overestimates K, by about 0.005 for
  4 ms.
* On the simulator, a bias of +0.003 to +0.005 remains at very low K
  (0.02).
* The PA measurement is made in the air: it does not see the back pressure
  of the previous layer.
* The right K depends on flow and temperature: a single value per filament
  is a compromise.
* Max flow: the thresholds (4 σ, 10 %, 3× the standard deviation, 3 °C)
  have only seen a few real INDX curves. The ripple of the extruder gear
  teeth might trigger the "unstable force" sign too early: look at the
  chart.
* The tool fan plugin depends on the internals of Kalico's INDX module
  (see [Precautions](#precautions)).

### To check on the first runs

1. The measurement starts: the command finds the load cell and receives
   samples.
2. No `Timer too close` or stepcompress error on the INDX board when PA is
   active outside a print.
3. The force varies by several hundred grams between the two flows.
4. The K found is close to a printed PA test at the same speed.
5. The printed flow ratio test starts with your `INDX_PRINT_START`, its
   blocks are in place and the adaptive mesh only covers them.

---

## Development and tests

### Repository layout

| path | content |
|---|---|
| `klipper_extras/indx_auto_pa/` | Kalico module: commands (`__init__.py`), PA analysis (`analysis.py`), max flow analysis (`flow.py`), retraction (`retract.py`), profiles (`profiles.py`), Orca settings (`slicer.py`), printed flow ratio test (`flowtest.py`), HTML reports and curves (`report.py`) |
| `klipper_extras/indx_heatsink_speed.py` | tool fan plugin |
| `klipper_extras/indx_eddy_check.py` | scanner calibration diagnosis |
| `klipper_extras/indx_chamber_soak.py` | chamber soak on a sensor |
| `klipper_extras/indx_i18n.py` | language of the messages, shared by all the plugins (loaded by `indx_auto_pa/i18n.py`) |
| `moonraker_extras/indx_auto_pa.py` | Moonraker component that serves the interface |
| `web/` | interface: `index.html`, `app.js`, `chart.js` (SVG charts), `mr.js` (Moonraker websocket client), `app.css`, `orca_library.json` (brand profiles of Orca's library), `i18n.js` (FR/EN button) and `i18n_en.js` (the English texts, also read by the plugins) |
| `config/` | `indx_auto_pa.cfg`, `indx_auto_pa_suite.cfg`, `indx_heatsink_speed.cfg`, `indx_chamber_soak.cfg` |
| `scripts/replay.py` | re-analysis of a capture |
| `scripts/orca_library.py` | rebuilds `web/orca_library.json` from an OrcaSlicer checkout |
| `tests/` | simulators, fake Klippy and fake Moonraker (`mock_moonraker.py` with aiohttp, `demo_server.py` with nothing to install), tests; `tests/fixtures/`: two Orca G-codes, a few Open Filament Database records, the demo's sample measurements (`demo/`) |
| `install.sh`, `uninstall.sh` | installation |

### Running the tests

```bash
pip install numpy pytest jinja2
python3 -m pytest tests
```

The interface tests also need `aiohttp` and Playwright with Chromium. They
are skipped when missing:

```bash
pip install aiohttp playwright && python3 -m playwright install chromium
```

### What the tests check

| file | what it checks |
|---|---|
| `tests/sim.py` | simulators: first-order nozzle (time constant = true K), Klipper's triangular PA smoothing, noise, drift, sensor delay, the INDX's inverted force; hotend that breaks away for max flow |
| `test_analysis.py` | the K found is within ±0.006 of the true K (0.02 to 0.07, several noise seeds), the force sign, edge cases |
| `test_search_calib.py` | the K search (fewer values, back to the grid without a sign change), the exponential estimator and its interval, the live force, the validated K, the calibration (factor, estimator weights), the re-analysis, `INDX_PA_MODEL`, the outer walls' limit |
| `test_module.py` | the whole `INDX_AUTO_PA` on a fake Klippy (`fake_klippy.py`): PA put back as before, K never 0 during the sweep, fan and acceleration restored, files written, INDX Suite settings |
| `test_flow.py` | melting limit at 15, 22 or 26 mm³/s found within -1.5 and +4.5 mm³/s, heater sign, "no limit", curve fit, the whole `INDX_MAX_FLOW` |
| `test_profiles.py` | profiles: saved after a measurement, filament and temperature taken from the INDX, `INDX_AUTO_PA_USE`, `INDX_AUTO_PA_PROFILE`, brand and manufacturer's range, flow ratio, kept after a restart, never deleted with old measurements, nozzle kept per profile (a measurement with another nozzle is flagged), retraction typed in (`RETRACT=`) |
| `test_retract_temps.py` | retraction on a simulated nozzle (pressure, suck-back), temperature choice, one flow measurement per temperature, the series report and its three proposals, `INDX_FLOW_TEMPS_USE`, temperatures kept inside the manufacturer's range |
| `test_check.py` | reading the settings block of an Orca G-code and an Orca profile, comparison with the measurements, file material different from the loaded one, `STOP=1` |
| `test_chamber_soak.py` | chamber soak on a simulated clock: target reached, plateau, time limit, skip file, cancelled print, fan |
| `test_eddy_check.py` | scanner diagnosis: clean signal, touching nozzle, passing jump, weak signal far from the bed, noise, missing data; `SAVE=1`: steps read again, table in Kalico's format |
| `test_heatsink.py` | speed cap, `on_temp` threshold, Kalico's rules kept, stuck detection, board protection, against a copy of Kalico's fan |
| `test_config.py` | documented options known to the module, extension declaration following the INDX Suite's rules, no value cut by a `;` or a `#`, macros that compile as in Klipper |
| `test_web.py` | the interface in a real browser against the fake Moonraker: pages and navigation (address, back), home (filament on the head, to do, latest measurements), a filament's page (list, search, profile created, values, measurements, nozzle and measurement to redo, Orca export), steps (states, load confirmed, step skipped, measurement started from its form, resumed after a reload), flow ratio test (pasted start, print, block picked, G-code of the Orca page), measurements (list, curves, folded details, comparison, K slider, filters, retraction, temperature series and its proposals), free measurement of every kind, Printer page, brand search, Orca check, chamber soak, FR/EN, light, dark and like-Mainsail theme (readable primary colour), phone layout |
| `test_i18n.py` | every French text of the code has its translation, with the same `%s` / `%d`; `INDX_AUTO_PA_LANGUAGE`, the `language:` option and messages in English |
| `test_flowtest.py` | flow ratio test: extrusion rule against a real Orca line, rendering of Orca's start (`[var]`, `{var[i]}`, `{if}`), bed, every line of every block at its flow ratio, speeds under the max flow, objects before the start, command (`PRINT=1`, `PICK=`, pasted start, `INFO=1`, errors) |
| `test_demo.py` | `tests/demo_server.py` with `numpy` and `aiohttp` blocked: page files, samples, websocket, commands, file upload (multipart without `cgi`), a clear message for a measurement without `numpy`, no access outside the served folders |
| `test_docs.py` | every link of the French and English READMEs leads to a section or a file that exists, and every section is in the table of contents |

### Trying the interface without a printer

**Without installing anything** (Python 3.7 or later, nothing downloaded
from PyPI, so also behind a firewall that blocks `pip install`):

```bash
python3 tests/demo_server.py          # Windows: py tests\demo_server.py
```

The browser opens on `http://localhost:7125/server/indx_auto_pa/web/`
(Ctrl+C to stop). It is a fake Moonraker made with Python's standard
library only: it runs the real module on the fake Klippy, as if ABS were
loaded in T0, with the INDX presets. The Measurements page starts with four
sample measurements (two PA, one max flow, one retraction). Everything else works: profiles and their steps, brands
(with Internet), Orca export and check, flow ratio test (the G-code is
written to the demo's G-code folder), chamber soak, FR/EN. Only a **new
simulated measurement** needs `numpy`: without it, the page says so and the
rest goes on. The data go to the system's temporary folder
(`indx_auto_pa_demo`); `--fresh` starts again from the samples, `--config`
changes the folder, `--port` the port, `--no-browser` does not open the
browser.

**With `aiohttp` and `numpy`**, `tests/mock_moonraker.py` is the same fake
Moonraker, the one of the interface tests, and simulated measurements
work:

```bash
pip install aiohttp numpy
python3 tests/mock_moonraker.py --seed
```

then open `http://localhost:7125/server/indx_auto_pa/web/`. `--seed` first
makes two PA measurements and one max flow, `--fresh` empties the config
folder (by default `/tmp/iap_config`), `--port` changes the port. For both,
add
`?ofd=http://localhost:7125/ofd/` to the page address to search the few
Open Filament Database records of `tests/fixtures/ofd` instead of the real
database.

The module itself loads without `numpy`: on a printer without it, the
profiles, the page, the Orca export and check and the flow ratio test
work; only the measurements need `numpy`.

---

## License and credits

AGPL-3.0, like the projects this module derives from (see [LICENSE](LICENSE)
and [NOTICE.md](NOTICE.md)):

* [PrusaPATuner](https://github.com/CNCKitchen/PrusaPATuner) by Stefan
  Hermann / CNC Kitchen: the method, the estimators and bd_pressure
  metrics, and the Max Flow module;
* [KAPAT](https://github.com/vzagranichnyy/KAPAT): the measurement inside
  Klippy (load cell collector, lookahead callbacks, XY wobble), and the idea
  of searching K by secant rather than sweeping everything;
* the work on automatic load cell PA calibration in Klipper (Klipper forum,
  "Automatic PA calibration using hotend loadcells"): the exponential fit
  A + B·exp(−t/τ) + D·t;
* [autopa](https://github.com/G0BL1N/autopa), the Snapmaker U1's load cell
  PA calibration, and bd_pressure: credited by PrusaPATuner and KAPAT;
* the INDX Suite ([BondtechAB/INDX](https://github.com/BondtechAB/INDX)):
  the way to serve a page through Moonraker;
* the [Open Filament Database](https://openfilamentdatabase.org) (MIT):
  filament brands, ranges and densities, read by the browser;
* the filament library of [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer):
  the list of brand profile names (`web/orca_library.json`).
