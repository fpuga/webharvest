# Output contract of the webharvest CLI

Type: grilling
Status: open
Blocked by: 01
Label: wayfinder:grilling

## Question

> Inputs from [Build the benchmark corpus](03-build-corpus.md): the corpus asserts the diagnostics `http_404`, `dns_error`, `waf_challenge`, `cloudflare_challenge`, `connect_timeout` and `image_evidence`, plus per-URL diagnostics during a crawl. Rename them here if needed and the manifest follows. Evidence the contract must cover:
>
> - AWS WAF now answers **HTTP 202** + `x-amzn-waf-action: challenge`, not 403. Cloudflare sends 403 + `cf-mitigated: challenge`.
> - Idera's 404 body is a 239 KB extractable page, so a 4xx status must suppress content.
> - Check marks are scored semantically (`yes`/`no`), so the contract only has to pick one unambiguous rendering per cell.

What exactly does `webharvest` emit and promise to its consumers (LLM agents in `wiki-ingest` and `deep-research`)? Per-page Markdown frontmatter fields (source URL, final URL after redirects, HTTP status, fetched_at, extractor/strategy used, title, author, date_published, date_modified, language…), run-level manifest/diagnostics (JSON? per-page status codes such as `ok`, `http_404`, `dns_error`, `waf_challenge`, `robots_disallowed`, `pdf_skipped`, `js_rendered_escalated`, `suspected_loss`, `image_evidence`), INDEX file, exit codes, stdout/stderr split, and command/flag surface (`single` vs. crawl, `--prefix`, `--max-pages`, `--download-images`, `--wayback`, `--render`…), aligned with the CLI conventions from 01. Must cover headless navigation failures explicitly (`net::ERR_NAME_NOT_RESOLVED`, `net::ERR_HTTP_RESPONSE_CODE_FAILURE` on empty-body 404s, bodies of 4xx pages never saved as content) and report which wait condition ended a render — see [Simon Willison tooling](09-simonw-tooling-relevance.md). Includes the 01 decisions on exit codes (0/1/2 vs `ExitCode` enum with `WARNING=3` for partial harvests), machine-readable output (`--output-mode text|json` + full output to disk with capped stdout summary), and global-option placement — see `../research/01-cli-conventions.md` "Decisions for the human" #4–#6.

> Note from [Package scaffolding decisions](08-scaffolding-decisions.md): run this session with `/domain-modeling` as well as `/grilling`, and **seed `CONTEXT.md`** with the glossary it settles (Harvest, Page vs. Document, Diagnostic and its taxonomy, Loss, Escalation, Snapshot, Case…). Logs are not diagnostics: per-page diagnostics are output data; `--log-level` (default `warning`) only debugs webharvest itself. The version (`webharvest.__version__`, manual SemVer) can be stamped into manifest/frontmatter; contract changes bump the minor and use a `BREAKING CHANGE:` commit footer.
