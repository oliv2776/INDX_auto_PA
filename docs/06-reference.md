# 6. Référence : commandes, options, macros

[← Ventilateur de l'outil](05-ventilateur-outil.md) · [Sommaire](../README.md) · [Résultats →](07-resultats.md)

- [6.1 Commandes](#61-commandes)
- [6.2 Section `[indx_auto_pa]`](#62-section-indx_auto_pa)
- [6.3 Section `[indx_heatsink_speed]`](#63-section-indx_heatsink_speed)
- [6.4 Ordre de priorité](#64-ordre-de-priorité)
- [6.5 Moonraker](#65-moonraker)
- [6.6 État lisible dans les macros](#66-état-lisible-dans-les-macros)

## 6.1 Commandes

| commande | rôle |
|---|---|
| `INDX_AUTO_PA` | mesure le pressure advance ([paramètres](02-pressure-advance.md#25-paramètres)) |
| `INDX_AUTO_PA_APPLY [K=]` | applique le dernier K mesuré, ou celui donné, avec `SET_PRESSURE_ADVANCE` |
| `INDX_AUTO_PA_RESULT` | affiche les derniers résultats (PA et débit max) |
| `INDX_MAX_FLOW` | mesure le débit volumique max ([paramètres](03-debit-max.md#34-paramètres)) |
| `SET_INDX_HEATSINK_SPEED [SPEED=] [ON_TEMP=]` | ventilateur de l'outil, jusqu'au prochain redémarrage ([chapitre 5](05-ventilateur-outil.md)) |

Macros de `indx_auto_pa.cfg`, visibles dans le panneau des macros de
Mainsail : `AUTO_PA` (= `INDX_AUTO_PA`) et `MAX_FLOW` (= `INDX_MAX_FLOW`),
avec les mêmes paramètres.

## 6.2 Section `[indx_auto_pa]`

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
| `estimator` | median | `median`, `bd`, `fall`, `segments`, `integral` ou `phase` |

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
| `results_dir` | `~/printer_data/config/indx_auto_pa` | dossier des résultats. L'interface ne le voit que s'il est dans le dossier de config |
| `keep_results` | 10 | nombre de résultats gardés, PA et débit max confondus |

## 6.3 Section `[indx_heatsink_speed]`

| option | défaut | rôle |
|---|---|---|
| `speed` | 1.0 | vitesse maximale du ventilateur de l'outil (0,4 à 1,0) |
| `min_speed` | 0.4 | plancher de `speed` et de `SPEED=` (0,2 à 1,0) |
| `on_temp` | – (Kalico : 40) | seuil de démarrage, de 25 à 60 °C |

## 6.4 Ordre de priorité

Pour une valeur de mesure, du plus fort au plus faible :

1. le paramètre de la commande (`KEND=0.1`), ou le champ rempli dans
   l'interface ;
2. le réglage de l'INDX Suite (Réglages, Extensions, Auto PA), avec
   `indx_auto_pa_suite.cfg` ;
3. l'option de `[indx_auto_pa]` ;
4. la valeur par défaut du module.

## 6.5 Moonraker

| section de `moonraker.conf` | rôle |
|---|---|
| `[indx_auto_pa]` | charge le composant qui sert l'interface. Option : `web_path` (par défaut le dossier `web/` du dépôt) |
| `[update_manager indx_auto_pa]` | mises à jour depuis Mainsail |

## 6.6 État lisible dans les macros

`printer.indx_auto_pa` :

| champ | contenu |
|---|---|
| `last` | dernier PA : `k_opt`, `estimates`, `filament`, `temp`, `tool`, `applied`, `notes`… |
| `last_flow` | dernier débit max : `max_flow`, `limit_flow`, `limit_source`, `above_range`, `markers`… |
| `activity` | `state` (`idle`, `homing`, `heating`, `sweep`, `flow`, `analysis`…), `eta_s`, `elapsed_s` |
| `defaults` | valeurs utilisées quand un paramètre manque |
| `has_load_cell` | cellule de charge trouvée |
| `results_path` | dossier des résultats, relatif au dossier de config |

`printer.indx_heatsink_speed` : `speed`, `min_speed`, `on_temp`, `fans`.

Exemple, dans une macro :

```
{% set k = printer.indx_auto_pa.last.k_opt %}
{% if k %}RESPOND MSG="Dernier K mesuré : {k}"{% endif %}
```
