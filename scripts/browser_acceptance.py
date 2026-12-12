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

from workspace import source_revision

ROOT = Path(__file__).resolve().parents[1]
SIZES = [(1366, 768), (1440, 900), (1920, 1080), (768, 1024), (390, 844)]
PAGES = [
    ("Overview", "Environmental overview"), ("Air Quality", "Air Quality"),
    ("Anomalies", "Anomaly Monitoring"), ("Incidents", "Incident Explorer"),
    ("AI Investigations", "Investigation Intelligence"), ("Observability", "Operational Intelligence"),
    ("Multi-City", "Multi-City Control Center"), ("AI Engineering Lab", "AI Engineering Lab"),
]
LAB_TABS = [
    "Vector Search Benchmark", "Agentic AI Evaluation", "AI Security Evaluation",
    "Memory & Embedding Lab", "Architecture Decisions",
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
        (folder / "REVISION").write_text(source_revision())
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


def screenshot(page, out, name, focus, tab=None):
    page.evaluate("document.querySelector('[data-testid=stMain]').scrollTop = 0")
    page.wait_for_timeout(120)
    metric = page.evaluate("""() => {
            const heading = document.querySelector('h1');
            const main = document.querySelector('main') || document.querySelector('[data-testid="stMain"]');
            const small = [...main.querySelectorAll('p')].filter(e => e.offsetWidth &&
                parseFloat(getComputedStyle(e).fontSize) < 14).length;
            return {zoom: visualViewport.scale, width: innerWidth, height: innerHeight,
                tabOverflow: Math.max(0, ...[...main.querySelectorAll('[role=tab], [role=tablist], .lab-bar, .lab-figure, .lab-net, .lab-steps')]
                    .filter(e=>e.offsetWidth).map(e=>e.scrollWidth-e.clientWidth)),
                // Streamlit tables scroll internally. Measure their actual viewport and container bounds.
                frameOverflow: Math.max(0, ...[...main.querySelectorAll('[data-testid=stDataFrame],.lab-net,.lab-figure')]
                    .filter(e=>e.offsetWidth).map(e=>{
                        const r=e.getBoundingClientRect(), parent=e.parentElement.getBoundingClientRect();
                        return Math.max(-r.left, r.right-innerWidth, r.right-parent.right, parent.left-r.left);
                    })),
                overflow: Math.max(document.documentElement.scrollWidth-innerWidth, main.scrollWidth-main.clientWidth),
                captionStyles: [...new Set([...main.querySelectorAll("p")].filter(e=>e.offsetWidth)
                    .map(e=>[getComputedStyle(e).fontSize,getComputedStyle(e).color].join(" ")))].slice(0,8),
                clipped: [...main.querySelectorAll('button p, h1, [data-testid="stMetricValue"] > div, label p')]
                   .filter(e=>e.clientWidth > 0 && e.scrollWidth > e.clientWidth+1).length,
                titleBottom: heading.getBoundingClientRect().bottom, smallParagraphs: small,
                visibleMetrics: [...document.querySelectorAll('[data-testid="stMetric"]')]
                    .filter(e=>e.offsetWidth && e.getBoundingClientRect().top >= 0 && e.getBoundingClientRect().bottom <= innerHeight).length};
        }""")
    if tab:
        active = page.get_by_role("tabpanel").filter(visible=True)
        if active.count() != 1 or not active.get_by_test_id("stDataFrame").count():
            raise RuntimeError("Missing engineering data table")
        if page.get_by_test_id("stException").count():
            raise RuntimeError("Engineering view failed")
        if tab == LAB_TABS[0]:
            if active.locator(".lab-bar").count() != 6:
                raise RuntimeError("Incomplete vector chart")
        if tab == LAB_TABS[3]:
            graph = active.locator(".lab-net")
            drawing = graph.locator("img")
            if drawing.is_visible():
                if not drawing.evaluate("el => el.complete && el.naturalWidth > 0"):
                    raise RuntimeError("Graph failed to load")
            elif not graph.locator(".triples").is_visible() or graph.locator(".triples b").count() != 10:
                raise RuntimeError("Missing responsive graph alternative")
    page.screenshot(path=out / name, animations="disabled", mask=[page.locator('input[type=password]')])
    return dict(file=name, keyboardFocus=focus, tab=tab, **metric)


def exercise_controls(page, out, stem):
    def select(label, value):
        box = page.get_by_role("combobox", name=label)
        box.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
        box.click()
        if box.get_attribute("aria-expanded") != "true":
            box.press("ArrowDown")
        page.get_by_role("option", name=value, exact=True).click(timeout=6000)

    select("Architecture decision record", "Qdrant · Migration candidate")
    page.get_by_text("Consider Qdrant", exact=False).first.wait_for()
    page.get_by_role("tab", name=LAB_TABS[1], exact=True).click()
    select("Inspect a replay", "Rising series")
    page.get_by_text("1 evidence round · 3 references", exact=True).wait_for()
    page.get_by_role("tab", name=LAB_TABS[0], exact=True).click()
    select("Corpus size", "32 vectors")
    page.get_by_text("Query p95 · 32 vectors", exact=True).wait_for()
    select("Comparison metric", "Disk footprint")
    page.get_by_text("Disk footprint · 32 vectors", exact=True).wait_for()
    page.get_by_test_id("stSpinner").first.wait_for(state="hidden")
    page.locator("summary").filter(has_text="Evidence, reproducibility and downloads").click()
    for text, ext in [("Download evidence JSON", "json"), ("Download vector CSV", "csv")]:
        with page.expect_download() as downloaded:
            page.get_by_role("button", name=text).click()
        downloaded.value.save_as(out / f"{stem}.{ext}")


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
        stem = f"{mode}-{width}x{height}-{index+1}"
        if label != "AI Engineering Lab":
            results.append(screenshot(page, out, stem + ".png", focus))
            continue
        page.get_by_text("Historical evidence", exact=False).first.wait_for()
        if page.get_by_role("tab").count() != len(LAB_TABS):
            raise RuntimeError("Missing tab")
        for number, name in enumerate(LAB_TABS, 1):
            item = page.get_by_role("tab", name=name, exact=True)
            item.press("Enter")
            page.wait_for_function("name => document.querySelector('[role=tab][aria-selected=true]')?.innerText.trim() === name", arg=name)
            page.wait_for_timeout(280)
            visible = item.evaluate("el => el.matches(':focus-visible') && getComputedStyle(el).outlineStyle !== 'none'")
            results.append(screenshot(page, out, f"{stem}-{number}.png", focus and visible, name))
            if number == 4:
                page.locator(".lab-net").screenshot(path=out / f"{stem}-graph.png")
        if width in (390, 1440):
            exercise_controls(page, out, stem)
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
    if len(records) != len(SIZES) * 2 * (len(PAGES) + len(LAB_TABS) - 1):
        raise SystemExit("Incomplete browser coverage")
    for ext in ("json", "csv"):
        copies = list(out.glob("*-8." + ext))
        if len(copies) != 4 or len({p.read_bytes() for p in copies}) != 1:
            raise SystemExit("Inconsistent offline exports")
    if any(row["frameOverflow"] > 1 or row["tabOverflow"] > 1 or row["smallParagraphs"] or not row["visibleMetrics"]
           or not row["keyboardFocus"] or row["clipped"] or row["overflow"] > 1 or row["zoom"] != 1 or not 0 < row["titleBottom"] <= row["height"]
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
