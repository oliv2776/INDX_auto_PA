# 9. Développement et tests

[← Dépannage](08-depannage.md) · [Sommaire](../README.md)

- [9.1 Organisation du dépôt](#91-organisation-du-dépôt)
- [9.2 Lancer les tests](#92-lancer-les-tests)
- [9.3 Ce que vérifient les tests](#93-ce-que-vérifient-les-tests)
- [9.4 Essayer l'interface sans imprimante](#94-essayer-linterface-sans-imprimante)

## 9.1 Organisation du dépôt

| chemin | contenu |
|---|---|
| `klipper_extras/indx_auto_pa/` | module Kalico : commandes (`__init__.py`), analyse PA (`analysis.py`), analyse débit max (`flow.py`), rapports HTML et courbes (`report.py`) |
| `klipper_extras/indx_heatsink_speed.py` | greffon du ventilateur de l'outil |
| `moonraker_extras/indx_auto_pa.py` | composant Moonraker qui sert l'interface |
| `web/` | interface : `index.html`, `app.js`, `chart.js` (graphiques SVG), `mr.js` (client websocket Moonraker), `app.css` |
| `config/` | `indx_auto_pa.cfg`, `indx_auto_pa_suite.cfg`, `indx_heatsink_speed.cfg` |
| `scripts/replay.py` | réanalyse d'une capture |
| `tests/` | simulateurs, faux Klippy et faux Moonraker, tests |
| `docs/` | cette documentation |
| `install.sh`, `uninstall.sh` | installation |

## 9.2 Lancer les tests

```bash
pip install numpy pytest jinja2
python3 -m pytest tests
```

Les tests de l'interface demandent en plus `aiohttp` et Playwright avec
Chromium. Ils sont sautés s'ils manquent :

```bash
pip install aiohttp playwright && python3 -m playwright install chromium
```

## 9.3 Ce que vérifient les tests

| fichier | ce qu'il vérifie |
|---|---|
| `tests/sim.py` | simulateurs : buse du premier ordre (constante de temps = K vrai), lissage PA triangulaire de Klipper, bruit, dérive, retard capteur, force inversée de l'INDX ; hotend qui décroche pour le débit max |
| `test_analysis.py` | le K retrouvé est à ±0,006 du vrai K (0,02 à 0,07, plusieurs graines de bruit), le sens de la force, les cas limites |
| `test_module.py` | `INDX_AUTO_PA` en entier sur un faux Klippy (`fake_klippy.py`) : PA remis comme avant, K jamais à 0 pendant le balayage, ventilateur et accélération restaurés, fichiers écrits, réglages de l'INDX Suite |
| `test_flow.py` | limite de fusion à 15, 22 ou 26 mm³/s retrouvée entre -1,5 et +4,5 mm³/s, signe de chauffe, « aucune limite », ajustement de la courbe, `INDX_MAX_FLOW` en entier |
| `test_heatsink.py` | plafond de vitesse, seuil `on_temp`, règles de Kalico gardées, détection de blocage, contre une copie du ventilateur de Kalico |
| `test_config.py` | options documentées connues du module, déclaration d'extension conforme aux règles de l'INDX Suite, aucune valeur coupée par un `;` ou un `#`, macros qui se compilent comme dans Klipper |
| `test_web.py` | l'interface dans un vrai navigateur contre le faux Moonraker : liste, courbes, comparaison, curseur de K, mesure lancée depuis la page |
| `test_docs.py` | les liens de la documentation mènent à des fichiers et des chapitres qui existent |

## 9.4 Essayer l'interface sans imprimante

`tests/mock_moonraker.py` est un faux Moonraker. Il fait tourner le vrai
module sur le faux Klippy, donc une mesure lancée depuis la page écrit de
vrais fichiers de résultat.

```bash
pip install aiohttp numpy
python3 tests/mock_moonraker.py --seed
```

puis ouvre `http://localhost:7125/server/indx_auto_pa/web/`. `--seed` fait
d'abord deux mesures de PA et une de débit max, `--fresh` vide le dossier
de config (par défaut `/tmp/iap_config`), `--port` change le port.
