"""The web interface against the mock Moonraker, in a real browser.
Skipped when aiohttp or Playwright (with its Chromium) is not installed."""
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
    assert len(pg.query_selector_all(".res-item")) == 3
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
    first.locator("button", has_text="rétraction").click()
    assert "INDX_RETRACT_TEST FILAMENT=ABS" in pg.inner_text("#dlg")
    pg.click("#dlg button[value=cancel]")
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
