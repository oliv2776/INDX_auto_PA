# INDX auto PA

Deux calibrations faites par la cellule de charge du **Bondtech INDX**,
pour **Kalico** (et Klipper) :

* `INDX_AUTO_PA` : le **pressure advance** ;
* `INDX_MAX_FLOW` : le **débit volumique max** de la hotend (voir
  [Débit max](#débit-max-indx_max_flow)).

C'est l'adaptation à l'INDX de l'outil de Stefan Hermann (CNC Kitchen),
[PrusaPATuner](https://github.com/CNCKitchen/PrusaPATuner), qui fait ces
mesures sur les Prusa à cellule de charge (Core One, MK4…). La mesure dans
Klippy reprend la méthode de [KAPAT](https://github.com/vzagranichnyy/KAPAT).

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
* copie `config/indx_auto_pa.cfg` et `config/indx_auto_pa_suite.cfg` dans
  `~/printer_data/config/` (sans écraser une copie existante) ;
* pour l'interface : crée le lien
  `~/moonraker/moonraker/components/indx_auto_pa.py`, ajoute
  `[indx_auto_pa]` et `[update_manager indx_auto_pa]` à `moonraker.conf` s'ils
  manquent, et l'entrée **Auto PA** dans la barre latérale de Mainsail
  (`.theme/navi.json`, en gardant tes entrées).

Ensuite, dans `printer.cfg`, **après** les includes de l'INDX Suite :

```ini
[include indx_auto_pa.cfg]
[include indx_auto_pa_suite.cfg]   # seulement avec l'INDX Suite (installation complète)
```

Enfin, redémarre Klipper et Moonraker :
`sudo systemctl restart klipper moonraker`.

**Mise à jour** : depuis Mainsail (Machine, Mise à jour), ou
`cd ~/INDX_auto_PA && git pull`. Après une mise à jour qui ajoute des
fichiers de configuration ou l'interface (comme celle-ci), relance
`./install.sh` une fois : il ne refait que ce qui manque.

Pour désinstaller : `./uninstall.sh`. Il retire les liens, l'entrée de la
barre latérale et `[indx_auto_pa]` de `moonraker.conf`. Retire ensuite les
includes de `printer.cfg`.

## Interface

**Auto PA** dans la barre latérale de Mainsail, ou
`http://<adresse-de-l-imprimante>/server/indx_auto_pa/web/` (aussi dans
Fluidd et sur téléphone). Comme celle de l'INDX Suite, la page est servie
par Moonraker : aucune modification de nginx n'est nécessaire.

* **Mesurer** : un formulaire pour le PA, un autre pour le débit max. Les
  champs vides prennent les valeurs par défaut, affichées en gris. Une
  estimation de la durée et du filament s'affiche avant de lancer, puis une
  confirmation. Pendant la mesure, la page montre l'étape (origine, chauffe,
  balayage, analyse), une barre de progression, les messages de Klipper et
  un bouton d'arrêt d'urgence.
* **Résultats** : toutes les mesures enregistrées.
  * PA : le K, les cinq estimateurs (chacun peut être appliqué), le cycle
    médian avec un curseur pour parcourir les K, et les courbes des
    estimateurs.
  * Débit max : la limite et les quatre signes, la force selon le débit
    avec la courbe des bas débits, l'écart-type, la température et la
    puissance de chauffe, et la capture complète.
  * Au survol, une infobulle donne les valeurs. Coche **comparer** sur une
    ou deux autres mesures du même type pour superposer leurs courbes
    (deux filaments, deux températures…).
  * Boutons : appliquer le K, télécharger le rapport HTML ou le CSV,
    supprimer.

La page n'utilise que l'API standard de Moonraker : le websocket et les
fichiers de `config/indx_auto_pa/`.

**Avec l'INDX Suite** (`indx_auto_pa_suite.cfg`), le module est déclaré
comme extension :
* il apparaît dans `INDX_STATUS` et dans le journal de support ;
* ses principaux réglages sont dans l'interface de l'INDX Suite, sous
  Réglages, Extensions, **Auto PA** : K max, pas de K, cycles, retard du
  capteur, débit max testé, pas de débit, marge, ventilateur.

Les valeurs réglées là passent avant celles de `[indx_auto_pa]`. Un
paramètre tapé dans la commande passe avant les deux.

## Vitesse du ventilateur de l'outil (facultatif)

Le ventilateur qui refroidit le dissipateur de l'outil est piloté par le
module INDX de Kalico lui-même (`klippy/extras/indx/heatsink_fan.py`) :
100 % dès qu'une chauffe de la carte INDX a une consigne, que la buse est à
40 °C ou plus, ou que le moteur de l'extrudeur est activé. La vitesse est
fixée dans son code : aucune option de Kalico ne la change.

`indx_heatsink_speed` (installé par `install.sh`) plafonne cette vitesse sans
modifier Kalico. Dans `printer.cfg` :

```ini
[include indx_heatsink_speed.cfg]   # speed: 0.7 par défaut, à régler dedans
```

puis `RESTART`. Pour essayer sans redémarrer :
`SET_INDX_HEATSINK_SPEED SPEED=0.6` (sans paramètre : l'état et les tours par
minute).

`on_temp:` change aussi le seuil de 40 °C (de 25 à 60) : le ventilateur
démarre quand la buse l'atteint et s'arrête quand elle redescend en dessous.
Avec `on_temp:` dans la config, `ON_TEMP=` l'essaie en direct. Le greffon fait
alors lui-même la vérification de Kalico, avec les mêmes règles : la
consigne de chauffe et le moteur de l'extrudeur allument toujours le
ventilateur, et la détection de blocage reste. Au-dessus de 40 °C, la chaleur
de la buse remonte dans le dissipateur après l'arrêt d'une impression : ne
monte pas trop haut, surtout avec du PLA chargé.

* Les règles de marche et d'arrêt restent celles de Kalico, et la vitesse
  repasse à 100 % si Klipper s'arrête.
* Le plancher est 0,4 (`min_speed`) : sous 1000 tr/min pendant 5 s, Kalico
  croit le ventilateur bloqué et arrête l'imprimante.
* Moins d'air, c'est plus de risque de heat creep, surtout en PLA dans une
  enceinte chaude : descends par paliers de 0,1 et valide chaque palier sur
  une longue impression.
* Le greffon s'appuie sur le fonctionnement interne du module INDX de Kalico :
  après une mise à jour de Kalico, vérifie les tr/min dans Mainsail. Si le
  module a changé, soit `RESTART` affiche une erreur qui le dit, soit le
  plafond ne s'applique plus ; dans les deux cas, retire l'include.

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
* `INDX_AUTO_PA_RESULT` : affiche les derniers résultats (PA et débit max) ;
* dans les macros : `printer.indx_auto_pa.last` (`k_opt`, `estimates`,
  `filament`…) et `printer.indx_auto_pa.last_flow` (`max_flow`,
  `limit_flow`, `markers`…).

## Débit max (INDX_MAX_FLOW)

La buse extrude dans l'air, sans mouvement XY, par **paliers de débit
croissants** : de 5 à 35 mm³/s par pas de 1,5, deux secondes par palier. Le
test dure environ 45 s et consomme environ 350 mm de filament. Pour chaque
palier, le module mesure la force de poussée une fois stabilisée, ainsi que la
température de buse et la puissance de chauffe.

```
INDX_MAX_FLOW TEMP=230 FILAMENT=PETG
```

(`MAX_FLOW` fait la même chose depuis Mainsail. Si ton `indx_auto_pa.cfg`
date d'avant ce test, recopie la macro `MAX_FLOW` depuis
`config/indx_auto_pa.cfg` : `install.sh` n'écrase pas ta copie.)

Le module cherche quatre signes de limite :

| signe | ce qui se passe |
|---|---|
| force au-dessus de la courbe | la force décroche vers le haut de la courbe des bas débits (F = a·Qᵇ + c) : le cœur du filament ne fond plus |
| force instable | l'écart-type de la force dépasse 3 fois celui des bas débits, souvent avant le décrochage |
| chauffe | la buse passe 3 °C sous la consigne, ou la chauffe est à fond : la cartouche ne suit plus |
| effondrement | la force chute après son maximum : l'extrudeur saute des pas |

La **limite** est le premier des trois premiers signes ; l'effondrement ne
sert que si aucun autre n'est apparu. Le **débit max conseillé** est la
limite moins 15 %, comme le fait PrusaPATuner. Mets-le en débit volumique
max dans le profil filament du slicer.

À savoir :
* **Les derniers paliers peuvent faire sauter l'extrudeur.** C'est voulu :
  c'est le signe le plus tardif. Le test s'arrête de lui-même si la buse
  passe 15 °C sous la consigne.
* **`max_extrude_only_velocity`** de `[extruder]` doit autoriser le palier
  le plus haut : 35 mm³/s font 14,6 mm/s de filament en 1,75. Sinon la
  commande refuse de démarrer et indique le MAX possible.
* **« Aucune limite atteinte »** : la hotend suit encore au dernier palier.
  Relance avec un MAX plus haut, par exemple `MAX=50 STEP=2`.
* **Ventilateur** : coupé par défaut. `FAN=60` fait le test avec la CPAP à
  60 %, plus proche de l'impression (le souffle refroidit la buse).
* La détection de bouchon de l'INDX (`indx_clog`) ne compte pas les
  extrusions sans mouvement XY : elle ne se déclenche pas pendant ce test.
* Le chiffre est la limite de **fusion** dans l'air. En impression, la
  qualité (refroidissement des couches, contre-pression) peut demander moins.
  Les seuils viennent de PrusaPATuner, que son auteur présente comme une
  première version à régler sur des données réelles.
* À refaire pour chaque outil, filament et température : la limite monte
  avec la température.

Paramètres : `MIN=` `MAX=` `STEP=` (mm³/s), `DWELL=` (s par palier),
`SETTLE=` (part du palier ignorée, 0,5), `WARMUP=` (s), `DERATE=` (marge,
0,15), `FAN=` (%), `MAXFILAMENT=` (mm). Les valeurs par défaut se règlent
dans `[indx_auto_pa]` (options `flow_…`).

## Lire le résultat

Les fichiers sont dans `~/printer_data/config/indx_auto_pa/`, donc visibles
dans l'onglet *Machine* de Mainsail. Les 10 derniers résultats sont
gardés, PA et débit max confondus.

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

Les fichiers du test de débit commencent par `flow_`. Le CSV contient
force, écart-type, courbe de base, température et puissance par palier.

Pour réanalyser une capture sur un PC, par exemple avec un autre délai
capteur ou une autre marge :

```bash
python3 scripts/replay.py PLA_215C_20261211-162242.json --sensor-delay 0.002
python3 scripts/replay.py flow_PETG_230C_20261211-164415.json --derate 0.10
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
* Débit max : les seuils (4 σ, 10 %, 3× l'écart-type, 3 °C) n'ont jamais
  vu de vraie courbe d'INDX. Le cran de l'engrenage d'extrusion ajoute
  peut-être une ondulation qui grandit avec la vitesse et ferait réagir le
  signe « force instable » trop tôt : regarde le rapport.
* Mode multi-outils : la mesure vaut pour l'outil sur la tête (T0, T1…). Il
  faut la refaire pour chaque outil et chaque filament.

* L'interface n'a tourné que contre le faux Moonraker. Le composant
  Moonraker reprend la méthode de l'INDX Suite, qui fonctionne chez Bondtech,
  mais si « Auto PA » affiche une erreur 404 : vérifie que `[indx_auto_pa]` est
  bien dans `moonraker.conf`, puis regarde `moonraker.log`.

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
  et l'accélération sont restaurés, et que les fichiers sont écrits ;
* `tests/test_config.py` vérifie les fichiers de configuration, et que la
  déclaration d'extension suit les règles de l'INDX Suite ;
* `tests/test_web.py` ouvre l'interface dans un vrai navigateur (Playwright)
  contre `tests/mock_moonraker.py` : un faux Moonraker qui fait tourner le
  vrai module sur le faux Klippy. Le test vérifie la liste, les courbes, la
  comparaison, le curseur de K et une mesure lancée depuis la page. Pour
  essayer l'interface sur un PC :
  `pip install aiohttp numpy && python3 tests/mock_moonraker.py --seed`,
  puis ouvre `http://localhost:7125/server/indx_auto_pa/web/` ;
* `tests/test_flow.py` simule une hotend qui décroche (limite de fusion
  à 15, 22 ou 26 mm³/s, puis effondrement) et vérifie que la limite est
  trouvée entre -1,5 et +4,5 mm³/s, ainsi que le signe de chauffe, le cas
  « aucune limite », l'ajustement de la courbe et `INDX_MAX_FLOW` en entier
  sur le faux Klippy.

## Licence et crédits

AGPL-3.0, comme les projets dont ce module dérive (voir `LICENSE` et
`NOTICE.md`) :

* [PrusaPATuner](https://github.com/CNCKitchen/PrusaPATuner) de Stefan
  Hermann / CNC Kitchen : la méthode, les estimateurs et les métriques
  bd_pressure, et le module Max Flow ;
* [KAPAT](https://github.com/vzagranichnyy/KAPAT) : la mesure dans Klippy
  (collecteur de la cellule de charge, callbacks lookahead, wobble XY) ;
* [autopa](https://github.com/G0BL1N/autopa), la calibration PA par
  cellule de charge du Snapmaker U1, et bd_pressure : cités par
  PrusaPATuner et KAPAT.
