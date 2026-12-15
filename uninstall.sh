#!/bin/bash
# INDX auto PA - remove the module link (the config and results stay)
set -euo pipefail
KLIPPER_DIR="${KLIPPER_DIR:-$HOME/klipper}"
for d in plugins extras; do
    for m in indx_auto_pa indx_heatsink_speed.py indx_eddy_check.py indx_chamber_soak.py; do
        if [ -L "$KLIPPER_DIR/klippy/$d/$m" ]; then
            rm "$KLIPPER_DIR/klippy/$d/$m"
            echo "Supprimé : $KLIPPER_DIR/klippy/$d/$m"
        fi
    done
done
MOONRAKER_DIR="${MOONRAKER_DIR:-$HOME/moonraker}"
CONFIG_DIR="${CONFIG_DIR:-$HOME/printer_data/config}"
COMP="$MOONRAKER_DIR/moonraker/components/indx_auto_pa.py"
if [ -L "$COMP" ]; then
    rm "$COMP"
    echo "Supprimé : $COMP"
fi
python3 - "$CONFIG_DIR/.theme/navi.json" "$CONFIG_DIR/moonraker.conf" <<'PY'
import json, os, re, sys
navi_p, mc_p = sys.argv[1], sys.argv[2]
if os.path.exists(navi_p):
    try:
        navi = json.load(open(navi_p))
        keep = [e for e in navi if not (isinstance(e, dict) and e.get("href") == "/server/indx_auto_pa/web/")]
        if len(keep) != len(navi):
            json.dump(keep, open(navi_p, "w"), indent=2)
            print("Barre latérale : entrée Auto PA retirée")
    except ValueError:
        pass
if os.path.exists(mc_p):
    text = open(mc_p).read()
    new = re.sub(r"\n?^\[indx_auto_pa\]\s*$", "", text, flags=re.M)
    if new != text:
        open(mc_p, "w").write(new)
        print("moonraker.conf : [indx_auto_pa] retiré")
PY
echo "Retire [include indx_auto_pa.cfg] (et indx_auto_pa_suite.cfg, indx_heatsink_speed.cfg, indx_chamber_soak.cfg) de printer.cfg,"
echo "[update_manager indx_auto_pa] de moonraker.conf si tu veux,"
echo "puis : sudo systemctl restart klipper moonraker"
echo "Les résultats restent dans ~/printer_data/config/indx_auto_pa."
