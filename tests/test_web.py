"""The web interface against the mock Moonraker, in a real browser.
Skipped when aiohttp or Playwright (with its Chromium) is not installed."""
import json
import os
import re
import socket
import subprocess
import sys
import time

import pytest

aiohttp = pytest.importorskip("aiohttp")
sync_api = pytest.importorskip("playwright.sync_api")

HERE = os.path.dirname(os.path.abspath(__file__))


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    port = _free_port()
    cfg = str(tmp_path_factory.mktemp("config"))
    proc = subprocess.Popen([sys.executable, os.path.join(HERE, "mock_moonraker.py"),
                             "--port", str(port), "--config", cfg, "--seed"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    url = "http://127.0.0.1:%d/server/indx_auto_pa/web/" % port
    deadline = time.time() + 90
    while time.time() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            break
        except OSError:
            if proc.poll() is not None:
                pytest.fail(proc.stdout.read().decode())
            time.sleep(0.5)
    yield url
    proc.terminate()
    proc.wait(10)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip("no Chromium for Playwright: %s" % e)
        yield b
        b.close()


def _page(browser, url, errors):
    pg = browser.new_page(viewport={"width": 1280, "height": 900})
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto(url)
    pg.wait_for_selector("#st-conn.on", timeout=10000)
    return pg


def _nav(pg, where):
    """Go to a page of the interface by its address (#filaments/PETG...)."""
    pg.evaluate("h => { location.hash = h; }", "#" + where)
    page = where.split("/")[0]
    pg.wait_for_selector("#page-%s:not([hidden])" % page, timeout=5000)


def _free(pg, kind):
    """Open Mesure libre on one kind of measurement."""
    _nav(pg, "results")
    pg.click("#btn-free")
    pg.click("#dlg .seg-btn[data-kind=%s]" % kind)


def test_pages_and_navigation(server, browser):
    """Home by default; the side menu opens each page and the address keeps it."""
    errors = []
    pg = _page(browser, server, errors)
    assert pg.is_visible("#page-home") and pg.get_attribute("#nav-home", "aria-current") == "page"
    for p in ("filaments", "results", "printer", "orca", "settings", "home"):
        pg.click("#nav-" + p)
        pg.wait_for_selector("#page-%s:not([hidden])" % p)
        assert pg.evaluate("location.hash") == "#" + p
        assert pg.get_attribute("#nav-" + p, "aria-current") == "page"
        assert len(pg.query_selector_all("main > section.page:not([hidden])")) == 1
    pg.go_back()
    pg.wait_for_selector("#page-settings:not([hidden])")
    assert not errors, errors


def test_home_page(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    pg.wait_for_selector("#home-todo .row", timeout=10000)
    assert "ABS" in pg.inner_text("#home-loaded")                 # INDX's loaded filament
    todo = pg.inner_text("#home-todo")
    assert "SAVE_CONFIG" in todo and "Carte de torsion" in todo    # printer, from Klipper
    assert "Débit max" in todo                                     # a filament's next step
    assert "Charger le filament" not in todo                       # a reminder, not a task
    assert len(pg.query_selector_all("#home-results .row")) >= 4
    pg.click("#home-results .row >> nth=0")
    pg.wait_for_selector("#page-results:not([hidden]) .res-item[aria-current=true]")
    assert not errors, errors


def test_results_and_charts(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#nav-results")
    pg.wait_for_selector(".res-item", timeout=10000)
    assert len(pg.query_selector_all(".res-item")) == 4
    # newest first: the max flow result, its main chart, the rest folded
    assert "Débit" in pg.inner_text(".res-item[aria-current=true]")
    assert pg.query_selector(".hero") is not None
    assert "Parois extérieures :" in pg.inner_text("#res-detail")
    assert len(pg.query_selector_all(".chart svg")) >= 3
    assert not pg.is_visible("#res-detail details.tech table")
    pg.click("#res-detail details.tech summary")
    assert pg.is_visible("#res-detail details.tech table")
    # a PA result: K, how many estimators agree, compared with the other one
    pa = [it for it in pg.query_selector_all(".res-item") if "PA" in it.inner_text()]
    assert len(pa) == 2
    # the PETG one searched the K: fewer values, said so
    pa[0].click()
    pg.wait_for_selector("text=Cycle médian")
    assert "valeurs de K mesurées sur 17" in pg.inner_text("#res-detail")
    assert "Intervalle à 90 %" in pg.inner_text("#res-detail")
    # the PLA one measured every K
    pa = [it for it in pg.query_selector_all(".res-item") if "PA" in it.inner_text()]
    pa[1].click()
    pg.wait_for_function("document.querySelector('#res-detail').innerText.includes('PLA')")
    assert "valeurs de K mesurées" not in pg.inner_text("#res-detail")
    assert "méthodes d'accord" in pg.inner_text(".hero")
    pg.locator(".res-item input[type=checkbox]").first.click()
    pg.wait_for_timeout(300)
    assert pg.locator(".res-item input[type=checkbox]").first.is_checked()
    assert len(pg.query_selector_all(".legend-item")) >= 4
    # the K slider redraws the cycle
    pg.fill(".slider-row input[type=range]", "8")
    assert "K = 0.0400" in pg.inner_text(".slider-row")
    assert not errors, errors


def test_free_measurement_from_the_page(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    _free(pg, "flow")
    pg.fill("#dlg input[name=TEMP]", "245")
    pg.fill("#dlg input[name=FILAMENT]", "ASA web")
    assert "paliers" in pg.inner_text("#dlg .estimate")
    pg.click("#dlg-ok")                                   # continue
    pg.wait_for_selector("#dlg[open] #dlg-body code")
    assert "INDX_MAX_FLOW FILAMENT=ASA_web TEMP=245" in pg.inner_text("#dlg-body")
    pg.click("#dlg-ok")                                   # start
    pg.wait_for_selector("#run:not([hidden])", timeout=5000)
    pg.wait_for_function("document.querySelector('.res-item[aria-current=true]') && "
                         "document.querySelector('.res-item[aria-current=true]').innerText.includes('ASA_WEB')",
                         timeout=60000)
    assert pg.evaluate("location.hash") == "#results"
    assert not errors, errors


def test_measurement_hint_uses_presets(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    _free(pg, "pa")
    pg.fill("#dlg input[name=FILAMENT]", "tpu")
    assert "Pas encore de profil TPU" in pg.inner_text("#dlg [data-hint=pa]")
    pg.click("#dlg button[value=cancel]")
    assert not errors, errors


def test_filaments_page(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#nav-filaments")
    pg.wait_for_selector("#fil-nav .fil-item[data-name=PLA]", timeout=10000)
    nav = pg.inner_text("#fil-nav")
    assert "PLA" in nav and "PETG" in nav                # made by the seeded measurements
    assert "pas encore de profil" in nav                 # ABS, loaded, without a profile
    assert "Nouveau filament" in pg.inner_text("#fil-detail")
    # the search filters the list
    pg.fill("#fil-search", "petg")
    assert pg.query_selector("#fil-nav .fil-item[data-name=PLA]") is None
    pg.fill("#fil-search", "")
    # a new profile from the dialog opens its page
    pg.click("#btn-new-profile")
    pg.fill("#dlg input[name=NAME]", "abs")
    pg.fill("#dlg input[name=K]", "0.052")
    pg.fill("#dlg input[name=NOTE]", "noir mat")
    pg.click("#dlg-ok")
    pg.wait_for_function("document.querySelector('#fil-detail h1') && "
                         "document.querySelector('#fil-detail h1').innerText === 'ABS'", timeout=10000)
    assert pg.evaluate("location.hash") == "#filaments/ABS"
    head = pg.inner_text("#fil-detail .fil-head")
    assert "noir mat" in head and "sur T0" in head and "K 0.0520" in head
    assert "sur T0" in pg.inner_text("#fil-nav .fil-item[data-name=ABS]")
    # its values
    pg.click("#fil-detail .tab[data-tab=results]")
    pg.wait_for_selector("#fil-detail .kv")
    assert "0.0520 · saisi à la main" in pg.inner_text("#fil-detail .kv")
    assert pg.evaluate("location.hash") == "#filaments/ABS/results"
    # the free measurement form now knows it
    _free(pg, "pa")
    pg.fill("#dlg input[name=FILAMENT]", "abs")
    assert "Profil ABS : K 0.0520" in pg.inner_text("#dlg [data-hint=pa]")
    pg.click("#dlg button[value=cancel]")
    assert not errors, errors


def test_printer_page(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#nav-printer")
    pg.wait_for_selector("#cal-list .cal-row", timeout=10000)
    txt = pg.inner_text("#cal-list")
    # INDX setup state
    assert "Setup INDX (5 étapes sur 6)" in txt and "Bed soak time" in txt
    soak = pg.locator(".cal-row", has_text="Bed soak time")
    assert "facultatif" in soak.inner_text()              # optional INDX step
    # the scanner: drive current and height done, twist map missing
    assert "reg_drive_current 14" in txt and "101 points de 0.30 à 4.30 mm" in txt
    twist = pg.locator(".cal-row", has_text="Carte de torsion")
    assert "à faire" in twist.inner_text()
    assert twist.locator("button").get_attribute("title") == "INDX_CAL_SCANNER_TWIST CONFIRM=1"
    assert pg.locator("#cal-list button", has_text="Utiliser le scanner").count() == 1   # load cell mesh
    # motion
    assert "mzv 54.2 Hz" in txt and "scanner_110" in txt
    shaper = pg.locator(".cal-row", has_text="Input shaper").first
    assert "fait" in shaper.inner_text()
    pc = pg.locator(".cal-row", has_text="Correction de phase (X/Y)").first
    assert "pas activée" in pc.inner_text()
    assert pc.locator("button").get_attribute("title") == "PHASE_CORRECTION_ENABLE"
    # chamber and fans
    env = pg.locator(".cal-card", has_text="Enceinte et ventilateurs").inner_text()
    assert "temperature_sensor chamber" in env and "min_power 0.2" in env
    # the filaments are on their own page
    assert "Filaments (Auto PA)" not in txt
    # SAVE_CONFIG pending, and the count in the menu
    assert "attendent SAVE_CONFIG" in pg.inner_text("#cal-pending")
    assert pg.inner_text("#cal-count").strip() == "2"
    # a command goes through the confirm dialog
    twist.locator("button").click()
    assert "INDX_CAL_SCANNER_TWIST CONFIRM=1" in pg.inner_text("#dlg")
    pg.click("#dlg button[value=cancel]")
    assert not errors, errors


def test_filament_values_show_retraction(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    _nav(pg, "filaments/PETG/results")
    pg.wait_for_selector("#fil-detail .kv")
    kv = pg.inner_text("#fil-detail .kv")
    assert re.search(r"Rétraction\n\d\.\d\d mm à 35 mm/s", kv)
    assert len(pg.query_selector_all("#fil-detail .row.link")) >= 3     # its measurements
    pg.click("#fil-detail .row.link >> nth=0")
    pg.wait_for_selector("#page-results:not([hidden]) .res-item[aria-current=true]")
    assert "PETG" in pg.inner_text(".res-item[aria-current=true]")
    assert not errors, errors


def test_phase_correction_states(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    def row(pc):
        return pg.evaluate("""pc => {
            const m = window.IAP.buildCalib({objects: ['phase_correction'], status: {phase_correction: pc}, autopa: {}});
            const r = m.groups.find(g => g.title === 'Mouvement').rows.find(r => r.label.startsWith('Correction de phase'));
            return [r.state, r.detail, r.cmd || ''];
        }""", pc)
    base = {"enabled": True, "saved": 1797100000.0, "profile_ok": True, "broken": None,
            "active": {"stepper_x": False, "stepper_y": False}, "stuck": {}, "reversed": []}
    # enabled, X/Y at rest: attached at the next move, not a problem
    st, detail, _ = row(base)
    assert st == "ok" and "prochain mouvement" in detail
    assert row(dict(base, active={"stepper_x": True, "stepper_y": True}))[0] == "ok"
    st, detail, cmd = row(dict(base, stuck={"stepper_x": "no SPI"}))
    assert st == "redo" and "stepper_x (no SPI)" in detail and cmd == "PHASE_CORRECTION_STATUS"
    assert row(dict(base, enabled=False))[2] == "PHASE_CORRECTION_ENABLE"
    assert row(dict(base, saved=None))[2] == "PHASE_CORRECTION_CALIBRATE"
    assert row(dict(base, profile_ok=False, profile_problems={"stepper_y": ["mres 2->3"]}))[0] == "redo"
    assert not errors, errors


def test_orca_profile_math(server, browser):
    """buildOrca: measured values in, Orca filament profile out; the part fan
    compensated for Kalico's min_power and for Klipper's off_below."""
    errors = []
    pg = _page(browser, server, errors)
    o = pg.evaluate("""() => window.IAP.buildOrca({
        name: 'ABS', material: 'ABS', temp: 255, nozzle: 0.4,
        pa: {k: 0.0312, temp: 245, source: 'mesure', date: '2026-12-12 15:00:00'},
        flow: {max_flow: 30.2, limit: 35.5, temp: 245, source: 'mesure'},
        retract: {length: 0.6, speed: 35, temp: 255},
        temps: {chosen: 255, rows: [{temp: 245}, {temp: 255}]}
    }, {fan: {min_power: 0.2, max_power: 1.0}})""")
    j = o["json"]
    assert o["name"] == "ABS INDX Auto PA" and o["file"] == "ABS INDX Auto PA.json"
    assert j["inherits"] == "Generic ABS @System" and j["filament_type"] == ["ABS"]
    assert j["nozzle_temperature"] == ["255"] and j["nozzle_temperature_initial_layer"] == ["255"]
    assert j["pressure_advance"] == ["0.0312"] and j["enable_pressure_advance"] == ["1"]
    assert j["filament_max_volumetric_speed"] == ["25"]          # 0.7 x 35.5
    assert j["filament_retraction_length"] == ["0.6"]
    assert j["filament_retraction_speed"] == ["35"] and j["filament_deretraction_speed"] == ["35"]
    # ABS: 30 % real on short layers -> (0.30 - 0.2) / 0.8 = 13 %; overhang 50 % -> 38 %
    assert j["fan_min_speed"] == ["13"] and j["fan_max_speed"] == ["13"]
    assert j["overhang_fan_speed"] == ["38"] and j["support_material_interface_fan_speed"] == ["50"]
    assert j["reduce_fan_stop_start_freq"] == ["0"] and j["fan_cooling_layer_time"] == ["15"]
    assert j["filament_extruder_variant"] == ["Direct Drive Standard"]
    notes = " ".join(o["notes"])
    assert "remesure-le à 255" in notes and "INDX_CHAMBER_SOAK" in notes and "Flow ratio pas renseigné" in notes
    # Klipper: off_below, no scaling; PLA family keeps the fan on
    k = pg.evaluate("""() => window.IAP.buildOrca({name: 'PLA_SILK', material: 'PLA', temp: 215},
                                                 {fan: {off_below: 0.1, max_power: 0.8}}).json""")
    assert k["inherits"] == "Generic PLA @System"
    assert k["fan_min_speed"] == ["75"] and k["fan_max_speed"] == ["100"]   # 0.6 / 0.8
    assert k["reduce_fan_stop_start_freq"] == ["1"]
    assert "pressure_advance" not in k and "filament_max_volumetric_speed" not in k
    fr = pg.evaluate("""() => window.IAP.buildOrca({name: 'PLA', material: 'PLA',
        flow_ratio: {value: 0.973, source: 'manuel', date: '2026-12-15 12:00:00'}}, {}).json.filament_flow_ratio""")
    assert fr == ["0.973"]
    # unknown material: no fan, a note
    u = pg.evaluate("() => window.IAP.buildOrca({name: 'XYZ', material: 'XYZ'}, {})")
    assert "fan_min_speed" not in u["json"] and "non reconnu" in " ".join(u["notes"])
    assert not errors, errors


def test_orca_button_downloads_profile(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    _nav(pg, "printer")                         # Klipper's config (the fan) is read
    pg.wait_for_selector("#cal-list .cal-row", timeout=10000)
    _nav(pg, "filaments/PETG/orca")
    pg.wait_for_selector("#fil-detail table.orca-rows")
    assert "Generic PETG @System" in pg.inner_text("#fil-detail")
    assert "pas encore téléchargé" in pg.inner_text("#fil-detail")
    pg.click("#fil-detail button:has-text('Télécharger le .json')")
    pg.wait_for_selector("#dlg[open] table.orca-rows")
    text = pg.inner_text("#dlg")
    assert "PETG INDX Auto PA" in text and "Generic PETG @System" in text
    assert "Ventilateur min" in text and "min_power 0.2" in text and "25 % réels" in text
    assert "Pressure advance K" in text
    with pg.expect_download() as dl:
        pg.click("#dlg-ok")
    d = dl.value
    assert d.suggested_filename == "PETG INDX Auto PA.json"
    data = json.loads(open(d.path(), encoding="utf-8").read())
    assert data["from"] == "User" and data["fan_min_speed"] == ["6"]   # (0.25 - 0.2) / 0.8
    # a user preset as Orca writes it: no system-profile keys, or the import is refused
    for key in ("type", "instantiation", "compatible_printers", "setting_id", "filament_id"):
        assert key not in data, key
    # the final step knows it was downloaded
    pg.wait_for_function("document.querySelector('#fil-detail').innerText.includes('à jour (téléchargé le')")
    assert not errors, errors


def test_chamber_soak_progress_and_skip(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    pg.wait_for_selector("#st-chamber:not([hidden])")
    assert "Enceinte 31" in pg.inner_text("#st-chamber")
    # the print start's wait (sent here as it would run from INDX_PRINT_START)
    pg.evaluate("""() => { const ws = new WebSocket('ws://' + location.host + '/websocket');
        ws.onopen = () => ws.send(JSON.stringify({jsonrpc: '2.0', id: 1, method: 'printer.gcode.script',
                                                  params: {script: 'INDX_CHAMBER_SOAK'}})); }""")
    pg.wait_for_selector("#chamber-wait:not([hidden])", timeout=10000)
    text = pg.inner_text("#chamber-wait")
    assert "45 °C pour ABS" in text and "°C/min" in text and "encore ~" in text
    assert "/ 45" in pg.inner_text("#st-chamber")
    pg.click("#btn-chamber-skip")
    pg.wait_for_selector("#chamber-wait", state="hidden", timeout=10000)
    assert not errors, errors


def _ofd_url(server):
    return server + "?ofd=" + server.split("/server/")[0] + "/ofd/"


def test_ofd_search_and_brand_helpers(server, browser):
    errors = []
    pg = _page(browser, _ofd_url(server), errors)
    names = pg.evaluate("""async () => {
        const idx = await (await fetch('/ofd/orcaslicer/index.json')).json();
        return [window.IAP.ofdSearch(idx, 'sunlu pla+').map(e => e.filament),
                window.IAP.ofdSearch(idx, 'amazon petg').map(e => e.brand),
                window.IAP.ofdSearch(idx, 'zzz').length];
    }""")
    assert names[0][0] == "PLA+ 2.0" and names[1] == ["Amazon Basics"] and names[2] == 0
    b = pg.evaluate("""() => {
        const lib = {names: ['SUNLU PLA+ 2.0 @System', 'SUNLU PLA+ @System']};
        const e = {brand: 'SUNLU', filament: 'PLA+ 2.0', material: 'PLA',
                   path: 'brands/sunlu/materials/PLA/filaments/pla+_20.json'};
        const fil = {density: 1.23, min_print_temperature: 205, max_print_temperature: 235,
                     slicer_settings: {orcaslicer: {profile_name: 'SUNLU PLA+ 2.0'}}};
        const preset = {nozzle_temperature: ['220'], filament_density: ['1.23']};
        return [window.IAP.brandFromOfd(e, preset, fil, lib),
                window.IAP.orcaParentFor({brand: 'Amazon Basics', filament: 'PETG', material: 'PETG'}, {}, lib)];
    }""")
    assert b[0]["orca"] == "SUNLU PLA+ 2.0 @System" and b[0]["temp"] == 220
    assert b[0]["temp_min"] == 205 and b[0]["density"] == 1.23 and b[1] is None
    o = pg.evaluate("""() => window.IAP.buildOrca({
        name: 'SUNLU_PLA+', material: 'PLA', temp: 245,
        brand: {brand: 'SUNLU', product: 'PLA+ 2.0', temp_min: 205, temp_max: 235, density: 1.23,
                ofd: 'brands/sunlu/materials/PLA/filaments/pla+_20.json', orca: 'SUNLU PLA+ 2.0 @System'}
    }, {fan: {min_power: 0.2}, lib: {orcaslicer: 'v2.5.4', names: ['SUNLU PLA+ 2.0 @System']},
        preset: {name: 'SUNLU PLA+ 2.0 (OFD)', from: 'User', inherits: 'Generic PLA @System',
                 filament_vendor: ['SUNLU'], filament_density: ['1.23'], nozzle_temperature: ['220'],
                 hot_plate_temp: ['60'], filament_notes: ['x'], filament_settings_id: ['SUNLU PLA+ 2.0 (OFD)']}})""")
    j = o["json"]
    assert j["inherits"] == "SUNLU PLA+ 2.0 @System" and o["parent"]["kind"] == "brand"
    assert [x["name"] for x in o["parents"]] == ["SUNLU PLA+ 2.0 @System", "Generic PLA @System"]
    assert j["filament_vendor"] == ["SUNLU"] and j["hot_plate_temp"] == ["60"]
    assert j["nozzle_temperature"] == ["245"]                         # measured wins
    assert j["filament_notes"][0].startswith("Profil généré par INDX Auto PA")
    assert j["name"] == "SUNLU_PLA+ INDX Auto PA" and "type" not in j
    notes = " ".join(o["notes"])
    assert "245 °C est au-dessus de la plage de SUNLU PLA+ 2.0 (205-235 °C)" in notes
    g = pg.evaluate("""() => window.IAP.buildOrca({name: 'X', material: 'PLA', brand: {orca: 'Gone @System'}},
                                                 {lib: {names: []}, parent: 'Generic PLA @System'}).json.inherits""")
    assert g == "Generic PLA @System"        # a brand profile this Orca lacks is not offered
    assert not errors, errors


def test_brand_picked_in_the_dialog(server, browser):
    errors = []
    pg = _page(browser, _ofd_url(server), errors)
    _nav(pg, "filaments")
    pg.click("#btn-new-profile")
    pg.fill("#dlg input[name=BRAND_Q]", "sunlu pla")
    pg.wait_for_selector("#dlg .brand-hit", timeout=10000)
    pg.locator("#dlg .brand-hit", has_text="PLA+ 2.0").click()
    pg.wait_for_function("document.querySelector('#dlg .brand-pick').innerText.includes('profil Orca de la marque')",
                         timeout=10000)
    info = pg.inner_text("#dlg .brand-pick")
    assert "SUNLU PLA+ 2.0" in info and "buse 205-235 °C" in info and "SUNLU PLA+ 2.0 @System" in info
    assert pg.input_value("#dlg input[name=NAME]") == "SUNLU_PLA+_2.0"
    assert pg.input_value("#dlg input[name=MATERIAL]") == "PLA"
    assert pg.input_value("#dlg input[name=TEMP]") == "220"
    pg.fill("#dlg input[name=TEMP]", "245")                        # above the range
    pg.click("#dlg-ok")
    pg.wait_for_function("document.querySelector('#fil-detail h1') && "
                         "document.querySelector('#fil-detail h1').innerText === 'SUNLU_PLA+_2.0'", timeout=10000)
    head = pg.inner_text("#fil-detail .fil-head")
    assert "SUNLU PLA+ 2.0" in head and "hors plage" in head
    # the Orca export inherits the brand's profile and keeps the manufacturer's values
    pg.click("#fil-detail .tab[data-tab=orca]")
    pg.click("#fil-detail button:has-text('Télécharger le .json')")
    pg.wait_for_selector("#dlg[open] table.orca-rows")
    text = pg.inner_text("#dlg")
    assert "SUNLU PLA+ 2.0 @System (marque)" in pg.inner_html("#dlg select[name=PARENT]")
    assert "Open Filament Database" in text and "HORS de la plage du fabricant 205-235" in text
    pg.select_option("#dlg select[name=PARENT]", "Generic PLA @System")
    with pg.expect_download() as dl:
        pg.click("#dlg-ok")
    data = json.loads(open(dl.value.path(), encoding="utf-8").read())
    assert data["inherits"] == "Generic PLA @System" and data["filament_vendor"] == ["SUNLU"]
    assert data["nozzle_temperature"] == ["245"] and data["filament_density"] == ["1.23"]
    assert not errors, errors


def test_orca_check_gcode_and_dropped_preset(server, browser, tmp_path):
    errors = []
    pg = _page(browser, server, errors)
    _nav(pg, "orca")
    pg.wait_for_selector("#chk-files .chk-file", timeout=10000)
    assert "benchy_SUNLU_PLA.gcode" in pg.inner_text("#chk-files")
    pg.locator("#chk-files .chk-file", has_text="benchy").get_by_role("button", name="Comparer").click()
    pg.wait_for_selector("#chk-result table.orca-rows", timeout=15000)
    text = pg.inner_text("#chk-result")
    assert "SUNLU_PLA+ INDX Auto PA" in text and "OrcaSlicer 2.5.3" in text
    assert "Comparé au profil Auto PA PLA (type de filament du fichier (PLA))" in text
    assert "Pressure advance K" in text and "à changer" in text
    # an Orca preset dropped in the page: compared, then corrected under its own name
    preset = {"name": "Mon PLA", "from": "User", "inherits": "Generic PLA @System",
              "is_custom_defined": "0", "filament_settings_id": ["Mon PLA"], "version": "2.5.0.3",
              "nozzle_temperature": ["200"], "pressure_advance": ["0.02"], "enable_pressure_advance": ["1"],
              "filament_flow_ratio": ["0.97"], "fan_min_speed": ["35"]}
    f = tmp_path / "Mon PLA.json"
    f.write_text(json.dumps(preset))
    pg.set_input_files("#chk-input", str(f))
    pg.wait_for_function("document.querySelector('#chk-result').innerText.includes('Mon PLA')", timeout=15000)
    pg.select_option("#chk-profile", "PLA")
    pg.locator("#chk-presets .chk-file", has_text="Mon PLA").get_by_role("button", name="Comparer").click()
    pg.wait_for_function("document.querySelector('#chk-result').innerText.includes('Comparé au profil Auto PA PLA (FILAMENT=PLA)')",
                         timeout=15000)
    pg.get_by_role("button", name="Corriger « Mon PLA »").click()
    pg.wait_for_selector("#dlg[open] table.orca-rows")
    dlg = pg.inner_text("#dlg")
    assert "Avant" in dlg and "Profil parent : Generic PLA @System" in dlg   # the preset's own, the only one
    assert "Ton profil Orca « Mon PLA » corrigé" in dlg
    with pg.expect_download() as dl:
        pg.click("#dlg-ok")
    assert dl.value.suggested_filename == "Mon PLA.json"
    data = json.loads(open(dl.value.path(), encoding="utf-8").read())
    assert data["name"] == "Mon PLA" and data["inherits"] == "Generic PLA @System"
    assert data["filament_flow_ratio"] == ["0.97"]                   # kept
    assert data["nozzle_temperature"] == ["215"]                     # the profile's
    assert data["pressure_advance"] != ["0.02"]                      # the measured K
    assert not errors, errors


def test_english_page_and_language_button(server, browser):
    """French by default; the EN button switches the page and the console
    messages; a browser without a choice follows the printer."""
    # the pages of the tests before, still open, each chose French: they
    # would set the printer back to French once it is English
    for ctx in list(browser.contexts):
        ctx.close()
    errors = []
    pg = _page(browser, server, errors)
    assert pg.inner_text("#nav-results").strip().startswith("Mesures")
    assert pg.inner_text("#btn-lang").strip() == "EN"
    assert pg.evaluate("document.documentElement.lang") == "fr"
    pg.click("#btn-lang")
    pg.wait_for_selector("#st-conn.on", timeout=10000)
    pg.wait_for_function("document.documentElement.lang === 'en'", timeout=10000)
    assert pg.inner_text("#nav-results").strip().startswith("Measurements")
    assert pg.inner_text("#nav-printer").strip().startswith("Printer")
    assert pg.inner_text("#btn-lang").strip() == "FR"
    assert "Klipper ready" in pg.inner_text("#st-conn")
    # text built by the script
    _nav(pg, "filaments/PETG")
    pg.wait_for_selector("#fil-detail .step")
    detail = pg.inner_text("#fil-detail")
    assert "Nozzle" in detail and "Load the filament" in detail and "Final Orca profile" in detail
    assert "Check a print" in detail and "Why this order" in detail
    _nav(pg, "results")
    pg.wait_for_selector(".res-item", timeout=10000)
    pa = [it for it in pg.query_selector_all(".res-item") if "PA" in it.inner_text()]
    pa[0].click()
    pg.wait_for_selector("text=Median cycle")
    assert "methods agree" in pg.inner_text("#res-detail") and "technical details" in pg.inner_text("#res-detail").lower()
    _nav(pg, "settings")
    assert pg.get_attribute("#set-lang .seg-btn[data-lang=en]", "aria-pressed") == "true"
    pg.close()             # or it would set the printer back to English below

    # a new browser, no choice yet: it follows the printer (English)
    pg2 = browser.new_page(viewport={"width": 1280, "height": 900})
    pg2.on("pageerror", lambda e: errors.append(str(e)))
    pg2.goto(server)
    pg2.wait_for_function("document.documentElement.lang === 'en'", timeout=30000)
    pg2.wait_for_selector("#st-conn.on", timeout=10000)
    assert pg2.inner_text("#nav-home").strip() == "Home"
    # back to French from Réglages, for the page and the printer
    _nav(pg2, "settings")
    pg2.click("#set-lang .seg-btn[data-lang=fr]")
    pg2.wait_for_function("document.documentElement.lang === 'fr'", timeout=10000)
    pg2.wait_for_selector("#st-conn.on", timeout=10000)
    assert pg2.inner_text("#nav-home").strip() == "Accueil"
    pg2.wait_for_timeout(1500)
    pg3 = _page(browser, server, errors)
    pg3.wait_for_timeout(1500)
    assert pg3.evaluate("document.documentElement.lang") == "fr"
    assert not errors, errors


def test_theme_light_dark_and_mainsail(server, browser):
    """Dark like Mainsail by default; the app bar button picks light or dark
    for this browser; "like Mainsail" follows its mode and primary colour."""
    errors = []
    pg = _page(browser, server, errors)
    assert pg.evaluate("document.documentElement.dataset.theme") == "dark"
    bg = pg.evaluate("getComputedStyle(document.body).backgroundColor")
    assert bg == "rgb(18, 18, 18)"                                  # Mainsail's background
    pg.click("#btn-theme")
    assert pg.evaluate("document.documentElement.dataset.theme") == "light"
    pg.reload()
    pg.wait_for_selector("#st-conn.on", timeout=10000)
    assert pg.evaluate("document.documentElement.dataset.theme") == "light"
    _nav(pg, "settings")
    assert pg.get_attribute("#set-theme .seg-btn[data-theme=light]", "aria-pressed") == "true"
    # Mainsail set to light with a pink primary colour, in Moonraker's database
    pg.evaluate("""() => new Promise(res => { const ws = new WebSocket('ws://' + location.host + '/websocket');
        ws.onopen = () => ws.send(JSON.stringify({jsonrpc: '2.0', id: 1, method: 'server.database.post_item',
            params: {namespace: 'mainsail', key: 'uiSettings', value: {mode: 'light', primary: '#e91e63'}}}));
        ws.onmessage = () => { ws.close(); res(); }; })""")
    pg.click("#set-theme .seg-btn[data-theme=dark]")
    assert pg.evaluate("document.documentElement.dataset.theme") == "dark"
    pg.click("#set-theme .seg-btn[data-theme=mainsail]")
    pg.reload()
    pg.wait_for_selector("#st-conn.on", timeout=10000)
    pg.wait_for_function("document.documentElement.dataset.theme === 'light'", timeout=5000)
    css = pg.evaluate("""() => { const s = getComputedStyle(document.documentElement);
        return [s.getPropertyValue('--primary').trim(), s.getPropertyValue('--primary-fill').trim(),
                s.getPropertyValue('--primary-ink').trim()]; }""")
    assert css[0] == "#e91e63"
    # white on the filled buttons, links on white: readable
    assert pg.evaluate("c => IapTheme.contrast(c, '#ffffff')", css[1]) >= 4.5
    assert pg.evaluate("c => IapTheme.contrast(c, '#ffffff')", css[2]) >= 4.5
    _nav(pg, "settings")
    assert "#e91e63" in pg.inner_text("#set-theme-hint")
    # back to Mainsail's defaults for the other tests
    pg.evaluate("""() => new Promise(res => { const ws = new WebSocket('ws://' + location.host + '/websocket');
        ws.onopen = () => ws.send(JSON.stringify({jsonrpc: '2.0', id: 1, method: 'server.database.post_item',
            params: {namespace: 'mainsail', key: 'uiSettings', value: {}}}));
        ws.onmessage = () => { ws.close(); res(); }; })""")
    assert not errors, errors


def test_phone_layout(server, browser):
    errors = []
    pg = browser.new_page(viewport={"width": 390, "height": 844})
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(server + "#filaments/PETG")
    pg.wait_for_selector("#st-conn.on", timeout=10000)
    pg.wait_for_selector("#fil-detail .step")
    nav = pg.locator(".sidenav").bounding_box()
    assert nav["y"] > 700 and nav["width"] >= 380                 # a bar at the bottom
    assert not pg.is_visible(".fil-side") and pg.is_visible("#fil-detail .back")
    pg.click("#fil-detail .back")
    pg.wait_for_selector(".fil-side", state="visible")
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    assert not errors, errors


def test_wizard_step_states(server, browser):
    """The steps of a filament: each one's state from the profile alone."""
    errors = []
    pg = _page(browser, server, errors)
    r = pg.evaluate("""() => {
      const W = window.IAP;
      const st = (p, mem, loaded, check) => W.wizardSteps('X', p, {loaded: loaded || {}, temp: p && p.temp ? [p.temp, 'profil'] : null,
                                                             mem: mem || {skip: {}}, check: check || null});
      const ids = s => s.map(x => x.id + ':' + x.state).join(' ');
      const none = st(null);
      const fresh = {material: 'PLA', temp: 210, nozzle: 0.4};
      const full = {material: 'PLA', temp: 215, nozzle: 0.4, temps: {chosen: 215, rows: [{temp: 205}, {temp: 215}]},
                    flow: {max_flow: 20, temp: 215}, pa: {k: 0.04, temp: 215}, retract: {length: 0.6},
                    flow_ratio: {value: 0.98}};
      const sig = W.orcaSig(full);
      const L = {material: 'PLA', tool: 0};
      return {
        none: ids(none), nonePreview: none.slice(1).every(x => x.preview),
        fresh: ids(st(fresh)), freshCur: W.wizardCurrent(st(fresh, null, L)),
        skipped: ids(st(fresh, {skip: {temps: true, load: true}})),
        full: ids(st(full, {skip: {}, sig: sig, sigDate: '2026-12-15'}, L)),
        fullCur: W.wizardCurrent(st(full, {skip: {}, sig: sig}, L)),
        checked: ids(st(full, {skip: {}, sig: sig}, L, {file: 'a.gcode', profile: 'X', differences: 0})),
        toFix: ids(st(full, {skip: {}, sig: sig}, L, {file: 'a.gcode', profile: 'X', differences: 2})),
        other: ids(st(full, {skip: {}, sig: sig}, L, {file: 'a.gcode', profile: 'Y', differences: 2})),
        hotter: ids(st(Object.assign({}, full, {temp: 225}), {skip: {}, sig: sig}, L)),
      };
    }""")
    assert r["none"].startswith("ident:todo") and r["nonePreview"]
    assert r["fresh"] == ("ident:ok load:todo temps:opt flow:todo pa:todo retract:opt "
                          "ratio:opt final:todo check:opt")
    assert r["freshCur"] == 2            # loaded: the temperature comes next
    assert "load:ok temps:skip flow:todo" in r["skipped"]
    assert r["full"] == ("ident:ok load:ok temps:ok flow:ok pa:ok retract:ok ratio:ok final:ok check:opt")
    assert r["fullCur"] == -1            # ready: the print check is optional
    assert r["checked"].endswith("check:ok") and r["toFix"].endswith("check:redo")
    assert r["other"].endswith("check:opt")          # a check of another profile
    # the profile temperature changed: flow and K to redo, Orca profile out of date
    assert "flow:redo pa:redo" in r["hotter"] and "final:redo" in r["hotter"]
    assert not errors, errors


def test_wizard_new_filament(server, browser):
    """Create a profile from the Filaments page, confirm the load, skip a
    step, run a measurement from its step, and find the steps after a reload."""
    errors = []
    pg = _page(browser, server, errors)
    _nav(pg, "filaments")
    pg.wait_for_selector("#fil-detail .step.preview")
    assert len(pg.query_selector_all("#fil-detail .step.preview")) == 8
    pg.click("#fil-detail button.primary:has-text('Créer le profil')")
    pg.fill("#dlg-body input[name=NAME]", "wiz pla")
    pg.fill("#dlg-body input[name=MATERIAL]", "PLA")
    pg.fill("#dlg-body input[name=TEMP]", "215")
    pg.click("#dlg-ok")
    pg.wait_for_selector("#fil-detail .step.current.open[data-step=load]", timeout=10000)
    assert pg.evaluate("location.hash") == "#filaments/WIZ_PLA"
    assert "215 °C" in pg.inner_text("#fil-detail .fil-head")
    # the INDX says ABS is loaded: confirm by hand
    pg.click("#fil-detail .step.current .step-body button.primary")
    pg.wait_for_selector("#fil-detail .step.current.open[data-step=temps]")
    pg.click("#fil-detail .step.current button:has-text('Passer')")
    pg.wait_for_selector("#fil-detail .step.current.open[data-step=flow]")
    assert "passé" in pg.inner_text("#fil-detail .step[data-step=temps]")
    # the max flow from its step: the form is there, the confirmation warns about ABS
    assert pg.input_value("#fil-detail .step.current input[name=TEMP]") == "215"
    assert "paliers" in pg.inner_text("#fil-detail .step.current .estimate")
    pg.click("#fil-detail .step.current .step-form-go")
    body = pg.inner_text("#dlg-body")
    assert "INDX_MAX_FLOW FILAMENT=WIZ_PLA TEMP=215" in body and "ABS" in body
    pg.click("#dlg-ok")
    pg.wait_for_selector("#run:not([hidden])", timeout=5000)
    assert "Débit max · WIZ_PLA" in pg.inner_text("#run-title")
    pg.wait_for_selector("#fil-detail .step.current[data-step=pa]", timeout=60000)
    assert "mm³/s à 215 °C" in pg.inner_text("#fil-detail .step[data-step=flow]")
    pg.wait_for_selector(".toast button:has-text('Voir la mesure')")
    # a step opens and closes on its title
    pg.click("#fil-detail .step[data-step=flow] .step-head")
    pg.wait_for_selector("#fil-detail .step.open[data-step=flow] .mform")
    pg.click("#fil-detail .step[data-step=flow] .step-head")
    pg.wait_for_selector("#fil-detail .step.open", state="detached")
    # the address keeps the page
    pg.reload()
    pg.wait_for_selector("#st-conn.on", timeout=10000)
    pg.wait_for_selector("#fil-detail .step.current.open[data-step=pa]", timeout=10000)
    assert "3/8" in pg.inner_text("#fil-nav .fil-item[data-name=WIZ_PLA]")     # loaded, skipped, flow
    assert not errors, errors


def test_flow_ratio_test_from_the_path(server, browser):
    """Prepare the printed flow ratio test with a pasted start G-code, print
    it through Moonraker, pick the smoothest block."""
    errors = []
    pg = _page(browser, server, errors)
    _nav(pg, "filaments/PLA")
    pg.click("#fil-detail .step[data-step=ratio] .step-head")
    pg.click("#fil-detail .step[data-step=ratio] button:has-text('Préparer le test')")
    pg.wait_for_selector("#dlg[open] .ft-gcode", timeout=8000)
    # found in the newest Orca G-code of the printer
    pg.click("#dlg .ft-gcode summary")
    assert "fichier Orca link_bottom2_ABS.gcode" in pg.inner_text("#dlg-body")
    assert pg.input_value("#dlg textarea[name=FT_START]").startswith("INDX_PRINT_START BED=[bed_temperature")
    # pasted instead: kept, and used
    pg.fill("#dlg textarea[name=FT_START]", "PRINT_START BED=[bed_temperature_initial_layer_single] EXTRUDER={nozzle_temperature[0]}")
    pg.fill("#dlg textarea[name=FT_END]", "PRINT_END")
    pg.select_option("#dlg select[name=FT_MODE]", "fine")
    pg.fill("#dlg input[name=FT_CENTER]", "0.98")
    pg.click("#dlg-ok")
    pg.wait_for_selector("#dlg[open] .ft-bed", timeout=10000)
    body = pg.inner_text("#dlg-body")
    assert "PRINT_START BED=60 EXTRUDER=215" in body and "collé dans cette page" in body
    assert len(pg.query_selector_all("#dlg .ft-block")) == 9
    pg.click("#dlg-ok")                 # print now
    pg.wait_for_function("window.IAP.state.print_stats.state === 'printing'", timeout=5000)
    assert pg.evaluate("window.IAP.state.print_stats.filename") == "indx_flow_ratio_PLA.gcode"
    btn = "#fil-detail .step[data-step=ratio] button:has-text('Choisir le meilleur bloc')"
    pg.wait_for_selector(btn)
    pg.click(btn)
    pg.wait_for_selector("#dlg[open] .ft-block")
    assert pg.is_disabled("#dlg-ok")
    pg.click("#dlg .ft-block[data-n='6']")
    assert "0.985" in pg.inner_text("#dlg .ft-choice")        # 0.96 + 5 x 0.005
    pg.click("#dlg-ok")
    pg.wait_for_function("(window.IAP.state.indx_auto_pa.profiles.PLA.flow_ratio || {}).value === 0.985", timeout=5000)
    pg.wait_for_function("document.querySelector('#fil-detail .step[data-step=ratio]').innerText.includes('bloc 6')")
    # changed afterwards: the block picked is shown, another one replaces it
    if not pg.is_visible("#fil-detail .step[data-step=ratio] button:has-text('Changer de bloc')"):
        pg.click("#fil-detail .step[data-step=ratio] .step-head")
    pg.click("#fil-detail .step[data-step=ratio] button:has-text('Changer de bloc')")
    pg.wait_for_selector("#dlg[open] .ft-block.sel[data-n='6']")
    assert "Bloc 6 choisi" in pg.inner_text("#dlg .ft-choice")
    pg.click("#dlg .ft-block[data-n='5']")
    pg.click("#dlg-ok")
    pg.wait_for_function("(window.IAP.state.indx_auto_pa.profiles.PLA.flow_ratio || {}).value === 0.98", timeout=5000)
    # the Orca page shows what was pasted, and can go back to Orca's
    _nav(pg, "orca")
    pg.wait_for_selector("#ft-end", timeout=8000)
    assert pg.input_value("#ft-end") == "PRINT_END" and "collé dans cette page" in pg.inner_text("#ft-gcode-box")
    pg.click("#btn-ft-reset")
    pg.wait_for_function("document.querySelector('#ft-start') && document.querySelector('#ft-start').value.startsWith('INDX_PRINT_START')",
                         timeout=8000)
    assert pg.query_selector("#btn-ft-reset") is None
    assert not errors, errors


def test_results_filter_and_retraction(server, browser):
    """Results: filter by kind and filament; a retraction measurement has its
    detail and can go into the profile."""
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#nav-results")
    pg.wait_for_selector(".res-filter")
    assert pg.inner_text(".res-filter .seg-btn[data-kind=retract]").lower().startswith("rétraction")
    pg.click(".res-filter .seg-btn[data-kind=retract]")
    pg.wait_for_selector(".seg-btn[data-kind=retract][aria-pressed=true]")
    items = pg.query_selector_all(".res-item")
    assert items and all("Rétr." in it.inner_text() for it in items)
    assert "mm conseillés" in pg.inner_text("#res-detail")
    assert "Pression restante selon la rétraction" in pg.inner_text("#res-detail")
    # kept after a reload
    pg.reload()
    pg.wait_for_selector("#st-conn.on", timeout=10000)
    pg.wait_for_selector(".seg-btn[data-kind=retract][aria-pressed=true]")
    # the filament filter
    pg.click(".res-filter .seg-btn[data-kind=all]")
    pg.select_option(".res-fil", "PLA")
    names = [it.inner_text() for it in pg.query_selector_all(".res-item")]
    assert names and all("PLA" in n for n in names)
    pg.click(".res-filter .seg-btn[data-kind=retract]")
    assert "Aucune mesure de ce type" in pg.inner_text("#res-list")
    pg.select_option(".res-fil", "")
    pg.click(".res-filter .seg-btn[data-kind=retract]")
    pg.click("#res-detail button:has-text('Mettre dans le profil')")
    pg.click("#dlg-ok")
    pg.wait_for_function("(window.IAP.state.indx_auto_pa.profiles.PETG.retract || {}).source === 'manuel'", timeout=5000)
    pg.click(".res-filter .seg-btn[data-kind=all]")
    assert not errors, errors


def test_free_measurement_every_kind(server, browser):
    """Mesure libre: temperatures, max flow, PA, retraction and the printed
    flow ratio test; a retraction started from it."""
    errors = []
    pg = _page(browser, server, errors)
    _free(pg, "retract")
    kinds = pg.evaluate("Array.from(document.querySelectorAll('#dlg .seg-btn')).map(b => b.dataset.kind)")
    assert kinds == ["temps", "flow", "pa", "retract", "ratio"]
    pg.fill("#dlg input[name=FILAMENT]", "petg")
    pg.fill("#dlg input[name=SPEED]", "40")
    pg.click("#dlg-ok")
    pg.wait_for_selector("#dlg[open] #dlg-body code")
    assert "INDX_RETRACT_TEST FILAMENT=petg SPEED=40" in pg.inner_text("#dlg-body")
    pg.click("#dlg-ok")
    pg.wait_for_selector("#page-results:not([hidden])", timeout=60000)
    pg.wait_for_function("document.querySelector('#res-detail').innerText.includes('Rétraction · PETG')", timeout=10000)
    # the flow ratio opens the preparation
    _free(pg, "ratio")
    pg.fill("#dlg input[name=FILAMENT]", "PLA")
    pg.click("#dlg-ok")
    pg.wait_for_selector("#dlg[open] .ft-gcode", timeout=8000)
    pg.click("#dlg button:has-text('Annuler')")
    assert not errors, errors


def test_wizard_nozzle_and_reopen(server, browser):
    """The nozzle is chosen in a filament's header; a measurement made with
    another nozzle is to redo."""
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#nav-filaments")
    pg.click("#fil-nav .fil-item[data-name=PETG]")
    pg.wait_for_selector("#fil-detail select[name=WIZ_NOZZLE]")
    assert pg.input_value("#fil-detail select[name=WIZ_NOZZLE]") == "0.4"
    pg.select_option("#fil-detail select[name=WIZ_NOZZLE]", "0.6")
    pg.wait_for_function("window.IAP.state.indx_auto_pa.profiles.PETG.nozzle === 0.6", timeout=5000)
    pg.wait_for_selector("#fil-detail .step[data-step=pa].redo", timeout=5000)
    assert "buse 0.40 (profil 0.60)" in pg.inner_text("#fil-detail .step[data-step=pa]")
    assert "a une buse de 0.40 mm, le profil est pour 0.60 mm" in pg.inner_text("#fil-detail .step[data-step=load]")
    pg.click("#fil-detail .step[data-step=pa] .step-head")
    assert "La mesure ne vaudra pas pour ce profil" in pg.inner_text("#fil-detail .step[data-step=pa] .warn-box")
    pg.click("#fil-detail .step[data-step=pa] .step-form-go")
    assert "La mesure ne vaudra pas pour ce profil" in pg.inner_text("#dlg-body")
    pg.click("#dlg button:has-text('Annuler')")
    pg.select_option("#fil-detail select[name=WIZ_NOZZLE]", "0.4")
    pg.wait_for_function("window.IAP.state.indx_auto_pa.profiles.PETG.nozzle === 0.4", timeout=5000)
    assert not errors, errors


def test_pa_model_for_orca_from_the_pa_step(server, browser):
    """K at several flows from a filament's PA step, then Orca's adaptive
    pressure advance in the export."""
    errors = []
    pg = _page(browser, server, errors)
    _nav(pg, "filaments/PLA")
    pg.click("#fil-detail .step[data-step=pa] .step-head")
    box = "#fil-detail .step[data-step=pa] .sub-block"
    assert "PA selon le débit" in pg.inner_text("#fil-detail .step[data-step=pa]")
    pg.click(box + " button:has-text('Mesurer à plusieurs débits')")
    pg.fill("#dlg input[name=FLOWS]", "6,12")
    pg.click("#dlg-ok")
    pg.wait_for_function("((window.IAP.state.indx_auto_pa.profiles.PLA.pa_model || {}).points || []).length === 2",
                         timeout=120000)
    pg.wait_for_function("document.querySelector('#fil-detail .step[data-step=pa]') && "
                         "document.querySelector('#fil-detail .step[data-step=pa]').innerText.includes('6.0 mm³/s : K')")
    # the outer walls in the profile's values
    pg.click("#fil-detail .tab[data-tab=results]")
    kv = pg.inner_text("#fil-detail .kv")
    assert "K selon le débit" in kv and "Parois extérieures" in kv
    # Orca: adaptive pressure advance on, one line per flow
    pg.click("#fil-detail .tab[data-tab=orca]")
    pg.wait_for_selector("#fil-detail table.orca-rows")
    assert "Pressure advance adaptatif" in pg.inner_text("#fil-detail table.orca-rows")
    pg.click("#fil-detail button:has-text('Télécharger le .json')")
    pg.wait_for_selector("#dlg[open] table.orca-rows")
    with pg.expect_download() as dl:
        pg.click("#dlg-ok")
    data = json.loads(open(dl.value.path(), encoding="utf-8").read())
    assert data["adaptive_pressure_advance"] == ["1"]
    lines = data["adaptive_pressure_advance_model"][0].split("\n")
    assert len(lines) == 2 and lines[0].endswith(",6.00,1000") and lines[1].split(",")[1] == "12.00"
    # the live force of the last sweep is in the status
    assert pg.evaluate("window.IAP.state.indx_auto_pa.live.t.length") > 100
    assert not errors, errors


def test_known_k_and_calibration(server, browser):
    """A K validated on a print, the calibration card, the re-analysis."""
    errors = []
    pg = _page(browser, server, errors)
    _nav(pg, "filaments/PETG")
    pg.click("#fil-detail .step[data-step=pa] .step-head")
    sel = "#fil-detail .step[data-step=pa]"
    pg.fill(sel + " input[name=KNOWN_K]", "0.05")
    pg.click(sel + " .sub-block button:has-text('Enregistrer')")
    pg.wait_for_function("(window.IAP.state.indx_auto_pa.profiles.PETG.known_k || {}).value === 0.05", timeout=5000)
    pg.wait_for_function("document.querySelector('%s').innerText.includes('Validé : 0.0500, mesuré')" % sel)
    assert window_k(pg) == 0.05
    _nav(pg, "settings")
    pg.wait_for_selector("#set-calib table")
    txt = pg.inner_text("#set-calib")
    assert "1 K validé" in txt and "PETG" in txt and "Facteur appliqué" in txt
    pg.click("#set-calib-on .seg-btn[data-on='1']")
    pg.wait_for_function("window.IAP.state.indx_auto_pa.calibration.enabled === true", timeout=5000)
    pg.wait_for_selector("#set-calib-on .seg-btn[data-on='1'][aria-pressed=true]")
    pg.click("#btn-reanalyse-all")
    pg.click("#dlg-ok")
    pg.wait_for_selector(".toast:has-text('Mesures réanalysées')", timeout=30000)
    # back as it was
    pg.click("#set-calib-on .seg-btn[data-on='0']")
    pg.wait_for_function("window.IAP.state.indx_auto_pa.calibration.enabled === false", timeout=5000)
    assert not errors, errors


def window_k(pg):
    return pg.evaluate("window.IAP.state.indx_auto_pa.profiles.PETG.pa.k")


def test_temperature_series_and_its_proposals(server, browser):
    """INDX_FLOW_TEMPS from Mesure libre: one series in Mesures; at its end
    the page asks for the temperature, puts it into the profile, then
    measures the K at it."""
    errors = []
    pg = _page(browser, server, errors)
    before = pg.evaluate("window.IAP.state.indx_auto_pa.profiles.PETG.temp")
    _free(pg, "temps")
    pg.fill("#dlg input[name=FILAMENT]", "PETG")
    pg.fill("#dlg input[name=TEMPS]", "225,235")
    pg.check("#dlg input[name=PA]")
    pg.click("#dlg-ok")
    pg.wait_for_selector("#dlg[open] #dlg-body code")
    code = pg.inner_text("#dlg-body code")
    assert "INDX_FLOW_TEMPS FILAMENT=PETG TEMPS=225,235" in code and "APPLY=0" in code and "PA=1" not in code
    assert "La page te demande quelle température garder" in pg.inner_text("#dlg-body")
    pg.click("#dlg-ok")
    # the choice, before anything else
    pg.wait_for_function("document.querySelector('#dlg[open] #dlg-title') && "
                         "document.querySelector('#dlg-title').innerText.startsWith('Choisir la température')",
                         timeout=120000)
    assert pg.query_selector_all("#dlg .choose-row input:checked")
    assert len(pg.query_selector_all("#dlg .choose-row")) == 2          # every temperature measured
    assert pg.text_content("#dlg-ok") == "Utiliser et mesurer le K"
    assert pg.text_content("#dlg button[value=cancel]") == "Plus tard"
    assert pg.evaluate("window.IAP.state.indx_auto_pa.profiles.PETG.temp") == before
    detail = pg.inner_text("#res-detail")
    assert "Températures · PETG" in detail and "Force de poussée selon le débit" in detail
    t = int(float(pg.get_attribute("#dlg .choose-row input:checked", "value")))
    pg.click("#dlg-ok")
    pg.wait_for_function("window.IAP.state.indx_auto_pa.profiles.PETG.temp === %d" % t, timeout=8000)
    assert pg.evaluate("window.IAP.state.indx_auto_pa.profiles.PETG.temps.applied") is True
    # then the K at that temperature
    pg.wait_for_function("(window.IAP.state.indx_auto_pa.profiles.PETG.pa || {}).temp === %d" % t, timeout=120000)
    pg.wait_for_timeout(1500)
    assert not pg.evaluate("document.querySelector('#dlg').open"), pg.inner_text("#dlg")
    pg.click(".res-filter .seg-btn[data-kind=flow_temps]")
    assert all("°C" in it.inner_text() for it in pg.query_selector_all(".res-item"))
    pg.wait_for_selector("#res-detail .proposal.on")
    pg.click(".res-filter .seg-btn[data-kind=all]")
    # a series that ended while the page was away: asked at the next load
    pg.evaluate("localStorage.setItem('iap.pendingTemps', JSON.stringify({known: [], pa: false}))")
    pg.reload()
    pg.wait_for_selector("#st-conn.on", timeout=10000)
    pg.wait_for_selector("#dlg[open] .choose-row", timeout=10000)
    assert pg.evaluate("localStorage.getItem('iap.pendingTemps')") is None
    pg.click("#dlg button[value=cancel]")
    # "later": the button of the series detail and of the filament step
    pg.evaluate("window.IAP.chooseTemp(window.IAP.results().filter(r => r.kind === 'flow_temps')[0], false)")
    pg.wait_for_selector("#dlg[open] .choose-row")
    pg.click("#dlg button[value=cancel]")
    pg.wait_for_selector(".toast:has-text('Température à choisir plus tard')")
    # a series launched elsewhere (here the console, APPLY=0): another page
    # asks once it is saved; Later is remembered in that browser
    pg2 = _page(browser, server, errors)
    pg2.evaluate("window.IAP.gcode('INDX_FLOW_TEMPS FILAMENT=PETG TEMPS=230,240 APPLY=0 MIN=5 MAX=25 STEP=4')")
    pg2.wait_for_selector("#dlg[open] .choose-row", timeout=120000)
    assert "Choisir la température" in pg2.inner_text("#dlg-title")
    sid = pg2.evaluate("window.IAP.results().filter(r => r.kind === 'flow_temps')[0].id")
    pg2.click("#dlg button[value=cancel]")
    pg2.wait_for_function("localStorage.getItem('iap.tempsLater')")
    assert pg2.evaluate("JSON.parse(localStorage.getItem('iap.tempsLater'))") == [sid]
    pg2.reload()
    pg2.wait_for_selector("#st-conn.on", timeout=10000)
    pg2.wait_for_timeout(1500)
    assert not pg2.evaluate("document.querySelector('#dlg').open")
    # answered, so that the pages of the next tests are not asked
    pg2.evaluate("sid => window.IAP.gcode('INDX_FLOW_TEMPS_USE ID=' + sid + ' TEMP=230')", sid)
    assert not errors, errors


def test_flow_ratio_plan_orientation(server, browser):
    """The plan of the printed blocks: front/back and left/right flips,
    kept in Moonraker's database."""
    errors = []
    pg = _page(browser, server, errors)
    pg.evaluate("""() => {
        const blocks = [];
        for (let i = 0; i < 11; i++) blocks.push({n: i + 1, ratio: 0.9 + i / 100, size: 25,
            x: 100 + (i % 6) * 30, y: 150 + Math.floor(i / 6) * 30});
        const d = document.createElement('div'); d.id = 'ftt';
        d.appendChild(window.IAP.flowTestDiagram({blocks}, null, null));
        document.body.appendChild(d);
        window.__blocks = blocks;
    }""")

    def pos(n):
        return pg.evaluate("n => { const r = document.querySelector('#ftt .ft-block[data-n=\"' + n + '\"] rect:not(.ft-tab)');"
                           " return [parseFloat(r.getAttribute('x')), parseFloat(r.getAttribute('y'))]; }", n)
    b1, b7, b6 = pos(1), pos(7), pos(6)
    assert b1[1] > b7[1] and b1[0] < b6[0]              # block 1 front left
    pg.click("#ftt button[data-flip=fy]")
    b1, b7 = pos(1), pos(7)
    assert b1[1] < b7[1]                                  # row 1-6 at the back
    pg.click("#ftt button[data-flip=fx]")
    b1, b6 = pos(1), pos(6)
    assert b1[0] > b6[0]                                  # and on the right
    pg.wait_for_function("JSON.parse(localStorage.getItem('iap.ftView')).fx === true")
    saved = pg.evaluate("window.IAP.reload && 1")
    assert saved
    # kept for the next page, from Moonraker's database
    pg2 = _page(browser, server, errors)
    pg2.evaluate("localStorage.removeItem('iap.ftView')")
    pg2.reload()
    pg2.wait_for_selector("#st-conn.on", timeout=10000)
    pg2.wait_for_function("localStorage.getItem('iap.ftView') && JSON.parse(localStorage.getItem('iap.ftView')).fy === true", timeout=5000)
    # back to the default for the other tests
    pg.click("#ftt button[data-flip=fx]")
    pg.click("#ftt button[data-flip=fy]")
    assert not errors, errors


def test_printer_page_drivers_speed_and_vibrations(server, browser):
    """Mouvement card: the stepper drivers, the motion limits and the
    vibrations, with the existing tools when they are installed."""
    errors = []
    pg = _page(browser, server, errors)
    base = """{
        'tmc2240 stepper_x': {run_current: 1.4, temperature: 48.2},
        'tmc2240 stepper_y': {run_current: 1.4, temperature: 51.0},
        'tmc2240 extruder': {run_current: 0.6, temperature: 104.5},
        toolhead: {max_velocity: 500, max_accel: 12000},
        configfile: {settings: {resonance_tester: {}, 'tmc2240 extruder': {stealthchop_threshold: 999999},
            'autotune_tmc stepper_x': {motor: 'ldo-42sth48-2504ac', tuning_goal: 'performance'},
            'autotune_tmc stepper_y': {motor: 'ldo-42sth48-2504ac', tuning_goal: 'performance'}}}}"""

    def rows(objects):
        return pg.evaluate("""([objs, st]) => {
            const m = window.IAP.buildCalib({objects: objs, status: st, autopa: {}});
            const g = m.groups.filter(x => x.title === 'Mouvement')[0];
            return g ? g.rows.map(r => ({label: r.label, state: r.state, cmd: r.cmd || null, link: r.link || null, detail: r.detail})) : [];
        }""", [objects, pg.evaluate("() => (" + base + ")")])
    tmc = ["tmc2240 stepper_x", "tmc2240 stepper_y", "tmc2240 extruder", "toolhead"]
    r = {x["label"]: x for x in rows(tmc)}
    d = r["Drivers des moteurs"]
    assert d["state"] == "opt" and "TMC2240" in d["detail"] and "stepper_x 1.40 A" in d["detail"]
    assert "extruder 0.60 A stealthChop" in d["detail"] and "klipper_tmc_autotune" in d["link"]
    t = r["Température des drivers"]
    assert t["state"] == "todo" and "extruder 105 °C" in t["detail"]
    v = r["Vitesse et accélération max"]
    assert v["cmd"] is None and "max_velocity 500 mm/s, max_accel 12000 mm/s²" in v["detail"] and "auto_speed" in v["link"]
    assert r["Vibrations selon la vitesse"]["link"].endswith("klippain-shaketune")
    # the tools installed
    r = {x["label"]: x for x in rows(tmc + ["autotune_tmc stepper_x", "autotune_tmc stepper_y", "auto_speed", "shaketune"])}
    assert r["Drivers des moteurs"]["state"] == "ok" and "ldo-42sth48-2504ac, performance" in r["Drivers des moteurs"]["detail"]
    assert r["Vitesse et accélération max"]["cmd"] == "AUTO_SPEED"
    assert r["Vibrations selon la vitesse"]["cmd"] == "CREATE_VIBRATIONS_PROFILE"
    r = {x["label"]: x for x in rows(tmc + ["gcode_macro TEST_SPEED"])}
    assert r["Vitesse et accélération max"]["cmd"] == "TEST_SPEED"
    assert not errors, errors


def test_filament_heat_from_the_filament_page(server, browser):
    """The heat capacity INDX keeps for the tool is a preset's: said in the
    load and max flow steps, measured from the page, then kept."""
    errors = []
    pg = _page(browser, server, errors)
    pg.evaluate("window.IAP.gcode('INDX_AUTO_PA_PROFILE NAME=ABS TEMP=245 NOZZLE=0.4')")
    pg.wait_for_function("window.IAP.state.indx_auto_pa.profiles.ABS")
    pg.evaluate("location.hash='#filaments/ABS'")
    load = "#fil-detail .step[data-step=load]"
    pg.wait_for_selector(load)
    assert "chaleur du filament pas mesurée" in pg.inner_text(load)
    flow = "#fil-detail .step[data-step=flow]"
    if not pg.query_selector(flow + ".open"):
        pg.click(flow + " .step-head")
    pg.wait_for_selector(flow + " .heat-box .warn-box")
    pg.click(flow + " .heat-box button[data-heat=measure]")
    pg.wait_for_selector("#dlg[open] #dlg-body code")
    assert pg.inner_text("#dlg-body code").startswith("INDX_FILAMENT_HEAT FILAMENT=ABS TEMP=")
    pg.click("#dlg-ok")
    pg.wait_for_function("window.IAP.state.indx_auto_pa.loaded.heat === 'measured'", timeout=20000)
    pg.wait_for_function("(window.IAP.state.indx_auto_pa.profiles.ABS.heat || {}).dhc === 2.1234", timeout=5000)
    pg.wait_for_function("!document.querySelector('%s .heat-box')" % flow, timeout=5000)
    assert "chaleur du filament pas mesurée" not in pg.inner_text(load)
    assert not errors, errors
