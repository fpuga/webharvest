# A tier for the Chrome tests

Type: grilling (HITL)
Status: open
Blocked by: —
Label: wayfinder:grilling

> Opened on 2026-12-20 from the code review of [Render and escalation](29-render-escalation.md), at the human's request. `docs/contributors/testing.md` ("Headless browser tests") says the tests that drive the local Chrome move to their own opt-in `browser` tier when together they take more than about 10 s. After the review they take 9.9–10.1 s, at the edge.

## Question

Do the Chrome tests move to an opt-in `browser` tier, get faster, or stay where they are with another limit in `testing.md`?

Read first: `.scratch/harvester-v2/map.md`; `docs/contributors/testing.md` (tiers, "Headless browser tests", coverage policy); `scripts/test.sh` and `pytest.ini`; the Comments of [29](29-render-escalation.md) (the code review); `tests/test_chrome_browser.py`, `tests/test_chrome_process.py` and `tests/test_cli_chrome.py`.

Facts (measured on 2026-12-20 on this machine, Chrome 159, `uv run pytest --durations=0`):

- The three files hold 13 `integration` tests and take 9.9 s, about 72 % of the default run (13.6 s). The rest of the default suite takes 3.8 s.
- The slowest: a page that does not load in time (2.05 s; `TIMEOUT_S` of the module is 2 s), the CLI rendering a scripted page (1.09 s, its own Chrome), a page that never goes quiet (1.09 s, `SETTLE_S` 1 s), a navigation stopped after `load` (1.09 s), a Chrome killed between two renders (0.95 s, its own Chrome). The rest are under 0.9 s each.
- Three Chrome starts per run: `test_chrome_browser.py`'s module renderer, `test_chrome_process.py`'s second test, and `cli.main` in `test_cli_chrome.py`. Playwright's synchronous API refuses a second instance in a thread while one runs, which is why they are apart.
- Without the three files, coverage of `src/webharvest` is 96.4 % (`chrome.py` 40 %), against the gate's 96 % (`cov_threshold` in `scripts/test.sh`). On a machine without Chrome they skip, so the default gate already passes without them there.

Options to weigh, none chosen:

1. **A `browser` tier**, as `testing.md` says: a marker in `pytest.ini`, the tier hook in `tests/conftest.py`, a flag in `scripts/test.sh`, `AGENTS.md`'s tier list. `chrome.py` then leaves the default coverage gate, whose margin drops to about 0.4 points; decide whether the tier counts towards coverage and when it runs (before a commit that touches `chrome.py`, the render's tickets).
2. **Faster tests**: shorter limits in the module (`TIMEOUT_S` 2 → 1 s, `SETTLE_S` 1 → 0.5 s) if they stay reliable; fewer Chrome starts (the CLI test through `harvest` with a real `ChromeRenderer`, or one renderer for more files); `pytest-xdist` is not a dependency.
3. **Keep the tier** and restate the limit in `testing.md` (for example as a share of the default run), with this measurement as its basis.
