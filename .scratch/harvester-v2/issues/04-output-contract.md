# Output contract of the webharvest CLI

Type: grilling
Status: open
Blocked by: 01
Label: wayfinder:grilling

## Question

What exactly does `webharvest` emit and promise to its consumers (LLM agents in `wiki-ingest` and `deep-research`)? Per-page Markdown frontmatter fields (source URL, final URL after redirects, HTTP status, fetched_at, extractor/strategy used, title, author, date_published, date_modified, language…), run-level manifest/diagnostics (JSON? per-page status codes such as `ok`, `http_404`, `dns_error`, `waf_challenge`, `robots_disallowed`, `pdf_skipped`, `js_rendered_escalated`, `suspected_loss`, `image_evidence`), INDEX file, exit codes, stdout/stderr split, and command/flag surface (`single` vs. crawl, `--prefix`, `--max-pages`, `--download-images`, `--wayback`, `--render`…), aligned with the CLI conventions from 01.
