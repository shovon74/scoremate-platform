"""
probe_submit.py — Single page submit probe
==========================================
Opens ONE page in visible browser, lets you see the structure.
Prints all DOM elements with 'answer' or 'correct' in their class/attributes.

Usage:
    cd /Users/shib.bose/Desktop/ScoreMate
    source venv/bin/activate
    python scripts/jumpinto_scraper/probe_submit.py
"""
import json, time
from pathlib import Path
from playwright.sync_api import sync_playwright

AUTH_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJpc3MiOiJodHRwczovL3d3dy5qdW1waW50by5jb20iLCJzdWIiOiI5T2Jxc2JhSUZaSHQyNjA4"
    "MjFCRCIsImlhdCI6MTc4ODgxMzYwOCwiZXhwIjoxODIwMzQ5NjA4LCJqdGkiOiI4NDY0M2ViOS03"
    "ZGMzLTRjODgtYjAzMC0xODFiMjQ4YmNjZWIifQ.7DD76i1S8vwkOpcZS8dxeHYqZ2v0NAugxR8EM3WWph4"
)

OUTPUT_DIR = Path(__file__).parent / "output"
AUTH_COOKIE = {"name": "assessment_access_token", "value": AUTH_TOKEN,
               "domain": "www.jumpinto.com", "path": "/",
               "httpOnly": True, "secure": True, "sameSite": "Strict"}

post_responses = {}

def on_response(response):
    url = response.url
    if "jumpinto.com/api" in url and response.status < 400:
        try:
            ct = response.headers.get("content-type", "")
            if "json" in ct:
                body = response.json()
                post_responses[url] = body
                if "submit" in url or "answer" in url or "result" in url or "check" in url:
                    print(f"  🎯 KEY: {url}")
                    print(json.dumps(body, indent=2)[:1000])
        except Exception as e:
            pass

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False, args=["--disable-blink-features=AutomationControlled"])
    ctx = browser.new_context(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36",
        viewport={"width": 1440, "height": 900}
    )
    ctx.add_cookies([AUTH_COOKIE])
    page = ctx.new_page()
    page.on("response", on_response)

    # Go straight to the reading page
    TARGET = "https://www.jumpinto.com/ielts/practice/academic/19/1/reading/1"
    print(f"Navigating to {TARGET}")
    page.goto(TARGET, wait_until="networkidle", timeout=30000)
    time.sleep(2)
    print(f"URL: {page.url}")

    if "login" in page.url:
        print("⚠️  Hit login page — waiting 30s for manual action")
        try:
            page.wait_for_url("**/reading/**", timeout=30000)
        except Exception:
            pass

    # Show all buttons on page
    buttons = page.evaluate("""
    () => Array.from(document.querySelectorAll('button, [role="button"], a')).map(el => ({
        tag: el.tagName,
        text: el.innerText?.trim()?.slice(0,80),
        cls: el.className?.slice(0,80),
        id: el.id,
        aria: el.getAttribute('aria-label'),
        title: el.getAttribute('title'),
        href: el.href
    })).filter(el => el.text || el.aria || el.title)
    """)
    print("\n=== ALL BUTTONS/LINKS ===")
    for b in buttons:
        print(f"  [{b['tag']}] text={b['text']!r} | aria={b['aria']!r} | cls={b['cls']!r}")

    # Show all SVGs (icons - paper plane is likely an SVG)
    svgs = page.evaluate("""
    () => Array.from(document.querySelectorAll('svg')).map(el => ({
        parent_tag: el.parentElement?.tagName,
        parent_cls: el.parentElement?.className?.slice(0,100),
        parent_text: el.parentElement?.innerText?.trim()?.slice(0,50),
        cls: el.className?.baseVal?.slice(0,100) || '',
        aria: el.getAttribute('aria-label'),
        role: el.getAttribute('role'),
    }))
    """)
    print(f"\n=== SVG ICONS ({len(svgs)}) ===")
    for s in svgs[:30]:
        print(f"  parent=[{s['parent_tag']}] cls={s['parent_cls']!r} | text={s['parent_text']!r} | svg_aria={s['aria']!r}")

    # Take a screenshot
    page.screenshot(path=str(OUTPUT_DIR / "probe_initial.png"), full_page=False)
    print("\n📸 Screenshot saved: output/probe_initial.png")
    print("\n⏳ Browser stays open. Press Ctrl+C to exit.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass

    browser.close()
