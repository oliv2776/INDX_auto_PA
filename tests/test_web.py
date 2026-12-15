"""The web interface against the mock Moonraker, in a real browser.
Skipped when aiohttp or Playwright (with its Chromium) is not installed."""
import json
import os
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


def test_results_and_charts(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#tab-btn-results")
    pg.wait_for_selector(".res-item", timeout=10000)
    assert len(pg.query_selector_all(".res-item")) == 4
    # newest first: the max flow result, with its charts
    assert "Débit" in pg.inner_text(".res-item[aria-current=true]")
    assert pg.query_selector(".hero") is not None
    assert len(pg.query_selector_all(".chart svg")) >= 3
    # a PA result, compared with the other one
    pa = [it for it in pg.query_selector_all(".res-item") if "PA" in it.inner_text()]
    pa[0].click()
    pg.wait_for_selector("text=Cycle médian")
    # ticking re-renders the list: click, then read the new state
    pg.locator(".res-item input[type=checkbox]").first.click()
    pg.wait_for_timeout(300)
    assert pg.locator(".res-item input[type=checkbox]").first.is_checked()
    assert len(pg.query_selector_all(".legend-item")) >= 4
    # the K slider redraws the cycle
    pg.fill(".slider-row input[type=range]", "8")
    assert "K = 0.0400" in pg.inner_text(".slider-row")
    assert not errors, errors


def test_launch_from_the_page(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    pg.fill("#form-flow input[name=TEMP]", "245")
    pg.fill("#form-flow input[name=FILAMENT]", "ASA web")
    pg.click("#form-flow button[type=submit]")
    assert "INDX_MAX_FLOW TEMP=245 FILAMENT=ASA_web" in pg.inner_text("#dlg-body")
    pg.click("#dlg-ok")
    pg.wait_for_selector("#run:not([hidden])", timeout=5000)
    pg.wait_for_selector("#tab-results:not([hidden])", timeout=60000)
    pg.wait_for_function("document.querySelector('.res-item[aria-current=true]') && "
                         "document.querySelector('.res-item[aria-current=true]').innerText.includes('ASA_WEB')",
                         timeout=10000)
    assert not errors, errors


def test_profiles_tab(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#tab-btn-profiles")
    pg.wait_for_selector("#prof-list table", timeout=10000)
    rows = pg.inner_text("#prof-list")
    assert "PLA" in rows and "PETG" in rows          # made by the seeded measurements
    assert "ABS" in pg.inner_text("#prof-loaded")    # INDX's loaded filament
    # a new profile from the dialog
    pg.click("#btn-new-profile")
    pg.fill("#dlg input[name=NAME]", "abs")
    pg.fill("#dlg input[name=K]", "0.052")
    pg.fill("#dlg input[name=NOTE]", "noir mat")
    pg.click("#dlg-ok")
    # wait for the note: a seeded profile can already show K 0.0520
    pg.wait_for_function("document.querySelector('#prof-list').innerText.includes('noir mat')",
                         timeout=10000)
    assert "0.0520" in pg.locator("#prof-list tr", has_text="noir mat").inner_text()
    assert "chargé" in pg.inner_text("#prof-list")   # ABS is the loaded filament
    # the measure form now knows it
    pg.click("#tab-btn-measure")
    assert "Profil ABS : K 0.0520" in pg.inner_text("[data-hint=pa]")
    assert not errors, errors


def test_measurement_hint_uses_presets(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    pg.fill("#form-pa input[name=FILAMENT]", "tpu")
    hint = pg.inner_text("[data-hint=pa]")
    assert "Pas encore de profil TPU" in hint
    assert not errors, errors


def test_calibrations_tab(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#tab-btn-calib")
    pg.wait_for_selector("#cal-list .cal-row", timeout=10000)
    txt = pg.inner_text("#cal-list")
    # INDX setup state
    assert "Setup INDX (5 étapes sur 6)" in txt and "Bed soak time" in txt
    soak = pg.locator(".cal-row", has_text="Bed soak time")
    assert "facultatif" in soak.inner_text()              # optional INDX step
    # the scanner: drive current and height done, twist map missing
    assert "reg_drive_current 14" in txt and "101 points de 0.30 à 4.30 mm" in txt
    assert "Carte de torsion" in txt
    twist = pg.locator(".cal-row", has_text="Carte de torsion")
    assert "à faire" in twist.inner_text()
    assert twist.locator("button").get_attribute("title") == "INDX_CAL_SCANNER_TWIST CONFIRM=1"
    assert "Utiliser le scanner" in txt                    # print start meshes with the load cell
    # motion
    assert "mzv 54.2 Hz" in txt and "scanner_110" in txt
    # resonance_tester has no status object: found in the config
    shaper = pg.locator(".cal-row", has_text="Input shaper")
    assert "fait" in shaper.inner_text()
    # phase correction: calibrated, not enabled
    pc = pg.locator(".cal-row", has_text="Correction de phase")
    assert "pas activée" in pc.inner_text()
    assert pc.locator("button").get_attribute("title") == "PHASE_CORRECTION_ENABLE"
    # SAVE_CONFIG pending
    assert "attendent SAVE_CONFIG" in txt
    # filaments: the loaded ABS first
    rows = pg.locator(".cal-row", has_text="(chargé)")
    assert "ABS (chargé)" in rows.first.inner_text()
    assert "à faire" in pg.inner_text("#cal-count") or "à faire" in pg.inner_text("#cal-summary")
    # retraction and temperature tests: commands behind a confirmation
    first = rows.first
    assert "Rétraction pas mesurée" in first.inner_text()
    assert first.locator("button", has_text="rétraction").get_attribute("title") == \
        "INDX_RETRACT_TEST FILAMENT=ABS"
    assert first.locator("button", has_text="températures").get_attribute("title") == \
        "INDX_FLOW_TEMPS FILAMENT=ABS"
    # they open their form in the Measure tab, with the filament
    first.locator("button", has_text="rétraction").click()
    assert pg.input_value("#form-retract input[name=FILAMENT]") == "ABS"
    pg.click("#tab-btn-calib")
    # a missing filament measurement opens the measure form with that filament
    rows.first.locator("button", has_text="débit").click()
    assert pg.input_value("#form-flow input[name=FILAMENT]") == "ABS"
    # a command goes through the confirm dialog
    pg.click("#tab-btn-calib")
    twist = pg.locator(".cal-row", has_text="Carte de torsion")
    twist.locator("button").click()
    assert "INDX_CAL_SCANNER_TWIST CONFIRM=1" in pg.inner_text("#dlg")
    pg.click("#dlg button[value=cancel]")
    assert not errors, errors


def test_profiles_table_shows_retraction(server, browser):
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#tab-btn-profiles")
    pg.wait_for_selector("#prof-list table")
    assert "Rétraction" in pg.inner_text("#prof-list tr")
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
    pg.click("#tab-btn-calib")                  # loads Klipper's config (the fan)
    pg.wait_for_selector("#cal-list .cal-row, #cal-list div", timeout=10000)
    pg.click("#tab-btn-profiles")
    pg.wait_for_selector("#prof-list table", timeout=10000)
    row = pg.locator("#prof-list tr", has_text="PETG")
    row.get_by_role("button", name="Orca").click()
    pg.wait_for_selector("#dlg[open] table.orca-rows")
    text = pg.inner_text("#dlg")
    assert "PETG INDX Auto PA" in text and "Generic PETG @System" in text
    assert "Ventilateur min" in text and "min_power 0.2" in text and "25 % réels" in text
    assert "Pressure advance K" in text
    with pg.expect_download() as dl:
        pg.click("#dlg-ok")
    d = dl.value
    assert d.suggested_filename == "PETG INDX Auto PA.json"
    import json
    data = json.loads(open(d.path(), encoding="utf-8").read())
    assert data["from"] == "User" and data["fan_min_speed"] == ["6"]   # (0.25 - 0.2) / 0.8
    # a user preset as Orca writes it: no system-profile keys, or the import is refused
    for key in ("type", "instantiation", "compatible_printers", "setting_id", "filament_id"):
        assert key not in data, key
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
    pg.click("#tab-btn-profiles")
    pg.wait_for_selector("#prof-list table", timeout=10000)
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
    pg.wait_for_function("document.querySelector('#prof-list').innerText.includes('SUNLU_PLA+_2.0')",
                         timeout=10000)
    row = pg.locator("#prof-list tr", has_text="SUNLU_PLA+_2.0")
    assert "SUNLU PLA+ 2.0" in row.inner_text() and "hors plage" in row.inner_text()
    # the Orca export inherits the brand's profile and keeps the manufacturer's values
    row.get_by_role("button", name="Orca").click()
    pg.wait_for_selector("#dlg[open] table.orca-rows")
    text = pg.inner_text("#dlg")
    assert "SUNLU PLA+ 2.0 @System (marque)" in pg.inner_html("#dlg select[name=PARENT]")
    assert "Open Filament Database" in text and "HORS de la plage du fabricant 205-235" in text
    pg.select_option("#dlg select[name=PARENT]", "Generic PLA @System")
    with pg.expect_download() as dl:
        pg.click("#dlg-ok")
    import json
    data = json.loads(open(dl.value.path(), encoding="utf-8").read())
    assert data["inherits"] == "Generic PLA @System" and data["filament_vendor"] == ["SUNLU"]
    assert data["nozzle_temperature"] == ["245"] and data["filament_density"] == ["1.23"]
    assert not errors, errors


def test_orca_check_gcode_and_dropped_preset(server, browser, tmp_path):
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#tab-btn-profiles")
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
    errors = []
    pg = _page(browser, server, errors)
    assert pg.inner_text("#tab-btn-measure").strip() == "Mesurer"
    assert pg.inner_text("#btn-lang").strip() == "EN"
    assert pg.evaluate("document.documentElement.lang") == "fr"
    pg.click("#btn-lang")
    pg.wait_for_selector("#st-conn.on", timeout=10000)
    pg.wait_for_function("document.documentElement.lang === 'en'", timeout=10000)
    assert pg.inner_text("#tab-btn-measure").strip() == "Measure"
    assert pg.inner_text("#tab-btn-profiles").startswith("Profiles")
    assert pg.inner_text("#btn-lang").strip() == "FR"
    assert "Start the measurement" in pg.inner_text("#form-flow")
    # text built by the script
    pg.click("#tab-btn-profiles")
    pg.wait_for_selector("#tab-profiles:not([hidden])")
    assert "Nozzle" in pg.inner_text("#tab-profiles")
    pg.click("#tab-btn-results")
    pg.wait_for_selector(".res-item", timeout=10000)
    pa = [it for it in pg.query_selector_all(".res-item") if "PA" in it.inner_text()]
    pa[0].click()
    pg.wait_for_selector("text=Median cycle")
    assert "Recommended K" in pg.inner_text("#tab-results")
    # the guided path in English
    pg.click("#tab-btn-profiles")
    pg.click("#btn-wizard")
    pg.wait_for_selector("#wizard:not([hidden])")
    assert "New filament path" in pg.inner_text("#wizard")
    assert "Identify the filament" in pg.inner_text("#wizard .wiz-step.current")
    assert "Final Orca profile" in pg.inner_text("#wizard")
    pg.click("#wiz-close")

    # a new browser, no choice yet: it follows the printer (English)
    pg2 = browser.new_page(viewport={"width": 1280, "height": 900})
    pg2.on("pageerror", lambda e: errors.append(str(e)))
    pg2.goto(server)
    pg2.wait_for_function("document.documentElement.lang === 'en'", timeout=15000)
    pg2.wait_for_selector("#st-conn.on", timeout=10000)
    assert pg2.inner_text("#tab-btn-measure").strip() == "Measure"
    # back to French, for the page and the printer
    pg2.click("#btn-lang")
    pg2.wait_for_function("document.documentElement.lang === 'fr'", timeout=10000)
    pg2.wait_for_selector("#st-conn.on", timeout=10000)
    assert pg2.inner_text("#tab-btn-measure").strip() == "Mesurer"
    pg2.wait_for_timeout(1500)
    pg3 = _page(browser, server, errors)
    pg3.wait_for_timeout(1500)
    assert pg3.evaluate("document.documentElement.lang") == "fr"
    assert not errors, errors


def test_wizard_step_states(server, browser):
    """The guided path: each step's state from the profile alone."""
    errors = []
    pg = _page(browser, server, errors)
    r = pg.evaluate("""() => {
      const W = window.IAP;
      const st = (p, mem, loaded) => W.wizardSteps('X', p, {loaded: loaded || {}, temp: p && p.temp ? [p.temp, 'profil'] : null,
                                                             mem: mem || {skip: {}}});
      const ids = s => s.map(x => x.id + ':' + x.state).join(' ');
      const none = st(null);
      const fresh = {material: 'PLA', temp: 210, nozzle: 0.4};
      const full = {material: 'PLA', temp: 215, nozzle: 0.4, temps: {chosen: 215, rows: [{temp: 205}, {temp: 215}]},
                    flow: {max_flow: 20, temp: 215}, pa: {k: 0.04, temp: 215}, retract: {length: 0.6},
                    flow_ratio: {value: 0.98}};
      const sig = W.orcaSig(full);
      return {
        none: ids(none), nonePreview: none.slice(1).every(x => x.preview),
        fresh: ids(st(fresh)), freshCur: W.wizardCurrent(st(fresh, null, {material: 'PLA', tool: 0})),
        skipped: ids(st(fresh, {skip: {temps: true, load: true}})),
        full: ids(st(full, {skip: {}, sig: sig, sigDate: '2026-12-15'}, {material: 'PLA', tool: 0})),
        fullCur: W.wizardCurrent(st(full, {skip: {}, sig: sig}, {material: 'PLA', tool: 0})),
        hotter: ids(st(Object.assign({}, full, {temp: 225}), {skip: {}, sig: sig}, {material: 'PLA', tool: 0})),
      };
    }""")
    assert r["none"].startswith("ident:todo") and r["nonePreview"]
    assert r["fresh"] == ("ident:ok load:todo temps:opt flow:todo pa:todo retract:opt "
                          "ratio:opt final:todo")
    assert r["freshCur"] == 2            # loaded: the temperature comes next
    assert "load:ok temps:skip flow:todo" in r["skipped"]
    assert r["full"] == ("ident:ok load:ok temps:ok flow:ok pa:ok retract:ok ratio:ok final:ok")
    assert r["fullCur"] == -1
    # the profile temperature changed: flow and K to redo, Orca profile out of date
    assert "flow:redo pa:redo" in r["hotter"] and r["hotter"].endswith("final:redo")
    assert not errors, errors


def test_wizard_new_filament(server, browser):
    """Create a profile from the path, confirm the load, skip a step, run a
    measurement, and find the path again after a reload."""
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#tab-btn-profiles")
    pg.click("#btn-wizard")
    pg.wait_for_selector("#wizard:not([hidden]) .wiz-step.current[data-step=ident]")
    assert len(pg.query_selector_all("#wizard .wiz-step.preview")) == 7
    pg.click("#wizard .wiz-step.current button.primary")
    pg.fill("#dlg-body input[name=NAME]", "wiz pla")
    pg.fill("#dlg-body input[name=MATERIAL]", "PLA")
    pg.fill("#dlg-body input[name=TEMP]", "215")
    pg.click("#dlg-ok")
    pg.wait_for_selector("#wizard .wiz-step.current[data-step=load]", timeout=10000)
    assert pg.input_value("#wiz-profile") == "WIZ_PLA"
    assert "215 °C" in pg.inner_text("#wizard .wiz-step[data-step=ident]")
    # the INDX says ABS is loaded: confirm by hand
    pg.click("#wizard .wiz-step.current button.primary")
    pg.wait_for_selector("#wizard .wiz-step.current[data-step=temps]")
    pg.click("#wizard .wiz-step.current button:has-text('Passer')")
    pg.wait_for_selector("#wizard .wiz-step.current[data-step=flow]")
    assert "passé" in pg.inner_text("#wizard .wiz-step[data-step=temps]")
    # run the max flow from the path: the confirmation warns about ABS
    pg.click("#wizard .wiz-step.current button.primary")
    body = pg.inner_text("#dlg-body")
    assert "INDX_MAX_FLOW FILAMENT=WIZ_PLA TEMP=215" in body and "ABS" in body
    pg.click("#dlg-ok")
    pg.wait_for_selector("#run:not([hidden])", timeout=5000)
    assert "Débit max · WIZ_PLA" in pg.inner_text("#run-title")
    pg.wait_for_selector("#wizard .wiz-step.current[data-step=pa]", timeout=60000)
    assert "mm³/s à 215 °C" in pg.inner_text("#wizard .wiz-step[data-step=flow]")
    # kept in the browser
    pg.reload()
    pg.wait_for_selector("#st-conn.on", timeout=10000)
    pg.click("#tab-btn-profiles")
    pg.wait_for_selector("#wizard:not([hidden]) .wiz-step.current[data-step=pa]", timeout=10000)
    pg.click("#wiz-close")
    assert pg.is_hidden("#wizard")
    assert not errors, errors


def test_flow_ratio_test_from_the_path(server, browser):
    """Prepare the printed flow ratio test with a pasted start G-code, print
    it through Moonraker, pick the smoothest block."""
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#tab-btn-profiles")
    pg.click("#btn-wizard")
    pg.select_option("#wiz-profile", "PLA")
    pg.click("#wizard .wiz-step[data-step=ratio] button:has-text('Préparer le test')")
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
    pg.wait_for_selector("#wizard .wiz-step[data-step=ratio] button:has-text('Choisir le meilleur bloc')")
    pg.click("#wizard .wiz-step[data-step=ratio] button:has-text('Choisir le meilleur bloc')")
    pg.wait_for_selector("#dlg[open] .ft-block")
    assert pg.is_disabled("#dlg-ok")
    pg.click("#dlg .ft-block[data-n='6']")
    assert "0.985" in pg.inner_text("#dlg .ft-choice")        # 0.96 + 5 x 0.005
    pg.click("#dlg-ok")
    pg.wait_for_function("(window.IAP.state.indx_auto_pa.profiles.PLA.flow_ratio || {}).value === 0.985", timeout=5000)
    assert "bloc 6" in pg.inner_text("#wizard .wiz-step[data-step=ratio]")
    # what was pasted is shown the next time
    pg.click("#wizard .wiz-step[data-step=ratio] button:has-text('Refaire le test')")
    pg.wait_for_selector("#dlg[open] .ft-gcode[open]", timeout=8000)
    assert pg.input_value("#dlg textarea[name=FT_END]") == "PRINT_END"
    pg.check("#dlg input[name=FT_RESET]")
    pg.click("#dlg-ok")
    pg.wait_for_selector("#dlg[open] .ft-bed", timeout=10000)
    assert "INDX_PRINT_START BED=60" in pg.inner_text("#dlg-body")
    pg.click("#dlg button:has-text('Annuler')")
    assert not errors, errors


def test_results_filter_and_retraction(server, browser):
    """Results: filter by kind and filament; a retraction measurement has its
    detail and can go into the profile."""
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#tab-btn-results")
    pg.wait_for_selector(".res-filter")
    assert pg.inner_text(".seg-btn[data-kind=retract]").startswith("Rétraction")
    pg.click(".seg-btn[data-kind=retract]")
    pg.wait_for_selector(".seg-btn[data-kind=retract][aria-pressed=true]")
    items = pg.query_selector_all(".res-item")
    assert items and all("Rétr." in it.inner_text() for it in items)
    assert "mm conseillés" in pg.inner_text("#res-detail")
    assert "Pression restante selon la rétraction" in pg.inner_text("#res-detail")
    # kept after a reload
    pg.reload()
    pg.wait_for_selector("#st-conn.on", timeout=10000)
    pg.click("#tab-btn-results")
    pg.wait_for_selector(".seg-btn[data-kind=retract][aria-pressed=true]")
    # the filament filter
    pg.click(".seg-btn[data-kind=all]")
    pg.select_option(".res-fil", "PLA")
    names = [it.inner_text() for it in pg.query_selector_all(".res-item")]
    assert names and all("PLA" in n for n in names)
    pg.click(".seg-btn[data-kind=retract]")
    assert "Aucune mesure de ce type" in pg.inner_text("#res-list")
    pg.select_option(".res-fil", "")
    pg.click(".seg-btn[data-kind=retract]")
    pg.click("#res-detail button:has-text('Mettre dans le profil')")
    pg.click("#dlg-ok")
    pg.wait_for_function("(window.IAP.state.indx_auto_pa.profiles.PETG.retract || {}).source === 'manuel'", timeout=5000)
    pg.click(".seg-btn[data-kind=all]")
    assert not errors, errors


def test_measure_tab_has_every_calibration(server, browser):
    """Measure: temperatures, max flow, PA, retraction and the printed flow
    ratio test, in that order; a retraction started from the page."""
    errors = []
    pg = _page(browser, server, errors)
    ids = pg.evaluate("Array.from(document.querySelectorAll('#tab-measure form')).map(f => f.id)")
    assert ids == ["form-temps", "form-flow", "form-pa", "form-retract", "form-ratio"]
    pg.fill("#form-retract input[name=FILAMENT]", "petg")
    pg.fill("#form-retract input[name=SPEED]", "40")
    pg.click("#form-retract button[type=submit]")
    assert "INDX_RETRACT_TEST SPEED=40 FILAMENT=petg" in pg.inner_text("#dlg-body")
    pg.click("#dlg-ok")
    pg.wait_for_selector("#tab-results:not([hidden])", timeout=60000)
    assert "Rétraction · PETG" in pg.inner_text("#res-detail")
    # the flow ratio card opens the preparation
    pg.click("#tab-btn-measure")
    pg.fill("#form-ratio input[name=FILAMENT]", "PLA")
    pg.click("#form-ratio button[type=submit]")
    pg.wait_for_selector("#dlg[open] .ft-gcode", timeout=8000)
    pg.click("#dlg button:has-text('Annuler')")
    assert not errors, errors


def test_wizard_nozzle_and_reopen(server, browser):
    """The path opens from a profile row; the nozzle is chosen in it, and a
    measurement made with another nozzle is to redo."""
    errors = []
    pg = _page(browser, server, errors)
    pg.click("#tab-btn-profiles")
    pg.click("#prof-list tr:has-text('PETG') button:has-text('Parcours')")
    pg.wait_for_selector("#wizard:not([hidden])")
    assert pg.input_value("#wiz-profile") == "PETG"
    assert "buse 0.40 mm" in pg.inner_text("#wizard .wiz-step[data-step=ident]")
    pg.select_option("#wizard select[name=WIZ_NOZZLE]", "0.6")
    pg.wait_for_function("window.IAP.state.indx_auto_pa.profiles.PETG.nozzle === 0.6", timeout=5000)
    pg.wait_for_selector("#wizard .wiz-step[data-step=pa].redo", timeout=5000)
    assert "buse 0.40 (profil 0.60)" in pg.inner_text("#wizard .wiz-step[data-step=pa]")
    assert "a une buse de 0.40 mm, le profil est pour 0.60 mm" in pg.inner_text("#wizard .wiz-step[data-step=load]")
    pg.click("#wizard .wiz-step[data-step=pa] button:has-text('Lancer')")
    assert "La mesure ne vaudra pas pour ce profil" in pg.inner_text("#dlg-body")
    pg.click("#dlg button:has-text('Annuler')")
    pg.select_option("#wizard select[name=WIZ_NOZZLE]", "0.4")
    pg.wait_for_function("window.IAP.state.indx_auto_pa.profiles.PETG.nozzle === 0.4", timeout=5000)
    pg.click("#wiz-close")
    assert not errors, errors
