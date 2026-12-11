#!/bin/bash
# INDX auto PA - remove the module link (the config and results stay)
set -euo pipefail
KLIPPER_DIR="${KLIPPER_DIR:-$HOME/klipper}"
for d in plugins extras; do
    if [ -L "$KLIPPER_DIR/klippy/$d/indx_auto_pa" ]; then
        rm "$KLIPPER_DIR/klippy/$d/indx_auto_pa"
        echo "Supprimé : $KLIPPER_DIR/klippy/$d/indx_auto_pa"
    fi
done
echo "Retire [include indx_auto_pa.cfg] de printer.cfg puis redémarre Klipper."
echo "Les résultats restent dans ~/printer_data/config/indx_auto_pa."
