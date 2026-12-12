# 1. Installation, mise à jour, désinstallation

[← Sommaire](../README.md) · [Chapitre suivant : Pressure advance →](02-pressure-advance.md)

- [1.1 Prérequis](#11-prérequis)
- [1.2 Installer](#12-installer)
- [1.3 Ce que fait install.sh](#13-ce-que-fait-installsh)
- [1.4 Activer dans printer.cfg](#14-activer-dans-printercfg)
- [1.5 Mettre à jour](#15-mettre-à-jour)
- [1.6 Désinstaller](#16-désinstaller)

## 1.1 Prérequis

* **Kalico** (ou Klipper) avec la cellule de charge de l'INDX configurée en
  `[load_cell_probe]`. Calibrée de préférence : la mesure lit alors la force
  en grammes, sinon elle travaille sur les valeurs brutes du capteur.
* Le **module INDX de Kalico** (section `[indx]`) pour le ventilateur de
  l'outil.
* **numpy** dans l'environnement de Klippy (`~/klippy-env`). Kalico l'a déjà,
  `install.sh` l'installe sinon.
* **Moonraker** pour l'interface web, et Mainsail ou Fluidd.
* L'**INDX Suite** n'est pas obligatoire. Avec son installation complète,
  `indx_auto_pa_suite.cfg` ajoute ses réglages dans l'interface de la Suite
  ([chapitre 4](04-interface.md#45-avec-lindx-suite)).

## 1.2 Installer

En SSH, avec ton utilisateur (pas en `sudo`) :

```bash
cd ~
git clone https://github.com/oliv2776/INDX_auto_PA.git
cd INDX_auto_PA
./install.sh
```

Des dossiers différents se passent en variables :
`KLIPPER_DIR=… MOONRAKER_DIR=… CONFIG_DIR=… KLIPPY_ENV=… ./install.sh`
(par défaut `~/klipper`, `~/moonraker`, `~/printer_data/config`,
`~/klippy-env`).

## 1.3 Ce que fait install.sh

Il ne refait que ce qui manque, et peut être relancé autant de fois que
nécessaire.

| quoi | où |
|---|---|
| lien du module de mesure | `~/klipper/klippy/plugins/indx_auto_pa` (Klipper : `klippy/extras`, exclu de son dépôt git) |
| lien du greffon du ventilateur | `~/klipper/klippy/plugins/indx_heatsink_speed.py` |
| numpy | vérifié, installé dans `~/klippy-env` s'il manque |
| `indx_auto_pa.cfg`, `indx_heatsink_speed.cfg` | copiés dans `~/printer_data/config/` s'ils n'y sont pas (jamais écrasés) |
| `indx_auto_pa_suite.cfg` | copié, et **mis à jour** s'il a changé (l'ancien gardé en `.bak`) : il n'est pas fait pour être modifié à la main |
| lien du composant Moonraker (interface) | `~/moonraker/moonraker/components/indx_auto_pa.py`, exclu du dépôt git de Moonraker |
| `[indx_auto_pa]` et `[update_manager indx_auto_pa]` | ajoutés à `moonraker.conf` s'ils manquent |
| entrée **Auto PA** de la barre latérale | ajoutée à `~/printer_data/config/.theme/navi.json`, en gardant tes entrées |
| dossier des résultats | `~/printer_data/config/indx_auto_pa/` |

Sous Kalico, le dossier `klippy/plugins/` est ignoré par son dépôt git :
Moonraker ne voit pas Kalico comme modifié.

## 1.4 Activer dans printer.cfg

Après les includes de l'INDX Suite :

```ini
[include indx_auto_pa.cfg]           # mesures, macros AUTO_PA et MAX_FLOW
[include indx_auto_pa_suite.cfg]     # seulement avec l'INDX Suite (installation complète)
[include indx_heatsink_speed.cfg]    # facultatif : ventilateur de l'outil (chapitre 5)
```

`indx_auto_pa_suite.cfg` contient une section `[indx_extension]` que seule
l'INDX Suite connaît : sans elle, Klipper refuserait de démarrer.

Puis redémarre les deux services. `RESTART` ne relance que Klipper, et
Moonraker ne charge ses composants qu'à son démarrage :

```bash
sudo systemctl restart klipper moonraker
```

## 1.5 Mettre à jour

* Depuis Mainsail : Machine, Mise à jour, **indx_auto_pa**. Moonraker fait
  le `git pull` et redémarre Klipper et Moonraker.
* Ou en SSH : `cd ~/INDX_auto_PA && git pull`, puis
  `sudo systemctl restart klipper moonraker`.

Après une mise à jour qui ajoute des fichiers (une nouvelle config, un
nouveau greffon), relance `./install.sh` une fois. Il ne réécrit pas tes
fichiers `indx_auto_pa.cfg` et `indx_heatsink_speed.cfg` : une nouvelle
option s'y ajoute à la main, à partir des fichiers du dossier `config/` du
dépôt.

Si tu as ajouté `[update_manager indx_auto_pa]` à la main avant
`install.sh`, vérifie que sa ligne `managed_services` contient
`klipper moonraker`.

## 1.6 Désinstaller

```bash
cd ~/INDX_auto_PA && ./uninstall.sh
```

Il retire les liens, l'entrée de la barre latérale et `[indx_auto_pa]` de
`moonraker.conf`. Retire ensuite toi-même les includes de `printer.cfg` (et
`[update_manager indx_auto_pa]` si tu veux), puis
`sudo systemctl restart klipper moonraker`. Les résultats restent dans
`~/printer_data/config/indx_auto_pa/`.
