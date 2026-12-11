# Triage failures for upstream contribution

Type: grilling
Status: open
Blocked by: 05, 15
Label: wayfinder:grilling

## Question

For each failure pattern the benchmark exposes in an extractor we keep (trafilatura, markitdown, …): is it a **clear bug**, a **broadly useful improvement** across varied use cases, or **niche** (site-specific markup, our preference)? Check upstream for existing issues/PRs first. Only bug/broad items get a minimal reduced HTML fixture (committed under the fixtures dir) and graduate into draft-issue + HITL-publish tickets; niche items stay as local workarounds.
