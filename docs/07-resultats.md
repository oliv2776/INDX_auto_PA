# 7. Résultats et fichiers

[← Référence](06-reference.md) · [Sommaire](../README.md) · [Dépannage →](08-depannage.md)

- [7.1 Où sont les résultats](#71-où-sont-les-résultats)
- [7.2 Les fichiers d'une mesure](#72-les-fichiers-dune-mesure)
- [7.3 Lire un résultat de pressure advance](#73-lire-un-résultat-de-pressure-advance)
- [7.4 Lire un résultat de débit max](#74-lire-un-résultat-de-débit-max)
- [7.5 Réanalyser une capture](#75-réanalyser-une-capture)

## 7.1 Où sont les résultats

Dans `~/printer_data/config/indx_auto_pa/`, donc aussi visibles dans
l'onglet *Machine* de Mainsail. Le plus simple est de les parcourir dans
l'onglet **Résultats** de l'interface ([chapitre 4](04-interface.md)).

Les 10 derniers résultats sont gardés, PA et débit max confondus
(`keep_results`).

## 7.2 Les fichiers d'une mesure

Le nom contient le filament, la température et la date :
`PLA_215C_20261211-162242` pour un PA, `flow_PETG_230C_20261211-164415`
pour un débit max.

| fichier | contenu |
|---|---|
| `.html` | rapport autonome avec ses graphiques, lisible dans un navigateur |
| `.csv` | mesures par K (PA) ou par palier (débit max), séparées par des `;` |
| `.json` | résumé, réglages de la mesure et courbes, lus par l'interface |
| `.npz` | capture brute de la cellule de charge (numpy), pour réanalyser |

## 7.3 Lire un résultat de pressure advance

* **K au bord de la plage** (message ATTENTION) : le vrai K est peut-être
  dehors. Relance avec la plage proposée.
* **Gros écart entre estimateurs** (plus de 3 pas de K) : regarde le cycle
  médian et les courbes. Causes possibles : signal trop faible, câbles qui
  tirent sur la tête, filament qui touche le plateau.
* **Signal faible** (moins de ~100 g entre débit lent et rapide) :
  augmente `VFR`.
* **Cycle médian** : au bon K, la force suit le créneau. Plus bas, elle
  traîne. Plus haut, elle fait un pic au départ et un creux à l'arrêt.

## 7.4 Lire un résultat de débit max

* **Force selon le débit** : tant que les points suivent la courbe des bas
  débits, la hotend suit. La limite est là où ils décrochent vers le haut.
* **Écart-type** : une montée nette avant le décrochage est souvent le
  premier signe.
* **Température et chauffe** : une buse qui passe sous sa consigne, ou une
  chauffe à 100 %, veut dire que la chauffe ne suit plus.
* **« Aucune limite atteinte »** : relance avec un MAX plus haut.

## 7.5 Réanalyser une capture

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
