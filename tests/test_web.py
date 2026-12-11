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
                         "document.querySelector('.res-item[aria-current=true]').innerText.includes('ASA_web')",
                         timeout=10000)
    assert not errors, errors
