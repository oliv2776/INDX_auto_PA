# INDX auto PA

Calibration automatique du **pressure advance** avec la cellule de charge du
**Bondtech INDX**, pour **Kalico** (et Klipper).

C'est l'adaptation à l'INDX de l'outil de Stefan Hermann (CNC Kitchen),
[PrusaPATuner](https://github.com/CNCKitchen/PrusaPATuner), qui mesure le PA
sur la Prusa Core One L grâce à la cellule de charge de la tête Nextruder. La
mesure dans Klippy reprend la méthode de
[KAPAT](https://github.com/vzagranichnyy/KAPAT).

> **Statut : expérimental, jamais lancé sur une vraie machine.** Le module a
> seulement été testé hors machine, sur un simulateur (voir *Tests*). Lance
> la première mesure en restant devant l'imprimante.

## Principe

La buse chauffée extrude **dans le vide** (Z 50 au-dessus du centre du
plateau), en alternant un débit lent (1,9 mm³/s) et un débit rapide
(19,2 mm³/s). On répète ce cycle pour une série de valeurs de K (0 à 0,08
par pas de 0,005). La cellule de charge de la Smart Head mesure la poussée
du filament dans la buse :

* **K trop bas** : la force monte et redescend lentement (la pression suit
  avec du retard) ;
* **K trop haut** : pic au démarrage, creux à l'arrêt ;
* **bon K** : la force suit la commande en créneau.

Cinq estimateurs de PrusaPATuner sont calculés, puis le résultat retenu est
leur médiane :

| estimateur | ce qu'il mesure |
|---|---|
| `bd` | coût composite bd_pressure (dépassement, retards, stabilisation…), minimum |
| `fall` | aire signée de la descente, passage à zéro |
| `segments` | K + aire de descente / amplitude, segment par segment |
| `integral` | aire intégrale U1, passage à zéro |
| `phase` | déphasage force/commande par corrélation croisée, passage à zéro |

Différences avec PrusaPATuner :
* la mesure se fait dans Klippy (pas de G-code à imprimer, ni de
  télémétrie UDP) ;
* pas de scipy : la corrélation passe par une FFT numpy ;
* les aires sont mesurées par rapport à la réponse idéale **lissée** par le
  `pressure_advance_smooth_time` de Klipper (fenêtre triangulaire centrée).
  Sans cette correction, le résultat serait trop haut d'environ
  smooth_time/2 ;
* le retard du filtre du capteur est compensé (`sensor_delay`).

## Ce qui est propre à l'INDX

* **Cellule de charge** : celle de `[load_cell_probe]` (Kalico la garde dans
  cet objet). Sur l'INDX, l'extrusion fait **baisser** la force mesurée : le
  sens est détecté tout seul.
* **INDX Suite et le PA** : la Suite n'applique le PA que pendant
  l'impression d'un fichier. Hors impression, elle le laisse à 0. Pendant la
  mesure, le module règle donc le K directement sur l'extrudeur, puis remet
  la valeur d'avant. Le résultat passe par `SET_PRESSURE_ADVANCE ADVANCE=…`
  (sans `EXTRUDER=`), que la Suite garde comme valeur voulue pour les
  impressions.
* **Jamais de K = 0 pendant le balayage** (minimum `k_floor` 0,001) : un
  passage 0 → K au milieu d'une extrusion force Kalico à vider toute la
  génération de pas. Ce changement-là n'a lieu qu'au début, machine à
  l'arrêt.
* **Un outil doit être sur la tête** (`active_tool` ≥ 0). En mode un seul
  outil sans dock, mets-le avec `INDX_SEAT_TOOL_BY_HAND TOOL=0`.
* **`max_extrude_cross_section: 50`** de la Suite peut rester : le petit
  mouvement XY (« wobble ») qui force Klipper à appliquer le PA est calculé
  pour respecter cette limite (environ 0,2 mm sur Y).
* Le **ventilateur de pièce** (la CPAP) est coupé pendant la mesure, puis
  remis à sa vitesse.
* **À lancer depuis la console** (Mainsail/Fluidd), jamais dans un fichier
  d'impression : la commande refuse de démarrer pendant une impression.

## Installation

Sur le CM4 (ou le Pi), en SSH :

```bash
cd ~
git clone https://github.com/oliv2776/INDX_auto_PA.git
cd INDX_auto_PA
./install.sh
```

Le script :
* crée le lien `~/klipper/klippy/plugins/indx_auto_pa`. Avec Klipper,
  c'est `klippy/extras`, et le lien est exclu du dépôt git de Klipper ;
* vérifie que `numpy` est installé dans `~/klippy-env`, et l'installe sinon
  (Kalico l'a déjà) ;
* copie `config/indx_auto_pa.cfg` dans `~/printer_data/config/`.

Ensuite, dans `printer.cfg`, **après** les includes de l'INDX Suite :

```ini
[include indx_auto_pa.cfg]
```

Enfin, redémarre Klipper : `sudo systemctl restart klipper`.

Pour les mises à jour depuis Mainsail, ajoute ceci à `moonraker.conf` :

```ini
[update_manager indx_auto_pa]
type: git_repo
path: ~/INDX_auto_PA
origin: https://github.com/oliv2776/INDX_auto_PA.git
primary_branch: main
is_system_service: False
managed_services: klipper
```

Pour désinstaller : `./uninstall.sh`, puis retire l'include.

## Utilisation

1. Charge le filament. L'outil doit être sur la tête et la tête dégagée
   (rien sur le plateau sous la buse).
2. Dans la console :

   ```
   INDX_AUTO_PA TEMP=215 FILAMENT=PLA
   ```

   (`AUTO_PA` fait la même chose, c'est la macro visible dans Mainsail.)
3. La machine prend l'origine si besoin, monte à Z 50 au centre, chauffe, puis
   extrude environ **400 mm de filament en un peu plus de 3 minutes**. Le
   filament tombe sur le plateau : retire-le ensuite.
4. Le résultat s'affiche dans la console et le K est appliqué. Reporte-le
   dans le **profil filament du slicer** : le G-code du slicer remplace la
   valeur à chaque impression.

Paramètres utiles (tous facultatifs) :

| paramètre | défaut | rôle |
|---|---|---|
| `TEMP=` | – | température de buse (M109), obligatoire si la buse est froide |
| `FILAMENT=` | – | nom, utilisé pour les fichiers de résultat |
| `KSTART=` `KEND=` `KSTEP=` | 0 / 0,08 / 0,005 | plage de K balayée |
| `CYCLES=` | 8 | cycles lent/rapide par valeur de K |
| `VFR=` `VFR_LOW=` | 19,24 / 1,92 | débits rapide / lent (mm³/s) |
| `APPLY=0` | 1 | ne pas appliquer le résultat |
| `ESTIMATOR=` | median | `bd`, `fall`, `segments`, `integral` ou `phase` |
| `MAXFILAMENT=` | 600 | refuse un balayage plus long (mm) |

Exemples :
* PETG : `INDX_AUTO_PA TEMP=240 FILAMENT=PETG`
* TPU, plage plus haute et débits plus bas :
  `INDX_AUTO_PA TEMP=225 FILAMENT=TPU KEND=0.3 KSTEP=0.02 VFR=6 VFR_LOW=0.8`
* plus rapide (moins précis) : `CYCLES=5 KSTEP=0.01`

Autres commandes :
* `INDX_AUTO_PA_APPLY` : réapplique le dernier résultat (ou `K=0.045`) ;
* `INDX_AUTO_PA_RESULT` : affiche le dernier résultat ;
* `printer.indx_auto_pa.last` dans les macros : `k_opt`, `estimates`,
  `filament`…

## Lire le résultat

Les fichiers sont dans `~/printer_data/config/indx_auto_pa/`, donc visibles
dans l'onglet *Machine* de Mainsail. Les 10 derniers sont gardés.

* `…html` : le rapport. Il contient le cycle moyen à K bas, au K trouvé et
  à K haut, les courbes des cinq estimateurs et le tableau par K ;
* `…csv` : les mesures par K ;
* `…json` et `…npz` : le résumé et la capture brute de la cellule de charge.

**À quoi faire attention :**
* **K au bord de la plage** (message ATTENTION) : relance avec la plage
  proposée ;
* **gros écart entre estimateurs** (plus de 3 pas de K) : regarde le rapport.
  Les causes possibles sont un signal trop faible, des fils qui tirent sur la
  tête, ou du filament qui touche le plateau ;
* **signal faible** (moins de ~100 g entre lent et rapide) : augmente `VFR`.

Pour réanalyser une capture sur un PC, par exemple avec un autre délai capteur :

```bash
python3 scripts/replay.py PLA_215C_20261211-162242.json --sensor-delay 0.002
```

## Limites connues, et ce qu'il faudra vérifier sur la machine

* **Jamais testé sur une vraie INDX.** À vérifier en premier :
  1. la mesure démarre bien (la commande trouve la cellule de charge et
     reçoit des échantillons) ;
  2. pas d'erreur `Timer too close` ni de stepcompress sur la carte de
     l'INDX quand le PA est actif hors impression ;
  3. la force varie bien de plusieurs centaines de grammes entre les deux
     débits.
* Le **retard du filtre** de l'ADS131M02 (`sensor_delay: 0.003`) est
  estimé, pas mesuré. Un retard non compensé fait surestimer le K (environ
  +0,005 pour 4 ms).
* Sur le simulateur, il reste un biais de +0,003 à +0,005 à très bas K
  (0,02).
* La mesure dans l'air ne voit pas la contre-pression de la couche
  précédente. Comme pour PrusaPATuner, c'est une bonne valeur de départ, à
  confirmer sur une impression.
* Mode multi-outils : la mesure vaut pour l'outil sur la tête (T0, T1…). Il
  faut la refaire pour chaque outil et chaque filament.

## Tests

```bash
pip install numpy pytest
python3 -m pytest tests
```

* `tests/sim.py` simule une buse (réponse du premier ordre, constante de
  temps = K vrai), le lissage PA triangulaire de Klipper, le bruit, la
  dérive, le retard capteur et la force inversée de l'INDX ;
* `tests/test_analysis.py` vérifie que le K retrouvé est à ±0,006 du vrai K
  (0,02 à 0,07, plusieurs graines de bruit) ;
* `tests/test_module.py` fait tourner `INDX_AUTO_PA` en entier sur un faux
  Klippy (`tests/fake_klippy.py`). Il vérifie que le PA est remis comme
  avant, que K ne passe jamais par 0 pendant le balayage, que le ventilateur
  et l'accélération sont restaurés, et que les fichiers sont écrits.

## Licence et crédits

AGPL-3.0, comme les projets dont ce module dérive (voir `LICENSE` et
`NOTICE.md`) :

* [PrusaPATuner](https://github.com/CNCKitchen/PrusaPATuner) de Stefan
  Hermann / CNC Kitchen : la méthode, les estimateurs et les métriques
  bd_pressure ;
* [KAPAT](https://github.com/vzagranichnyy/KAPAT) : la mesure dans Klippy
  (collecteur de la cellule de charge, callbacks lookahead, wobble XY) ;
* [autopa](https://github.com/G0BL1N/autopa), la calibration PA par
  cellule de charge du Snapmaker U1, et bd_pressure : cités par
  PrusaPATuner et KAPAT.
