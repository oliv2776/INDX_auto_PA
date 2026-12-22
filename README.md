# INDX auto PA

> Pressure advance et débit max mesurés par la cellule de charge du Bondtech INDX, pour Kalico (et Klipper), avec une interface web pour lancer, suivre et comparer les mesures.

*English: [README.en.md](README.en.md)*

---

## Table des matières

**Partie 1 : Présentation**

1. [Qu'est-ce que INDX auto PA ?](#quest-ce-que-indx-auto-pa-)
2. [Démarrage rapide](#démarrage-rapide)

**Partie 2 : Installation**

3. [Installation](#installation)
   - [Prérequis](#prérequis)
   - [Installer](#installer)
   - [Ce que fait install.sh](#ce-que-fait-installsh)
   - [Activer dans printer.cfg](#activer-dans-printercfg)
   - [Mettre à jour](#mettre-à-jour)
   - [Désinstaller](#désinstaller)

**Partie 3 : Les mesures**

4. [Pressure advance (INDX_AUTO_PA)](#pressure-advance-indx_auto_pa)
   - [Principe du pressure advance](#principe-du-pressure-advance)
   - [Les six estimateurs](#les-six-estimateurs)
   - [Chercher le K au lieu de tout balayer](#chercher-le-k-au-lieu-de-tout-balayer)
   - [Ce qui est propre à l'INDX](#ce-qui-est-propre-à-lindx)
   - [Lancer une mesure de PA](#lancer-une-mesure-de-pa)
   - [Paramètres de INDX_AUTO_PA](#paramètres-de-indx_auto_pa)
   - [Après la mesure de PA](#après-la-mesure-de-pa)
   - [K validé à l'impression et recalage](#k-validé-à-limpression-et-recalage)
   - [PA selon le débit (INDX_PA_MODEL)](#pa-selon-le-débit-indx_pa_model)
5. [Débit max (INDX_MAX_FLOW)](#débit-max-indx_max_flow)
   - [Principe du débit max](#principe-du-débit-max)
   - [Les quatre signes de limite](#les-quatre-signes-de-limite)
   - [Lancer une mesure de débit max](#lancer-une-mesure-de-débit-max)
   - [Paramètres de INDX_MAX_FLOW](#paramètres-de-indx_max_flow)
   - [À savoir sur le débit max](#à-savoir-sur-le-débit-max)
   - [Chaleur du filament (INDX_FILAMENT_HEAT)](#chaleur-du-filament-indx_filament_heat)
6. [Température et rétraction](#température-et-rétraction)
   - [Tester les températures (INDX_FLOW_TEMPS)](#tester-les-températures-indx_flow_temps)
   - [Mesurer la rétraction (INDX_RETRACT_TEST)](#mesurer-la-rétraction-indx_retract_test)
   - [Ce que ces deux mesures ne disent pas](#ce-que-ces-deux-mesures-ne-disent-pas)
7. [Profils de filament](#profils-de-filament)
   - [Ce que l'INDX fournit](#ce-que-lindx-fournit)
   - [Un profil se remplit tout seul](#un-profil-se-remplit-tout-seul)
   - [Filament et température d'une mesure](#filament-et-température-dune-mesure)
   - [Appliquer le K d'un profil](#appliquer-le-k-dun-profil)
   - [Étapes d'un filament](#étapes-dun-filament)
   - [Test de flow ratio imprimé (INDX_FLOW_RATIO_TEST)](#test-de-flow-ratio-imprimé-indx_flow_ratio_test)
   - [Gérer les profils](#gérer-les-profils)
   - [Marque du filament (Open Filament Database)](#marque-du-filament-open-filament-database)
   - [Profil pour OrcaSlicer](#profil-pour-orcaslicer)
   - [Vérifier les réglages d'Orca](#vérifier-les-réglages-dorca)

**Partie 4 : Interface**

8. [Interface web](#interface-web)
   - [Ouvrir l'interface](#ouvrir-linterface)
   - [Accueil](#accueil)
   - [Filaments](#filaments)
   - [Mesures](#mesures)
   - [Imprimante](#imprimante)
   - [Orca](#orca)
   - [Réglages](#réglages)
   - [Thème clair ou sombre](#thème-clair-ou-sombre)
   - [Comment elle fonctionne](#comment-elle-fonctionne)
   - [Français ou anglais](#français-ou-anglais)
9. [Avec l'INDX Suite](#avec-lindx-suite)

**Partie 5 : Outils pour la tête INDX**

10. [Ventilateur de l'outil (indx_heatsink_speed)](#ventilateur-de-loutil-indx_heatsink_speed)
   - [Ce que fait Kalico](#ce-que-fait-kalico)
   - [Activer le greffon](#activer-le-greffon)
   - [Baisser la vitesse](#baisser-la-vitesse)
   - [Changer le seuil de température](#changer-le-seuil-de-température)
   - [Ce qui ne change pas](#ce-qui-ne-change-pas)
   - [Précautions](#précautions)
   - [Protection de la carte de la tête](#protection-de-la-carte-de-la-tête)
11. [Vérifier le scanner (indx_eddy_check)](#vérifier-le-scanner-indx_eddy_check)
    - [Quand s'en servir](#quand-sen-servir)
    - [Lancer la vérification](#lancer-la-vérification)
    - [Lire le résultat](#lire-le-résultat)
    - [Calibrer le scanner avec (SAVE=1)](#calibrer-le-scanner-avec-save1)
12. [Attente de l'enceinte (indx_chamber_soak)](#attente-de-lenceinte-indx_chamber_soak)
    - [Pourquoi attendre l'enceinte](#pourquoi-attendre-lenceinte)
    - [Brancher la sonde](#brancher-la-sonde)
    - [Activer l'attente](#activer-lattente)
    - [Ce qui arrête l'attente](#ce-qui-arrête-lattente)

**Partie 6 : Référence**

13. [Référence](#référence)
   - [Commandes](#commandes)
   - [Section [indx_auto_pa]](#section-indx_auto_pa)
   - [Section [indx_heatsink_speed]](#section-indx_heatsink_speed)
   - [Section [indx_chamber_soak]](#section-indx_chamber_soak)
   - [Ordre de priorité](#ordre-de-priorité)
   - [Moonraker](#moonraker)
   - [État lisible dans les macros](#état-lisible-dans-les-macros)
14. [Résultats et fichiers](#résultats-et-fichiers)
    - [Où sont les résultats](#où-sont-les-résultats)
    - [Les fichiers d'une mesure](#les-fichiers-dune-mesure)
    - [Lire un résultat de pressure advance](#lire-un-résultat-de-pressure-advance)
    - [Lire un résultat de débit max](#lire-un-résultat-de-débit-max)
    - [Réanalyser une capture](#réanalyser-une-capture)

**Partie 7 : Dépannage et développement**

15. [Dépannage](#dépannage)
    - [Unknown command](#unknown-command)
    - [L'interface affiche une erreur 404](#linterface-affiche-une-erreur-404)
    - [Klipper ne démarre plus après l'installation](#klipper-ne-démarre-plus-après-linstallation)
    - [La mesure refuse de démarrer](#la-mesure-refuse-de-démarrer)
    - [Orca et la recherche de marque](#orca-et-la-recherche-de-marque)
    - [INDX Heatsink fan block detected](#indx-heatsink-fan-block-detected)
16. [Limites connues](#limites-connues)
    - [À vérifier lors des premiers essais](#à-vérifier-lors-des-premiers-essais)
17. [Développement et tests](#développement-et-tests)
    - [Organisation du dépôt](#organisation-du-dépôt)
    - [Lancer les tests](#lancer-les-tests)
    - [Ce que vérifient les tests](#ce-que-vérifient-les-tests)
    - [Essayer l'interface sans imprimante](#essayer-linterface-sans-imprimante)
18. [Licence et crédits](#licence-et-crédits)

---

**Partie 1 : Présentation**

---

## Qu'est-ce que INDX auto PA ?

INDX auto PA ajoute à Kalico des calibrations faites par la cellule de
charge de la Smart Head du **Bondtech INDX** :

* **pressure advance** : `INDX_AUTO_PA` mesure le K dans l'air et
  l'applique ;
* **débit volumique max** : `INDX_MAX_FLOW` trouve le débit où la hotend
  ne fond plus assez vite ;
* **température et rétraction** : `INDX_FLOW_TEMPS` mesure le débit max à
  plusieurs températures et propose la plus basse qui suffit ;
  `INDX_RETRACT_TEST` trouve la rétraction qui fait tomber la pression dans
  la buse ;
* des **profils de filament** : K, débit max, température, rétraction et
  flow ratio de chaque filament, enregistrés après chaque mesure, avec les
  noms de matériaux de l'INDX, la marque et la plage du fabricant tirées de
  l'Open Filament Database ; `INDX_AUTO_PA_USE` applique le K du filament
  chargé ;
* **OrcaSlicer** : un profil filament prêt à importer, ventilateur adapté
  à ton `[fan]`, et `INDX_AUTO_PA_CHECK` qui compare les réglages d'Orca
  d'un G-code ou d'un profil aux mesures ;
* une **interface web**, « Auto PA » dans Mainsail, pour lancer les
  mesures, les suivre, parcourir et comparer les courbes, gérer les
  profils et voir ce qui reste à calibrer ;
* en option, des **outils pour la tête et l'imprimante** : vitesse et seuil
  du ventilateur de l'outil (`indx_heatsink_speed`), diagnostic et
  calibration du scanner (`indx_eddy_check`), attente de l'enceinte sur
  une sonde (`indx_chamber_soak`).

C'est l'adaptation à l'INDX de l'outil de Stefan Hermann (CNC Kitchen),
[PrusaPATuner](https://github.com/CNCKitchen/PrusaPATuner), qui fait ces
mesures sur les Prusa à cellule de charge. La mesure dans Klippy reprend la
méthode de [KAPAT](https://github.com/vzagranichnyy/KAPAT).

> **Statut : expérimental.** Le pressure advance, le débit max et la
> calibration du scanner ont tourné sur une vraie INDX (Voron Trident,
> Kalico). Le reste (températures, rétraction, enceinte, vérification
> d'Orca) n'a été testé que hors machine : simulateur, faux Klippy, faux
> Moonraker et navigateur. Reste devant l'imprimante pendant les premières
> mesures, et compare le résultat à un test imprimé.

Ce projet n'est pas un module Bondtech.

---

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
#[include indx_chamber_soak.cfg]    # facultatif : attente de l'enceinte (sonde)
```

Puis `sudo systemctl restart klipper moonraker`. Ouvre **Auto PA** dans la
barre latérale de Mainsail, ou tape dans la console :

```
INDX_AUTO_PA TEMP=215 FILAMENT=PLA
INDX_MAX_FLOW TEMP=215 FILAMENT=PLA
```

Pour un nouveau filament, **+ Nouveau** dans la page **Filaments** de
l'interface crée son profil, puis sa page donne les étapes dans l'ordre (voir
[Étapes d'un filament](#étapes-dun-filament)) : température, débit
max, K, rétraction, test de flow ratio imprimé (préparé par l'outil, voir
[Test de flow ratio imprimé](#test-de-flow-ratio-imprimé-indx_flow_ratio_test)),
profil Orca final. En première ligne du G-code de démarrage d'Orca,
`INDX_AUTO_PA_CHECK QUIET=1` signale chaque impression dont les réglages ne
suivent pas les mesures.

---

**Partie 2 : Installation**

---

## Installation

### Prérequis

* **Kalico** (ou Klipper) avec la cellule de charge de l'INDX configurée en
  `[load_cell_probe]`. Calibrée de préférence : la mesure lit alors la force
  en grammes, sinon elle travaille sur les valeurs brutes du capteur.
* Le **module INDX de Kalico** (section `[indx]`), pour le ventilateur de
  l'outil.
* **numpy** dans l'environnement de Klippy (`~/klippy-env`). Kalico l'a
  déjà, `install.sh` l'installe sinon.
* **Moonraker** pour l'interface web, avec Mainsail ou Fluidd.
* L'**INDX Suite** n'est pas obligatoire. Avec son installation complète,
  `indx_auto_pa_suite.cfg` ajoute des réglages dans l'interface de la Suite
  (voir [Avec l'INDX Suite](#avec-lindx-suite)).

### Installer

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

### Ce que fait install.sh

Il ne refait que ce qui manque, et peut être relancé autant de fois que
nécessaire.

| quoi | où |
|---|---|
| lien du module de mesure | `~/klipper/klippy/plugins/indx_auto_pa` (Klipper : `klippy/extras`, exclu de son dépôt git) |
| liens des greffons facultatifs | `indx_heatsink_speed.py`, `indx_eddy_check.py`, `indx_chamber_soak.py`, au même endroit |
| numpy | vérifié, installé dans `~/klippy-env` s'il manque |
| `indx_auto_pa.cfg`, `indx_heatsink_speed.cfg`, `indx_chamber_soak.cfg` | copiés dans `~/printer_data/config/` s'ils n'y sont pas (jamais écrasés) |
| `indx_auto_pa_suite.cfg` | copié, et **mis à jour** s'il a changé (l'ancien gardé en `.bak`) : il n'est pas fait pour être modifié à la main |
| lien du composant Moonraker (interface) | `~/moonraker/moonraker/components/indx_auto_pa.py`, exclu du dépôt git de Moonraker |
| `[indx_auto_pa]` et `[update_manager indx_auto_pa]` | ajoutés à `moonraker.conf` s'ils manquent |
| entrée **Auto PA** de la barre latérale | ajoutée à `~/printer_data/config/.theme/navi.json`, en gardant tes entrées |
| dossier des résultats | `~/printer_data/config/indx_auto_pa/` |

Sous Kalico, le dossier `klippy/plugins/` est ignoré par son dépôt git :
Moonraker ne voit pas Kalico comme modifié.

### Activer dans printer.cfg

Après les includes de l'INDX Suite :

```ini
[include indx_auto_pa.cfg]           # mesures, macros AUTO_PA et MAX_FLOW
[include indx_auto_pa_suite.cfg]     # seulement avec l'INDX Suite (installation complète)
[include indx_heatsink_speed.cfg]    # facultatif : ventilateur de l'outil
[include indx_chamber_soak.cfg]      # facultatif : attente de l'enceinte, avec une sonde
```

`[indx_eddy_check]` (diagnostic du scanner) s'ajoute à la main, voir
[Vérifier le scanner](#vérifier-le-scanner-indx_eddy_check).

`indx_auto_pa_suite.cfg` contient une section `[indx_extension]` que seule
l'INDX Suite connaît : sans elle, Klipper refuserait de démarrer.

Puis redémarre les deux services. `RESTART` ne relance que Klipper, et
Moonraker ne charge ses composants qu'à son démarrage :

```bash
sudo systemctl restart klipper moonraker
```

### Mettre à jour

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

### Désinstaller

```bash
cd ~/INDX_auto_PA && ./uninstall.sh
```

Il retire les liens, l'entrée de la barre latérale et `[indx_auto_pa]` de
`moonraker.conf`. Retire ensuite toi-même les includes de `printer.cfg` (et
`[update_manager indx_auto_pa]` si tu veux), puis
`sudo systemctl restart klipper moonraker`. Les résultats restent dans
`~/printer_data/config/indx_auto_pa/`.

---

**Partie 3 : Les mesures**

---

## Pressure advance (INDX_AUTO_PA)

### Principe du pressure advance

La buse chauffée extrude **dans le vide**, Z 50 au-dessus du centre du
plateau. Elle alterne un débit lent (1,92 mm³/s, une seconde) et un débit
rapide (19,24 mm³/s, un quart de seconde), et répète ce cycle pour une
série de valeurs de K : de 0 à 0,08 par pas de 0,005, 8 cycles chacune. La
cellule de charge de la Smart Head mesure pendant ce temps la poussée du
filament dans la buse :

* **K trop bas** : la force monte et redescend lentement, la pression suit
  avec du retard ;
* **K trop haut** : pic au démarrage, creux à l'arrêt ;
* **bon K** : la force suit le créneau de la commande.

Un petit mouvement en Y (« wobble », environ 0,2 mm) accompagne chaque
extrusion : Klipper n'applique le pressure advance qu'aux mouvements qui
ont du XY.

Avec les réglages par défaut, une mesure prend environ 3 minutes et 400 mm
de filament.

Par rapport à PrusaPATuner :
* la mesure se fait dans Klippy : pas de G-code à imprimer, ni de
  télémétrie réseau ;
* pas de scipy : la corrélation passe par une FFT numpy ;
* les aires sont mesurées par rapport à la réponse idéale **lissée** par le
  `pressure_advance_smooth_time` de Klipper (fenêtre triangulaire centrée).
  Sans cette correction, le résultat serait trop haut d'environ
  smooth_time/2 ;
* le retard du filtre de la cellule de charge est compensé
  (`sensor_delay`, 3 ms par défaut).

### Les six estimateurs

| estimateur | ce qu'il mesure | bon K |
|---|---|---|
| `bd` | coût composite bd_pressure : dépassement, retards, stabilisation… | le minimum |
| `fall` | aire signée de la descente, par rapport à la réponse idéale | passage à zéro |
| `segments` | K + aire de descente / amplitude, cycle par cycle | médiane |
| `integral` | aire intégrale U1 | passage à zéro |
| `phase` | déphasage force/commande, par corrélation croisée | passage à zéro |
| `exp` | constante de temps de la réponse à chaque changement de débit | médiane des fronts |

L'estimateur `exp` vient des travaux sur le PA par cellule de charge dans
Klipper (forum Klipper, « Automatic PA calibration using hotend
loadcells ») : après chaque passage lent → rapide ou rapide → lent, la
force suit A + B·exp(−t/τ) + D·t (D absorbe la dérive du capteur), et la
constante de temps τ de la buse est le K. Le K réglé pendant la mesure ne
change que l'amplitude B, pas τ : chaque front de chaque K donne donc une
valeur. L'ajustement commence une demi-`smooth_time` après le front, là où
la commande lissée est stable, et les fronts mal ajustés (R² sous 0,6,
amplitude trop faible, τ au bord de la plage) sont écartés. Le résultat est
la médiane, avec un **intervalle de confiance à 90 %** (console, rapport,
interface).

Le K retenu est la **médiane** des estimateurs qui tombent dans la plage
balayée. `ESTIMATOR=` en choisit un seul. L'écart entre les estimateurs
est affiché : plus de trois pas de K d'écart veut dire qu'il faut regarder
les courbes avant de faire confiance au résultat.

### Chercher le K au lieu de tout balayer

Par défaut (`MODE=SECANT`, option `mode: secant`), la mesure ne passe pas
par toutes les valeurs de K de la plage (comme les modes Bisection et
Secant de KAPAT) :

1. elle mesure les deux bouts de la plage, `KSTART` et `KEND` ;
2. l'aire intégrale (estimateur `integral`) change de signe au bon K :
   s'il y a un changement de signe entre les deux bouts, la valeur
   suivante est prise par la méthode de la sécante, sur la grille de
   `KSTEP`, en resserrant l'encadrement d'au moins un quart à chaque fois ;
3. une fois l'encadrement réduit à un pas de K, elle mesure encore une ou
   deux valeurs de chaque côté, pour les autres estimateurs.

Sur la plage par défaut (17 valeurs), elle en mesure en général 6 à 8 : à
peu près deux fois moins de temps et de filament. Sans changement de
signe entre les deux bouts (plage mal choisie, mesure ratée), elle mesure
toute la grille et le dit. Chaque K est mesuré à part, après deux paliers
lents (la file de mouvements se vide entre deux valeurs, pour l'analyse).

`MODE=GRID` (ou `mode: grid`) mesure chaque valeur, comme avant : utile
pour regarder toutes les courbes, ou si la recherche tombe mal.

### Ce qui est propre à l'INDX

* **Cellule de charge** : celle de `[load_cell_probe]`, que Kalico garde
  dans cet objet. Sur l'INDX, l'extrusion fait **baisser** la force
  mesurée : le sens est détecté tout seul.
* **INDX Suite et le PA** : la Suite n'applique le PA que pendant
  l'impression d'un fichier, et le laisse à 0 le reste du temps. Pendant
  la mesure, le module règle donc le K directement sur l'extrudeur, puis
  remet la valeur d'avant. Le résultat passe par
  `SET_PRESSURE_ADVANCE ADVANCE=…` (sans `EXTRUDER=`), que la Suite garde
  comme valeur voulue pour les impressions.
* **Jamais de K = 0 pendant le balayage** (minimum `k_floor`, 0,001) : un
  passage de 0 à un K au milieu d'une extrusion force Kalico à vider toute
  la génération de pas. Ce passage n'a lieu qu'au début, machine à l'arrêt.
* **Un outil doit être sur la tête.** En mode un seul outil sans dock,
  mets-le avec `INDX_SEAT_TOOL_BY_HAND TOOL=0`.
* **`max_extrude_cross_section: 50`** de la Suite peut rester : le wobble
  est calculé pour respecter cette limite.
* Le **ventilateur de pièce** (la CPAP) est coupé pendant la mesure, puis
  remis à sa vitesse.
* **À lancer depuis la console ou l'interface**, jamais dans un fichier
  d'impression : la commande refuse de démarrer pendant une impression.

### Lancer une mesure de PA

1. Charge le filament. L'outil est sur la tête, et rien ne traîne sur le
   plateau sous la buse.
2. Lance la mesure depuis l'étape **Pressure advance** de la page du
   filament dans l'[interface web](#interface-web) (ou **Mesure libre**
   dans la page **Mesures**), ou dans la console :

   ```
   INDX_AUTO_PA TEMP=215 FILAMENT=PLA
   ```

   La macro `AUTO_PA` fait la même chose depuis le panneau des macros de
   Mainsail.
3. La machine prend l'origine si besoin, monte à Z 50 au centre, chauffe,
   puis extrude. Le filament tombe sur le plateau : retire-le ensuite.
4. Le résultat s'affiche dans la console, le K est appliqué et la mesure
   est enregistrée (voir [Résultats et fichiers](#résultats-et-fichiers)).

Exemples :

* PETG : `INDX_AUTO_PA TEMP=240 FILAMENT=PETG`
* TPU, plage plus haute et débits plus bas :
  `INDX_AUTO_PA TEMP=225 FILAMENT=TPU KEND=0.3 KSTEP=0.02 VFR=6 VFR_LOW=0.8`
* plus rapide, moins précis : `INDX_AUTO_PA TEMP=215 CYCLES=5 KSTEP=0.01`
* sans appliquer le résultat : `INDX_AUTO_PA TEMP=215 APPLY=0`

### Paramètres de INDX_AUTO_PA

Tous facultatifs. Sans paramètre, la commande prend les réglages de
l'INDX Suite s'il y en a, sinon ceux de `[indx_auto_pa]` (voir [Ordre de
priorité](#ordre-de-priorité)).

| paramètre | défaut | rôle |
|---|---|---|
| `FILAMENT=` | le filament chargé (INDX) | nom du filament : le profil et les fichiers de résultat |
| `TEMP=` | voir [Filament et température d'une mesure](#filament-et-température-dune-mesure) | température de buse (M109) |
| `PROFILE=` | `FILAMENT` | profil où enregistrer le résultat |
| `SAVE_PROFILE=` | 1 | 0 : ne pas enregistrer dans le profil |
| `KSTART=` `KEND=` `KSTEP=` | 0 / 0,08 / 0,005 | plage de K balayée |
| `CYCLES=` | 8 | cycles lent/rapide par valeur de K |
| `VFR=` `VFR_LOW=` | 19,24 / 1,92 | débits rapide / lent (mm³/s) |
| `TSLOW=` `TFAST=` | 1,0 / 0,25 | durée d'un palier lent / rapide (s) |
| `WARMUP=` | 4 | durée du premier palier lent, en nombre de paliers |
| `APPLY=` | 1 | 0 : ne pas appliquer le résultat |
| `ESTIMATOR=` | median | `median`, `bd`, `fall`, `segments`, `integral`, `phase` ou `exp` |
| `MODE=` | SECANT | `SECANT` : recherche du K ([détails](#chercher-le-k-au-lieu-de-tout-balayer)) ; `GRID` : toute la plage |
| `MAXFILAMENT=` | 600 | refuse un balayage plus long (mm de filament, compté sur toute la plage) |

Le bon K dépend du débit : il baisse quand le débit monte. Pour te
rapprocher de tes impressions, mets dans `VFR=` le débit volumique de ton
profil.

### Après la mesure de PA

* Le K est enregistré dans le [profil du filament](#profils-de-filament).
  Reporte-le aussi dans le **profil filament du slicer**, ou appelle
  `INDX_AUTO_PA_USE` après le G-code du slicer : le slicer remplace la
  valeur à chaque impression.
* `INDX_AUTO_PA_APPLY` réapplique le dernier résultat, ou une autre
  valeur avec `K=0.045`.
* `INDX_AUTO_PA_RESULT` affiche les derniers résultats.
* La mesure se fait dans l'air : elle ne voit pas la contre-pression de la
  couche précédente. C'est une bonne valeur de départ, à confirmer sur une
  impression.
* Elle vaut pour l'outil sur la tête et pour ce filament : refais-la pour
  chaque outil et chaque filament.
* Pendant la mesure, l'interface montre la **force en direct** (les 12
  dernières secondes, à 40 Hz).

### K validé à l'impression et recalage

La mesure se fait dans l'air, sans la contre-pression de la couche du
dessous. Si une impression donne un meilleur K (test de pressure advance
d'Orca, pièce avec des coins nets…), donne-le à l'outil :

```
INDX_AUTO_PA_PROFILE NAME=PETG KNOWN_K=0.045
```

ou, dans l'interface, **K validé à l'impression** dans l'étape **Pressure
advance** du filament. Ce K devient celui du profil (origine « validé à
l'impression »), et il est gardé avec la dernière mesure de ce profil
(son K médian et chacun de ses estimateurs) : une paire qui dit de combien
la mesure se trompe sur ton imprimante. `CLEAR=KNOWN_K` l'efface.

Le **recalage** se sert de ces paires pour corriger les mesures suivantes
(idée reprise de PrusaPATuner, qui ajuste ses poids sur un K connu) :

* avec **un** K validé, un facteur : K validé / K mesuré, appliqué à la
  médiane ;
* à partir de **deux**, chaque estimateur reçoit son propre facteur et un
  poids d'après son erreur (calculée en laissant de côté la paire testée
  dès trois paires) : le K recalé est la moyenne pondérée des estimateurs
  corrigés. Ceux qui suivent le mieux tes impressions comptent le plus.

Il est désactivé par défaut :

```
INDX_AUTO_PA_CALIBRATE            # l'état, les paires, l'erreur avant et après
INDX_AUTO_PA_CALIBRATE ENABLE=1   # les prochaines mesures sont recalées
INDX_AUTO_PA_CALIBRATE ENABLE=0
```

ou **Réglages**, **Recalage du K** dans l'interface. Une mesure recalée
garde le K mesuré à côté (`k_measured`), et sa provenance le dit
(« recalé sur 2 impression(s) : mesuré 0,0380 »). Le recalage ne s'applique
qu'avec `ESTIMATOR=median`.

**Réanalyser** : la capture brute de chaque mesure est gardée (`.npz`).
`INDX_AUTO_PA_REANALYSE ID=<mesure>` refait l'analyse sans rien extruder,
avec les estimateurs actuels et le recalage s'il est activé ;
`ALL=1` les reprend toutes, et `PROFILES=1` met aussi à jour le K des
profils qui viennent de ces mesures (pas un K saisi ou validé à la main).
Dans l'interface : **Réanalyser** sur une mesure, ou **Réanalyser toutes
les mesures** dans **Réglages**.

### PA selon le débit (INDX_PA_MODEL)

Le bon K baisse en général quand le débit monte. Orca peut en tenir compte
(**pressure advance adaptatif**) : il choisit le K de chaque trait d'après
son débit, à partir de mesures faites à plusieurs débits.

```
INDX_PA_MODEL FILAMENT=PLA TEMP=215 FLOWS=5,10,15,20
```

fait une recherche du K (voir [Chercher le K](#chercher-le-k-au-lieu-de-tout-balayer))
par débit rapide, environ 1 min 30 et 150 à 250 mm de filament chacune. Sans
`FLOWS=`, quatre débits : un quart, la moitié, trois quarts et la totalité
du débit max du profil (20 mm³/s sans débit max). Les autres paramètres sont
ceux d'`INDX_AUTO_PA` (`MODE=`, `KSTART=`, `KEND=`, `KSTEP=`, `CYCLES=`).

Chaque débit est une mesure normale, visible dans **Mesures**. Le K du
profil ne change pas ; les points (débit, K) vont dans le profil
(`pa_model`), puis dans l'export Orca : `adaptive_pressure_advance` activé
et une ligne `K,débit,accélération` par point. L'accélération est celle de
la mesure (`accel`, 1000) : dans l'air, seul le débit change, et Orca garde
le même K pour toutes les accélérations quand il n'en a qu'une. Le K du
profil reste la valeur de secours d'Orca (changements d'outil).

Si le K **monte** avec le débit, l'inverse de ce qu'Orca attend, la console
et l'interface le signalent : vérifie l'extrudeur avant d'activer le mode
adaptatif. Dans l'interface : **Mesurer à plusieurs débits**, dans l'étape
**Pressure advance** du filament. `CLEAR=PA_MODEL` efface les points.

---

## Débit max (INDX_MAX_FLOW)

### Principe du débit max

La buse extrude dans l'air, sans mouvement XY, par **paliers de débit
croissants** : de 5 à 35 mm³/s par pas de 1,5, deux secondes par palier.
Le test dure environ 45 s et consomme environ 350 mm de filament. Pour
chaque palier, le module relève la force de poussée une fois stabilisée,
ainsi que la température de buse et la puissance de chauffe.

Tant que la hotend fond assez vite, la force suit une courbe régulière qui
monte de moins en moins vite (F = a·Qᵇ + c, avec b < 1 : le plastique
fondu se fluidifie quand on le pousse plus fort). Quand la fusion ne suit
plus, le cœur du filament reste à moitié solide et la force décroche vers
le haut.

C'est le module Max Flow de PrusaPATuner, porté sans scipy. Le signe de
chauffe est un ajout.

### Les quatre signes de limite

| signe | ce qui se passe |
|---|---|
| force au-dessus de la courbe | la force dépasse nettement la courbe ajustée sur les bas débits : le cœur du filament ne fond plus |
| force instable | l'écart-type de la force dépasse 3 fois celui des bas débits, souvent avant le décrochage |
| chauffe | la buse passe 3 °C sous la consigne, ou la chauffe est à fond : elle ne suit plus |
| effondrement | la force chute après son maximum : l'extrudeur saute des pas |

La **limite** est le premier des trois premiers signes. L'effondrement ne
sert que si aucun autre n'est apparu. Le **débit max conseillé** est la
limite moins 15 %, comme le fait PrusaPATuner. Pour le profil du slicer,
l'[export Orca](#profil-pour-orcaslicer) prend une marge plus grande : 70 %
de la limite, pour des parois imprimées longtemps à débit constant.

### Lancer une mesure de débit max

Depuis l'étape **Débit max** de la page du filament dans l'interface (ou
**Mesure libre**), ou dans la console :

```
INDX_MAX_FLOW TEMP=230 FILAMENT=PETG
```

La macro `MAX_FLOW` fait la même chose depuis Mainsail. Si ton
`indx_auto_pa.cfg` date d'avant ce test, recopie la macro `MAX_FLOW`
depuis `config/indx_auto_pa.cfg` du dépôt : `install.sh` n'écrase pas ta
copie.

Exemples :

* hotend qui suit encore à 35 mm³/s : `INDX_MAX_FLOW TEMP=230 MAX=50 STEP=2`
* avec la CPAP à 60 %, plus proche de l'impression :
  `INDX_MAX_FLOW TEMP=230 FAN=60`

### Paramètres de INDX_MAX_FLOW

| paramètre | défaut | rôle |
|---|---|---|
| `FILAMENT=` | le filament chargé (INDX) | nom du filament : le profil et les fichiers de résultat |
| `TEMP=` | voir [Filament et température d'une mesure](#filament-et-température-dune-mesure) | température de buse |
| `PROFILE=` | `FILAMENT` | profil où enregistrer le résultat |
| `SAVE_PROFILE=` | 1 | 0 : ne pas enregistrer dans le profil |
| `MIN=` `MAX=` `STEP=` | 5 / 35 / 1,5 | paliers de débit (mm³/s) |
| `DWELL=` | 2 | durée d'un palier (s) |
| `SETTLE=` | 0,5 | part du début de chaque palier ignorée (mise en pression) |
| `WARMUP=` | 3 | extrusion au débit mini avant la mesure (s) |
| `DERATE=` | 0,15 | marge retirée de la limite |
| `FAN=` | 0 | ventilateur de pièce pendant le test (%) |
| `MAXFILAMENT=` | 600 | refuse un test plus long (mm de filament) |

### À savoir sur le débit max

* **Les derniers paliers peuvent faire sauter l'extrudeur.** C'est voulu :
  c'est le signe le plus tardif. Le test s'arrête de lui-même si la buse
  passe 15 °C sous la consigne (`flow_abort_drop`), si la chauffe se coupe
  (puissance à 0 avec la buse sous la consigne), si la consigne passe à 0,
  ou si le modèle de chauffe de Kalico s'éloigne trop de la mesure (voir
  plus bas).
  Avant chaque palier, le test laisse la file de mouvements descendre à
  0,6 s (Kalico en garde sinon jusqu'à 4 s d'avance, deux paliers) : il
  s'arrête au plus un palier après le problème. L'extrudeur marque donc un
  très court arrêt entre deux paliers, que la mesure ne prend pas en
  compte.
* **`max_extrude_only_velocity`** de `[extruder]` doit autoriser le palier
  le plus haut : 35 mm³/s font 14,6 mm/s de filament en 1,75. Sinon la
  commande refuse de démarrer et indique le MAX possible.
* **« Aucune limite atteinte »** : la hotend suit encore au dernier palier.
  Relance avec un MAX plus haut.
* **Ventilateur** : coupé par défaut. Un ventilateur qui souffle refroidit
  la buse et donne une limite plus basse, plus proche de l'impression.
* La détection de bouchon de l'INDX (`indx_clog`) ne compte pas les
  extrusions sans mouvement XY : elle ne se déclenche pas pendant ce test.
* Le chiffre est la limite de **fusion** dans l'air. En impression, la
  qualité (refroidissement des couches, contre-pression) peut demander
  moins.
* Les seuils viennent de PrusaPATuner, que son auteur présente comme une
  première version à régler sur des données réelles.
* À refaire pour chaque outil, filament et température : la limite monte
  avec la température.
* **Parois extérieures** : Orca distingue la perte de brillance, qui donne
  le débit max des parois extérieures, de la déformation des parois, qui
  donne le débit max. La mesure cherche donc aussi les **premiers signes**,
  avec des seuils deux fois plus doux (force à 2 σ ou 5 % au-dessus de la
  courbe, écart-type doublé, buse à 1,5 °C sous la consigne), moins la même
  marge. Le résultat s'affiche (« Parois extérieures : 14,0 mm³/s
  conseillés ») et va dans le profil. L'export Orca ne l'écrit pas : le
  réglage **Max external volumetric speed** n'existe que dans les versions
  récentes d'Orca. Les notes de l'export le donnent, avec la vitesse de
  paroi extérieure correspondante en 0,2 × largeur de buse.

---

### Chaleur du filament (INDX_FILAMENT_HEAT)

Kalico calcule la température que la buse INDX devrait avoir, à partir de la
puissance envoyée et de la chaleur que le filament emporte. Un chargement
par l'INDX met la valeur du préréglage du matériau. Si ton filament en
emporte plus, le calcul s'emballe à haut débit : `INDX heat watch ... the
heater model expects it 40 C hotter`, impression en pause, et un test de
débit max qui trouve la limite du calcul au lieu de celle de la fusion.

```
INDX_FILAMENT_HEAT FILAMENT=ESUN_ABS TEMP=250
```

mesure cette chaleur sur l'outil de la tête, filament déjà chargé ou non :
elle lance `LOAD_FILAMENT TOOL=<n> TYPE=<matériau> TEMP=<°C> MEASURE=1` de
l'INDX Suite (qui refuse sans `TYPE=` ni `TEMP=`), garde le matériau et la
couleur enregistrés, coupe la chauffe à la fin (`COOL=`), et enregistre la
valeur dans le profil. À faire avant le test de débit max.

Chaque nouveau chargement remet le préréglage. `INDX_FILAMENT_HEAT
RESTORE=1 FILAMENT=<nom>` remet la valeur du profil, sans chauffer ni
bouger. Dans l'interface, les étapes **Charger le filament**, **Choisir la
température** et **Débit max** le signalent, avec les boutons **Mesurer la
chaleur du filament** et **Remettre la valeur mesurée**. Refusé pendant une
impression, même en pause.

## Température et rétraction

Deux mesures de plus avec la cellule de charge, pour régler ce qu'on règle
d'habitude avec des pièces de test : la température du filament et la
longueur de rétraction. Les résultats vont dans le profil du filament, et
la page du filament les montre, chacune dans son étape, avec son formulaire.

### Tester les températures (INDX_FLOW_TEMPS)

Plus la buse est chaude, plus le plastique fond vite : le débit max monte,
mais de moins en moins. Au-delà, la chaleur en plus coûte en détails, en
surplombs et en suintement. `INDX_FLOW_TEMPS` mesure le débit max à
plusieurs températures (une mesure `INDX_MAX_FLOW` complète à chacune, de la
plus froide à la plus chaude) et en retient une :

* avec `TARGET=` (mm³/s) : la plus basse qui donne ce débit ;
* sans : la plus basse à moins de 10 % du meilleur débit mesuré.

À la fin, il propose aussi trois températures, pour choisir selon ce qui
compte pour la pièce (le test ne voit que la fusion : plus froid, des
détails plus nets et moins de fils ; plus chaud, de meilleures liaisons
entre couches, que la cellule de charge ne mesure pas) :

| Proposition | Température |
|---|---|
| **Débit max** | celle qui donne le plus haut débit (la plus froide en cas d'égalité) |
| **Compromis** | la plus basse à moins de 10 % du meilleur débit |
| **Qualité** | avec `TARGET=`, la plus basse qui donne ce débit ; sans, la plus basse à moins de 20 % du meilleur débit |

Quand plusieurs propositions tombent sur la même température, elles ne
font qu'une.

```
INDX_FLOW_TEMPS                                   # TEMP-10 à TEMP+10 par 5 °C
INDX_FLOW_TEMPS FILAMENT=ABS TEMPS=240,245,250,255 TARGET=25
INDX_FLOW_TEMPS FILAMENT=ABS PA=1                 # puis le K à la température retenue
```

| Paramètre | Par défaut | Rôle |
|---|---|---|
| `TEMPS=` | la température du filament −10, −5, 0, +5, +10 °C, gardées dans la plage du fabricant si le profil a une marque : la fenêtre glisse dans la plage (une température au bord de la plage, comme celle choisie la fois d'avant, garde ses cinq essais), et ne raccourcit que si la plage fait moins de 20 °C | de 2 à 8 températures |
| `TARGET=` | – | débit voulu (mm³/s) |
| `APPLY=` | 1 | 1 : la température retenue devient celle du profil, avec son débit max ; 0 : seulement noter les mesures |
| `PA=` | 0 | 1 : mesure ensuite le K à la température retenue (`INDX_AUTO_PA`) |
| `CHOICE=` | – | `flow`, `balance` ou `quality` : la température retenue est cette proposition (sinon la règle ci-dessus) |
| `SPACING=` | `temps_spacing` (40) | écart en mm entre les endroits où la tête se place pour chaque température ; 0 : toutes au même endroit |
| `SAVE_PROFILE=` | 1 | 0 : rien dans le profil |

Les autres paramètres d'`INDX_MAX_FLOW` (`MIN=`, `MAX=`, `STEP=`...) passent
à chaque mesure. Compte environ une minute par température, plus la chauffe,
et autant de filament qu'`INDX_MAX_FLOW` à chaque fois.

**Une place par température** : le filament extrudé dans le vide tombe en
tas sur le plateau. Pour que le tas d'une température ne gêne pas la
suivante, la tête se place à chaque fois à `SPACING=` mm de la précédente,
sur une grille autour du point de mesure (à droite, à gauche, devant,
derrière, puis en diagonale), toujours à 20 mm au moins des bords. Le point
de mesure lui-même reste libre pour la mesure du K qui suit. La console dit
où va chaque température.

**Dans l'interface**, le test ne choisit rien tout seul : la page lance
`INDX_FLOW_TEMPS ... APPLY=0`, puis, à la fin, ouvre **Choisir la
température** avec toutes les températures mesurées, les propositions
marquées sur les leurs ; le tableau de la série a aussi **prendre** sur
chaque ligne. **Utiliser cette température** la met
dans le profil avec son débit max (`INDX_FLOW_TEMPS_USE`). Si la case
**Mesurer ensuite le K à la température choisie** était cochée, le bouton
devient **Utiliser et mesurer le K** et lance `INDX_AUTO_PA` à cette
température. **Plus tard** laisse le profil tel quel ; l'étape **Choisir la
température** du filament passe alors à faire, avec un bouton pour rouvrir
le choix. Le choix vient après la dernière température : chaque
température est d'abord une mesure de débit max complète. Si la page a été
fermée ou rechargée pendant la série, ou a perdu Moonraker, elle pose la
question au prochain chargement, une fois l'imprimante au repos ; de même
pour une série lancée ailleurs (autre navigateur, console avec `APPLY=0`)
dont le profil attend encore son choix, sauf si tu as déjà répondu **Plus
tard** dans ce navigateur. Lancée en
console avec `APPLY=0`, la série donne à la fin la commande
`INDX_FLOW_TEMPS_USE` à compléter.

**Un rapport pour toute la série** : `temps_<filament>_<date>` (`.html`,
`.csv`, `.json`), en plus du rapport de chaque température. Il donne les
trois propositions, le tableau des températures (débit conseillé, limite et
signe qui l'a donnée, parois extérieures, coupure de chauffe éventuelle,
lien vers chaque mesure), la force selon le débit pour toutes les
températures sur un même graphique, le débit conseillé selon la
température, l'écart-type, la puissance de chauffe et les notes de chaque
mesure. Un palier pendant lequel la chauffe s'est coupée (ou à partir
duquel elle est restée coupée) est retiré des courbes : la force y vient
de la buse qui refroidit, pas de la fusion. Le `.csv` contient tous les
paliers de toutes les températures, avec une colonne `used` (0 pour ces
paliers retirés).

Pour mettre une autre proposition dans le profil, sans refaire le test :

```
INDX_FLOW_TEMPS_USE ID=temps_ABS_20261216-210931 TEMP=250
```

La température devient celle du profil, avec le débit max et la limite des
parois extérieures mesurés à cette température. Dans l'interface, c'est le
bouton **Mettre dans le profil** de la proposition.

Le K dépend de la température : après un changement, mesure-le à nouveau
(`PA=1`, ou l'étape **Pressure advance** du filament).

### Mesurer la rétraction (INDX_RETRACT_TEST)

Pendant l'extrusion, la cellule de charge lit la pression dans la buse.
Quand l'extrudeur s'arrête, cette pression ne tombe que lentement : c'est
elle qui fait suinter le plastique, puis les fils. Une rétraction tire le
filament en arrière et la fait chuter d'un coup.

`INDX_RETRACT_TEST` extrude à débit constant, s'arrête en rétractant d'une
longueur R, attend, remet le filament, et recommence pour chaque R. Pour
chacune, il compare la pression juste après la rétraction (de 0,05 à
0,35 s) à celle de l'extrusion. La rétraction conseillée est la plus courte
qui la fait passer sous le seuil (5 %) et l'y laisse pour les longueurs
suivantes.

```
INDX_RETRACT_TEST                                 # le filament chargé, à sa température
INDX_RETRACT_TEST FILAMENT=ABS SPEED=40 LENGTHS=0,0.2,0.4,0.6,0.8,1
```

La console donne, pour chaque longueur, la pression qui reste juste après la
rétraction et à la fin de la pause (en % de celle d'extrusion ; négative :
la rétraction aspire), et le temps de reprise : combien de millisecondes
l'extrusion suivante met à retrouver 90 % de sa pression.

| Paramètre | Par défaut | Rôle |
|---|---|---|
| `LENGTHS=` | 0, 0,2, 0,4, 0,6, 0,8, 1, 1,2, 1,6, 2 | longueurs testées (mm, au moins 3, jusqu'à 8) |
| `SPEED=` | 35 | vitesse de rétraction (mm/s) |
| `FLOW=` | 10 | débit de l'extrusion avant chaque rétraction (mm³/s) |
| `HOLD=` | 1 | pause après la rétraction (s) |
| `EXTRUDE=` | 2,5 | extrusion avant chaque rétraction (s) |
| `THRESHOLD=` | 5 | seuil de pression restante (% de celle d'extrusion) |
| `SAVE_PROFILE=` | 1 | 0 : rien dans le profil |

Le test dure environ 40 s et utilise une dizaine de centimètres de filament.
Le détail est dans `indx_auto_pa/retract_<filament>_<temp>C_<date>.csv`.

Règle le pressure advance d'abord : il réduit la rétraction nécessaire.

### Ce que ces deux mesures ne disent pas

* La température est choisie sur la fusion seulement. La tenue entre
  couches, l'état des surplombs, la brillance se jugent sur une pièce.
* La rétraction est mesurée dans l'air, buse immobile. En impression, les
  déplacements, le Z hop et l'essuyage changent la donne : c'est un point de
  départ, à confirmer avec le test de rétraction d'Orca (fils entre les
  tours). Une rétraction plus longue que nécessaire ne fait qu'aspirer et
  ralentir les reprises.
* Aucune des deux ne règle le débit (flow ratio) : c'est la quantité de
  plastique par millimètre de trait, qui dépend du diamètre réel du filament
  et de l'extrudeur. Le capteur de force ne le voit pas : voir le
  [test de flow ratio imprimé](#test-de-flow-ratio-imprimé-indx_flow_ratio_test).

---

## Profils de filament

Un profil garde, pour un filament, le **K**, le **débit max**, la
**température** retenue, la **rétraction** mesurés (ou saisis à la main), le
**flow ratio** choisi sur le test imprimé (ou saisi), la **marque** et la plage du
fabricant, avec la température et la buse de chaque mesure. Les profils sont
dans `~/printer_data/config/indx_auto_pa/profiles.json`.

### Ce que l'INDX fournit

Auto PA se sert de ce que l'INDX Suite sait déjà :

* **les noms de matériaux** : ceux des préréglages de l'INDX
  (`filament_presets` de `LOAD_FILAMENT` : PLA, PETG, ABS, ASA, PA, PC,
  TPU, et ceux que tu as ajoutés), avec leur température de chargement ;
* **le filament chargé** dans l'outil sur la tête : son matériau, sa
  température de chargement, sa buse et son nom (`t<n>_material`,
  `t<n>_temp`, `t<n>_nozzle`, `t<n>_name`, enregistrés par `LOAD_FILAMENT` et
  `INDX_SET_MATERIAL`).

Le K et le débit max ne sont pas rangés dans les préréglages de l'INDX : quand
on modifie un préréglage, `INDX_FILAMENT_PRESET` le reconstruit avec ses
seuls champs à lui, et une valeur ajoutée serait perdue. Kalico n'a pas de
profils de filament.

Sans l'INDX Suite, tout marche aussi : il faut seulement donner `FILAMENT=`
et `TEMP=`.

### Un profil se remplit tout seul

Chaque mesure enregistre son résultat dans le profil du filament (le nom de
`FILAMENT=`, ou `PROFILE=`), et le crée s'il n'existe pas :

* `INDX_AUTO_PA` y met le K, avec la température, le débit rapide, la date
  et la mesure d'où il vient ;
* `INDX_MAX_FLOW` y met le débit max conseillé, avec la limite trouvée, la
  température et le ventilateur ;
* `INDX_FLOW_TEMPS` y met les températures testées et, avec `APPLY=1`, celle
  retenue et son débit max ;
* `INDX_RETRACT_TEST` y met la rétraction conseillée et sa vitesse ;
* la première mesure donne aussi au profil sa température ; chaque mesure
  note la buse de l'outil avec son résultat, quand l'INDX la connaît.

**Un profil vaut pour une buse.** Sa buse se choisit à la création (la
fenêtre propose celle de l'outil, sinon 0,4) ou dans l'en-tête de sa page ;
sans elle, la première mesure lui donne celle de l'outil. Une mesure faite
avec une autre buse ne la change pas : elle est enregistrée avec sa propre
buse, la console prévient, et l'étape est marquée **à refaire**. Pour le
même filament sur une autre buse, crée un autre profil (`ABS_06` pour de
l'ABS en 0,6).

Le profil n'est **pas** mis à jour quand le résultat n'est pas sûr : K au bord
de la plage balayée, aucune limite de débit atteinte. `SAVE_PROFILE=0` (ou la
case de l'interface) mesure sans toucher au profil.

Les noms sont en majuscules, un seul mot : `pla silk` devient `PLA_SILK`. Un
profil peut porter un autre nom que son matériau (`PETG_CF` en PETG) : il
garde alors le matériau INDX à part.

### Filament et température d'une mesure

Sans `FILAMENT=`, la mesure prend le **filament chargé** dans l'outil sur la
tête, s'il est connu de l'INDX. Sans `TEMP=`, et si la buse n'a pas déjà une
consigne, elle chauffe à la première température trouvée dans cet ordre :

1. la température du **profil** ;
2. la température de chargement de l'outil, si c'est ce filament qui est
   chargé ;
3. la température du **préréglage INDX** du matériau.

La console dit ce qui a été pris (« filament chargé dans T0 : ABS »,
« TEMP=245 (préréglage INDX ABS) »). Avec une buse déjà en chauffe, la
mesure garde sa consigne. Sinon, sans rien de tout ça, `TEMP=` est demandé.
Une température hors de la plage de la marque du profil est signalée.

```
INDX_AUTO_PA                      # le filament chargé, à sa température
INDX_MAX_FLOW FILAMENT=PETG       # 240 °C, celle du préréglage INDX
INDX_AUTO_PA FILAMENT=PLA_SILK    # la température de son profil
```

### Appliquer le K d'un profil

```
INDX_AUTO_PA_USE                  # le profil du filament chargé
INDX_AUTO_PA_USE NAME=PETG_CF     # un profil donné
INDX_AUTO_PA_USE QUIET=1          # sans profil : ne rien changer, sans erreur
```

Sans `NAME=`, la commande cherche le profil au nom du filament chargé, puis un
profil de ce matériau. Elle passe par `SET_PRESSURE_ADVANCE ADVANCE=…`, que
l'INDX Suite garde comme valeur voulue pour les impressions.

Le slicer envoie souvent son propre `SET_PRESSURE_ADVANCE` en début
d'impression ou à chaque changement de filament. Pour que le profil gagne,
appelle `INDX_AUTO_PA_USE QUIET=1` **après** lui : à la fin de ton
`PRINT_START`, ou dans le G-code de début du filament du slicer.

Le débit max ne s'applique pas dans Klipper : c'est un réglage du slicer
(débit volumique max du profil filament).

### Étapes d'un filament

L'onglet **Calibration** de la page d'un filament (page **Filaments**)
donne ses étapes dans l'ordre où les mesures s'accordent entre elles.
Chaque étape montre son état et sa valeur ; celle en cours est ouverte, avec
ce qu'elle fait, son formulaire et le bouton pour la lancer. Rien n'oblige à
les suivre : chacune peut être lancée, refaite ou passée.

Avant les étapes, le profil : **+ Nouveau** ouvre la fenêtre **Nouveau
profil** (nom, matériau INDX, buse, marque dans l'Open Filament Database,
température). Un profil sans buse ou sans température le signale dans
l'en-tête de sa page ; la buse se choisit dans sa liste **Buse**.

| # | Étape | Ce qu'elle lance | Fait quand |
|---|---|---|---|
| 1 | Charger le filament | rien : charge-le avec la macro de l'INDX, puis **C'est chargé** | l'INDX indique ce filament dans un outil qui a la buse du profil, ou tu l'as confirmé |
| 2 | Choisir la température (facultatif) | `INDX_FLOW_TEMPS` | une température est retenue |
| 3 | Débit max | `INDX_MAX_FLOW` | mesuré à la température du profil |
| 4 | Pressure advance | `INDX_AUTO_PA` | K mesuré à la température du profil |
| 5 | Rétraction (facultatif) | `INDX_RETRACT_TEST` | mesurée |
| 6 | Flow ratio (facultatif) | `INDX_FLOW_RATIO_TEST` : préparer, imprimer, choisir le bloc le plus lisse (voir [Test de flow ratio imprimé](#test-de-flow-ratio-imprimé-indx_flow_ratio_test)) ; ou saisi à la main | choisi ou saisi |
| 7 | Profil Orca final | le profil Orca, à réimporter (même nom), et `INDX_AUTO_PA_CHECK QUIET=1` à mettre en tête du G-code de démarrage d'Orca | téléchargé depuis la dernière mesure |
| 8 | Vérifier une impression (facultatif) | `INDX_AUTO_PA_CHECK FILE=... FILAMENT=...` sur un G-code tranché avec ce profil | Orca suit les mesures (des écarts : **à corriger**) |

À savoir :

* **L'état vient du profil**, donc des mesures faites ailleurs (**Mesure
  libre**, console) comptent aussi. Si la température du profil change, le
  débit max et le K repassent à **à refaire**, et le profil Orca final aussi.
  Une mesure faite avec une autre buse que celle du profil est aussi **à
  refaire**.
* **Pourquoi cet ordre** : le K dépend de la température, donc il se mesure
  une fois celle-ci choisie ; la rétraction vient après le K, qui réduit la
  rétraction nécessaire. Le flow ratio vient après les deux, alors qu'Orca le
  place en tête de ses calibrations : chez Orca, le K et la rétraction se
  règlent sur des pièces imprimées, que le flow ratio change ; ici, ils se
  mesurent dans l'air et le flow ratio n'y change rien, tandis que le test de
  flow ratio imprimé, lui, se sert du K et de la rétraction (débuts et fins de
  lignes, déplacements entre les blocs).
* Chaque mesure reçoit `TEMP=` (la température du profil) : une buse déjà
  chaude à une autre température ne la change pas.
* Avant de lancer, la fenêtre de confirmation montre la commande et
  prévient si l'INDX indique un autre filament ou une autre buse dans
  l'outil.
* La mesure se suit dans la carte en haut de la page, quelle que soit la
  page ; l'arrêt d'urgence est dans la barre du haut.
* **Passer** saute une étape, **Reprendre** la remet ; une étape faite peut
  être refaite (ouvre-la, change les réglages, relance).
* Le profil est **prêt** une fois les étapes 1 à 7 faites ou passées : la
  vérification d'une impression reste facultative.
* **Reprendre un filament déjà créé** : sa ligne dans la liste de la page
  **Filaments**, ou **Continuer la calibration** dans l'**Accueil** pour
  celui qui est sur la tête.
* Ce que l'imprimante ne peut pas savoir (filament confirmé, étapes
  passées, profil Orca téléchargé) est gardé dans le navigateur.
* `INDX_FLOW_TEMPS` enregistre aussi le débit max : après l'étape 2,
  l'étape 3 est en général déjà faite.

### Test de flow ratio imprimé (INDX_FLOW_RATIO_TEST)

Le flow ratio (la quantité de plastique par millimètre de trait) ne se voit
qu'en imprimant. `INDX_FLOW_RATIO_TEST` prépare le test de flow ratio
d'Orca sans passer par Orca : une rangée de blocs plats de 28 mm, chacun
imprimé avec son propre flow ratio. Celui dont le dessus est le plus lisse
donne la valeur du filament.

Le G-code est écrit dans le dossier des G-code de l'imprimante
(`indx_flow_ratio_<FILAMENT>.gcode`), avec :

* la **règle d'extrusion d'Orca** : E par mm = (largeur − hauteur ×
  (1 − π/4)) × hauteur / section du filament × flow ratio, vérifiée ligne
  par ligne sur des fichiers d'Orca 2.5. La valeur choisie est donc celle à
  mettre dans le profil filament d'Orca (avec le flow ratio du process
  d'Orca à 1, ce que la commande vérifie) ;
* les **largeurs de ligne, hauteurs de couche, vitesses et accélérations**
  du dernier G-code d'Orca du dossier (ou de `FROM=`), de préférence un
  G-code tranché pour la buse du profil. S'il n'y en a que pour une autre
  buse, ses vitesses et son démarrage servent, avec les largeurs et
  hauteurs par défaut d'Orca pour la buse du profil, et la console le dit ;
* les **mesures du profil** : température (`TEMP=` sinon celle du profil),
  K, rétraction, et des vitesses limitées à la vitesse volumétrique max
  qu'Orca utiliserait (70 % de la limite de fusion) ;
* le **plateau** du fichier Orca s'il est du même matériau, sinon le milieu
  de la plage du fabricant, sinon une valeur par matériau (`BED=` pour la
  donner) ;
* un **objet par bloc** (`EXCLUDE_OBJECT_DEFINE`) avant le démarrage : le
  maillage adaptatif ne couvre que les blocs, et un bloc raté peut être
  annulé depuis Mainsail.

Chaque bloc a 5 couches : la première, 3 couches pleines, puis le dessus en
lignes parallèles. Le bloc 1 a une languette et se trouve aux X et Y les
plus petits ; les suivants vont vers les X croissants, rangée par rangée
vers les Y croissants. Le plan de la page le dessine avec X0 à gauche et Y0
devant, ce qui est le cas d'un Voron ; si ton plateau, vu de l'avant, ne
lui ressemble pas (repère : la languette), **inverser avant / arrière** et
**inverser gauche / droite** sous le plan le retournent. Le choix est gardé
dans la base de Moonraker (`indx_auto_pa`, `ft_view`), pour tous les
navigateurs.

**Le G-code de démarrage et de fin** sont ceux d'Orca, avec leurs
variables (`[bed_temperature_initial_layer_single]`,
`{nozzle_temperature_initial_layer[0]}`, `{if ...}{endif}`...) remplacées par
les valeurs du test. Ils viennent, dans l'ordre :

1. des options `flow_test_start:` et `flow_test_end:` de `[indx_auto_pa]` ;
2. de ce qui a été **collé dans la page** : la fenêtre **Préparer le test**
   les montre et permet de coller ceux d'Orca (Réglages de l'imprimante,
   G-code machine). Ils sont gardés dans
   `config/indx_auto_pa/orca_start.gcode` et `orca_end.gcode` ;
3. du dernier G-code d'Orca envoyé à l'imprimante.

Une ligne `INDX_AUTO_PA_CHECK` du démarrage est retirée (le test n'a pas de
réglages d'Orca à comparer). Une expression que le test ne sait pas
remplacer (un calcul comme `{nozzle_temperature[0] + 5}`) arrête la
préparation avec un message : colle un démarrage sans elle, ou mets l'option.

Dans la page, l'étape **Flow ratio (test imprimé)** du
[filament](#étapes-dun-filament), ou **Mesure libre**, **Flow ratio** :

1. **Préparer le test** : normal (±0,05 par 0,01, 11 blocs) ou fin (±0,02
   par 0,005, 9 blocs), autour du flow ratio du profil (sinon celui du
   dernier fichier Orca de ce matériau, sinon 1). La fenêtre suivante
   montre le fichier, la durée, le filament, la ligne de démarrage et le
   plan des blocs.
2. **Imprimer maintenant** : l'impression part par Moonraker, comme depuis
   Mainsail (plateau propre et vide).
3. **Choisir le meilleur bloc** : le plan du plateau, vu de dessus, avant
   en bas ; un clic sur le bloc le plus lisse, puis **Enregistrer**. Trop
   peu de flow : sillons entre les lignes du dessus ; trop : bourrelets,
   surface rugueuse. Entre deux blocs aussi bons, le plus bas.
4. Après un test normal, **Affiner** refait un test fin autour de la valeur
   choisie. Un bloc du bord est signalé : le meilleur peut être au-delà.

Dans la console :

```
INDX_FLOW_RATIO_TEST FILAMENT=PLA                     # prépare le test
INDX_FLOW_RATIO_TEST FILAMENT=PLA PRINT=1             # prépare et lance l'impression
INDX_FLOW_RATIO_TEST FILAMENT=PLA PICK=7              # bloc 7 : son flow ratio va dans le profil
INDX_FLOW_RATIO_TEST FILAMENT=PLA CENTER=0.97 STEP=0.005 COUNT=9   # test fin
```

| Paramètre | Par défaut | Rôle |
|---|---|---|
| `FILAMENT=` | le filament chargé | profil du filament |
| `TEMP=` | celle du profil, sinon de chargement, sinon le préréglage INDX | buse (°C) |
| `BED=` | voir plus haut | plateau (°C) |
| `CENTER=` | flow ratio du profil, sinon du fichier Orca du même matériau, sinon 1 | flow ratio du bloc du milieu |
| `STEP=` | 0,01 | écart entre deux blocs |
| `COUNT=` | 11 | nombre de blocs (3 à 15) |
| `FROM=` | le dernier G-code d'Orca | G-code d'Orca dont reprendre les réglages |
| `PRINT=` | 0 | 1 : lance l'impression |
| `PICK=` | – | enregistre le flow ratio du bloc n dans le profil |
| `INFO=` | 0 | 1 : seulement dire d'où viendraient le démarrage et la fin (pour la page) |

Le flow ratio choisi est marqué « test » dans le profil (avec le numéro du
bloc). L'export Orca le reprend et `INDX_AUTO_PA_CHECK` signale un écart de
plus de 0,005.

### Gérer les profils

Dans la page **Filaments** de l'interface, ou dans la console :

```
INDX_AUTO_PA_PROFILE                                  # la liste
INDX_AUTO_PA_PROFILE NAME=PETG_CF MATERIAL=PETG TEMP=250 NOTE="noir, 1 kg"
INDX_AUTO_PA_PROFILE NAME=PLA K=0.045 MAX_FLOW=18     # saisi à la main
INDX_AUTO_PA_PROFILE NAME=PLA FLOW_RATIO=0.973        # résultat du test de flow ratio d'Orca
INDX_AUTO_PA_PROFILE NAME=PLA RETRACT=0.6 RETRACT_SPEED=40   # rétraction saisie à la main
INDX_AUTO_PA_PROFILE NAME=PLA NOZZLE=0.6              # la buse du profil
INDX_AUTO_PA_PROFILE NAME=PLA CLEAR=FLOW              # efface le débit max (PA, FLOW, FLOW_RATIO, RETRACT, BRAND ou ALL)
INDX_AUTO_PA_PROFILE NAME=PLA DELETE=1                # supprime le profil
```

Une valeur saisie à la main est marquée « manuel » ; une mesure suivante la
remplace. Le flow ratio ne se mesure pas avec la cellule de charge (elle voit
une pression, pas le volume déposé) : il se choisit sur le
[test imprimé](#test-de-flow-ratio-imprimé-indx_flow_ratio_test), ou se saisit
après le test d'Orca (`FLOW_RATIO=`, ou le champ de la fenêtre Modifier). L'export Orca le reprend et `INDX_AUTO_PA_CHECK`
signale un écart de plus de 0,005. Dans la page Mesures, **Mettre dans le profil** remplace la
valeur du profil par celle d'une mesure plus ancienne.

Dans une macro : `printer.indx_auto_pa.profiles["PLA"].pa.k`,
`printer.indx_auto_pa.profiles["PLA"].flow.max_flow`,
`printer.indx_auto_pa.loaded.material`.

### Marque du filament (Open Filament Database)

Dans la fenêtre **Nouveau profil** ou **Modifier**, le champ **Marque et
filament** cherche dans l'[Open Filament Database](https://openfilamentdatabase.org)
(base ouverte des filaments par marque, licence MIT) : tape par exemple
`sunlu pla+` ou `amazon basics petg` et choisis la ligne. Le profil garde :

* la marque et le produit ;
* la plage de température de buse et de plateau du fabricant, et la densité ;
* le profil de la marque dans la bibliothèque de filaments d'Orca, s'il y en
  a un (par exemple `SUNLU PLA+ 2.0 @System`) ;
* et propose le nom, le matériau et la température du fabricant s'ils sont
  vides.

C'est le navigateur qui lit la base, pas l'imprimante : elle n'a pas besoin
d'Internet. La liste des profils de marque d'Orca est celle d'OrcaSlicer
2.5.4 (`web/orca_library.json`, refaite avec `scripts/orca_library.py`).

Tes mesures restent prioritaires sur les valeurs du fabricant. La plage du
fabricant sert à :

* `INDX_FLOW_TEMPS` sans `TEMPS=` : les températures testées restent dans la
  plage ;
* un avertissement quand une mesure ou la température du profil en sort
  (console, badge **hors plage** dans le tableau, fenêtre Orca).

Dans la console : `INDX_AUTO_PA_PROFILE NAME=SUNLU_PLA+ BRAND=SUNLU
PRODUCT="PLA+ 2.0" TEMP_MIN=205 TEMP_MAX=235 DENSITY=1.23`, et `CLEAR=BRAND`
pour l'enlever.

### Profil pour OrcaSlicer

Dans la page d'un filament, l'onglet **Orca** affiche les
réglages à mettre dans Orca, avec d'où vient chaque valeur, et **Télécharger le .json** télécharge un
profil filament prêt à importer (Fichier, Importer, Importer des
configurations). Orca ne peut pas lire les profils depuis l'imprimante :
on importe le fichier, ou on recopie les valeurs à la main.

| Réglage Orca | Valeur |
|---|---|
| Profil parent | le profil de la marque dans Orca s'il existe, sinon celui que l'Open Filament Database choisit (par exemple `Generic PLA Matte @System`), sinon `Generic <matériau> @System` ; un menu de la fenêtre permet de changer |
| Marque, densité, plateau, enceinte | ceux du fabricant (Open Filament Database), quand le profil a une marque |
| Température de buse | celle du profil (choisie par `INDX_FLOW_TEMPS`, ou celle de la mesure) |
| Pressure advance | le K du profil |
| Vitesse volumétrique max | 70 % de la limite de fusion mesurée (le plastique sort plus froid près de la limite) |
| Rétraction (remplacements du filament) | longueur et vitesse de `INDX_RETRACT_TEST` |
| Flow ratio | celui du profil (test imprimé, ou saisi) |
| Ventilateur | les puissances réelles du matériau, converties pour le `[fan]` de Klipper |

Le ventilateur tient compte de la config : avec `min_power` (Kalico), une
valeur Orca non nulle donne `min_power + valeur × (max_power - min_power)` ;
avec `off_below` (Klipper), `valeur × max_power`, et rien en dessous du
seuil. Avec `min_power: 0.2`, les 10 % d'Orca font 28 % réels. ABS, ASA, PC
et PA : ventilateur éteint sur les couches normales (adhésion entre
couches), seulement sur les couches courtes, les surplombs, les ponts et les
interfaces de support.

Le profil s'appelle `<NOM> INDX Auto PA` (avec la buse si ce n'est pas
0,4) : un nouvel import remplace l'ancien. Il est écrit comme un profil
utilisateur, comme Orca écrit les siens. La fenêtre signale ce qui manque
ou ne colle pas (K mesuré à une autre température, température hors de la
plage du fabricant, pas de débit max, flow ratio à calibrer dans Orca).

Si l'import échoue avec un profil de marque comme parent (« 0 imported »),
ton Orca est plus ancien que la liste : mets-le à jour ou choisis le parent
générique dans le menu.

### Vérifier les réglages d'Orca

Orca ne peut pas être lu depuis l'imprimante, mais il écrit tous ses réglages
à la fin de chaque G-code. `INDX_AUTO_PA_CHECK` les lit et les compare au
profil Auto PA du filament :

| réglage | « à changer » quand |
|---|---|
| filament | le fichier est découpé pour un autre matériau que celui chargé dans l'outil (G-code seulement) |
| température de buse | plus de 2,5 °C d'écart avec celle du profil |
| pressure advance | désactivé dans Orca, ou K à plus de 8 % (0,002 au moins) du K mesuré |
| vitesse volumétrique max | au-dessus de 70 % de la limite de fusion mesurée (« marge » quand elle est bien en dessous) |
| rétraction | plus de 0,1 mm d'écart avec celle d'`INDX_RETRACT_TEST` |
| flow ratio | plus de 0,005 d'écart avec celui du profil |
| plage du fabricant | la température d'Orca en sort (profil avec une marque) |

Le profil comparé : celui nommé dans le profil Orca (`<NOM> INDX Auto PA`),
sinon celui du filament chargé s'il est du même matériau, sinon celui du
type de filament du fichier ; ou `FILAMENT=`.

```
INDX_AUTO_PA_CHECK FILE=benchy.gcode     # un G-code du dossier de l'imprimante
INDX_AUTO_PA_CHECK QUIET=1               # le fichier en impression ; rien si tout va
INDX_AUTO_PA_CHECK STOP=1                # arrête l'impression si ça diffère
```

En première ligne du G-code de démarrage d'Orca, `INDX_AUTO_PA_CHECK QUIET=1`
prévient dans la console à chaque impression dont le profil Orca ne suit
pas les mesures (le profil imprimante généré pour ce dépôt l'a).

Dans la page **Orca**, la carte **Vérifier les réglages d'Orca** liste les derniers
G-code de l'imprimante (bouton **Comparer**) et accepte les profils filament
Orca glissés depuis l'ordinateur (sur Mac :
`~/Library/Application Support/OrcaSlicer/user/default/filament/`, avec
Cmd+Maj+G dans le Finder ; sous Windows :
`%APPDATA%\OrcaSlicer\user\default\filament` ; sous Linux :
`~/.config/OrcaSlicer/user/default/filament`). Un
profil glissé est copié dans `config/indx_auto_pa/orca/` pour la
comparaison ; **Corriger** télécharge ce même profil, sous son nom, avec les
valeurs mesurées et le ventilateur adapté : réimporté dans Orca, il remplace
l'ancien et garde tous ses autres réglages.

---

**Partie 4 : Interface**

---

## Interface web

### Ouvrir l'interface

* **Auto PA** dans la barre latérale de Mainsail, à côté de « INDX » ;
* ou `http://<adresse-de-l-imprimante>/server/indx_auto_pa/web/`, qui
  marche aussi avec Fluidd et sur téléphone.

La page reprend l'apparence de Mainsail : menu à gauche, cartes à bandeau
de titre, boutons en majuscules, sombre par défaut (voir
[Thème clair ou sombre](#thème-clair-ou-sombre)). La barre du haut montre
l'état de Klipper, la température de buse, celle de l'enceinte (avec
`[indx_chamber_soak]`), le bouton du thème, le bouton **EN**/**FR**, le
retour à Mainsail et l'**arrêt d'urgence** (M112, après confirmation),
toujours visible.

Au-dessus de chaque page :
* un message jaune si Klipper n'est pas prêt, si `[indx_auto_pa]` manque dans
  `printer.cfg` ou si une impression est en cours ;
* pendant l'attente de l'enceinte, sa progression avec le bouton **Passer
  l'attente** ;
* pendant une mesure, une carte avec l'étape (origine, chauffe, balayage,
  analyse), une barre de progression, la **force en direct** de la cellule
  de charge et, repliée, la console de Klipper.

Sur téléphone, le menu devient une barre en bas de l'écran ; la liste des
filaments et la page d'un filament s'affichent l'une après l'autre.

Le menu a six pages ; l'adresse garde la page (`#filaments/PLA`, `#results`...),
donc le bouton Retour du navigateur et les favoris marchent.

| Page | Ce qu'elle montre |
|---|---|
| **Accueil** | le filament sur la tête et où en est sa calibration, ce qui reste à faire, les dernières mesures, la dernière vérification Orca |
| **Filaments** | un profil par filament : ses étapes dans l'ordre, chacune avec son formulaire, ses valeurs, ses mesures et son profil Orca |
| **Mesures** | toutes les mesures enregistrées, leurs courbes, et la **Mesure libre** |
| **Imprimante** | ce qui vaut pour tous les filaments : setup INDX, scanner, mouvement, enceinte et ventilateurs |
| **Orca** | la vérification des réglages d'Orca et le G-code de démarrage et de fin du test de flow ratio |
| **Réglages** | la langue, le thème, les valeurs par défaut des mesures |

### Accueil

* **Filament sur la tête** : celui que l'INDX indique dans l'outil sur la
  tête, avec un anneau du nombre d'étapes faites (par exemple 5/8), la
  prochaine étape, ses valeurs (K, débit max, rétraction, flow ratio) et
  **Continuer la calibration**, qui ouvre sa page. Sans profil : **Créer le
  profil**, avec son nom déjà rempli.
* **À faire** : les calibrations de l'imprimante qui manquent (dont un
  `SAVE_CONFIG` en attente) et, pour chaque filament, sa prochaine étape à
  faire ou à refaire. Le chargement du filament n'y figure pas : c'est un
  rappel, pas une tâche.
* **Dernières mesures** : les cinq plus récentes ; un clic ouvre la mesure.
* **Orca** : le résultat de la dernière comparaison, ou un bouton pour
  comparer le dernier G-code envoyé à l'imprimante.

### Filaments

À gauche, les profils avec leur avancement (le filament sur la tête en
premier, avec **sur T0**) et une recherche ; **+ Nouveau** crée un profil
(voir [Marque du filament](#marque-du-filament-open-filament-database)). Le
filament chargé qui n'a pas encore de profil y figure aussi : un clic le
crée.

À droite, la page du filament :
* l'en-tête : matériau, **Buse** (une liste : la changer met à jour le
  profil), température (**hors plage** si elle sort de celle du fabricant),
  marque, note ; **Appliquer K**, **Modifier**, **Supprimer** ;
* **Calibration** : les [étapes du filament](#étapes-dun-filament), avec leur
  état. L'étape en cours est ouverte ; un clic sur le titre d'une autre
  l'ouvre. Une étape de mesure contient son formulaire (température remplie
  avec celle du profil, réglages avancés repliés, estimation de la durée et
  du filament) et **Lancer la mesure**. L'étape **Pressure advance** a en
  plus **K validé à l'impression** et **PA selon le débit (adaptatif
  d'Orca)** ; l'étape **Débit max** donne la limite des parois
  extérieures ;
* **Mesures** : les valeurs du profil avec leur origine (mesurée ou saisie,
  température, date) et les mesures de ce filament ; un clic ouvre la
  mesure ;
* **Orca** : les réglages du profil filament Orca avec d'où vient chaque
  valeur, **Télécharger le .json** (voir
  [Profil pour OrcaSlicer](#profil-pour-orcaslicer)), et la comparaison d'un
  G-code tranché avec ce profil.

Après une mesure lancée depuis une étape, la page reste sur le filament et
un message propose **Voir la mesure**.

### Mesures

À gauche, toutes les mesures enregistrées, les plus récentes en haut. À
droite, la mesure choisie : le résultat en grand, la courbe principale, puis
**Détails techniques**, replié.

**Filtres**, au-dessus de la liste : le type (**Tout**, **PA**, **Débit**,
**Rétraction**, avec leur nombre) et, quand il y en a plusieurs, le
filament. Le navigateur s'en souvient.

**Pressure advance :**
* le K, **fiable** ou **à vérifier** avec le nombre d'estimateurs d'accord
  (à 1,5 pas de K près), sa provenance et les mises en garde (K au bord de
  la plage, estimateurs en désaccord) ;
* l'intervalle à 90 % de l'estimateur exponentiel, et, pour une recherche,
  le nombre de K mesurés sur la grille ;
* le **cycle médian**, avec un curseur pour parcourir les K (au départ sur
  le K retenu) et la case « tous les K » pour les voir tous en gris ;
* **Réanalyser** refait l'analyse sur la capture enregistrée (voir
  [K validé à l'impression et recalage](#k-validé-à-limpression-et-recalage)) ;
* dans les détails : les six estimateurs, chacun avec un bouton
  **appliquer**, leurs courbes et le tableau par K.

**Débit max :**
* le débit conseillé, la limite et le signe qui l'a donnée, la force selon
  le débit avec la courbe des bas débits ;
* dans les détails : les signes de limite, l'écart-type, la température et
  la puissance de chauffe, la capture complète et le tableau par palier.

**Températures** (une série `INDX_FLOW_TEMPS`) :
* les trois propositions (**Débit max**, **Compromis**, **Qualité**), avec
  leur débit, leurs parois extérieures et la raison du choix. Celle qui est
  dans le profil est encadrée ; les autres ont un bouton **Mettre dans le
  profil** ;
* la force selon le débit, une courbe par température, et le tableau des
  températures, avec **voir** pour ouvrir la mesure de chacune ;
* dans les détails : le débit conseillé selon la température (avec les
  coupures de chauffe), l'écart-type, la puissance de chauffe, l'écart de
  la buse à sa consigne et les notes de chaque température.

L'étape **Choisir la température** d'un filament a un bouton **Voir la
série et ses propositions**.

**Rétraction :**
* la rétraction conseillée, le débit et la vitesse de la mesure, la
  pression restante selon la longueur (juste après l'arrêt et en fin de
  pause) ;
* dans les détails : la reprise après la rétraction et le tableau par
  longueur.

**Partout :**
* au survol, une infobulle donne les valeurs ;
* un clic sur une série de la légende la masque ;
* **comparer** : coche une ou deux autres mesures du même type pour
  superposer leurs courbes (deux filaments, deux températures…) ;
* boutons : appliquer le K, **mettre dans le profil** (remplace la valeur
  du profil par celle de cette mesure), télécharger le rapport HTML ou le
  CSV, supprimer la mesure.

**Mesure libre** lance une mesure sans passer par les étapes d'un filament,
pour un essai ou un filament sans profil : **Températures**
(`INDX_FLOW_TEMPS`), **Débit max**, **PA**, **Rétraction**
(`INDX_RETRACT_TEST`) ou **Flow ratio** (la préparation du
[test imprimé](#test-de-flow-ratio-imprimé-indx_flow_ratio_test)) :
* **Filament** : le champ propose les profils et les préréglages de l'INDX.
  Vide, c'est le filament chargé. Une ligne dit quel filament et quelle
  température la mesure prendra, et ce que contient déjà son profil. La
  case **Enregistrer dans le profil du filament** est cochée par défaut.
* Les champs vides prennent les valeurs par défaut, affichées en gris
  (celles de l'INDX Suite ou de `[indx_auto_pa]`).
* **Continuer** montre la commande exacte avant de lancer ; à la fin, la
  page ouvre la nouvelle mesure (un test des températures : le rapport de
  la série).

Les boutons qui lancent quelque chose sont grisés tant qu'une mesure ou une
impression est en cours.

### Imprimante

Ce qui est calibré sur l'imprimante et ce qui manque, une carte par partie.
Rien n'est mesuré pour l'afficher : la page lit ce que Klipper et l'INDX
Suite savent déjà. **Actualiser** relit tout, et fait recalculer à l'INDX
Suite l'état de son setup (`INDX_STATUS QUIET=1`, qui ne bouge rien). Le
menu montre le nombre de calibrations à faire.

| Partie | D'où ça vient | Ce qui compte comme fait |
|---|---|---|
| Setup INDX | `_INDX_STATE` de l'INDX Suite | chaque étape du setup ; **Reprendre le setup** lance `INDX_SETUP` à l'étape suivante. Le temps de chauffe du plateau (étape facultative de l'INDX) est marqué facultatif |
| Scanner | `[probe_eddy_current]` dans la config | courant de la bobine (`reg_drive_current` différent de 0), calibration de hauteur (`calibrate`), carte de torsion (`[axis_twist_compensation <scanner>]` mesurée), maillage du début d'impression au scanner (`INDX_PRINT_SETUP MESH=scanner`, facultatif) |
| Mouvement | `[input_shaper]`, `[skew_correction]`, `bed_mesh`, `phase_correction` | fréquences de l'input shaper enregistrées ; profils d'équerrage (facultatif) ; maillages enregistrés (pour info) ; avec [klipper-phase-correction](https://github.com/tetsu97/klipper-phase-correction) : profil mesuré, à jour avec le réglage des pilotes, activé et appliqué à chaque moteur ; drivers des moteurs (`tmc…`) : type, courant, stealthChop, réglés ou non par [klipper_tmc_autotune](https://github.com/andrewmcgr/klipper_tmc_autotune) (`autotune_tmc`), et leur température quand le driver la donne (TMC2240, TMC5160), à faire à partir de 100 °C ; `max_velocity` et `max_accel`, avec un bouton **Mesurer** si [klipper_auto_speed](https://github.com/Anonoei/klipper_auto_speed) est installé (`AUTO_SPEED`) ou **Tester** si la macro `TEST_SPEED` du [guide d'Ellis](https://ellis3dp.com/Print-Tuning-Guide/articles/determining_max_speeds_accels.html) l'est ; les vibrations selon la vitesse avec [Shake&Tune](https://github.com/Frix-x/klippain-shaketune) (`CREATE_VIBRATIONS_PROFILE`). Ces outils s'installent à part : la page dit seulement s'ils sont là et les lance |
| Enceinte et ventilateurs | `[indx_chamber_soak]`, `[fan]`, `[indx_heatsink_speed]` | pour info : température de l'enceinte et sa sonde, `min_power` ou `off_below` du ventilateur de pièce (repris par l'export Orca), vitesse du ventilateur du radiateur |

Un bouton lance la commande qui manque (calibration du scanner,
`SHAPER_CALIBRATE`, carte de torsion...), après une confirmation qui la
montre. Ces commandes font bouger ou chauffer l'imprimante et certaines
posent des questions dans Mainsail : suis-les dans sa console.

Quand des valeurs attendent `SAVE_CONFIG`, un bandeau le dit, avec le
bouton (Klipper redémarre).

Les filaments ne sont plus ici : chacun a sa page dans **Filaments**.

### Orca

* **Vérifier les réglages d'Orca** : les derniers G-code de l'imprimante et
  les profils Orca glissés depuis l'ordinateur, comparés aux mesures (voir
  [Vérifier les réglages d'Orca](#vérifier-les-réglages-dorca)). La liste
  **Profil Auto PA** force le profil de la comparaison.
* **G-code de démarrage et de fin du test de flow ratio** : ce que le
  [test imprimé](#test-de-flow-ratio-imprimé-indx_flow_ratio_test)
  utilisera, et d'où ça vient (dernier fichier Orca, texte collé, ou options
  de `[indx_auto_pa]`). **Enregistrer** garde ce qui est collé ; **Reprendre
  le dernier G-code d'Orca** l'oublie. La page le demande à l'imprimante
  avec `INDX_FLOW_RATIO_TEST INFO=1`, qui ne bouge rien.

### Réglages

* **Langue** : français ou anglais (voir [Français ou anglais](#français-ou-anglais)).
* **Thème** : **Comme Mainsail**, **Sombre** ou **Clair** (voir
  [Thème clair ou sombre](#thème-clair-ou-sombre)).
* **Recalage du K** : les K validés à l'impression, l'écart avec la mesure
  avant et après recalage, le bouton **Activé** / **Désactivé** et
  **Réanalyser toutes les mesures** (voir
  [K validé à l'impression et recalage](#k-validé-à-limpression-et-recalage)).
* **Mesures** : les valeurs par défaut de `[indx_auto_pa]` (plage de K,
  recherche, débits, paliers, marge...), prises quand un champ reste vide.
  Elles se changent dans `indx_auto_pa.cfg`, puis au redémarrage de Klipper.

### Thème clair ou sombre

Trois choix, dans **Réglages** :
* **Comme Mainsail** (par défaut) : le mode clair ou sombre et la couleur
  principale choisis dans les réglages de Mainsail, que la page lit dans la
  base de données de Moonraker (`mainsail` / `uiSettings`). Sans réglage
  dans Mainsail : sombre et bleu, comme Mainsail ;
* **Sombre** ou **Clair**, pour ce navigateur, quel que soit Mainsail.

Le bouton soleil ou lune de la barre du haut passe directement de l'un à
l'autre. Le choix est gardé dans le navigateur et s'applique avant
l'affichage de la page.

La couleur principale de Mainsail sert aux accents (menu, onglets,
courbes) ; pour les boutons pleins et les liens, la page l'assombrit ou
l'éclaircit juste assez pour que le texte reste lisible (contraste d'au
moins 4,5:1).

### Comment elle fonctionne

Comme celle de l'INDX Suite, la page est servie par Moonraker, sur
`/server/indx_auto_pa/web/`. Les configurations nginx standard de Mainsail
et Fluidd lui passent déjà `/server/` : nginx n'a pas besoin d'être modifié.

Le composant Moonraker (`moonraker_extras/indx_auto_pa.py`, chargé par la
section `[indx_auto_pa]` de `moonraker.conf`) ne fait que servir les
fichiers du dossier `web/`. La page n'utilise ensuite que l'API standard de
Moonraker :
* le websocket, pour lancer les commandes, suivre l'état de Klipper et
  recevoir ses messages ;
* le gestionnaire de fichiers, pour lire et supprimer les résultats dans
  `config/indx_auto_pa/`, y déposer les profils Orca à comparer et le
  fichier qui passe l'attente de l'enceinte, et lister les G-code.

Aucune bibliothèque externe : elle marche sans accès à Internet, sauf la
recherche de marque (l'Open Filament Database, lue par le navigateur).

### Français ou anglais

L'interface et les messages de la console sont en français par défaut. Le
bouton **EN** de la barre du haut (ou **Réglages**, **Langue**) passe la page en anglais (il devient **FR** pour
revenir) :

* le choix est gardé dans le navigateur ;
* il est envoyé à l'imprimante (`INDX_AUTO_PA_LANGUAGE`), donc les messages
  de la console, les rapports HTML et les messages des greffons
  (`INDX_CHAMBER_SOAK`, `INDX_EDDY_CHECK`, `SET_INDX_HEATSINK_SPEED`)
  passent aussi en anglais ;
* un navigateur qui n'a encore rien choisi prend la langue de l'imprimante.

Sans la page :

```
INDX_AUTO_PA_LANGUAGE LANG=en     # messages en anglais
INDX_AUTO_PA_LANGUAGE LANG=fr     # retour au français
INDX_AUTO_PA_LANGUAGE             # langue actuelle
```

Le choix est enregistré dans `config/indx_auto_pa/settings.json` et tient
après un redémarrage. Sans ce fichier, c'est l'option `language:` de
`[indx_auto_pa]` (`fr` par défaut) qui décide :

```ini
[indx_auto_pa]
language: en
```

Les noms des commandes et de leurs paramètres ne changent pas. Une mesure
faite en français garde ses notes en français dans son rapport HTML ; la
page traduit celles qu'elle reconnaît.

Les textes anglais sont dans `web/i18n_en.js` : une seule liste « texte
français → texte anglais », lue par la page et par les greffons. Pour
corriger une traduction, change la valeur anglaise ; le test
`tests/test_i18n.py` vérifie que chaque texte du code y est, avec les mêmes
`%s` / `%d` dans le même ordre.

## Avec l'INDX Suite

Avec l'installation complète de l'INDX Suite, ajoute
`[include indx_auto_pa_suite.cfg]`. Le module est alors déclaré comme
extension INDX :

* il apparaît dans `INDX_STATUS` et dans le journal de support ;
* ses principaux réglages sont dans l'interface de la Suite, sous
  Réglages, Extensions, **Auto PA** :

| réglage | défaut |
|---|---|
| K le plus haut du balayage PA | 0,08 |
| pas de K | 0,005 |
| cycles par K | 8 |
| retard du filtre de la cellule de charge | 3 ms |
| débit le plus haut du test de débit max | 35 mm³/s |
| pas de débit | 1,5 mm³/s |
| marge retirée du débit max | 15 % |
| ventilateur de pièce pendant le test de débit | 0 % |

Les valeurs réglées là passent avant celles de `[indx_auto_pa]`, et un
paramètre tapé dans la commande passe avant les deux. Elles sont gardées
par la Suite, comme ses propres réglages.

L'attente de l'enceinte se branche sur le démarrage d'impression de la Suite
avec `INDX_PRINT_SETUP BEFORE_HOME=INDX_CHAMBER_SOAK` (voir [Attente de
l'enceinte](#attente-de-lenceinte-indx_chamber_soak)).

---

**Partie 5 : Outils pour la tête INDX**

---

## Ventilateur de l'outil (indx_heatsink_speed)

### Ce que fait Kalico

Le ventilateur qui refroidit le dissipateur de l'outil n'a pas de section
dans `printer.cfg`. C'est le module INDX de Kalico qui le crée et le pilote
lui-même (`klippy/extras/indx/heatsink_fan.py`), et Mainsail l'affiche sous
le nom « Indx Heatsink ». Il tourne **à 100 %** dès que :

* une chauffe de la carte INDX a une consigne, même basse ;
* ou la buse est à **40 °C** ou plus ;
* ou un moteur de la carte INDX, celui de l'extrudeur, est activé, même
  buse froide. `M84` le coupe.

La vitesse et le seuil sont écrits en dur dans le code de Kalico : aucune
option ne les change. Le greffon `indx_heatsink_speed` les rend réglables
sans modifier Kalico.

### Activer le greffon

`install.sh` le met en place et copie `indx_heatsink_speed.cfg` dans
`~/printer_data/config/`. Dans `printer.cfg` :

```ini
[include indx_heatsink_speed.cfg]
```

puis `RESTART`. Le fichier contient :

```ini
[indx_heatsink_speed]
speed: 0.7
#min_speed: 0.4
#on_temp: 40
```

Si `SET_INDX_HEATSINK_SPEED` répond « Unknown command », voir [Unknown
command](#unknown-command).

### Baisser la vitesse

`speed:` plafonne la vitesse quand le ventilateur tourne (1.0 = 100 %).
Pour essayer sans redémarrer :

```
SET_INDX_HEATSINK_SPEED SPEED=0.6
```

La commande s'applique tout de suite et affiche les tours par minute. Sans
paramètre, elle affiche juste l'état. La valeur tient jusqu'au prochain
redémarrage : reporte celle que tu gardes dans `speed:`.

Le plancher est 0,4 (`min_speed`) : sous 1000 tr/min pendant 5 s, Kalico
croit le ventilateur bloqué et arrête l'imprimante. À fond, le ventilateur
de l'INDX fait plus de 19 000 tr/min, ce qui laisse de la marge.

### Changer le seuil de température

`on_temp:` (de 25 à 60 °C) remplace le seuil de 40 °C : le ventilateur
démarre quand la buse l'atteint, et s'arrête quand elle redescend en
dessous. Ça joue surtout sur le refroidissement après une impression.

```ini
[indx_heatsink_speed]
speed: 0.7
on_temp: 45
```

Avec `on_temp:` dans la config, `SET_INDX_HEATSINK_SPEED ON_TEMP=50`
l'essaie en direct. Sans `on_temp:`, c'est la vérification de Kalico qui
tourne, avec 40 °C, et `ON_TEMP=` est refusé.

### Ce qui ne change pas

* Une consigne de chauffe ou le moteur de l'extrudeur activé allument
  toujours le ventilateur, comme dans Kalico.
* Il repasse à 100 % si Klipper s'arrête (vitesse d'arrêt réglée sur la
  carte).
* La détection de blocage de Kalico reste active.

Avec `on_temp:`, le greffon fait lui-même la vérification de Kalico, avec
les mêmes règles et ce seuil.

### Précautions

* **Heat creep** : moins d'air sur le dissipateur, c'est plus de risque de
  bouchon, surtout en PLA dans une enceinte chaude. Descends la vitesse par
  paliers de 0,1, et valide chaque palier sur une longue impression (plus
  d'une heure). Les signes : sous-extrusion qui apparaît au bout d'un
  moment, extrudeur qui claque, filament dur à retirer.
* **Seuil haut** : au-dessus de 40 °C, la chaleur de la buse remonte dans
  le dissipateur après l'arrêt d'une impression. Avec du PLA chargé, reste
  vers 45–50 °C au plus.
* **Mises à jour de Kalico** : le greffon s'appuie sur l'intérieur du
  module INDX. Après une mise à jour de Kalico, regarde les tours par
  minute dans Mainsail. Si le module a changé, soit `RESTART` affiche une
  erreur qui le dit, soit le plafond ne s'applique plus. Dans les deux cas,
  retire l'include.

### Protection de la carte de la tête

Ce ventilateur refroidit aussi la carte de la Smart Head. Kalico arrête
l'imprimante quand elle dépasse 100 °C :

```
MCU 'indxmcu' shutdown: ADC out of range
Sensor 'temperature_sensor indx_board' temperature 100.009 not in range -273.150:100.000
```

Un ventilateur plafonné, dans une enceinte chaude (ABS, plateau à 110 °C),
peut y mener. Le greffon surveille donc la carte : à `board_temp` (70 °C par
défaut), il lève le plafond et met le ventilateur à 100 %, même quand Kalico
l'a arrêté (tête au repos dans une enceinte chaude), jusqu'à ce que la carte
redescende 5 °C plus bas. La console le dit, et `SET_INDX_HEATSINK_SPEED`
sans paramètre donne la température de la carte. `board_temp: 0` coupe la
protection.

---

## Vérifier le scanner (indx_eddy_check)

### Quand s'en servir

`PROBE_EDDY_CURRENT_CALIBRATE` lit le scanner tous les 0,04 mm, de 0 à
4 mm au-dessus de la hauteur acceptée. La fréquence doit augmenter à chaque
pas en se rapprochant du plateau. Sinon Kalico s'arrête sur « Failed
calibration - frequency not increasing each step », sans dire où.

`INDX_EDDY_CHECK` refait les mêmes mouvements et les mêmes lectures, à la
hauteur que tu choisis et sans rien à accepter. Il dit à quelles hauteurs
la fréquence n'augmente pas, et pourquoi c'est probable.

### Lancer la vérification

Active le greffon dans `printer.cfg` (`install.sh` crée le lien), puis
redémarre Klipper :

```ini
[indx_eddy_check]
```

Buse froide, consigne à 0 (la chauffe à induction perturbe le scanner) :

```
G28
INDX_EDDY_CHECK CHIP=scanner
```

| Paramètre | Rôle | Par défaut |
|---|---|---|
| `CHIP=` | le scanner, comme dans `[probe_eddy_current <nom>]` | `scanner` |
| `X=` `Y=` | le point lu : la tête se place pour que le **scanner**, pas la buse, soit au-dessus | 175, 175 |
| `START=` | hauteur de la buse au pas le plus bas, au-dessus du Z0 de `G28` | 0,3 mm |
| `SPEED=` | vitesse des mouvements en Z (mm/s) | 5 |

La buse est à côté du scanner : garde `START` au-dessus de 0 pour qu'elle
ne touche pas le plateau. La mesure dure environ 2 min.

### Lire le résultat

La console donne le bruit par pas, la fréquence et sa variation par pas à
quelques hauteurs, les pas en défaut et un diagnostic :

| Pas en défaut | Cause probable |
|---|---|
| aucun | le scanner répond bien. Si la calibration échoue quand même, la buse touche le plateau à ses premiers pas : accepte plus haut, avec un papier épais (le zéro de Z vient de la cellule de charge) |
| tous en bas | la buse touche ou frotte le plateau : relance avec un `START` plus haut |
| un ou deux pas, avec un signal qui change bien plus que le bruit autour | la lecture a sauté d'un coup : une perturbation passagère. Relance : si les pas en défaut changent de hauteur, c'est un parasite dans le temps (chauffe du plateau, ventilateur, moteur) ; s'ils restent à la même hauteur, c'est mécanique |
| tous en haut, avec un signal qui change moins que le bruit | loin du plateau, signal trop faible à cette distance |
| répartis partout | mesure bruitée : chauffe de la buse active, ventilateurs ou moteurs près du câble, câble ou connecteur |
| hauteurs sans mesure | le scanner n'envoie plus de données : câble, connecteur |

Chaque pas est écrit dans `config/indx_auto_pa/eddy_check_<puce>_<date>.csv`
(hauteur, nombre de lectures, fréquence, bruit, variation, défaut).

### Calibrer le scanner avec (SAVE=1)

Quand une perturbation passagère fausse un pas de temps en temps,
`PROBE_EDDY_CURRENT_CALIBRATE` échoue presque à chaque fois : il lui faut
101 pas sans accroc. `SAVE=1` calibre à sa place à partir des mêmes
lectures :

```
G28
INDX_EDDY_CHECK CHIP=scanner SAVE=1 X=<probe_x> Y=<probe_y>
SAVE_CONFIG
```

* Un pas en défaut est relu, avec celui du dessus (l'un des deux a sauté),
  jusqu'à `RETRIES=` fois (3). Quand tous les pas augmentent, la table est
  appliquée tout de suite et préparée pour `SAVE_CONFIG`, au format de
  Kalico (`calibrate` de `[probe_eddy_current <puce>]`).
* Les hauteurs de la table sont comptées depuis le Z0 de `G28`, celui de la
  cellule de charge : pas de papier à glisser. Mets le scanner au-dessus du
  point où `G28` palpe Z (`probe_x`, `probe_y` de `indx.cfg`, sinon le
  centre du plateau) pour que ce Z0 soit mesuré au même endroit.
* `START=` (0,2 mm par défaut avec `SAVE=1`, 0,5 au plus) est le bas de la
  table. Elle couvre `START` à `START` + 4 mm : la hauteur de palpage
  (`z_offset`) et celle du scan (`horizontal_move_z`) doivent être dedans.
* Si des pas restent en défaut, rien n'est enregistré.

---

## Attente de l'enceinte (indx_chamber_soak)

### Pourquoi attendre l'enceinte

L'ABS, l'ASA, le PC et le PA se soudent bien entre les couches quand l'air
autour de la pièce est chaud (45 à 55 °C). Un temps de préchauffage fixe
est trop court un jour froid et trop long un jour chaud. `INDX_CHAMBER_SOAK`
attend qu'une sonde dans l'enceinte atteigne la température du matériau.

C'est une attente en plus de celle du plateau de l'INDX Suite (`SOAK=`), qui
sert à autre chose : laisser le plateau finir de se dilater avant la prise
d'origine en Z. Les deux se suivent : plateau chaud, temps du plateau, puis
enceinte.

### Brancher la sonde

N'importe quelle sonde que Klipper lit en `[temperature_sensor]` : une
thermistance 100K sur une entrée libre de la carte mère, un capteur I2C
(BME280, AHT10...), ou une DS18B20 sur l'hôte. Sur une Manta M8P V2 avec une tête INDX, l'entrée TH0
est libre (la buse est lue par la tête) :

```
[temperature_sensor chamber]
sensor_type: Generic 3950      # ou ATC Semitec 104GT-2 : celui de ta thermistance
sensor_pin: PB0                # TH0 de la Manta M8P V2 (vérifie sur le schéma BTT)
min_temp: 0
max_temp: 100
```

Une DS18B20 (1-wire) ne se lit que depuis le micro-contrôleur hôte (le Pi
ou le CM4, avec l'overlay `w1-gpio`) : `sensor_type: DS18B20`,
`serial_no: 28-…` (donné par `ls /sys/bus/w1/devices/`), `sensor_mcu: host`.
Branchée sur le GPIO du CM4, alimente-la en 3,3 V, pas en 5 V.

Place-la à mi-hauteur, loin du plateau, du flux du ventilateur de pièce et
de la sortie du filtre, sans toucher une paroi : elle doit lire l'air
autour de la pièce.

### Activer l'attente

Dans `printer.cfg` :

```
[include indx_chamber_soak.cfg]
```

(`install.sh` copie ce fichier dans le dossier de config ; sa section
`[indx_chamber_soak]` donne la sonde, les températures par matériau, la
durée maximale et le reste.) Puis, une fois, dans la console, pour que le
démarrage d'impression de l'INDX Suite l'appelle avant la prise d'origine :

```
INDX_PRINT_SETUP BEFORE_HOME=INDX_CHAMBER_SOAK
```

Le matériau est celui que l'INDX a enregistré pour l'outil sur la tête.
Par défaut : ABS, ASA, PA et HIPS 45 °C, PC 50 °C ; `ABS_CF` prend celle de
l'ABS. Un matériau sans température (PLA, PETG...) n'attend pas. À la main :

```
INDX_CHAMBER_SOAK                          # matériau de l'outil sur la tête
INDX_CHAMBER_SOAK MATERIAL=ASA TARGET=50 TIMEOUT=45 FAN=30
```

Le plateau doit chauffer : c'est lui qui chauffe l'enceinte. Plateau
éteint, la commande le signale. `FAN=` fait tourner le ventilateur de pièce
pendant l'attente pour brasser l'air.

Avec l'attente sur la sonde, retire `SOAK=` du G-code de démarrage du
slicer : le plateau reprend le temps mesuré par `INDX_CAL_SOAK`.

### Ce qui arrête l'attente

| fin | quand | l'impression |
|---|---|---|
| atteinte | la sonde atteint la température du matériau | part |
| plafond | l'enceinte gagne moins de `plateau` °C (0,3) en `plateau_time` minutes (5) : elle ne montera plus avec ce plateau et cette pièce | part, avec un message |
| limite | `timeout` minutes (30) | part (`on_timeout: continue`) ou s'arrête en erreur (`on_timeout: stop`) |
| passée | bouton **Passer l'attente** de la page Auto PA | part |
| annulée | impression annulée depuis Mainsail | s'arrête |

Chaque minute, la console donne la température, la montée en °C/min et le
temps restant estimé. La page Auto PA affiche la température de l'enceinte
dans la barre du haut et, pendant l'attente, sa progression et le bouton pour la
passer. Une commande tapée attendrait la fin du démarrage d'impression :
le bouton écrit un fichier (`config/indx_auto_pa/chamber_skip`) que
l'attente surveille.

---

**Partie 6 : Référence**

---

## Référence

### Commandes

| commande | rôle |
|---|---|
| `INDX_AUTO_PA` | mesure le pressure advance ([paramètres](#paramètres-de-indx_auto_pa)) |
| `INDX_AUTO_PA_APPLY [K=]` | applique le dernier K mesuré, ou celui donné, avec `SET_PRESSURE_ADVANCE` |
| `INDX_AUTO_PA_RESULT` | affiche les derniers résultats (PA et débit max) |
| `INDX_MAX_FLOW` | mesure le débit volumique max ([paramètres](#paramètres-de-indx_max_flow)) |
| `INDX_AUTO_PA_USE [NAME=] [QUIET=1]` | applique le K du profil du filament chargé, ou de `NAME=` ([détails](#appliquer-le-k-dun-profil)) |
| `INDX_AUTO_PA_CALIBRATE [ENABLE=0\|1]` | recalage du K mesuré sur les K validés à l'impression ([détails](#k-validé-à-limpression-et-recalage)) |
| `INDX_AUTO_PA_REANALYSE ID=\|ALL=1 [PROFILES=1]` | refait l'analyse de mesures enregistrées, sans extruder ([détails](#k-validé-à-limpression-et-recalage)) |
| `INDX_PA_MODEL [FLOWS=] ...` | K à plusieurs débits, pour le pressure advance adaptatif d'Orca ([détails](#pa-selon-le-débit-indx_pa_model)) |
| `INDX_AUTO_PA_PROFILE [NAME=] [K=] [KNOWN_K=] [MAX_FLOW=] [FLOW_RATIO=] [RETRACT=] [RETRACT_SPEED=] [TEMP=] [MATERIAL=] [NOZZLE=] [NOTE=] [BRAND=] [PRODUCT=] [TEMP_MIN=] [TEMP_MAX=] [BED_MIN=] [BED_MAX=] [DENSITY=] [OFD=] [ORCA=] [CLEAR=] [DELETE=1]` | liste, crée, modifie ou supprime un profil ([détails](#gérer-les-profils), [marque](#marque-du-filament-open-filament-database)) |
| `INDX_AUTO_PA_CHECK [FILE=] [FILAMENT=] [QUIET=1] [STOP=1]` | compare les réglages d'Orca d'un G-code ou d'un profil Orca aux mesures ([détails](#vérifier-les-réglages-dorca)) |
| `INDX_FLOW_TEMPS [TEMPS=] [TARGET=] [APPLY=] [PA=1] ...` | débit max à plusieurs températures, un rapport pour la série et trois propositions ([détails](#tester-les-températures-indx_flow_temps)) |
| `INDX_FILAMENT_HEAT [FILAMENT=] [TEMP=] [RESTORE=1]` | mesure la chaleur prise par le filament chargé, pour le modèle de chauffe de Kalico, ou remet celle du profil ([détails](#chaleur-du-filament-indx_filament_heat)) |
| `INDX_FLOW_TEMPS_USE ID= TEMP=` | met dans le profil une température d'une série, avec son débit max |
| `INDX_RETRACT_TEST [LENGTHS=] [SPEED=] [FLOW=] [THRESHOLD=] ...` | rétraction qui fait tomber la pression dans la buse ([détails](#mesurer-la-rétraction-indx_retract_test)) |
| `INDX_EDDY_CHECK [CHIP=] [X=] [Y=] [START=] [SPEED=] [SAVE=1] [RETRIES=]` | dit pourquoi la calibration du scanner refuse ; avec `SAVE=1`, la fait en relisant les pas faussés ([détails](#vérifier-le-scanner-indx_eddy_check)), avec `[indx_eddy_check]` |
| `INDX_CHAMBER_SOAK [MATERIAL=] [TARGET=] [TIMEOUT=] [FAN=]` | attend que l'enceinte atteigne la température du matériau ([détails](#attente-de-lenceinte-indx_chamber_soak)), avec `[indx_chamber_soak]` |
| `SET_INDX_HEATSINK_SPEED [SPEED=] [ON_TEMP=]` | ventilateur de l'outil, jusqu'au prochain redémarrage ([détails](#ventilateur-de-loutil-indx_heatsink_speed)) |
| `INDX_FLOW_RATIO_TEST [FILAMENT=] [TEMP=] [BED=] [CENTER=] [STEP=] [COUNT=] [FROM=] [PRINT=1] [PICK=]` | prépare le test de flow ratio à imprimer, ou enregistre le bloc choisi ([détails](#test-de-flow-ratio-imprimé-indx_flow_ratio_test)) |
| `INDX_AUTO_PA_LANGUAGE [LANG=fr\|en]` | langue des messages de la console et des rapports ([détails](#français-ou-anglais)) |

Macros de `indx_auto_pa.cfg`, visibles dans le panneau des macros de
Mainsail : `AUTO_PA` (= `INDX_AUTO_PA`) et `MAX_FLOW` (= `INDX_MAX_FLOW`),
avec les mêmes paramètres.

### Section [indx_auto_pa]

Toutes les options sont facultatives. Les valeurs indiquées sont celles par
défaut.

**Pressure advance**

| option | défaut | rôle |
|---|---|---|
| `vfr` | 19.24 | débit rapide (mm³/s) |
| `vfr_low` | 1.92 | débit lent (mm³/s) |
| `tslow` / `tfast` | 1.0 / 0.25 | durée d'un palier lent / rapide (s) |
| `cycles` | 8 | cycles lent/rapide par valeur de K |
| `kstart` / `kend` / `kstep` | 0.0 / 0.08 / 0.005 | plage de K |
| `k_floor` | 0.001 | K minimum pendant le balayage (jamais 0) |
| `warmup` | 4 | premier palier lent, en nombre de paliers |
| `maxfilament` | 600 | refuse une mesure plus longue (mm de filament) |
| `wobble` | auto | mouvement XY par segment (mm). `auto` : le plus petit que `max_extrude_cross_section` accepte |
| `wobble_axis` | Y | axe du wobble (X ou Y) |
| `accel` | 1000 | accélération pendant la mesure (mm/s²) |
| `apply` | True | appliquer le résultat |
| `fan_off` | True | couper le ventilateur de pièce pendant la mesure |
| `sensor_delay` | 0.003 | retard du filtre de la cellule de charge (s) |
| `estimator` | median | `median`, `bd`, `fall`, `segments`, `integral`, `phase` ou `exp` |
| `mode` | secant | `secant` : recherche du K ; `grid` : toute la plage |

**Débit max**

| option | défaut | rôle |
|---|---|---|
| `flow_min` / `flow_max` / `flow_step` | 5 / 35 / 1.5 | paliers de débit (mm³/s) |
| `flow_dwell` | 2.0 | durée d'un palier (s) |
| `flow_settle` | 0.5 | part du début de palier ignorée |
| `flow_warmup` | 3.0 | extrusion au débit mini avant la mesure (s) |
| `flow_derate` | 0.15 | marge retirée de la limite |
| `flow_temp_drop` | 3.0 | buse plus basse que la consigne de tant de °C : signe de chauffe |
| `flow_abort_drop` | 15.0 | buse plus basse que la consigne de tant de °C : arrêt du test |

**Commun**

| option | défaut | rôle |
|---|---|---|
| `park_x` / `park_y` | centre du plateau | position de la mesure |
| `park_z` | 50 | hauteur de la mesure (mm) |
| `temps_spacing` | 40 | `INDX_FLOW_TEMPS` : écart (mm) entre les places de chaque température ; 0 : même place |
| `cool_down` | all | chauffe coupée à la fin de chaque mesure (`INDX_AUTO_PA`, `INDX_MAX_FLOW`, `INDX_FLOW_TEMPS`, `INDX_RETRACT_TEST`, `INDX_PA_MODEL`, `INDX_FILAMENT_HEAT`), erreur comprise, jamais pendant une impression (même en pause) : `all` buse et plateau, `nozzle` buse seule, `none` rien. `COOL=` sur la commande (`COOL=0` garde tout chaud). Une série `INDX_FLOW_TEMPS` ne coupe qu'à la fin ; le test de flow ratio imprimé finit par `TURN_OFF_HEATERS` |
| `results_dir` | `~/printer_data/config/indx_auto_pa` | dossier des résultats. L'interface ne le voit que s'il est dans le dossier de config |
| `keep_results` | 10 | nombre de résultats gardés, PA et débit max confondus |
| `flow_test_start` / `flow_test_end` | – | G-code de démarrage et de fin du test de flow ratio, avec les variables d'Orca. Vides : ceux collés dans la page, sinon ceux du dernier G-code d'Orca ([détails](#test-de-flow-ratio-imprimé-indx_flow_ratio_test)) |
| `language` | fr | langue des messages et des rapports, `fr` ou `en`. Le bouton de la page et `INDX_AUTO_PA_LANGUAGE` passent devant ([détails](#français-ou-anglais)) |

### Section [indx_heatsink_speed]

| option | défaut | rôle |
|---|---|---|
| `speed` | 1.0 | vitesse maximale du ventilateur de l'outil (0,4 à 1,0) |
| `min_speed` | 0.4 | plancher de `speed` et de `SPEED=` (0,2 à 1,0) |
| `on_temp` | – (Kalico : 40) | seuil de démarrage, de 25 à 60 °C |
| `board_temp` | 70 | température de la carte de la tête où le ventilateur passe à 100 % malgré le plafond (40 à 95 °C, 0 : jamais) |

### Section [indx_chamber_soak]

| option | défaut | rôle |
|---|---|---|
| `sensor` | – (obligatoire) | l'objet Klipper de la sonde, par exemple `temperature_sensor chamber` |
| `targets` | `ABS:45, ASA:45, PC:50, PA:45, HIPS:45` | température de l'enceinte par matériau INDX (`ABS_CF` prend celle d'`ABS`) |
| `timeout` | 30 | durée maximale de l'attente en minutes (0 : aucune) |
| `on_timeout` | `continue` | `continue` ou `stop` (le démarrage s'arrête en erreur) |
| `plateau`, `plateau_time` | 0.3, 5 | l'attente s'arrête si l'enceinte gagne moins de `plateau` °C en `plateau_time` minutes |
| `fan` | 0 | ventilateur de pièce pendant l'attente (%) |

### Ordre de priorité

Pour une valeur de mesure, du plus fort au plus faible :

1. le paramètre de la commande (`KEND=0.1`), ou le champ rempli dans
   l'interface ;
2. le réglage de l'INDX Suite (Réglages, Extensions, Auto PA), avec
   `indx_auto_pa_suite.cfg` ;
3. l'option de `[indx_auto_pa]` ;
4. la valeur par défaut du module.

### Moonraker

| section de `moonraker.conf` | rôle |
|---|---|
| `[indx_auto_pa]` | charge le composant qui sert l'interface. Option : `web_path` (par défaut le dossier `web/` du dépôt) |
| `[update_manager indx_auto_pa]` | mises à jour depuis Mainsail |

### État lisible dans les macros

`printer.indx_auto_pa` :

| champ | contenu |
|---|---|
| `last` | dernier PA : `k_opt`, `estimates`, `filament`, `temp`, `tool`, `applied`, `notes`… |
| `last_flow` | dernier débit max : `max_flow`, `limit_flow`, `limit_source`, `above_range`, `markers`… |
| `activity` | `state` (`idle`, `homing`, `heating`, `sweep`, `flow`, `analysis`…), `eta_s`, `elapsed_s` |
| `defaults` | valeurs utilisées quand un paramètre manque |
| `has_load_cell` | cellule de charge trouvée |
| `results_path` | dossier des résultats, relatif au dossier de config |
| `language` | langue des messages : `fr` ou `en` |
| `last_temps`, `last_retract` | derniers `INDX_FLOW_TEMPS` (températures, débits, choix) et `INDX_RETRACT_TEST` |
| `flow_info` | réponse d'`INDX_FLOW_RATIO_TEST INFO=1` : `start`, `end`, `start_source`, `end_source` (`option`, `pasted` ou le nom du G-code), `pasted` |
| `last_check` | dernier `INDX_AUTO_PA_CHECK` : `file`, `orca_profile`, `profile`, `rows` (`key`, `orca`, `measured`, `state`, `advice`), `differences` |
| `profiles` | les profils, par nom : `material`, `temp`, `nozzle`, `note`, `pa` (`k`, `temp`, `nozzle`, `date`, `source`…), `flow` (`max_flow`, `limit`, `temp`, `nozzle`…), `temps`, `retract` (`length`, `speed`…), `flow_ratio` (`value`, `source` : `manuel` ou `test`, `block`), `flow_test` (`file`, `ratios`, `blocks`, `temp`, `bed`, `start`, `picked`…), `brand` (`brand`, `product`, `temp_min`, `temp_max`, `bed_min`, `bed_max`, `density`, `ofd`, `orca`) |
| `loaded` | le filament chargé dans l'outil sur la tête, d'après l'INDX : `tool`, `material`, `temp`, `nozzle`, `name` |
| `presets` | les préréglages de l'INDX : nom et température |

`printer.indx_heatsink_speed` : `speed`, `min_speed`, `on_temp`, `fans`,
`board_temp`, `boosted`.

`printer.indx_chamber_soak` : `active`, `temperature_now`, `targets`,
`last` (`material`, `target`, `start`, `end`, `minutes`, `result`) et,
pendant l'attente, `material`, `target`, `temperature`, `rate`, `eta_min`,
`elapsed_min`.

Exemple, dans une macro :

```
{% set k = printer.indx_auto_pa.last.k_opt %}
{% if k %}RESPOND MSG="Dernier K mesuré : {k}"{% endif %}
{% set p = printer.indx_auto_pa.profiles["PLA"] %}
{% if p and p.flow %}RESPOND MSG="Débit max du PLA : {p.flow.max_flow} mm3/s"{% endif %}
```

---

## Résultats et fichiers

### Où sont les résultats

Dans `~/printer_data/config/indx_auto_pa/`, donc aussi visibles dans
l'onglet *Machine* de Mainsail. Le plus simple est de les parcourir dans
la page **Mesures** de l'[interface web](#interface-web).

Les 10 derniers résultats sont gardés, PA et débit max confondus
(`keep_results`).

### Les fichiers d'une mesure

Le nom contient le filament, la température et la date :
`PLA_215C_20261211-162242` pour un PA, `flow_PETG_230C_20261211-164415`
pour un débit max.

| fichier | contenu |
|---|---|
| `.html` | rapport autonome avec ses graphiques, lisible dans un navigateur |
| `.csv` | mesures par K (PA) ou par palier (débit max), séparées par des `;` |
| `.json` | résumé, réglages de la mesure et courbes, lus par l'interface |
| `.npz` | capture brute de la cellule de charge (numpy), pour réanalyser |

Les autres commandes écrivent aussi leurs mesures dans ce dossier :
`retract_<filament>_<T>C_<date>` (`.json`, `.csv`, `.npz`) pour la
rétraction, `temps_<filament>_<date>` (`.json`, `.csv`, `.html`) pour une
série `INDX_FLOW_TEMPS`, `eddy_check_<date>.csv` pour le scanner. Le sous-dossier
`orca/` garde les profils Orca glissés dans l'interface pour être comparés ;
`orca_start.gcode` et `orca_end.gcode`, le démarrage et la fin collés pour le
test de flow ratio. Le test lui-même est dans le dossier des G-code :
`indx_flow_ratio_<filament>.gcode`.

`profiles.json`, dans le même dossier, contient les [profils de
filament](#profils-de-filament). Il n'est jamais supprimé avec les anciennes
mesures. S'il devient illisible, il est mis de côté en `profiles.json.bad`
et les profils repartent de zéro.

### Lire un résultat de pressure advance

* **K au bord de la plage** (message ATTENTION) : le vrai K est peut-être
  dehors. Relance avec la plage proposée.
* **Gros écart entre estimateurs** (plus de 3 pas de K) : regarde le cycle
  médian et les courbes. Causes possibles : signal trop faible, câbles qui
  tirent sur la tête, filament qui touche le plateau.
* **Signal faible** (moins de ~100 g entre débit lent et rapide) :
  augmente `VFR`.
* **Cycle médian** : au bon K, la force suit le créneau. Plus bas, elle
  traîne. Plus haut, elle fait un pic au départ et un creux à l'arrêt.

### Lire un résultat de débit max

* **Force selon le débit** : tant que les points suivent la courbe des bas
  débits, la hotend suit. La limite est là où ils décrochent vers le haut.
* **Écart-type** : une montée nette avant le décrochage est souvent le
  premier signe.
* **Température et chauffe** : une buse qui passe sous sa consigne, ou une
  chauffe à 100 %, veut dire que la chauffe ne suit plus.
* **« Écart au modèle de chauffe (Kalico) »** : Kalico calcule, à partir
  de la puissance envoyée, du ventilateur et du filament (densité, capacité
  thermique), la température que la buse devrait avoir. Le test extrude
  beaucoup de filament dans le vide : si le modèle compte mal la chaleur
  qu'il emporte, il attend la buse bien plus chaude qu'elle n'est, alors
  qu'elle tient sa consigne. À 40 °C d'écart, la surveillance de chauffe de
  l'INDX Suite remet la consigne à 0 ; à 50 °C (`max_model_error`), Kalico
  arrête l'imprimante. Le test suit cet écart avant chaque palier et
  s'arrête avant : à 35 °C, ou quand le palier suivant risquerait
  d'atteindre 38 °C au rythme où l'écart monte. Le dernier palier mesuré
  devient la limite (signe **écart au modèle de chauffe**) : elle vaut aussi
  à l'impression, où la surveillance mettrait l'impression en pause. Pour
  la repousser, mesure le filament : `INDX_FILAMENT_HEAT FILAMENT=<nom> TEMP=<°C>`
  (sa capacité thermique, enregistrée pour l'outil), puis refais la mesure.
  L'écart de chaque palier est dans le rapport, le tableau par palier et le
  `.csv` (`model_gap_c`). Sans le modèle de chauffe INDX (autre tête, modèle
  pas encore mesuré), rien ne change.
* **« Chauffe coupée »** : la puissance tombe à 0 alors que la buse est
  sous sa consigne. La chauffe n'est pas à bout, elle s'est arrêtée : la
  surveillance de chauffe de l'INDX Suite (voir juste au-dessus), une macro
  qui a remis la consigne à 0... Cherche dans `klippy.log` à l'heure de la
  mesure (`INDX heat watch`). Les paliers suivants ne comptent pas.
* **« Surtension de sa bobine de chauffe »** : la tête INDX envoie à chaque
  mesure de température un indicateur de surtension de la bobine, que
  Kalico n'utilise pas. Le test le surveille et dit quand il change. Sa
  bobine coupe quand elle ne « voit » plus la buse comme d'habitude (le
  réglage de la bobine appelle ça « target removed ») : une buse qui bouge
  dans la tête, par exemple un outil que la force d'extrusion tire hors de
  son assise. Les changements sont aussi notés dans `klippy.log`
  (`INDX coil overvoltage flag`) et dans le `.json` (`overvoltage_events`).
* **« Aucune limite atteinte »** : relance avec un MAX plus haut.

### Réanalyser une capture

Sur l'imprimante, `INDX_AUTO_PA_REANALYSE ID=<mesure>` (ou **Réanalyser**
dans l'interface) refait l'analyse avec les réglages de la mesure (voir
[K validé à l'impression et recalage](#k-validé-à-limpression-et-recalage)).

`scripts/replay.py` refait l'analyse d'une mesure enregistrée sur un PC,
par exemple avec un autre retard capteur, un autre estimateur ou une autre
marge, et écrit un nouveau rapport HTML. Il lui faut le `.json` et le
`.npz` de la mesure, côte à côte.

```bash
pip install numpy
python3 scripts/replay.py PLA_215C_20261211-162242.json --sensor-delay 0.002
python3 scripts/replay.py PLA_215C_20261211-162242.json --estimator fall
python3 scripts/replay.py flow_PETG_230C_20261211-164415.json --derate 0.10
```

---

**Partie 7 : Dépannage et développement**

---

## Dépannage

### Unknown command

Klipper n'a pas chargé la section de la commande. Si la section était bien
dans la config mais que son module manquait, Klipper refuserait carrément
de démarrer. Vérifie dans l'ordre :

1. le code est à jour et installé :
   `cd ~/INDX_auto_PA && git pull && ./install.sh` ;
2. le lien existe :
   `ls -l ~/klipper/klippy/plugins/` doit montrer `indx_auto_pa`,
   `indx_heatsink_speed.py`, `indx_eddy_check.py` et `indx_chamber_soak.py` ;
3. l'include est dans `printer.cfg`, et pas en commentaire :
   `indx_auto_pa.cfg` pour les commandes `INDX_AUTO_PA...`, `INDX_MAX_FLOW`,
   `INDX_FLOW_TEMPS` et `INDX_RETRACT_TEST`, `indx_heatsink_speed.cfg` pour
   `SET_INDX_HEATSINK_SPEED`, `indx_chamber_soak.cfg` pour
   `INDX_CHAMBER_SOAK`, la section `[indx_eddy_check]` pour
   `INDX_EDDY_CHECK` ;
4. Klipper a redémarré (`RESTART`) après l'ajout de l'include.

### L'interface affiche une erreur 404

Une réponse 404 de Moonraker (`"code":404,"message":"Not Found"`) veut dire
que la page n'est pas enregistrée chez lui :

1. redémarre Moonraker : `sudo systemctl restart moonraker`. `RESTART` ne
   relance que Klipper ;
2. `ls -l ~/moonraker/moonraker/components/indx_auto_pa.py` doit montrer un
   lien vers le dépôt (sinon relance `./install.sh`) ;
3. `grep -n "indx_auto_pa" ~/printer_data/config/moonraker.conf` doit
   trouver une ligne `[indx_auto_pa]` toute seule ;
4. `grep -n "indx_auto_pa" ~/printer_data/logs/moonraker.log | tail -20`
   doit montrer `indx_auto_pa: interface at /server/indx_auto_pa/web/`. Un
   `Unable to load component` ou `could not serve the interface` est suivi
   de la raison.

### Klipper ne démarre plus après l'installation

* **`Section 'indx_extension indx_auto_pa' is not a valid config section`** :
  `indx_auto_pa_suite.cfg` est inclus sans l'INDX Suite. Retire son include.
* **`Error loading template 'gcode_macro _INDX_AUTO_PA:gcode'`** : ancienne
  version de `indx_auto_pa_suite.cfg` (avant le 11/12/2026). `git pull`
  puis `./install.sh`, qui la remplace, puis `RESTART`.
* **`Option '…' is not valid in section 'indx_auto_pa'`** : une option mal
  écrite. Compare avec la [section [indx_auto_pa]](#section-indx_auto_pa).
* En attendant, retirer l'include fautif suffit à faire redémarrer Klipper.

### La mesure refuse de démarrer

| message | quoi faire |
|---|---|
| aucun outil sur la tête | prends un outil, ou `INDX_SEAT_TOOL_BY_HAND TOOL=0` en mode un outil |
| buse trop froide | ajoute `TEMP=`, ou un `FILAMENT=` qui a un profil ou un préréglage INDX |
| FILAMENT=… : un mot, lettres, chiffres… | un seul mot : `PLA_SILK` plutôt que `PLA silk` |
| impossible pendant une impression | attends la fin de l'impression |
| aucune cellule de charge trouvée | vérifie `[load_cell_probe]` |
| extruderait … mm de filament (> MAXFILAMENT) | réduis la plage, les cycles ou le débit, ou monte `MAXFILAMENT=` |
| plus que max_extrude_only_velocity | monte `max_extrude_only_velocity` dans `[extruder]`, ou baisse `MAX=` |
| max_extrude_cross_section trop bas | baisse `VFR` ou `WARMUP`, ou monte `max_extrude_cross_section` |
| presque aucun échantillon de la cellule de charge | la cellule de charge n'envoie rien pendant la mesure : vérifie qu'un `PROBE` fonctionne |

### Orca et la recherche de marque

| symptôme | quoi faire |
|---|---|
| « Open Filament Database injoignable » | l'ordinateur (pas l'imprimante) doit avoir Internet ; un bloqueur de contenu peut aussi refuser `api.openfilamentdatabase.org` |
| Orca : « 0 imported » | le profil hérite d'un profil de marque que ton Orca n'a pas : mets Orca à jour, ou choisis le parent générique dans la fenêtre Orca |
| `INDX_AUTO_PA_CHECK` : aucun réglage de slicer trouvé | le G-code n'a pas le bloc de réglages : G-code binaire (désactive le « G-code binaire » dans Orca), ou un autre slicer |
| `INDX_AUTO_PA_CHECK` : pas de profil Auto PA pour ce filament | mesure le filament, ou choisis le profil à comparer (`FILAMENT=`, ou la liste de la carte) |

### INDX Heatsink fan block detected

C'est la détection de Kalico : le ventilateur de l'outil est resté sous
1000 tr/min pendant 5 s alors qu'il devait tourner. Vérifie qu'il n'est
pas bloqué. Avec `indx_heatsink_speed`, remonte `speed:` : à basse vitesse,
certains ventilateurs ne démarrent pas.

---

## Limites connues

* **Testé sur une seule machine** : le pressure advance, le débit max et la
  vérification du scanner sur une Voron Trident 350 avec Kalico. Les
  températures, la rétraction, l'attente de l'enceinte et la vérification
  d'Orca seulement sur simulateur, faux Klippy, faux Moonraker et
  navigateur.
* Le **flow ratio** ne se mesure pas avec la cellule de charge (elle voit
  une pression, pas le volume déposé) : il se choisit à l'œil sur le test
  imprimé. Le test lui-même (démarrage rendu, blocs, impression) n'a été
  vérifié que sur des fichiers et le faux Moonraker, pas encore imprimé.
* La recherche de marque lit l'Open Filament Database **depuis le
  navigateur** : sans Internet sur l'ordinateur, elle ne répond pas.
* Le **retard du filtre** de la cellule de charge (`sensor_delay: 0.003`)
  est estimé, pas mesuré. Un retard non compensé surestime le K, d'environ
  0,005 pour 4 ms.
* Sur le simulateur, il reste un biais de +0,003 à +0,005 à très bas K
  (0,02).
* La mesure de PA se fait dans l'air : elle ne voit pas la contre-pression
  de la couche précédente.
* Le bon K dépend du débit et de la température : une seule valeur par
  filament est un compromis.
* Débit max : les seuils (4 σ, 10 %, 3× l'écart-type, 3 °C) n'ont vu que
  quelques vraies courbes d'INDX. L'ondulation des crans de l'engrenage
  d'extrusion pourrait faire réagir le signe « force instable » trop tôt :
  regarde le graphique.
* Le greffon du ventilateur de l'outil dépend de l'intérieur du module INDX
  de Kalico (voir [Précautions](#précautions)).

### À vérifier lors des premiers essais

1. La mesure démarre : la commande trouve la cellule de charge et reçoit
   des échantillons.
2. Pas d'erreur `Timer too close` ni de stepcompress sur la carte de l'INDX
   quand le PA est actif hors impression.
3. La force varie de plusieurs centaines de grammes entre les deux débits.
4. Le K trouvé est proche d'un test de PA imprimé à la même vitesse.
5. Le test de flow ratio imprimé démarre avec ton `INDX_PRINT_START`, ses
   blocs sont à leur place et le maillage adaptatif ne couvre qu'eux.

---

## Développement et tests

### Organisation du dépôt

| chemin | contenu |
|---|---|
| `klipper_extras/indx_auto_pa/` | module Kalico : commandes (`__init__.py`), analyse PA (`analysis.py`), analyse débit max (`flow.py`), rétraction (`retract.py`), profils (`profiles.py`), réglages d'Orca (`slicer.py`), test de flow ratio imprimé (`flowtest.py`), rapports HTML et courbes (`report.py`) |
| `klipper_extras/indx_heatsink_speed.py` | greffon du ventilateur de l'outil |
| `klipper_extras/indx_eddy_check.py` | diagnostic de la calibration du scanner |
| `klipper_extras/indx_chamber_soak.py` | attente de l'enceinte sur une sonde |
| `klipper_extras/indx_i18n.py` | langue des messages, partagée par tous les greffons (`indx_auto_pa/i18n.py` le charge) |
| `moonraker_extras/indx_auto_pa.py` | composant Moonraker qui sert l'interface |
| `web/` | interface : `index.html`, `app.js`, `chart.js` (graphiques SVG), `mr.js` (client websocket Moonraker), `app.css`, `orca_library.json` (profils de marque de la bibliothèque d'Orca), `i18n.js` (bouton FR/EN) et `i18n_en.js` (les textes anglais, aussi lus par les greffons) |
| `config/` | `indx_auto_pa.cfg`, `indx_auto_pa_suite.cfg`, `indx_heatsink_speed.cfg`, `indx_chamber_soak.cfg` |
| `scripts/replay.py` | réanalyse d'une capture |
| `scripts/orca_library.py` | refait `web/orca_library.json` depuis un dépôt OrcaSlicer |
| `tests/` | simulateurs, faux Klippy et faux Moonraker (`mock_moonraker.py` avec aiohttp, `demo_server.py` sans rien à installer), tests ; `tests/fixtures/` : deux G-code Orca, quelques fiches de l'Open Filament Database, les mesures d'exemple de la démo (`demo/`) |
| `install.sh`, `uninstall.sh` | installation |

### Lancer les tests

```bash
pip install numpy pytest jinja2
python3 -m pytest tests
```

Les tests de l'interface demandent en plus `aiohttp` et Playwright avec
Chromium. Ils sont sautés s'ils manquent :

```bash
pip install aiohttp playwright && python3 -m playwright install chromium
```

### Ce que vérifient les tests

| fichier | ce qu'il vérifie |
|---|---|
| `tests/sim.py` | simulateurs : buse du premier ordre (constante de temps = K vrai), lissage PA triangulaire de Klipper, bruit, dérive, retard capteur, force inversée de l'INDX ; hotend qui décroche pour le débit max |
| `test_analysis.py` | le K retrouvé est à ±0,006 du vrai K (0,02 à 0,07, plusieurs graines de bruit), le sens de la force, les cas limites |
| `test_search_calib.py` | la recherche du K (moins de valeurs, retour à la grille sans changement de signe), l'estimateur exponentiel et son intervalle, la force en direct, le K validé, le recalage (facteur, poids des estimateurs), la réanalyse, `INDX_PA_MODEL`, la limite des parois extérieures |
| `test_module.py` | `INDX_AUTO_PA` en entier sur un faux Klippy (`fake_klippy.py`) : PA remis comme avant, K jamais à 0 pendant le balayage, ventilateur et accélération restaurés, fichiers écrits, réglages de l'INDX Suite |
| `test_flow.py` | limite de fusion à 15, 22 ou 26 mm³/s retrouvée entre -1,5 et +4,5 mm³/s, signe de chauffe, « aucune limite », ajustement de la courbe, `INDX_MAX_FLOW` en entier |
| `test_profiles.py` | profils : enregistrés après une mesure, filament et température pris de l'INDX, `INDX_AUTO_PA_USE`, `INDX_AUTO_PA_PROFILE`, marque et plage du fabricant, flow ratio, conservés après un redémarrage, jamais supprimés avec les anciennes mesures, buse gardée par profil (une mesure avec une autre buse est signalée), rétraction saisie (`RETRACT=`) |
| `test_retract_temps.py` | rétraction sur une buse simulée (pression, aspiration), choix de la température, une mesure de débit par température, rapport de la série et ses trois propositions, `INDX_FLOW_TEMPS_USE`, températures gardées dans la plage du fabricant |
| `test_eddy_check.py` | diagnostic du scanner : signal propre, buse qui touche, saut passager, signal faible loin du plateau, bruit, données manquantes ; `SAVE=1` : pas relus, table au format de Kalico |
| `test_chamber_soak.py` | attente de l'enceinte sur une horloge simulée : cible atteinte, plafond, limite de temps, fichier pour passer, impression annulée, ventilateur |
| `test_check.py` | lecture du bloc de réglages d'un G-code Orca et d'un profil Orca, comparaison aux mesures, matériau du fichier différent de celui chargé, `STOP=1` |
| `test_heatsink.py` | plafond de vitesse, seuil `on_temp`, règles de Kalico gardées, détection de blocage, protection de la carte, contre une copie du ventilateur de Kalico |
| `test_config.py` | options documentées connues du module, déclaration d'extension conforme aux règles de l'INDX Suite, aucune valeur coupée par un `;` ou un `#`, macros qui se compilent comme dans Klipper |
| `test_web.py` | l'interface dans un vrai navigateur contre le faux Moonraker : pages et navigation (adresse, retour), accueil (filament sur la tête, à faire, dernières mesures), page d'un filament (liste, recherche, profil créé, valeurs, mesures, buse et mesure à refaire, export Orca), étapes (états, chargement confirmé, étape passée, mesure lancée depuis son formulaire, reprise après rechargement), test de flow ratio (démarrage collé, impression, choix du bloc, G-code de la page Orca), mesures (liste, courbes, détails repliés, comparaison, curseur de K, filtres, rétraction, série de températures et ses propositions), mesure libre de chaque type, page Imprimante, recherche de marque, vérification Orca, attente de l'enceinte, FR/EN, thème clair, sombre et comme Mainsail (couleur principale lisible), mise en page sur téléphone |
| `test_i18n.py` | chaque texte français du code a sa traduction, avec les mêmes `%s` / `%d` ; `INDX_AUTO_PA_LANGUAGE`, option `language:` et messages en anglais |
| `test_flowtest.py` | test de flow ratio : règle d'extrusion contre une vraie ligne d'Orca, rendu du démarrage d'Orca (`[var]`, `{var[i]}`, `{if}`), plateau, chaque ligne de chaque bloc à son flow ratio, vitesses sous le débit max, objets avant le démarrage, commande (`PRINT=1`, `PICK=`, démarrage collé, `INFO=1`, erreurs) |
| `test_demo.py` | `tests/demo_server.py` avec `numpy` et `aiohttp` bloqués : fichiers de la page, exemples, websocket, commandes, envoi de fichier (multipart sans `cgi`), message clair pour une mesure sans `numpy`, pas d'accès hors des dossiers servis |
| `test_docs.py` | chaque lien des README français et anglais mène à une section ou un fichier qui existe, et chaque section est dans la table des matières |

### Essayer l'interface sans imprimante

**Sans rien installer** (Python 3.7 ou plus, rien à télécharger de PyPI,
donc aussi derrière un pare-feu qui bloque `pip install`) :

```bash
python3 tests/demo_server.py          # Windows : py tests\demo_server.py
```

Le navigateur s'ouvre sur `http://localhost:7125/server/indx_auto_pa/web/`
(Ctrl+C pour arrêter). C'est un faux Moonraker, fait seulement avec la
bibliothèque standard de Python : il fait tourner le vrai module sur le
faux Klippy, comme si de l'ABS était chargé dans T0, avec les préréglages de
l'INDX. La page Mesures part de quatre mesures d'exemple (deux PA, un
débit max, une rétraction). Tout le reste
marche : profils et leurs étapes, marques (avec Internet), export et
vérification Orca, test de flow ratio (le G-code est écrit dans le dossier
de G-code de la démo), attente de l'enceinte, FR/EN. Seule une **nouvelle
mesure simulée** demande `numpy` : sans lui, la page le dit et le reste
continue. Les données vont dans le dossier temporaire du système
(`indx_auto_pa_demo`) ; `--fresh` repart des exemples, `--config` change le
dossier, `--port` le port, `--no-browser` n'ouvre pas le navigateur.

**Avec `aiohttp` et `numpy`**, `tests/mock_moonraker.py` est le même faux
Moonraker, celui des tests de l'interface, et les mesures simulées
marchent :

```bash
pip install aiohttp numpy
python3 tests/mock_moonraker.py --seed
```

puis ouvre `http://localhost:7125/server/indx_auto_pa/web/`. `--seed` fait
d'abord deux mesures de PA et une de débit max, `--fresh` vide le dossier
de config (par défaut `/tmp/iap_config`), `--port` change le port. Pour les
deux, ajoute
`?ofd=http://localhost:7125/ofd/` à l'adresse de la page pour chercher dans
les quelques fiches de l'Open Filament Database de `tests/fixtures/ofd` au
lieu de la vraie base.

Le module lui-même se charge sans `numpy` : sur une imprimante qui ne l'a
pas, les profils, la page, l'export et la vérification Orca et le test de
flow ratio marchent ; seules les mesures demandent `numpy`.

---

## Licence et crédits

AGPL-3.0, comme les projets dont ce module dérive (voir [LICENSE](LICENSE) et
[NOTICE.md](NOTICE.md)) :

* [PrusaPATuner](https://github.com/CNCKitchen/PrusaPATuner) de Stefan
  Hermann / CNC Kitchen : la méthode, les estimateurs et les métriques
  bd_pressure, et le module Max Flow ;
* [KAPAT](https://github.com/vzagranichnyy/KAPAT) : la mesure dans Klippy
  (collecteur de la cellule de charge, callbacks lookahead, wobble XY), et
  l'idée de chercher le K par sécante plutôt que de tout balayer ;
* le travail sur la calibration automatique du PA par cellule de charge
  dans Klipper (forum Klipper, « Automatic PA calibration using hotend
  loadcells ») : l'ajustement exponentiel A + B·exp(−t/τ) + D·t ;
* [autopa](https://github.com/G0BL1N/autopa), la calibration PA par
  cellule de charge du Snapmaker U1, et bd_pressure : cités par
  PrusaPATuner et KAPAT ;
* l'INDX Suite ([BondtechAB/INDX](https://github.com/BondtechAB/INDX)) :
  la façon de servir une page par Moonraker ;
* l'[Open Filament Database](https://openfilamentdatabase.org) (MIT) : les
  marques, plages et densités des filaments, lues par le navigateur ;
* la bibliothèque de filaments d'[OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer) :
  la liste des noms de profils de marque (`web/orca_library.json`).
