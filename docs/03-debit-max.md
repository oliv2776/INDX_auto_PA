# 3. Débit max (`INDX_MAX_FLOW`)

[← Pressure advance](02-pressure-advance.md) · [Sommaire](../README.md) · [Interface web →](04-interface.md)

- [3.1 Principe](#31-principe)
- [3.2 Les quatre signes de limite](#32-les-quatre-signes-de-limite)
- [3.3 Lancer une mesure](#33-lancer-une-mesure)
- [3.4 Paramètres](#34-paramètres)
- [3.5 À savoir](#35-à-savoir)

## 3.1 Principe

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

## 3.2 Les quatre signes de limite

| signe | ce qui se passe |
|---|---|
| force au-dessus de la courbe | la force dépasse nettement la courbe ajustée sur les bas débits : le cœur du filament ne fond plus |
| force instable | l'écart-type de la force dépasse 3 fois celui des bas débits, souvent avant le décrochage |
| chauffe | la buse passe 3 °C sous la consigne, ou la chauffe est à fond : elle ne suit plus |
| effondrement | la force chute après son maximum : l'extrudeur saute des pas |

La **limite** est le premier des trois premiers signes. L'effondrement ne
sert que si aucun autre n'est apparu. Le **débit max conseillé** est la
limite moins 15 %, comme le fait PrusaPATuner. Mets-le en débit volumique
max dans le profil filament du slicer.

## 3.3 Lancer une mesure

Depuis l'onglet **Mesurer** de l'interface, ou dans la console :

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

## 3.4 Paramètres

| paramètre | défaut | rôle |
|---|---|---|
| `TEMP=` | – | température de buse, obligatoire si la buse est froide |
| `FILAMENT=` | – | nom, utilisé pour les fichiers de résultat |
| `MIN=` `MAX=` `STEP=` | 5 / 35 / 1,5 | paliers de débit (mm³/s) |
| `DWELL=` | 2 | durée d'un palier (s) |
| `SETTLE=` | 0,5 | part du début de chaque palier ignorée (mise en pression) |
| `WARMUP=` | 3 | extrusion au débit mini avant la mesure (s) |
| `DERATE=` | 0,15 | marge retirée de la limite |
| `FAN=` | 0 | ventilateur de pièce pendant le test (%) |
| `MAXFILAMENT=` | 600 | refuse un test plus long (mm de filament) |

## 3.5 À savoir

* **Les derniers paliers peuvent faire sauter l'extrudeur.** C'est voulu :
  c'est le signe le plus tardif. Le test s'arrête de lui-même si la buse
  passe 15 °C sous la consigne (`flow_abort_drop`).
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
