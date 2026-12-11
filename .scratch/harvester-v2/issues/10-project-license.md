# Choose the project license

Type: grilling
Status: open
Blocked by: —
Label: wayfinder:grilling

## Question

Which license does `webharvest` take, given it will be a **public** repo on the human's personal GitHub account (see [Package scaffolding decisions](08-scaffolding-decisions.md) #14)? Weigh MIT (redmine-cli's choice) against alternatives (Apache-2.0, a copyleft license…), the licenses of the extractors it calls in-process vs. via subprocess (trafilatura Apache-2.0, markitdown MIT, others from the benchmark shortlist), and the status of the committed corpus material (`corpus/manifest.yaml` URLs and assertions, hand-reduced HTML fixtures derived from third-party pages, which will be linked from upstream issues). Output: the `LICENSE` file choice, the `license` field for `pyproject.toml`, and whether fixtures/manifest need a separate note. Should be resolved before the first upstream issue that links fixtures.
