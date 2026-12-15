#!/bin/bash
# INDX auto PA - installer for Kalico (and Klipper)
# Links the module into klippy/plugins (Kalico) or klippy/extras (Klipper),
# checks numpy in the Klippy venv, copies the example config.
set -euo pipefail

KLIPPER_DIR="${KLIPPER_DIR:-$HOME/klipper}"
KLIPPY_ENV="${KLIPPY_ENV:-$HOME/klippy-env}"
MOONRAKER_DIR="${MOONRAKER_DIR:-$HOME/moonraker}"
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
# vitesse du ventilateur de l'outil ([indx_heatsink_speed], facultatif)
HS="$DEST/indx_heatsink_speed.py"
if [ -e "$HS" ] && [ ! -L "$HS" ]; then
    echo "$HS existe déjà et n'est pas un lien : laissé tel quel."
else
    ln -sfn "$SRC_DIR/klipper_extras/indx_heatsink_speed.py" "$HS"
    echo "Lien : $HS"
    if [ "$DEST" = "$KLIPPER_DIR/klippy/extras" ] && ! grep -qs "klippy/extras/indx_heatsink_speed.py" "$KLIPPER_DIR/.git/info/exclude"; then
        echo "klippy/extras/indx_heatsink_speed.py" >> "$KLIPPER_DIR/.git/info/exclude"
    fi
fi

# diagnostic du scanner ([indx_eddy_check], facultatif)
EC="$DEST/indx_eddy_check.py"
if [ -e "$EC" ] && [ ! -L "$EC" ]; then
    echo "$EC existe déjà et n'est pas un lien : laissé tel quel."
else
    ln -sfn "$SRC_DIR/klipper_extras/indx_eddy_check.py" "$EC"
    echo "Lien : $EC"
    if [ "$DEST" = "$KLIPPER_DIR/klippy/extras" ] && ! grep -qs "klippy/extras/indx_eddy_check.py" "$KLIPPER_DIR/.git/info/exclude"; then
        echo "klippy/extras/indx_eddy_check.py" >> "$KLIPPER_DIR/.git/info/exclude"
    fi
fi

# attente de l'enceinte ([indx_chamber_soak], facultatif)
CS="$DEST/indx_chamber_soak.py"
if [ -e "$CS" ] && [ ! -L "$CS" ]; then
    echo "$CS existe déjà et n'est pas un lien : laissé tel quel."
else
    ln -sfn "$SRC_DIR/klipper_extras/indx_chamber_soak.py" "$CS"
    echo "Lien : $CS"
    if [ "$DEST" = "$KLIPPER_DIR/klippy/extras" ] && ! grep -qs "klippy/extras/indx_chamber_soak.py" "$KLIPPER_DIR/.git/info/exclude"; then
        echo "klippy/extras/indx_chamber_soak.py" >> "$KLIPPER_DIR/.git/info/exclude"
    fi
fi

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

for f in indx_auto_pa.cfg indx_heatsink_speed.cfg indx_chamber_soak.cfg; do
    if [ -d "$CONFIG_DIR" ] && [ ! -e "$CONFIG_DIR/$f" ]; then
        cp "$SRC_DIR/config/$f" "$CONFIG_DIR/$f"
        echo "Copié : $CONFIG_DIR/$f"
    fi
done
# indx_auto_pa_suite.cfg is not meant to be edited (its values are changed
# from the INDX Suite settings): keep it up to date, with a backup.
SUITE="$CONFIG_DIR/indx_auto_pa_suite.cfg"
if [ -d "$CONFIG_DIR" ] && ! cmp -s "$SRC_DIR/config/indx_auto_pa_suite.cfg" "$SUITE"; then
    if [ -e "$SUITE" ]; then
        cp "$SUITE" "$SUITE.bak"
        echo "Sauvegarde : $SUITE.bak"
    fi
    cp "$SRC_DIR/config/indx_auto_pa_suite.cfg" "$SUITE"
    echo "Mis à jour : $SUITE"
