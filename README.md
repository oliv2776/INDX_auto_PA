# INDX auto PA

Calibrations faites par la cellule de charge du **Bondtech INDX**, pour
**Kalico** (et Klipper) :

* **pressure advance** : `INDX_AUTO_PA` mesure le K dans l'air et l'applique ;
* **débit volumique max** : `INDX_MAX_FLOW` trouve le débit où la hotend ne
  fond plus assez vite ;
* une **interface web** (« Auto PA » dans Mainsail) pour lancer les mesures,
  les suivre, parcourir et comparer les courbes ;
* en option, la **vitesse et le seuil du ventilateur de l'outil**
  (`indx_heatsink_speed`), que Kalico fixe à 100 % et 40 °C.

C'est l'adaptation à l'INDX de l'outil de Stefan Hermann (CNC Kitchen),
[PrusaPATuner](https://github.com/CNCKitchen/PrusaPATuner), qui fait ces
mesures sur les Prusa à cellule de charge. La mesure dans Klippy reprend la
méthode de [KAPAT](https://github.com/vzagranichnyy/KAPAT).

> **Statut : expérimental.** Tout a été testé hors machine (simulateur, faux
> Klippy, faux Moonraker, navigateur), pas encore sur une vraie INDX. Reste
> devant l'imprimante pendant les premières mesures, et compare le résultat
> à un test imprimé.

## Démarrage rapide

Sur le CM4 (ou le Pi), en SSH :

```bash
cd ~ && git clone https://github.com/oliv2776/INDX_auto_PA.git
cd INDX_auto_PA && ./install.sh
```

Dans `printer.cfg`, après les includes de l'INDX Suite :

```ini
[include indx_auto_pa.cfg]
[include indx_auto_pa_suite.cfg]    # avec l'INDX Suite (installation complète)
#[include indx_heatsink_speed.cfg]  # facultatif : ventilateur de l'outil
```

Puis `sudo systemctl restart klipper moonraker`. Ouvre **Auto PA** dans la
barre latérale de Mainsail, ou tape dans la console :

```
INDX_AUTO_PA TEMP=215 FILAMENT=PLA
INDX_MAX_FLOW TEMP=215 FILAMENT=PLA
```

## Documentation

1. [Installation, mise à jour, désinstallation](docs/01-installation.md)
2. [Pressure advance (`INDX_AUTO_PA`)](docs/02-pressure-advance.md)
3. [Débit max (`INDX_MAX_FLOW`)](docs/03-debit-max.md)
4. [Interface web et INDX Suite](docs/04-interface.md)
5. [Ventilateur de l'outil (`indx_heatsink_speed`)](docs/05-ventilateur-outil.md)
6. [Référence : commandes, options, macros](docs/06-reference.md)
7. [Résultats et fichiers](docs/07-resultats.md)
8. [Dépannage et limites connues](docs/08-depannage.md)
9. [Développement et tests](docs/09-developpement.md)

## Licence et crédits

AGPL-3.0, comme les projets dont ce module dérive (voir [LICENSE](LICENSE) et
[NOTICE.md](NOTICE.md)) :

* [PrusaPATuner](https://github.com/CNCKitchen/PrusaPATuner) de Stefan
  Hermann / CNC Kitchen : la méthode, les estimateurs et les métriques
  bd_pressure, et le module Max Flow ;
* [KAPAT](https://github.com/vzagranichnyy/KAPAT) : la mesure dans Klippy
  (collecteur de la cellule de charge, callbacks lookahead, wobble XY) ;
* [autopa](https://github.com/G0BL1N/autopa), la calibration PA par
  cellule de charge du Snapmaker U1, et bd_pressure : cités par
  PrusaPATuner et KAPAT ;
* l'INDX Suite ([BondtechAB/INDX](https://github.com/BondtechAB/INDX)) :
  la façon de servir une page par Moonraker.

Ce projet n'est pas un module Bondtech.
