"""Retake the screenshots in this folder, used by manusense-gui/README.md, on the demo parts (usability/demo/).

Needs what click_through.py needs (a built web/dist, Google Chrome, Playwright). Makes no paid calls, so the AI
steps aren't shown.

    python screenshots/take.py                   # starts the API on a free port
    python screenshots/take.py --url http://127.0.0.1:8000
"""
from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
GUI = HERE.parent
DEMO = GUI.parent / "usability" / "demo"
ap = argparse.ArgumentParser()
ap.add_argument("--url", help="a running API (default: start one)")
ap.add_argument("--only", help="comma-separated shot names, for trying one out")
args = ap.parse_args()
ONLY = set(args.only.split(",")) if args.only else None


def start_api() -> tuple[str, subprocess.Popen]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "api:app", "--port", str(port)], cwd=GUI / "app",
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            urllib.request.urlopen(url + "/api/shop/default", timeout=1); return url, proc
        except OSError:
            time.sleep(0.5)
    proc.kill(); sys.exit("API did not start")


def shot(target, name, **kw):
    """Save the page (or one element) as <name>.jpg."""
    if ONLY is None or name in ONLY:
        target.screenshot(path=HERE / f"{name}.jpg", type="jpeg", quality=85, **kw)
        print("saved", name)


def paste(page, code):               # a real paste over the whole editor: a new part
    page.evaluate("t => navigator.clipboard.writeText(t)", code)
    ed = page.locator(".code:not(.readonly) textarea")
    ed.click(); page.keyboard.press("ControlOrMeta+A"); page.keyboard.press("ControlOrMeta+V")
    page.wait_for_function("t => document.querySelector('.code:not(.readonly) textarea').value === t", arg=code)


def build(page):
    page.get_by_role("button", name="Build model").click()
    page.wait_for_function("() => ![...document.querySelectorAll('button')].some(b => b.textContent.includes('Building'))",
                           timeout=120_000)
    page.wait_for_timeout(800)


def results(page):                   # until panel 03 shows a final state
    page.locator("text=What the shop will flag").wait_for(timeout=120_000)
    end = time.time() + 180
    while time.time() < end:
        t = page.locator(".panel", has_text="What the shop will flag").first.inner_text()
        if "Checking this model" not in t and any(k in t for k in (" open", "Ready for the shop", "Check failed")):
            break
        time.sleep(0.3)
    page.wait_for_timeout(2500)      # price and viewer colours settle


def import_settings(page, path, preview=None):
    page.get_by_role("button", name="Import settings…").click()
    page.locator(".modal input[type=file]").set_input_files(str(path))
    page.locator(".import-labels").wait_for(timeout=60_000); page.wait_for_timeout(500)
    if preview:
        shot(page, preview)
    page.get_by_role("button", name="Import", exact=True).click(); page.wait_for_timeout(800)


def step1(page):
    page.locator(".stepper button", has_text="Part & intent").click()
    page.locator(".code:not(.readonly) textarea").wait_for()


def role(page, name):
    page.locator(".seg button", has_text=name).click(); page.wait_for_timeout(1000)


url, proc = (args.url, None) if args.url else start_api()
rev_a, rev_b = (DEMO / "motor_mount_rev_a.py").read_text(), (DEMO / "motor_mount_rev_b.py").read_text()
try:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": 1500, "height": 940}, device_scale_factor=1,
                                  permissions=["clipboard-read", "clipboard-write"])
        page = ctx.new_page()
        page.goto(url); page.wait_for_timeout(1000)
        shot(page, "01-start")

        # Designer, step 1: the motor mount's rev A with the demo's labels, brief and job shop.
        page.get_by_text("Enter as designer").first.click()
        page.locator(".code:not(.readonly) textarea").wait_for(); page.wait_for_timeout(1500)
        paste(page, rev_a); build(page)
        import_settings(page, DEMO / "motor_mount-settings.json", preview="02-import-settings")
        box = page.locator(".viewer canvas").first.bounding_box()
        page.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5); page.wait_for_timeout(800)
        shot(page, "03-intent")
        page.get_by_role("button", name="Whole part").click(); page.wait_for_timeout(500)
        shot(page, "04-brief")

        # Step 2: check and price.
        page.get_by_role("button", name="Check part →").click(); results(page)
        shot(page, "05-check")
        page.get_by_role("button", name="Breakdown").first.click(); page.wait_for_timeout(500)
        shot(page.locator(".panel", has_text="Model").first, "06-price-breakdown")
        page.keyboard.press("Escape")

        # Machinist: shop profile, then a verdict with a note on the first flag.
        role(page, "Machinist")
        shot(page, "07-machinist")
        page.locator(".iss", has_text="ISS-003").first.click()
        page.get_by_role("button", name="OK if they change…").click()
        page.get_by_placeholder("e.g. R3 lets us use").fill("R1.5 or more and we cut them with the Ø3 we already have. "
                                                            "R4 lets the Ø8 do it in one pass, which is cheaper.")
        send = page.get_by_role("button", name="Send to designer")
        send.scroll_into_view_if_needed(); page.wait_for_timeout(500)
        top, bot = page.get_by_text("Your call ·").bounding_box(), send.bounding_box()
        shot(page, "08-machinist-verdict", clip={"x": bot["x"] - 16, "y": top["y"] - 16,
                                                 "width": bot["width"] + 32, "height": bot["y"] + bot["height"] - top["y"] + 32})
        page.get_by_role("button", name="Send to designer").click(); page.wait_for_timeout(800)

        # The designer sees the reply on the same card.
        role(page, "Designer"); page.locator(".stepper button", has_text="Check & fix").click(); results(page)
        card = page.locator(".iss", has_text="ISS-003").first
        card.scroll_into_view_if_needed(); page.wait_for_timeout(500)
        shot(card, "09-designer-sees-reply")

        # A new revision: rev B pasted as a revision of rev A, so Before/After lists what was fixed.
        step1(page)
        page.once("dialog", lambda d: d.accept())   # "a new revision of …?" → yes
        paste(page, rev_b); build(page)
        page.get_by_role("button", name="Check part →").click(); results(page)
        page.locator(".panel", has_text="Before / after").first.scroll_into_view_if_needed(); page.wait_for_timeout(500)
        shot(page.locator(".panel", has_text="Before / after").first, "10-before-after")

        # The three-setup bracket, ghosted, so the side holes and the slot show through.
        step1(page); paste(page, (DEMO / "bracket.py").read_text()); build(page)
        import_settings(page, DEMO / "bracket-settings.json")
        page.get_by_role("button", name="Check part →").click(); results(page)
        page.evaluate("window.scrollTo(0, 0)")
        page.get_by_role("button", name="Ghosted").first.click(); page.wait_for_timeout(800)
        shot(page, "11-ghosted")
        browser.close()
finally:
    if proc:
        proc.terminate()