fi
mkdir -p "$CONFIG_DIR/indx_auto_pa"

# --- interface web (Moonraker) ---
WEB_OK=0
if [ -d "$MOONRAKER_DIR/moonraker/components" ]; then
    COMP="$MOONRAKER_DIR/moonraker/components/indx_auto_pa.py"
    if [ -e "$COMP" ] && [ ! -L "$COMP" ]; then
        echo "$COMP existe et n'est pas un lien : interface non installée."
    else
        ln -sfn "$SRC_DIR/moonraker_extras/indx_auto_pa.py" "$COMP"
        echo "Lien : $COMP"
        EXCL="$MOONRAKER_DIR/.git/info/exclude"
        if [ -d "$MOONRAKER_DIR/.git" ] && ! grep -qs "moonraker/components/indx_auto_pa.py" "$EXCL"; then
            echo "moonraker/components/indx_auto_pa.py" >> "$EXCL"
        fi
        WEB_OK=1
    fi
else
    echo "Moonraker introuvable dans $MOONRAKER_DIR (MOONRAKER_DIR=...) : interface non installée."
fi

MC="$CONFIG_DIR/moonraker.conf"
if [ "$WEB_OK" = 1 ] && [ -f "$MC" ]; then
    if ! grep -qs '^\[indx_auto_pa\]' "$MC"; then
        printf '\n[indx_auto_pa]\n' >> "$MC"
        echo "Ajouté à moonraker.conf : [indx_auto_pa]"
    fi
    if ! grep -qs '^\[update_manager indx_auto_pa\]' "$MC"; then
        cat >> "$MC" <<UM

[update_manager indx_auto_pa]
type: git_repo
path: $SRC_DIR
origin: https://github.com/oliv2776/INDX_auto_PA.git
primary_branch: main
is_system_service: False
managed_services: klipper moonraker
UM
        echo "Ajouté à moonraker.conf : [update_manager indx_auto_pa]"
    fi
fi

# --- entrée dans la barre latérale de Mainsail ---
if [ "$WEB_OK" = 1 ] && [ -d "$CONFIG_DIR" ]; then
    python3 - "$CONFIG_DIR/.theme/navi.json" <<'PY'
import json, os, sys
p = sys.argv[1]
entry = {"title": "Auto PA", "href": "/server/indx_auto_pa/web/", "target": "_self",
         "position": 86,
         "icon": "M16,11.78L20.24,4.45L21.97,5.45L16.74,14.5L10.23,10.75L5.46,19H22V21H2V3H4V17.54L9.5,8L16,11.78Z"}
navi = []
if os.path.exists(p):
    try:
        navi = json.load(open(p))
    except ValueError:
        print("Barre latérale : navi.json illisible, laissé tel quel"); sys.exit(0)
    if not isinstance(navi, list):
        print("Barre latérale : navi.json inattendu, laissé tel quel"); sys.exit(0)
if any(isinstance(e, dict) and e.get("href") == entry["href"] for e in navi):
    sys.exit(0)
navi.append(entry)
os.makedirs(os.path.dirname(p), exist_ok=True)
with open(p, "w") as f:
    json.dump(navi, f, indent=2)
print("Barre latérale de Mainsail : entrée Auto PA ajoutée")
PY
fi

cat <<MSG

Installé. Reste à faire :
  1. dans printer.cfg, après les includes de l'INDX Suite :
       [include indx_auto_pa.cfg]
     et, avec l'INDX Suite (installation complète), pour ses Réglages :
       [include indx_auto_pa_suite.cfg]
  2. redémarrer Klipper et Moonraker :
       sudo systemctl restart klipper moonraker
  3. l'interface : « Auto PA » dans la barre latérale de Mainsail, ou
       http://<adresse-de-l-imprimante>/server/indx_auto_pa/web/
     ou dans la console : INDX_AUTO_PA TEMP=215 FILAMENT=PLA
MSG
