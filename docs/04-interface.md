# 4. Interface web et INDX Suite

[← Débit max](03-debit-max.md) · [Sommaire](../README.md) · [Ventilateur de l'outil →](05-ventilateur-outil.md)

- [4.1 Ouvrir l'interface](#41-ouvrir-linterface)
- [4.2 Onglet Mesurer](#42-onglet-mesurer)
- [4.3 Onglet Résultats](#43-onglet-résultats)
- [4.4 Comment elle fonctionne](#44-comment-elle-fonctionne)
- [4.5 Avec l'INDX Suite](#45-avec-lindx-suite)

## 4.1 Ouvrir l'interface

* **Auto PA** dans la barre latérale de Mainsail, à côté de « INDX » ;
* ou `http://<adresse-de-l-imprimante>/server/indx_auto_pa/web/`, qui
  marche aussi avec Fluidd et sur téléphone.

Le bandeau du haut montre la température de buse et l'état de la connexion
à Moonraker. Un message jaune s'affiche si Klipper n'est pas prêt, si
`[indx_auto_pa]` manque dans `printer.cfg` ou si une impression est en
cours.

## 4.2 Onglet Mesurer

* **Deux formulaires**, un pour le pressure advance, un pour le débit max.
  Les champs vides prennent les valeurs par défaut, affichées en gris
  (celles de l'INDX Suite ou de `[indx_auto_pa]`). La température reprend
  la consigne de la buse si elle en a une.
* **Avant de lancer** : une estimation de la durée et du filament, puis une
  confirmation qui affiche la commande exacte.
* **Pendant la mesure** : l'étape (origine, chauffe, balayage, analyse),
  une barre de progression, les messages de Klipper et un bouton d'**arrêt
  d'urgence** (M112).
* À la fin, la page ouvre la nouvelle mesure dans l'onglet Résultats.

Les boutons sont grisés tant qu'une mesure ou une impression est en cours.

## 4.3 Onglet Résultats

À gauche, toutes les mesures enregistrées, les plus récentes en haut. À
droite, la mesure choisie.

**Pressure advance :**
* le K, sa provenance et l'écart entre estimateurs, avec les mises en garde
  (K au bord de la plage, estimateurs en désaccord) ;
* les cinq estimateurs, chacun avec un bouton **appliquer** ;
* le **cycle médian**, avec un curseur pour parcourir les K et la case
  « tous les K » pour les voir tous en gris ;
* les courbes des cinq estimateurs, et le tableau par K.

**Débit max :**
* le débit conseillé, la limite et le signe qui l'a donnée ;
* la force selon le débit avec la courbe des bas débits, l'écart-type, la
  température et la puissance de chauffe, la capture complète, et le
  tableau par palier.

**Partout :**
* au survol, une infobulle donne les valeurs ;
* un clic sur une série de la légende la masque ;
* **comparer** : coche une ou deux autres mesures du même type pour
  superposer leurs courbes (deux filaments, deux températures…) ;
* boutons : appliquer le K, télécharger le rapport HTML ou le CSV,
  supprimer la mesure.

Thème clair ou sombre selon le système.

## 4.4 Comment elle fonctionne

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
  `config/indx_auto_pa/`.

Aucune bibliothèque externe : elle marche sans accès à Internet.

## 4.5 Avec l'INDX Suite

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
