import sys, time
from playwright.sync_api import sync_playwright, Error, TimeoutError as PWTimeout
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
t0=time.monotonic()
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
    print(f"launch {time.monotonic()-t0:.2f}s")
    ctx = b.new_context(user_agent=UA)
    for u in sys.argv[1:]:
        page = ctx.new_page(); t=time.monotonic()
        try:
            r = page.goto(u, wait_until="networkidle", timeout=4000)
            print(u, "->", r.status if r else None, r.url if r else None, page.content()[:80].replace("\n"," "), f"{time.monotonic()-t:.2f}s")
        except PWTimeout as e: print(u, "TIMEOUT", str(e).splitlines()[0], f"{time.monotonic()-t:.2f}s", "content:", page.content()[:60])
        except Error as e: print(u, "ERROR", str(e).splitlines()[0])
        page.close()
    b.close()
