# Development history — Event Impact Lab

Historical notes from the development workspace. Use the root README for current portable setup; local credential-file paths and `runs/` references below describe that workspace. The selected archived records are now in `examples/`.

A local research prototype for the FTEC5660 event-to-stock project. The offline corpus and model workflow use Python 3.9+ with no extra packages. Optional PDF acquisition requires `pypdf`; the launcher can use the bundled Codex Python installation, or an interpreter selected with `PDF_PYTHON`.

## Start

From this folder run `python3 server.py`, then open http://127.0.0.1:8765.

The interface supports an offline preview immediately. Use `python3 lab.py --mode preview` for a command-line run. Select the negative-control case to see insufficient evidence.

## Current code structure

The harness controls the workflow; the model chooses permitted research actions within each role. Read `roles.py`, then `agent_runtime.py`, then `lab.py` to follow that distinction in code.

| Module | Responsibility |
| --- | --- |
| [roles.py](roles.py) | Role schemas, instructions, permitted tools and structural output contracts |
| [agent_runtime.py](agent_runtime.py) | One bounded search/read/coverage/finish loop and format repair |
| [lab.py](lab.py) | Shared budgets, workflow order, parallel researchers, checked handoffs and one revision |
| [model_client.py](model_client.py) | Configurable model transport and JSON decoding |
| [evidence_store.py](evidence_store.py) | Publication eligibility, keyword search and per-role evidence access |
| [validation.py](validation.py) | Claim checks and links from accepted claims into the displayed assessment |
| [evidence.py](evidence.py) | Financial normalization and brief completeness checks |
| [reporting.py](reporting.py) | Report status, metrics, diagnostic records and JSON persistence |
| [sources.py](sources.py) | Optional bounded public-source acquisition |
| [server.py](server.py), `web/` | Background jobs, progress and the local interface |

## What is implemented

- Local evidence search/read tools; ticker scope; date eligibility; conservative handling of date-only sources.
- Single-agent baseline and five-role model workflow. Event and company researchers run concurrently; the impact analyst and verifier follow them. At most one revision follows verification.
- Shared evidence, normalized passage checks, amount/currency/unit checks and typed financial measures, bounded steps, 24 total model requests and a 180-second soft runtime deadline. An in-flight network timeout can slightly exceed the deadline; shutdown is not a hard process kill.
- An optional primary-source acquisition checkbox: SEC recent-submissions discovery and a small issuer-document catalog for NVDA and AMD. Coverage and provider failures are explicit; this is not exhaustive market or news coverage.
- A fuller impact-brief format: event summary, company exposure, transmission channels, two or three conditional scenarios, horizons, evidence strength, falsification conditions and uncertainties. Missing structure leaves the run flagged for review.
- A loopback web interface, downloadable JSON report, source links, rejected claims, and run events saved under `runs/`.
- Errors create partial reports rather than fabricated conclusions. Connection errors are redacted. No model credentials are exposed in the interface.

## Configurable live model

Choose a provider that supports the OpenAI-compatible Chat Completions request shape. Locally set `LLM_BASE_URL` (including `/v1` where required), `LLM_MODEL`, and optionally `LLM_API_KEY`, then restart the server. `.env.example` documents the names; it is not loaded automatically. Never commit or paste credentials into chat.

The adapter sends `messages` to `/chat/completions` and reads `choices[0].message.content`. That content must be a JSON action object following the role contracts and instructions in `roles.py`. `LLM_TOKEN_FIELD` can be changed to `max_tokens` if the provider requires it. Compatibility varies; this is not a universal provider adapter. The DeepSeek adapter has been exercised with the saved local credential; other providers remain unverified. There is no silent fallback from live mode to preview.

Offline preview is deterministic extraction, NOT a simulated LLM performance result. Scripted transport tests check orchestration only. Neither is evidence that multi-agent reasoning improves quality.

## Original evidence and development cases

Four original company PDFs are archived under `data/sources/`, with SHA-256 hashes and source URLs in `manifest.json`. The corpus exposes normalized text from PDF page 2 of each source. Full original PDFs remain available for review; the agent view is intentionally limited to relevant pages.

The six development cases cover NVIDIA A100/H100 licensing in 2022, NVIDIA H20 and AMD MI308 licensing in April 2025, a later NVIDIA outcome update, a publication-cutoff control, and an artificial missing-company control. These represent two underlying policy-event groups, not six independent historical events. All are development cases. No Hong Kong-listed company is included yet.

