# 2. Pressure advance (`INDX_AUTO_PA`)

[← Installation](01-installation.md) · [Sommaire](../README.md) · [Débit max →](03-debit-max.md)

- [2.1 Principe](#21-principe)
- [2.2 Les cinq estimateurs](#22-les-cinq-estimateurs)
- [2.3 Ce qui est propre à l'INDX](#23-ce-qui-est-propre-à-lindx)
- [2.4 Lancer une mesure](#24-lancer-une-mesure)
- [2.5 Paramètres](#25-paramètres)
- [2.6 Après la mesure](#26-après-la-mesure)

## 2.1 Principe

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

## 2.2 Les cinq estimateurs

| estimateur | ce qu'il mesure | bon K |
|---|---|---|
| `bd` | coût composite bd_pressure : dépassement, retards, stabilisation… | le minimum |
| `fall` | aire signée de la descente, par rapport à la réponse idéale | passage à zéro |
| `segments` | K + aire de descente / amplitude, cycle par cycle | médiane |
| `integral` | aire intégrale U1 | passage à zéro |
| `phase` | déphasage force/commande, par corrélation croisée | passage à zéro |

Le K retenu est la **médiane** des estimateurs qui tombent dans la plage
balayée. `ESTIMATOR=` en choisit un seul. L'écart entre les estimateurs
est affiché : plus de trois pas de K d'écart veut dire qu'il faut regarder
les courbes avant de faire confiance au résultat.

## 2.3 Ce qui est propre à l'INDX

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

## 2.4 Lancer une mesure

1. Charge le filament. L'outil est sur la tête, et rien ne traîne sur le
   plateau sous la buse.
2. Lance la mesure depuis l'onglet **Mesurer** de l'interface
   ([chapitre 4](04-interface.md)), ou dans la console :

   ```
   INDX_AUTO_PA TEMP=215 FILAMENT=PLA
   ```

   La macro `AUTO_PA` fait la même chose depuis le panneau des macros de
   Mainsail.
3. La machine prend l'origine si besoin, monte à Z 50 au centre, chauffe,
   puis extrude. Le filament tombe sur le plateau : retire-le ensuite.
4. Le résultat s'affiche dans la console, le K est appliqué et la mesure
   est enregistrée ([chapitre 7](07-resultats.md)).

Exemples :

* PETG : `INDX_AUTO_PA TEMP=240 FILAMENT=PETG`
* TPU, plage plus haute et débits plus bas :
  `INDX_AUTO_PA TEMP=225 FILAMENT=TPU KEND=0.3 KSTEP=0.02 VFR=6 VFR_LOW=0.8`
* plus rapide, moins précis : `INDX_AUTO_PA TEMP=215 CYCLES=5 KSTEP=0.01`
* sans appliquer le résultat : `INDX_AUTO_PA TEMP=215 APPLY=0`

## 2.5 Paramètres

Tous facultatifs. Sans paramètre, la commande prend les réglages de
l'INDX Suite s'il y en a, sinon ceux de `[indx_auto_pa]`
([chapitre 6](06-reference.md#64-ordre-de-priorité)).

| paramètre | défaut | rôle |
|---|---|---|
| `TEMP=` | – | température de buse (M109), obligatoire si la buse est froide |
| `FILAMENT=` | – | nom, utilisé pour les fichiers de résultat |
| `KSTART=` `KEND=` `KSTEP=` | 0 / 0,08 / 0,005 | plage de K balayée |
| `CYCLES=` | 8 | cycles lent/rapide par valeur de K |
| `VFR=` `VFR_LOW=` | 19,24 / 1,92 | débits rapide / lent (mm³/s) |
| `TSLOW=` `TFAST=` | 1,0 / 0,25 | durée d'un palier lent / rapide (s) |
| `WARMUP=` | 4 | durée du premier palier lent, en nombre de paliers |
| `APPLY=` | 1 | 0 : ne pas appliquer le résultat |
| `ESTIMATOR=` | median | `median`, `bd`, `fall`, `segments`, `integral` ou `phase` |
| `MAXFILAMENT=` | 600 | refuse un balayage plus long (mm de filament) |

Le bon K dépend du débit : il baisse quand le débit monte. Pour te
rapprocher de tes impressions, mets dans `VFR=` le débit volumique de ton
profil.

## 2.6 Après la mesure

* Reporte le K dans le **profil filament du slicer** : le G-code du slicer
  remplace la valeur à chaque impression.
* `INDX_AUTO_PA_APPLY` réapplique le dernier résultat, ou une autre
  valeur avec `K=0.045`.
* `INDX_AUTO_PA_RESULT` affiche les derniers résultats.
* La mesure se fait dans l'air : elle ne voit pas la contre-pression de la
  couche précédente. C'est une bonne valeur de départ, à confirmer sur une
  impression.
* Elle vaut pour l'outil sur la tête et pour ce filament : refais-la pour
  chaque outil et chaque filament.
