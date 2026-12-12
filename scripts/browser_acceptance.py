"""Optional isolated Chromium acceptance, empty workspace and synthetic demo only."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
SIZES = [(1366, 768), (1440, 900), (1920, 1080), (768, 1024), (390, 844)]
PAGES = [
    ("Overview", "Environmental overview"), ("Air Quality", "Air Quality"),
    ("Anomalies", "Anomaly Monitoring"), ("Incidents", "Incident Explorer"),
    ("AI Investigations", "Investigation Intelligence"), ("Observability", "Operational Intelligence"),
    ("Multi-City", "Multi-City Control Center"),
]


@contextmanager
def services():
    """Never point screenshots at the user's working tree, credentials or forwarded ports."""
    if [name for _, name in socket.if_nameindex()] != ["lo"]:
        raise RuntimeError("An isolated loopback namespace is required")
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        for directory in ("src", ".streamlit"):
            shutil.copytree(ROOT / directory, folder / directory, ignore=shutil.ignore_patterns("__pycache__"))
        (folder / "scripts").mkdir()
        shutil.copyfile(ROOT / "scripts/workspace.py", folder / "scripts/workspace.py")
        (folder / "data").mkdir()
        children = []
        try:
            for cmd, port in (("start", 8501), ("demo", 8503)):
                proc = subprocess.Popen([sys.executable, "-B", "scripts/workspace.py", cmd],
                                        cwd=work, env=dict(HOME=work, PATH="/usr/bin:/bin", LC_ALL="C.UTF-8"),
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                children.append(proc)
                opener = build_opener(ProxyHandler({}))
                for _ in range(200):
                    if proc.poll() is not None:
                        raise RuntimeError("Startup failed")
                    try:
                        with opener.open(f"http://127.0.0.1:{port}/_stcore/health", timeout=1) as response:
                            if response.status == 200:
                                break
                    except OSError:
                        time.sleep(.2)
                else:
                    raise RuntimeError("Service not ready")
            yield (folder / ".citymind-local/CITYMIND_WORKSPACE_PASSWORD").read_text().strip()
        finally:
            for child in reversed(children):
                child.terminate()
                child.wait(timeout=40)


def capture(browser, password, out, mode, width, height):
    context = browser.new_context(viewport=dict(width=width, height=height), device_scale_factor=1,
                                  timezone_id="UTC", service_workers="block")
    page = context.new_page()
    page.set_default_timeout(20000)
    port = 8503 if mode == "demo" else 8501
    page.goto(f"http://127.0.0.1:{port}")
    if mode == "operational":
        field = page.get_by_label("Workspace password", exact=True)
        field.fill(password)
        field.press("Enter")
        field.wait_for(state="detached")
    page.get_by_role("heading", name=PAGES[0][1], exact=True).wait_for()
    results = []
    for index, (label, title) in enumerate(PAGES):
        sidebar = page.get_by_test_id("stSidebar")
        if not sidebar.is_visible() or sidebar.get_attribute("aria-expanded") == "false":
            page.get_by_role("button", name="Open sidebar").click()
        nav = sidebar.get_by_role("button", name=label)
        nav.click()
        page.get_by_role("heading", name=title, exact=True).first.wait_for()
        if width <= 768 and sidebar.get_attribute("aria-expanded") == "true":
            sidebar.get_by_role("button", name="Close sidebar").click()
        page.wait_for_function("document.fonts.status === 'loaded'")
        page.wait_for_timeout(800)
        if page.get_by_test_id("stException").count():
            raise RuntimeError("Browser rendered an exception")
        metric = page.evaluate("""() => {
            const heading = document.querySelector('h1');
            const main = document.querySelector('main') || document.querySelector('[data-testid="stMain"]');
            const small = [...main.querySelectorAll('p')].filter(e => e.offsetWidth &&
                parseFloat(getComputedStyle(e).fontSize) < 14).length;
            return {zoom: visualViewport.scale, width: innerWidth, height: innerHeight,
                overflow: Math.max(document.documentElement.scrollWidth-innerWidth, main.scrollWidth-main.clientWidth),
                titleBottom: heading.getBoundingClientRect().bottom, smallParagraphs: small,
                visibleMetrics: [...document.querySelectorAll('[data-testid="stMetric"]')]
                    .filter(e=>e.getBoundingClientRect().bottom <= innerHeight).length};
        }""")
        name = f"{mode}-{width}x{height}-{index+1}.png"
        page.screenshot(path=out / name, animations="disabled", mask=[page.locator('input[type=password]')])
        results.append(dict(file=name, **metric))
    context.close()
    return results


def main():
    from playwright.sync_api import sync_playwright
    os.umask(0o077)
    out = Path(tempfile.mkdtemp(prefix="citymind-browser-"))
    print(out, flush=True)
    records = []
    with services() as password, sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            for mode in ("demo", "operational"):
                for width, height in SIZES:
                    records.extend(capture(browser, password, out, mode, width, height))
        finally:
            browser.close()
    with (out / "measurements.json").open("x") as stream:
        json.dump(records, stream, indent=2)
    if any(row["overflow"] > 1 or row["zoom"] != 1 or not 0 < row["titleBottom"] <= row["height"]
           for row in records):
        raise SystemExit("Layout review required")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Browser acceptance incomplete. Check isolated dependencies and viewport evidence.") from None