`import_sources.py` rebuilds the page-level corpus and requires `pypdf` (the normal app remains dependency-free). `data/reference_checks.json` contains assistant-authored reference notes for review; it is never sent to agents. The original curated summary has been replaced; old runs retain their prior evidence and hashes.

Add source records with a unique `id`, ticker, title, source URL, section/page, kind, text and timezone-aware `published_at` or `published_date`. Date-only sources are eligible the following UTC day. Undated sources are excluded. Store snapshots and hashes with the record.

## What the checks cannot prove

Passage containment, normalized amounts and typed-field checks are mechanical tests, not semantic entailment. The same number can be misinterpreted. Units such as billion/million are normalized; percentages and per-share values have separate handling. Bare dollar symbols currently default to USD for these US cases. Period and measure labels are retained, but their meaning is not fully checked automatically. All live results remain drafts for human review. The model verifier can also be wrong. Scenarios are unvalidated hypotheses and must not be mistaken for factual claims. Model training knowledge may contain later events despite retrieval cutoffs. External customer demand and willingness to pay remain untested.

Do not treat code checks as a production release gate or a causal/forecasting evaluation. Provider costs are not calculated; token usage is retained when reported. Malformed JSON and role-format corrections are bounded by agent step and total call limits; there is no network retry or resume service. Local documents are sent to your chosen endpoint in live mode.

## Tests and evaluation

Run `python3 -m unittest discover -s tests -v`.

The two agent configurations have the same total request cap. A single agent can use up to 24 steps; the multi-agent workflow allocates steps across its roles. Compare actual calls, tokens, runtime, correction effort and model settings; request caps alone do not ensure equal computation. Human factual accuracy and reasoning scores are deliberately not filled in automatically.

For the oral exam, manually verify the case first. Collect additional independent cases before tuning, group related events into the same development/test split, and retain partial/failed runs. Compare single and multi outputs against a manually checked reference sheet. An offline preview cannot substitute for that experiment.

API request reference: https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create

## Comparison runner

`python3 evaluate.py` records the offline preview cases and creates an unfilled human scoring CSV. It does not run models. After configuration, `python3 evaluate.py --live` explicitly opts into single-agent and multi-agent requests (and possible provider charges). All reports, including failures, are retained in an evaluation folder. The bundled cases are development fixtures, not independent test results.

On macOS you can also start the server with `Start Demo.command` if your local settings permit it. Use a different port with `LAB_PORT` if 8765 is already in use; stop the previous server instead of starting two on the same port.

Verification performed: 11 core automated tests passed, including scripted five-role orchestration. Local HTTP checks passed for the interface response, two preview cases, cross-origin rejection, and unconfigured live-mode rejection. Browser visual review remains unverified. Subsequent DeepSeek integration tests are recorded below.

## DeepSeek connection

The local DeepSeek launcher is configured in `deepseek.local.json` (ignored by git). It reads the existing `DEEPSEEK_API_KEY` from the homework credential file directly into memory. No key is copied into this project. Keep that original file available or update `key_file` to a private local credential file.

Start with `python3 deepseek.py serve` or `Start DeepSeek Demo.command`. The usual `Start Demo.command` also chooses DeepSeek when local configuration exists. Live mode sends the local case and source notes to DeepSeek and incurs API charges. Preview remains available without model calls.

Configuration uses `deepseek-flash`, `max_tokens`, JSON-object output, and thinking disabled for the initial bounded comparison. The API model list was checked using the saved key. The initial unconfigured-format single run completed; the initial multi-agent test failed from truncated JSON. Failed runs remain under `runs/`. Do not compare timings across different model settings as if they were controlled benchmark results.

