# Run the extractor benchmark

Type: task (AFK)
Status: open
Blocked by: 02, 03
Label: wayfinder:task

## Question

Build a small benchmark runner in the repo (kept as a permanent dev tool, e.g. `bench/`) that runs each shortlisted extractor (from 02), with and without headless rendering where relevant, over every corpus case (from 03) using the cached snapshots, scores each assertion, and records runtime. Publish a results table (case × extractor, pass/fail per assertion, failure pattern tags) plus a per-pattern summary, linked from this ticket. Include the remote ceiling services on live URLs only for comparison.
