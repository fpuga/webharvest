# Rename the corpus diagnostic codes to the output contract

Type: task (AFK)
Status: open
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