Documentation: [JSON output](https://api-docs.deepseek.com/guides/json_mode/) and [thinking settings](https://api-docs.deepseek.com/guides/thinking_mode/).

## Live integration check

DeepSeek authentication and model listing succeeded. The default is now `deepseek-flash` with JSON output and thinking disabled. Initial failed format tests remain saved; the role prompts, bounded JSON recovery, and finish-envelope normalization were corrected from these failures. Verifier source reading is enforced by the harness. Reference-answer fields are excluded from model inputs.

A completed multi-agent run (`e1efef76915f`) returned `partial_needs_review`: three claims passed mechanical checks and two were rejected, with no runtime error. This is an integration check on one curated-summary case, not evidence of improved factual accuracy or readiness for investment use. All 16 local tests passed after the changes. The final-settings single-agent run (`056f3d8de29c`) completed with four mechanically linked claims, no rejected claims and no runtime error; its status remains `draft_needs_human_review`. These counts are not human accuracy scores.

## Original-source pilot comparison

Open http://127.0.0.1:8765/pilot for the report. Six cases were run once each in single and multi modes, alternating order. The report includes all 12 observations and the multi-agent runtime failure. It distinguishes mechanical citation retention from factual support and completeness. The assistant source check is not independent expert review.

Reproduce a new batch with `python3 evaluate.py --live --deepseek` (uses API credit). The pilot freezes source and case data, reference notes, code snapshots/hashes, protocol, usage and outputs under `runs/evaluation-20261128-074252-648813`. `report_pilot.py` renders the measured report and explicit review notes. Human correction time, a manual baseline and dollar billing are not collected. Input/output/cache tokens are cost proxies. Do not label these as measured dollar costs.

Known issues in the frozen first pilot: numeric-token checking could over-reject contextual dates and product IDs; literal quotation checking could omit useful source-supported facts; a multi-agent research stage could exhaust its allotted steps. The current version addresses parts of these issues, but improvements require a new versioned comparison rather than changing or discarding this pilot.

## Version 2: returning to the original project goals

The original aim is to reduce an analyst's work in preparing a sourced event-to-company impact brief. Single-versus-multi comparisons support that aim; they do not replace it. The current scope remains a research prototype.

| Original target | Current position |
| --- | --- |
| Event, ticker and assessment time supplied at runtime | Implemented; date-only documents are eligible on the following UTC day |
| Cited exposure and impact brief | Expanded format implemented; output still needs human review |
| Conditional scenarios, horizon, confidence and falsification | Structured fields and completeness checks implemented; magnitudes may correctly remain not estimable |
| At least 90% numerical primary citations | Citation mechanics implemented; the target has not been established by independent assessment |
| Brief in under 30 minutes and 50% analyst time saved | Runtime is recorded; end-to-end analyst time and manual baseline are unmeasured |
| Historical analogues and 20–30 cases across sectors | Not implemented as a validated evaluation; six development cases span two related policy-event groups |
| Intended HK analyst workflow | US-listed NVDA/AMD development examples only; HKEX adapter and representative HK cases remain outstanding |
| Customer and payer evidence | Still assumptions requiring validation |

Design patterns learned from [a-stock-data](https://github.com/simonlin1212/a-stock-data) were implemented independently: source routing, typed financial values, and clear retrieval statuses. Its scripts and embedded skill instructions were not installed or executed.

The optional retrieval uses SEC submissions metadata, up to two filing downloads and up to two configured issuer documents. It does not traverse older submissions archives or discover documents by event relevance. The issuer fallback is a known-source catalog, not general issuer-site crawling. It archives full downloaded documents and exposes their extracted pages/chunks to the run. Sources are merged only into that run; the frozen development corpus and first pilot remain unchanged. Event-news and unregistered-market adapters explicitly report unsupported coverage. Failed downloads do not become evidence of no announcement.

Status handling distinguishes a failed run, unavailable retrieval, and an investigation that found insufficient usable evidence. A supported output with incomplete coverage or brief fields remains partial. Source links, all cited passages and financial metadata are visible in the interface. A mechanically accepted claim is not a factual-accuracy score; summaries and scenarios are not exhaustively validated against each accepted claim.

Version 2 integration observations and frozen code copies are stored separately under `runs/v2-verification-*`. They include unsuccessful checks. These are development checks, not a rerun of the original pilot or evidence that multiple agents perform better. At the version 2 checkpoint, 37 automated tests covered source cutoffs, provider failures, currency/unit normalization, multiple passages, output completeness, role boundaries and bounded failure handling. JavaScript syntax has also been checked; visual browser review remains unverified.

The final integration run `8bfc7c889bdb` completed in 59.718 seconds with six mechanically retained claims, no rejected claims and no brief-field warnings. The earlier post-fix run `5ecddd796538` failed after malformed model JSON consumed a research step; it is preserved. Researchers now have five local steps within the unchanged shared 24-call cap. The live source check downloaded the three-page issuer PDF after a SEC filing download failed; coverage remained partial. See `runs/v2-verification-recovery-20261130/assistant_review.json` for limitations: one scenario restates an observed outcome and still needs revision before poster use. This inspection is not an independent accuracy assessment.


## Readability and usability update — 1 December 2026

The interface now leads with the event summary and company exposure, followed by business mechanisms, a scenario comparison table and uncertainties. Citations have readable names and expandable passages; full source records remain downloadable. Offline previews show an excerpt with the full supporting text available to expand. Run diagnostics are under a separate disclosure. Print / save PDF opens supporting passages for the printed brief.

The form uses a date/time picker and explicit time-zone selection. Agent mode and additional retrieval are under Advanced settings, with offline preview still the default. Ticker coverage is stated beside the input. Fixed time-zone offsets do not adjust for daylight saving.

The interface starts a background investigation and polls server-reported stages, rather than displaying an invented percentage. A session can reconnect to its active job after refreshing. One background investigation runs at a time; the last 20 job records are held in memory and disappear when the server stops. Saved run JSON files remain on disk. The synchronous `/api/run` endpoint remains available for existing clients.

New model instructions request short summaries and separate `observed_outcomes` from unresolved scenarios. Explicitly observed scenario entries are moved into reported outcomes by the harness. Unclassified scenarios receive a review warning. The model verifier is instructed to flag reported outcomes misrepresented as future scenarios; this remains model-based review, not guaranteed semantic detection. Old saved results and pilot measurements are unchanged.

Verification: all 41 Python tests passed, including stage callbacks, outcome separation and concurrent-job limits. Isolated headless Chrome checks passed for desktop and 390-pixel mobile layout, supporting passages, positive and negative previews, invalid dates, cross-origin rejection, polling and refresh recovery. Progress recovery was exercised with explicit synthetic job responses; saved model output was replayed for assessment presentation. These checks made no paid model calls and do not validate the revised prompts' live analytical quality. Desktop/mobile screenshots were inspected.


## Traceability and role-boundary update — 3 December 2026

New runs use report schema `3.0`. Each accepted fact has a stable claim ID within its brief. The model selects claim IDs for the event summary, company exposure and reported outcomes; Python assembles their text from accepted facts. Independent model-written factual summaries are withheld rather than displayed as fallback text.

Transmission channels, confidence, falsification conditions and conditional scenarios must reference nonempty sets of accepted claim IDs. A block referencing even one rejected or unknown ID is withheld. Monetary figures in these interpretations are checked against the linked factual statements. Scenario source IDs are derived from those claims. The interface provides clickable links from the assessment into the evidence cards, and makes interpretation assumptions expandable.

These links establish traceability, not semantic correctness. An accepted fact can still misinterpret its quotation. A qualitative interpretation can still be wrong despite citing valid facts. Model-reported evidence gaps are not independently established absence claims. The model verifier and human review remain necessary. Withheld text stays in explicit diagnostic fields and the raw run log; it is not presented as assessment content.

Evidence access is recorded per role. Direct reads and received passages are separate. Researchers' claims are mechanically checked before a handoff to the analyst. A handoff grants permission to cite only the received passages, not any other text in that document. The verifier receives eligible full-source views explicitly; its reads do not grant the analyst new access. `Harness.validate(..., role=...)` is always scoped in live workflows. Its unscoped form is retained only for compatibility with trusted manual inspection and is not an agent tool.

The coordinator cannot call research tools. Researchers return facts and gaps rather than full assessments. Malformed required lists, verifier fields and coordinator assignments trigger bounded schema repair. The existing five-role order, two parallel researchers, one revision, shared 24-call cap and 180-second soft deadline remain. No new third-party runtime dependencies were introduced.

Verification: 56 Python tests passed, including 15 new tests for narrative leakage, ambiguous IDs, unknown references, passage-level handoffs, per-role access, verifier isolation and end-to-end orchestration. One older test was strengthened: an observed-outcome label without accepted factual support must now be withheld. JavaScript syntax and isolated desktop/mobile browser checks passed, including claim links, source expansion, interpretation assumptions, the evidence ledger and older-report presentation.

Live DeepSeek integration is saved separately under `runs/traceability-integration-20261202-185045`, with code and source snapshots. Single-agent run `2cb53bf7b248` completed in 7.792 seconds with five mechanically accepted claims, no withheld statements and no brief warnings. Multi-agent run `ffb23209c991` completed in 33.153 seconds with six mechanically accepted claims, no withheld statements and one warning about missing financial metadata. It remains partial for human review. The analyst made no direct document reads and received ten checked research passages; the verifier read both cited source pages. The two modes used different development cases, so their timings and claim counts are not a comparative evaluation. No independent accuracy assessment is claimed.

`evaluate.py` now freezes every runtime module used by the refactored harness, as well as its own source. Previous pilot data, reports and frozen code snapshots were not rewritten.
