# Notice

INDX_auto_PA is licensed under the GNU Affero General Public License v3.0 or
later (see `LICENSE`).

It is derived from, and adapts to the Bondtech INDX and Kalico:

* **PrusaPATuner** by Stefan Hermann / CNC Kitchen, AGPL-3.0,
  https://github.com/CNCKitchen/PrusaPATuner. The sweep design (slow/fast
  square-wave in-air extrusion over a K range), the estimators (phase lag,
  U1 integral area, bd_pressure composite cost, signed rise/fall area,
  per-segment K estimate) and their default weights come from its
  `analysis.py`, ported here without scipy. The max flow test (stepped
  free-air flow ramp; power-law baseline, variance onset and collapse
  markers, 15 % derate) comes from its `flow_analysis.py` and
  `flow_gen.py`, also ported without scipy.
* **KAPAT** (Klipper Automatic Pressure Advance Tuner), AGPL-3.0,
  https://github.com/vzagranichnyy/KAPAT. The in-Klippy acquisition pattern
  (load cell collector, toolhead lookahead callbacks for exact transition
  times, small XY wobble so pressure advance applies) comes from it.

The web interface is served by Moonraker the way the INDX Suite serves its
own (BondtechAB/INDX, moonraker_extras/indx.py: a route on Moonraker's
AuthorizedFileHandler under /server/, and a Mainsail navi.json entry). No
code or asset of the INDX Suite interface is included.

PrusaPATuner and KAPAT in turn credit G0BL1N's autopa, Snapmaker U1's load
cell PA calibration and bd_pressure.

Changes in this project: Kalico plugin packaging; INDX Suite pressure
advance gate handling; K floor during the sweep; automatic wobble sizing
from max_extrude_cross_section; INDX tool and part fan handling; signed
areas measured against the smoothing-aware ideal response; sensor filter
delay compensation; a heater marker (nozzle temperature drop or saturated
heater power) for the max flow test; HTML/CSV/JSON/NPZ result files; offline replay script;
simulator and tests.
