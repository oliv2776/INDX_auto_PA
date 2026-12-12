# 5. Ventilateur de l'outil (`indx_heatsink_speed`)

[← Interface web](04-interface.md) · [Sommaire](../README.md) · [Référence →](06-reference.md)

- [5.1 Ce que fait Kalico](#51-ce-que-fait-kalico)
- [5.2 Activer le greffon](#52-activer-le-greffon)
- [5.3 Baisser la vitesse](#53-baisser-la-vitesse)
- [5.4 Changer le seuil de température](#54-changer-le-seuil-de-température)
- [5.5 Ce qui ne change pas](#55-ce-qui-ne-change-pas)
- [5.6 Précautions](#56-précautions)

## 5.1 Ce que fait Kalico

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

## 5.2 Activer le greffon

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

Si `SET_INDX_HEATSINK_SPEED` répond « Unknown command », l'include manque
ou Klipper n'a pas redémarré ([chapitre 8](08-depannage.md)).

## 5.3 Baisser la vitesse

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

## 5.4 Changer le seuil de température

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

## 5.5 Ce qui ne change pas

* Une consigne de chauffe ou le moteur de l'extrudeur activé allument
  toujours le ventilateur, comme dans Kalico.
* Il repasse à 100 % si Klipper s'arrête (vitesse d'arrêt réglée sur la
  carte).
* La détection de blocage de Kalico reste active.

Avec `on_temp:`, le greffon fait lui-même la vérification de Kalico, avec
les mêmes règles et ce seuil.

## 5.6 Précautions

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
