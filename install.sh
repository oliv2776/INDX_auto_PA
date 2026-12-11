#!/bin/bash
# INDX auto PA - installer for Kalico (and Klipper)
# Links the module into klippy/plugins (Kalico) or klippy/extras (Klipper),
# checks numpy in the Klippy venv, copies the example config.
set -euo pipefail

KLIPPER_DIR="${KLIPPER_DIR:-$HOME/klipper}"
KLIPPY_ENV="${KLIPPY_ENV:-$HOME/klippy-env}"
CONFIG_DIR="${CONFIG_DIR:-$HOME/printer_data/config}"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODULE=indx_auto_pa

if [ "$(id -u)" -eq 0 ]; then
    echo "Ne lance pas ce script en root (sudo) : lance-le avec ton utilisateur."
    exit 1
fi
if [ ! -d "$KLIPPER_DIR/klippy" ]; then
    echo "Kalico/Klipper introuvable dans $KLIPPER_DIR (KLIPPER_DIR=... pour un autre dossier)"
    exit 1
fi

if [ -d "$KLIPPER_DIR/klippy/plugins" ]; then
    DEST="$KLIPPER_DIR/klippy/plugins"
    echo "Kalico détecté : installation dans klippy/plugins"
else
    DEST="$KLIPPER_DIR/klippy/extras"
    echo "Klipper détecté : installation dans klippy/extras"
    if ! grep -qs "klippy/extras/$MODULE" "$KLIPPER_DIR/.git/info/exclude"; then
        echo "klippy/extras/$MODULE" >> "$KLIPPER_DIR/.git/info/exclude"
    fi
fi
if [ -e "$DEST/$MODULE" ] && [ ! -L "$DEST/$MODULE" ]; then
    echo "$DEST/$MODULE existe déjà et n'est pas un lien : supprime-le d'abord."
    exit 1
fi
ln -sfn "$SRC_DIR/klipper_extras/$MODULE" "$DEST/$MODULE"
echo "Lien : $DEST/$MODULE -> $SRC_DIR/klipper_extras/$MODULE"

PY="$KLIPPY_ENV/bin/python"
if [ -x "$PY" ]; then
    if ! "$PY" -c "import numpy" 2>/dev/null; then
        echo "numpy manque dans $KLIPPY_ENV : installation..."
        "$KLIPPY_ENV/bin/pip" install numpy
    fi
    "$PY" -c "import numpy; print('numpy', numpy.__version__, 'OK')"
else
    echo "Attention : $PY introuvable, vérifie que numpy est installé pour Klippy."
fi

if [ -d "$CONFIG_DIR" ] && [ ! -e "$CONFIG_DIR/indx_auto_pa.cfg" ]; then
    cp "$SRC_DIR/config/indx_auto_pa.cfg" "$CONFIG_DIR/indx_auto_pa.cfg"
    echo "Copié : $CONFIG_DIR/indx_auto_pa.cfg"
fi
mkdir -p "$CONFIG_DIR/indx_auto_pa"

cat <<MSG

Installé. Reste à faire :
  1. dans printer.cfg, après les includes de l'INDX Suite :
       [include indx_auto_pa.cfg]
  2. redémarrer Klipper : sudo systemctl restart klipper
  3. dans la console : INDX_AUTO_PA TEMP=215 FILAMENT=PLA
MSG
