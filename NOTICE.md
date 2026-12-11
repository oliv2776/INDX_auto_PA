# Notice

INDX_auto_PA is licensed under the GNU Affero General Public License v3.0 or
later (see `LICENSE`).

It is derived from, and adapts to the Bondtech INDX and Kalico:

* **PrusaPATuner** by Stefan Hermann / CNC Kitchen, AGPL-3.0,
  https://github.com/CNCKitchen/PrusaPATuner. The sweep design (slow/fast
  square-wave in-air extrusion over a K range), the estimators (phase lag,
  U1 integral area, bd_pressure composite cost, signed rise/fall area,
  per-segment K estimate) and their default weights come from its
  `analysis.py`, ported here without scipy.
* **KAPAT** (Klipper Automatic Pressure Advance Tuner), AGPL-3.0,
  https://github.com/vzagranichnyy/KAPAT. The in-Klippy acquisition pattern
  (load cell collector, toolhead lookahead callbacks for exact transition
  times, small XY wobble so pressure advance applies) comes from it.

PrusaPATuner and KAPAT in turn credit G0BL1N's autopa, Snapmaker U1's load
cell PA calibration and bd_pressure.

Changes in this project: Kalico plugin packaging; INDX Suite pressure
advance gate handling; K floor during the sweep; automatic wobble sizing
from max_extrude_cross_section; INDX tool and part fan handling; signed
areas measured against the smoothing-aware ideal response; sensor filter
delay compensation; HTML/CSV/JSON/NPZ result files; offline replay script;
simulator and tests.
