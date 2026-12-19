# ResolveIQ v1.0.0 release record — 2026-12-20

This is the complete local portfolio release, not an enterprise production certification.

- 33 automated tests passed locally (including organization-disjoint model splits, intervention outcome safeguards, and public-demo body/schema/input restrictions).
- Real UCI sentiment: 3,000 raw / 2,972 clean; held-out-domain macro F1 0.7781.
- Official FABSA: 10,000 raw / 9,253 clean; organization-disjoint test micro F1 0.6553 joint aspect/polarity; category-only 0.6999, macro F1 0.3097.
- Real dated OpinRank aggregate: 56,279 London reviews; 50 chronological test weeks. Dev-selected EWMA MAE 0.02167; adaptive MAE 0.02378; adaptive does not beat simpler EWMA.
- Author-created policy test: 26/30 correct policy ID or abstention; 0 unrelated false accepts; relevant recall 80%; small fixture, not independent validation.
- Simulated North intervention: 59/150 to 6/150; observed/peer-adjusted -35.33 pp, not causal.
- Built public-mode protections and precomputed static fallback; raw review corpora excluded from public source.
- Local JS syntax checks passed. Local Chromium and Docker unavailable; CI workflow includes full browser checks and container build/smoke. Public hosting status must be verified separately, not inferred from config.
- Remaining production work for actual enterprise customers: identity/role management, tenant-isolated persistent DB, DLP, governance, observability, stronger externally validated aspect/policy models, robust causal research and real customer deployment.
