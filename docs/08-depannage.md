# 8. Dépannage et limites connues

[← Résultats](07-resultats.md) · [Sommaire](../README.md) · [Développement →](09-developpement.md)

- [8.1 Unknown command](#81-unknown-command)
- [8.2 L'interface affiche une erreur 404](#82-linterface-affiche-une-erreur-404)
- [8.3 Klipper ne démarre plus après l'installation](#83-klipper-ne-démarre-plus-après-linstallation)
- [8.4 La mesure refuse de démarrer](#84-la-mesure-refuse-de-démarrer)
- [8.5 INDX Heatsink fan block detected](#85-indx-heatsink-fan-block-detected)
- [8.6 Limites connues](#86-limites-connues)
- [8.7 À vérifier lors des premiers essais](#87-à-vérifier-lors-des-premiers-essais)

## 8.1 Unknown command

Klipper n'a pas chargé la section de la commande. Si la section était bien
dans la config mais que son module manquait, Klipper refuserait carrément
de démarrer. Vérifie dans l'ordre :

1. le code est à jour et installé :
   `cd ~/INDX_auto_PA && git pull && ./install.sh` ;
2. le lien existe :
   `ls -l ~/klipper/klippy/plugins/` doit montrer `indx_auto_pa` et
   `indx_heatsink_speed.py` ;
3. l'include est dans `printer.cfg`, et pas en commentaire :
   `indx_auto_pa.cfg` pour `INDX_AUTO_PA` et `INDX_MAX_FLOW`,
   `indx_heatsink_speed.cfg` pour `SET_INDX_HEATSINK_SPEED` ;
4. Klipper a redémarré (`RESTART`) après l'ajout de l'include.

## 8.2 L'interface affiche une erreur 404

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

## 8.3 Klipper ne démarre plus après l'installation

* **`Section 'indx_extension indx_auto_pa' is not a valid config section`** :
  `indx_auto_pa_suite.cfg` est inclus sans l'INDX Suite. Retire son include.
* **`Error loading template 'gcode_macro _INDX_AUTO_PA:gcode'`** : ancienne
  version de `indx_auto_pa_suite.cfg` (avant le 11/12/2026). `git pull`
  puis `./install.sh`, qui la remplace, puis `RESTART`.
* **`Option '…' is not valid in section 'indx_auto_pa'`** : une option mal
  écrite. Compare avec le [chapitre 6](06-reference.md).
* En attendant, retirer l'include fautif suffit à faire redémarrer Klipper.

## 8.4 La mesure refuse de démarrer

| message | quoi faire |
|---|---|
| aucun outil sur la tête | prends un outil, ou `INDX_SEAT_TOOL_BY_HAND TOOL=0` en mode un outil |
| buse trop froide | ajoute `TEMP=` |
| impossible pendant une impression | attends la fin de l'impression |
| aucune cellule de charge trouvée | vérifie `[load_cell_probe]` |
| extruderait … mm de filament (> MAXFILAMENT) | réduis la plage, les cycles ou le débit, ou monte `MAXFILAMENT=` |
| plus que max_extrude_only_velocity | monte `max_extrude_only_velocity` dans `[extruder]`, ou baisse `MAX=` |
| max_extrude_cross_section trop bas | baisse `VFR` ou `WARMUP`, ou monte `max_extrude_cross_section` |
| presque aucun échantillon de la cellule de charge | la cellule de charge n'envoie rien pendant la mesure : vérifie qu'un `PROBE` fonctionne |

## 8.5 INDX Heatsink fan block detected

C'est la détection de Kalico : le ventilateur de l'outil est resté sous
1000 tr/min pendant 5 s alors qu'il devait tourner. Vérifie qu'il n'est
pas bloqué. Avec `indx_heatsink_speed`, remonte `speed:` : à basse vitesse,
certains ventilateurs ne démarrent pas.

## 8.6 Limites connues

* **Jamais testé sur une vraie INDX** : tout a été vérifié sur simulateur,
  faux Klippy, faux Moonraker et navigateur.
* Le **retard du filtre** de la cellule de charge (`sensor_delay: 0.003`)
  est estimé, pas mesuré. Un retard non compensé surestime le K, d'environ
  0,005 pour 4 ms.
* Sur le simulateur, il reste un biais de +0,003 à +0,005 à très bas K
  (0,02).
* La mesure de PA se fait dans l'air : elle ne voit pas la contre-pression
  de la couche précédente.
* Le bon K dépend du débit et de la température : une seule valeur par
  filament est un compromis.
* Débit max : les seuils (4 σ, 10 %, 3× l'écart-type, 3 °C) n'ont jamais vu
  de vraie courbe d'INDX. L'ondulation des crans de l'engrenage
  d'extrusion pourrait faire réagir le signe « force instable » trop tôt :
  regarde le graphique.
* Le greffon du ventilateur de l'outil dépend de l'intérieur du module INDX
  de Kalico ([chapitre 5](05-ventilateur-outil.md#56-précautions)).

## 8.7 À vérifier lors des premiers essais

1. La mesure démarre : la commande trouve la cellule de charge et reçoit
   des échantillons.
2. Pas d'erreur `Timer too close` ni de stepcompress sur la carte de l'INDX
   quand le PA est actif hors impression.
3. La force varie de plusieurs centaines de grammes entre les deux débits.
4. Le K trouvé est proche d'un test de PA imprimé à la même vitesse.
