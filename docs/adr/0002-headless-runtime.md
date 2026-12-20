# 0002. The render drives the local Chrome with Playwright for Python

## Status

Accepted, 2026-12-20 ([ticket 29](../../.scratch/harvester-v2/issues/29-render-escalation.md), decided by the human). How `ChromeRenderer` is built today is in [architecture](../contributors/architecture.md) and in `src/webharvest/chrome.py`; this record keeps the choice and its reasons.

## Context

[ADR 0001](0001-package-seams.md) makes the render a port of its own, `Renderer`, whose one real adapter, `ChromeRenderer`, drives the local Chrome. The output contract ([ticket 04](../../.scratch/harvester-v2/issues/04-output-contract.md), "Render") asks of it: the page's HTTP status and final URL, a navigation error mapped to the fetch code that fits (`net::ERR_NAME_NOT_RESOLVED` → `dns_error`), an empty-body 404 as `http_error`, `render_error` on a wait timeout, and the wait condition that ended the render in `rendered`'s detail. [Ticket 20](../../.scratch/harvester-v2/issues/20-access-options.md) fixes a browser user agent (not `HeadlessChrome`) and 45 s per render.

Three runtimes were weighed, plus Chrome's own `--dump-dom`. Each fact below was checked on 2026-12-20 against Google Chrome 159.0.8154.112 at `/usr/bin/google-chrome`, with a local HTTP server and the prototypes kept in the ticket's Answer:

- **`--dump-dom`** gives no HTTP status and no final URL, exits 0 on every page, a 404 with a body included, and writes `net::ERR_*` only to Chrome's log. It takes the DOM at the `load` event: a `setTimeout` of 300 ms was not in it, unless `--virtual-time-budget` was given. It cannot meet the contract.
- **Chrome DevTools Protocol over `--remote-debugging-pipe`**, with the standard library only (`os.posix_spawn` putting two pipes on fds 3 and 4, NUL-separated JSON): a prototype gave the status, the final URL and the headers of the main document (`Network.responseReceived`), the browser user agent (`Network.setUserAgentOverride`), and the `net::ERR_*` text from `Page.navigate` (`ERR_NAME_NOT_RESOLVED`, `ERR_HTTP_RESPONSE_CODE_FAILURE` on an empty 404, `ERR_SSL_PROTOCOL_ERROR`). No new dependency, but about 250 lines of transport and waiting to own, POSIX only, and no HAR.
- **Playwright for Python 1.66.0** (the newest outside the 7-day cooldown of `pyproject.toml`; 1.66.1 was uploaded on 2026-12-18): with `executable_path` set to the local Chrome it gave the same facts, raised with the same `net::ERR_*` text, and records HAR. Its Linux wheel is 52 MB and installs as 167 MB, a Node driver included, plus `greenlet` (a C extension). Importing `playwright.sync_api` takes about 66 ms (`python -X importtime`). `corpus/capture.py` already uses it.
- **Playwright through Node**: the same API, but every machine that runs webharvest would need Node and an npm package, and webharvest would ship a script in a second language.

## Decision

`ChromeRenderer` uses Playwright's synchronous Python API, with `executable_path` set to the Chrome webharvest finds (`WEBHARVEST_CHROME`, else the usual locations), never a browser Playwright downloads. Playwright is a runtime dependency of the package.

A render waits for the `load` event, then until the network is idle (Playwright's `networkidle`: no connection for 500 ms), but no longer than a settling limit after `load`; whichever comes first ends the wait, and `rendered`'s detail says which. Only a page whose `load` does not come within the 45 s of ticket 20 ends in `render_error`. The value of the settling limit is a constant in `chrome.py`.

## Consequences

- **Easier:**
  - Navigation, waiting and error reporting are Playwright's, a maintained library, instead of a protocol client of our own.
  - The capture tool and the CLI drive Chrome the same way.
  - A page that never goes quiet (analytics, polling) is taken with its content after the settling limit, instead of failing at 45 s as `networkidle` alone would make it.
- **Harder:**
  - Every install carries 167 MB for a feature that `--render auto` uses only on pages that need it, and Playwright releases monthly, so its pin moves often.
  - Playwright pins the protocol it speaks; a Chrome much newer than the pinned Playwright could break the render until the pin moves.
  - A page whose content arrives later than the settling limit after `load`, while the network is still busy, is taken without it.
- **Revisit when:**
  - the install size matters to a consumer (then the CDP-over-pipe prototype, behind the same port, or Playwright as an optional extra);
  - a Chrome update breaks the render before a Playwright release fixes it;
  - real runs show content missed because of the settling limit, or renders that always end on it.
