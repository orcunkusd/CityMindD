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
                launch = [sys.executable, "-B", "scripts/workspace.py", cmd]
                if cmd == "start" and os.getenv("BROWSER_E5"):
                    ai = folder / "local-ai"
                    ai.mkdir(mode=0o700)
                    for asset in ("model_qint8_avx512_vnni.onnx", "tokenizer.json"):
                        (ai / "e5").mkdir(exist_ok=True)
                        shutil.copyfile(Path(os.environ["BROWSER_E5"]) / asset, ai / "e5" / asset)
                    launch.extend(["--local-ai", str(ai)])
                proc = subprocess.Popen(launch,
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
    print(mode, width, height, flush=True)
    page.goto(f"http://127.0.0.1:{port}")
    if mode == "operational":
        field = page.get_by_label("Workspace password", exact=True)
        field.fill(password)
        field.press("Enter")
        field.wait_for(state="detached")
    page.get_by_role("heading", name=PAGES[0][1], exact=True).wait_for()
    page.locator(".cm-footer").first.wait_for()
    results = []
    for index, (label, title) in enumerate(PAGES):
        print(label, flush=True)
        sidebar = page.get_by_test_id("stSidebar")
        if not sidebar.is_visible() or sidebar.get_attribute("aria-expanded") == "false":
            page.get_by_role("button", name="Open sidebar").click()
        nav = sidebar.get_by_role("button", name=label)
        nav.press("Tab")
        page.keyboard.press("Shift+Tab")
        nav.focus()
        focus = nav.evaluate("el => el.matches(':focus-visible') && getComputedStyle(el).outlineStyle !== 'none'")
        nav.press("Enter")
        page.get_by_role("heading", name=title, exact=True).first.wait_for()
        if width <= 768 and sidebar.get_attribute("aria-expanded") == "true":
            sidebar.get_by_role("button", name="Close sidebar").click()
        page.wait_for_function("document.fonts.status === 'loaded'")
        page.locator(f'.cm-footer[data-view="{label}"]').first.wait_for()
        page.get_by_test_id("stSpinner").first.wait_for(state="hidden")
        page.wait_for_timeout(550)
        page.evaluate("document.querySelector('[data-testid=stMain]').scrollTop = 0")
        if (page.get_by_test_id("stException").count()
                or page.get_by_text("API rate limit reached", exact=True).count()):
            raise RuntimeError("Browser rendered an exception")
        metric = page.evaluate("""() => {
            const heading = document.querySelector('h1');
            const main = document.querySelector('main') || document.querySelector('[data-testid="stMain"]');
            const small = [...main.querySelectorAll('p')].filter(e => e.offsetWidth &&
                parseFloat(getComputedStyle(e).fontSize) < 14).length;
            return {zoom: visualViewport.scale, width: innerWidth, height: innerHeight,
                overflow: Math.max(document.documentElement.scrollWidth-innerWidth, main.scrollWidth-main.clientWidth),
                captionStyles: [...new Set([...main.querySelectorAll("p")].filter(e=>e.offsetWidth)
                    .map(e=>[getComputedStyle(e).fontSize,getComputedStyle(e).color].join(" ")))].slice(0,8),
                clipped: [...main.querySelectorAll('button p, h1, [data-testid="stMetricValue"] > div, label p')]
                   .filter(e=>e.clientWidth > 0 && e.scrollWidth > e.clientWidth+1).length,
                titleBottom: heading.getBoundingClientRect().bottom, smallParagraphs: small,
                visibleMetrics: [...document.querySelectorAll('[data-testid="stMetric"]')]
                    .filter(e=>e.offsetWidth && e.getBoundingClientRect().top >= 0 && e.getBoundingClientRect().bottom <= innerHeight).length};
        }""")
        name = f"{mode}-{width}x{height}-{index+1}.png"
        page.screenshot(path=out / name, animations="disabled", mask=[page.locator('input[type=password]')])
        results.append(dict(file=name, keyboardFocus=focus, **metric))
    context.close()
    return results


def main():
    from playwright.sync_api import sync_playwright
    os.umask(0o077)
    out = Path(tempfile.mkdtemp(prefix="citymind-browser-"))
    print(out, flush=True)
    records = []
    with services() as password, sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, chromium_sandbox=True,
                                             executable_path=os.getenv("CHROME"))
        try:
            for width, height in reversed(SIZES):
                for mode in ("demo", "operational"):
                    records.extend(capture(browser, password, out, mode, width, height))
                    (out / "progress.json").write_text(json.dumps(records))
        finally:
            browser.close()
    with (out / "measurements.json").open("x") as stream:
        json.dump(records, stream, indent=2)
    if any(not row["keyboardFocus"] or row["clipped"] or row["overflow"] > 1 or row["zoom"] != 1 or not 0 < row["titleBottom"] <= row["height"]
           for row in records):
        raise SystemExit("Layout review required")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Never include Playwright call arguments, which can include a password.
        import traceback
        print(type(error).__name__, [frame.lineno for frame in traceback.extract_tb(error.__traceback__)
                                    if frame.filename == __file__])
        raise SystemExit("Browser acceptance incomplete. Check isolated dependencies and viewport evidence.") from None
