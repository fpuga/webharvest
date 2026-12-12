# Rename the corpus diagnostic codes to the output contract

Type: task (AFK)
Status: resolved
Blocked by: 04
Label: wayfinder:task

## Question

> Follow-up of [Output contract of the webharvest CLI](04-output-contract.md) (2026-12-12), whose ticket said "rename them here if needed and the manifest follows".

Make the corpus speak the contract's diagnostic codes, so the bench and the future `webharvest` subject score against the same names:

- `http_404` → `http_error` (in `expect.diagnostic` and in `diagnostics_for`). The status number is the manifest's `http_status` field, not part of the code; decide whether the corpus needs an assertion on it (no case requires it today).
- `waf_challenge` and `cloudflare_challenge` → `challenge` (vendor goes in the contract's `detail`, which the corpus does not assert). Keep the vendor in each case's `notes`.
- `dns_error`, `connect_timeout`, `image_evidence` are unchanged.
- Update `corpus/README.md`'s "Diagnostic codes used here" paragraph to point at the contract instead of saying "final names follow the output contract".
- The snapshot-level `error_kind` written by `corpus/capture.py` is a capture fact, not a contract diagnostic: check whether it should follow too, and say why in the Answer.
- Regenerate `bench/RESULTS.md` and check with `bench verify` that only the renamed assertion labels changed (no score moves).

## Answer

Resolved 2026-12-12. The corpus now uses the contract's codes. Bench outcomes are identical, checked by `bench verify` and a field-by-field diff of `results.json`/`ceilings.json` against the pre-rename files, with the old codes mapped to the new ones.

- **Renames in `corpus/manifest.yaml`.** `http_404` → `http_error`: the `idera-sqlcomparison-404` `diagnostic` and the pgmig `diagnostics_for` entry. `cloudflare_challenge` → `challenge` for `idera-wiki-turnstile`, and `waf_challenge` → `challenge` for the three Quest/Toad cases. Each challenge case's `notes` names the vendor. `quest-toad-product-waf` had no notes, so it gained "AWS WAF challenge (HTTP 202, x-amzn-waf-action=challenge on 2026-12-11)". I checked that against its snapshot's `meta.json`. In the idera-wiki notes the vendor is "Cloudflare challenge": the snapshot confirms `cf-mitigated: challenge`, but nothing in the saved page says Turnstile, so the case notes do not claim it (the incident ref still does, as quoted from the friction log). The failure-pattern tags (`http-404-masked`, `waf-challenge`, `cloudflare-challenge`) are left alone. They describe the incident, not a diagnostic code.
- **No `http_status` assertion.** No case needs one today. The only `http_error` cases are a 404 whose number is not in question, and a discovery 404 whose point is that the URL is reported as an error, not as empty content. No subject can produce the field yet: plain extractors give `n/a`, and webharvest is not a bench subject. Add a key when the webharvest subject joins the bench and a case needs to tell, say, 403 from 404.
- **`error_kind` in `corpus/capture.py` stays as it is.** It classifies the capture script's own httpx exception (`timeout`, `connect_error`, `network_error`…) in gitignored `meta.json` files. It is not webharvest output, and nothing scores it against an expectation. The bench reads it only for `diffypick-tcp-drop`'s conditional `connect_timeout`, and that name is already the contract's. Renaming it would mean recapturing or rewriting the existing snapshots, which would gain nothing. The two vocabularies also do not line up one to one: capture's `timeout` covers read, write and pool timeouts, while the contract has only `read_timeout`. `corpus/README.md` now says that `error_kind` is a capture fact, not a contract code.
- **`corpus/README.md`.** "Diagnostic codes used here" now points to ticket 04's "Diagnostic codes" section, with `--help` as the future owner. It lists the codes the cases use and says that the vendor (`detail`) and the HTTP status are not asserted.
- **Results.** `bench run`, then `bench rescore-ceiling`, then `bench verify` (up to date). Diff against the previous results: only the assertion `target` labels, `manifest_sha256`, the ceiling's `rescored_on` (2026-12-11 → 2026-12-12) and `timings.json` (runtime noise). `RESULTS.md` changes match: 6 assertion labels, the corpus hash, the rescore date and the runtime table.
