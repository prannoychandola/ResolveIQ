# ResolveIQ AI v1.0.0
**Evidence-linked customer feedback and decision intelligence.**

[Live Python application](https://resolveiq-live.onrender.com/) · [Instant static fallback](https://prannoychandola.github.io/ResolveIQ/) · [CI verification](https://github.com/prannoychandola/ResolveIQ/actions/runs/50541835734)

ResolveIQ identifies emerging customer complaints, compares recent location and competitor performance, and turns source-linked findings into tracked interventions. This independently implemented portfolio prototype runs on a CPU with no paid API or API key. It is not a production-ready SaaS.

## Quick start

Python 3.12 recommended (tested with 3.12). From this directory:

```sh
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-data.txt
python scripts/prepare_data.py
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. Interactive API documentation: `/docs`.

The first visit runs a deterministic fictional 1,620-review, three-location scenario (including fictional competitor reviews). To upload feedback use JSON or CSV with `id,date,branch,rating,text,source`. Each ID must be unique; date is YYYY-MM-DD, rating 1–5, source is owned (default) or competitor. Up to 5,000 records per batch. `sample.csv` shows the schema.

### Try the full workflow

1. Run **Sample · baseline** and inspect the delivery alert.
2. Open **Issue explorer**, filter delivery, inspect review evidence and branch-specific counts, and create an intervention with an owner and location (try North).
3. In **Action center**, start it, then mark implemented with a date on or after the baseline end (2026-10-29).
4. Run **Sample follow-up**. It is a later, independently labelled simulated interval.
5. Return to the action, choose the follow-up run and compare rates. For a location-specific action, inspect the fixed-weight peer-adjusted change. The observed change is **not a causal effect**.
6. Open **Model evaluation** for real held-out benchmark results or **Policy studio** for source-grounded acknowledgement drafting.

Do not upload sensitive customer feedback. Best-effort email/number masking does not remove all PII. The saved report includes evidence excerpts, labels, IDs, dates, and branch names. Browser workspace key is a capability stored in local storage; whoever possesses it can access that workspace. Delete workspace data from the footer. Lost browser keys cannot recover data.

## Architecture

```
CSV/JSON -> validation + best-effort redaction -> binary NLP model
    -> clause-level aspect evidence -> 30-day comparison / branch analytics
    -> LSA/K-means complaint themes + rolling-origin weekly forecast
    -> ranked, evidence-linked findings
    -> SQLite run snapshots + owner + versioned intervention + audit events
    -> non-overlapping same-location follow-up comparison + fixed-weight peers
```

- **NLP:** word/character TF-IDF + logistic regression, trained from original UCI data included under CC BY 4.0. The 0.65 threshold is fixed and illustrative; uncertain clauses use a 1–2 star review fallback. Aspect labels are lexical, multi-label, not a trained ABSA model. Ratings are not inputs to the supervised classifier.
- **Emergence:** review-level count/denominator, previous versus recent 30 days, Wilson intervals, one-sided Fisher exact test, Bonferroni adjustment over six possible aspects, no significance flag unless both windows contain ≥20 reviews. Independence assumptions can fail. No transaction-level complaint rates or causal inference.
- **Discover:** TF-IDF, truncated SVD, normalized features, K-means with candidate K=2–7, minimum cluster size and silhouette selection. Exploratory clustering; reported silhouette is not held-out accuracy.
- **Priority:** bounded heuristic based on prevalence (35), growth (30), volume (20), low-rating severity (15). This is neither calibrated impact nor financial risk.
- **Forecast:** compares last-week, pooled, exponentially weighted and linear-trend four-week estimators. Rolling-origin method selection uses prior realized errors only. Sparse histories abstain. Empirical residual bands require 10 past origins and have no guaranteed coverage; historical Wilson interval describes the historical rate.
- **Policy:** word/character TF-IDF retrieval with transparent synonym expansion, selected relevance and ambiguity thresholds, citations, conservative aspect-specific acknowledgements and human review. No LLM or external API; no invented eligibility or automated messages.
- **Interventions:** SQLite transactional snapshots, SHA-256 data fingerprint, capability-scoped access, version conflict protection, constrained status transitions, append-only application audit events and nonoverlapping windows. Location scope is immutable, with 20-review minimum per comparison window. Overlapping network/location actions for the same finding are rejected. Location findings report exact denominators, counts, rates, Wilson intervals and prior-period change. Audit events are not tamper-proof against database administrators. The peer comparison freezes baseline peer membership and review-volume weights, abstains if any peer has fewer than 20 reviews in either window, and subtracts the peer rate change from the target rate change. It is descriptive rather than causal; parallel trends, spillovers and confounding are not controlled.

## Benchmark: actual held-out real data

Dataset: [UCI Sentiment Labelled Sentences](https://doi.org/10.24432/C57604), Kotzias (2015), CC BY 4.0. Read `data/README.md` for provenance. Labelled English sentences: 3,000 original, 2,972 after normalized exact duplicate removal and contradictory-label cleanup.

Leave-one-source-domain-out evaluation, fitting all preprocessing within the training fold; no holdout-based tuning. Unweighted mean macro F1:

| Model | Mean macro F1 |
|---|---:|
| Majority | 0.3326 |
| Word TF-IDF + logistic regression | 0.7524 |
| Word + character TF-IDF + logistic regression | 0.7781 |

Selected model per-domain macro F1: Amazon 0.802, IMDb 0.733, Yelp 0.800. Detailed per-domain confusion matrices, class recall, Brier scores and threshold coverage in `evaluation.json`. Reproduce with `python nlp.py`. This benchmark is curated binary sentiment, not business complaints, neutral/mixed language or temporal shift validation. Probabilities are not calibrated. The final serving model trains on all unique benchmark examples.

## Independent trained multi-label aspect/polarity model (v0.4)

**Aspect lab** accepts up to 100 nonempty review texts in a batch and returns supported
aspect and polarity labels with raw model scores. The model uses the official
[Chattermill FABSA release](https://huggingface.co/datasets/chattermill/fabsa),
with 10,000 human-labelled reviews across 7 industries. Source card declares MIT.
Original label mapping and source file fingerprint are documented in `data/fabsa/`;
the derived corpus includes best-effort masking and excludes original review IDs.
Names and other personal identifiers may remain; do not republish raw review text
in a public demo. See dataset attribution and provenance in that directory.

After normalized deduplication and conflict/cross-organization duplicate exclusion,
9,253 reviews remain. Train 5,789 reviews (44 organizations), validation 309 (11),
test 3,155 (14). Organization-disjoint random group splits, fixed seeds. Vocabulary
and classifiers fit only on train. Model selection and global prediction threshold
are determined on validation micro F1, then test metrics are reported.

| Model | Joint aspect + sentiment micro F1 | Joint macro F1 | Category-only micro F1 |
|---|---:|---:|---:|
| Label prevalence | 0.2899 | 0.0317 | 0.3973 |
| Word TF-IDF OVR logistic | 0.6305 | 0.2452 | 0.6668 |
| Word + character TF-IDF OVR logistic | **0.6553** | **0.3097** | **0.6999** |

The selected serving model uses threshold 0.20, trains on the same fixed training
subset lazily on the first request and predicts multiple category/polarity pairs.
It excludes labels with fewer than 15 training positives; evaluation still includes
all 36 labels to expose rare-category failures. 97.31% of holdout reviews receive
at least one above-threshold label; this is prediction coverage, not accuracy.
Small validation size, uneven organization sizes, tail imbalance and uncalibrated
scores limit generalizability. No temporal holdout is claimed. This experimental
taxonomy is intentionally separate from six operational complaint signals, so
saved intervention baseline rates stay comparable.

Reproduce with `python aspects.py`; view `aspect_evaluation.json`. The API
exposes `GET /aspects/evaluation` and `POST /aspects/predict`; the UI displays
model comparison, per-label support, and review-level results. It does not save
Aspect lab user input to the database.

## Temporal and policy evaluation (v1.0)

**Temporal**: [UCI OpinRank](https://doi.org/10.24432/C5QW4W) London hotel reviews (CC BY 4.0), 2007–2009. The source contains dates and text, not hand-labelled complaints. Apply the existing binary sentiment model to title+text and aggregate the fraction with negative score ≥0.65. 56,279 reviews in full weeks. Only weekly aggregate counts are included, no raw review texts or hotel identifiers. 148 eligible rolling origins, 98 development and 50 chronological test. No model uses future actual counts. Test MAE is in percentage points:

| Model | MAE |
|---|---:|
| Last week | 2.366 |
| Pooled four-week | 2.352 |
| EWMA four-week (selected on development) | **2.167** |
| Linear four-week | 2.566 |
| Adaptive selector | 2.378 |

The adaptive selector did not outperform the simpler EWMA and pooled baselines on this holdout; this is reported, not concealed. Forecasting a model-generated negative-rate proxy is not validation against actual complaint labels. `temporal_evaluation.json` is a reproducible aggregate report; download the official archive and run `python scripts/derive_temporal.py <archive.zip>`.

**Policy**: 16 authored development and 30 authored held-out fictional-policy queries, including unrelated prompts. The selected hybrid retriever obtained 86.67% exact policy/abstention match, 80% relevant-query recall, 100% accepted precision and zero false accepts among 10 unrelated test queries. Baseline word retrieval: 73.33% exact match. These small authored fixtures are not an independent commercial benchmark. `python policy.py` reproduces threshold and model selection.

## Portfolio demo / public source

- Repository: https://github.com/prannoychandola/ResolveIQ
- **Live Python application:** https://resolveiq-live.onrender.com/ — interactive end-to-end sample runs, actual inference, response drafts and intervention tracking. Deployed as a single free Render web service; the first visit can be slow after inactivity. First aspect-model fit took about 56 seconds in the live smoke test. Free quotas and ephemeral storage apply; no paid service is configured.
- **Instant static fallback:** https://prannoychandola.github.io/ResolveIQ/ — published from main /docs; run `python -m http.server 8080 --directory docs` locally. This uses precomputed Python reports from synthetic reviews, not live model inference.
- Render Blueprint `render.yaml` configures a free single-instance Python demo. Set `RESOLVEIQ_PUBLIC_DEMO=1` for public hosting: local upload controls are hidden; only seeded sample runs are saved. Users can test fictional aspect/policy prompts without saving their text. Storage is ephemeral on free hosting.
- Raw UCI/FABSA review corpora are deliberately gitignored. `scripts/prepare_data.py` downloads exact publisher files and verifies fingerprints; data attribution and licence references are in `data/`. The downloadable offline ZIP includes the derived data for local use, not for redistribution to the public repo. Verify distribution rights and residual PII before any raw dataset redistribution.

## Verification

```sh
python -m unittest discover -s tests -v
python nlp.py
python aspects.py
```

At release 1.0: 33 automated tests passed locally, including end-to-end FastAPI workflow, workspace isolation, overlapping action prevention, optimistic concurrency, same-location follow-up constraints, fixed peer weighting, missing peer abstention, count reconciliation, audit, deletion, organization split validation, model selection and batch aspect inference. JavaScript syntax checked. [GitHub Actions release run](https://github.com/prannoychandola/ResolveIQ/actions/runs/50541835734) passed clean data bootstrap, all 33 tests, Chromium desktop/mobile workflow smoke, and Docker build/start/health checks. GitHub Pages filtering and follow-up were independently verified in a browser. The deployed Render service passed a live scoped API smoke of health, public configuration, baseline and follow-up, intervention state transitions and outcome, policy retrieval/drafting, real aspect inference, temporal evaluation and workspace deletion. Reproduce the deployed API checks with `python scripts/live_smoke.py`. The local sandbox lacked Chromium/Docker; browser and container tests were executed in CI instead.

Tested package versions in `requirements-tested.txt`; portable supported ranges in `requirements.txt`. Use `pip install -r requirements-tested.txt` to reproduce the main package versions.

## Docker (local configuration)

```sh
docker build -t resolveiq .
docker run --rm -p 127.0.0.1:8000:8000 -v resolveiq-data:/data resolveiq
```

SQLite path configurable with `RESOLVEIQ_DB`; Docker uses /data. By default the local server is bound to loopback. Public-demo mode explicitly restricts runs to seeded synthetic datasets, caps input and workspace storage, restricts policy docs to fictional examples, applies rate/concurrency/body limits, best-effort masking, workspace capability isolation and security headers. Workspaces become eligible for pruning 24h after last run (pruned on a subsequent save). Ephemeral storage can reset. This is not enterprise authentication, DLP or a hardened SaaS. Do not enter confidential or personal data.

See `CHECKPOINT.md` for the release verification record and remaining operational limitations.
