# Event Impact Lab

A research prototype for the FTEC5660 Agentic AI for Business and FinTech group project. It investigates a company event using dated primary documents and produces an evidence-linked business-impact brief.

The project demonstrates agent tool use, parallel research, checked handoffs, a bounded execution harness and traceable reporting. Outputs remain drafts for source review.

## Quick start

Requires Python 3.9 or newer. The offline preview and automated tests use only the Python standard library.

```sh
git clone https://github.com/Dufy68/event-impact-lab.git
cd event-impact-lab
python3 server.py
```

Open **http://127.0.0.1:8765**. Choose a reference case and click **Preview evidence**. Preview extracts source text without model calls. Start Demo.command is also available on macOS.

## Connect a model

### DeepSeek

Set your own credential in your local environment; do not commit it:

```sh
export DEEPSEEK_API_KEY='YOUR_LOCAL_API_KEY'
python3 deepseek.py serve
```

The launcher defaults to `deepseek-flash`, JSON output and thinking disabled. Override the model through `LLM_MODEL`. Model availability depends on your provider account. AI requests use API credit; the preview is free of model calls.

An optional ignored `deepseek.local.json` may specify a model and a private credential file:

```json
{"model": "deepseek-flash", "key_file": ".env"}
```

The selected file must contain `DEEPSEEK_API_KEY=...`. Neither `.env` nor `deepseek.local.json` is included in the repository. `.env.example` is a template and is not loaded automatically.

### Other compatible providers

```sh
export LLM_BASE_URL='https://your-provider.example/v1'
export LLM_MODEL='YOUR_MODEL'
export LLM_API_KEY='YOUR_LOCAL_API_KEY'
export LLM_JSON_MODE=1
python3 server.py
```

The adapter uses Chat Completions-style requests. Some providers need `LLM_TOKEN_FIELD=max_tokens`. DeepSeek has been exercised; other providers are configurable but unverified. Credentials stay on the server. Evidence and task inputs are sent to the chosen model in AI modes.

## Architecture

```mermaid
flowchart TD
    UI[Local web interface] --> SERVER[Background job server]
    SERVER --> HARNESS[Harness: scope, budgets and workflow]
    DATA[Local primary documents] --> HARNESS
    ONLINE[Optional bounded SEC / issuer retrieval] --> HARNESS
    HARNESS --> C[Coordinator]
    C --> E[Event researcher]
    C --> B[Company researcher]
    E --> HANDOFF[Checked passage handoffs]
    B --> HANDOFF
    HANDOFF --> A[Impact analyst]
    A --> V[Verifier]
    V --> CHECK[Claim and narrative-link checks]
    CHECK --> Q{Issues to revise?}
    Q -->|Yes| R[At most one analyst revision and verifier recheck]
    Q -->|No| OUT[Final report and saved run record]
    R --> OUT
```

The diagram shows multi-agent mode. A clean first draft skips the revision. Single-agent mode uses one research agent followed by mechanical checks. Preview uses no model. All AI roles use the configured model with separate role instructions and contexts.

Read the code in this order:

| File | Responsibility |
| --- | --- |
| [roles.py](roles.py) | Role instructions, output contracts and allowed tools |
| [agent_runtime.py](agent_runtime.py) | Bounded JSON search/read/coverage/finish loop |
| [lab.py](lab.py) | Workflow, shared budgets, parallel researchers and checked handoffs |
| [evidence_store.py](evidence_store.py) | Cutoff filtering, keyword search and per-role passage access |
| [validation.py](validation.py) | Claim checks and assessment-to-claim links |
| [evidence.py](evidence.py) | Financial unit normalization and completeness checks |
| [model_client.py](model_client.py) | Provider transport and JSON decoding |
| [reporting.py](reporting.py) | Final status, diagnostics and JSON persistence |
| [sources.py](sources.py) | Optional public-document acquisition |
| [server.py](server.py), [web/](web/) | Local jobs, progress and interface |

The harness chooses the overall sequence; agents choose permitted research actions. The coordinator assigns tasks rather than dynamically creating a workflow. Search uses keyword overlap, not embeddings or a vector database.

## Evidence and safeguards

- Company and publication-cutoff filtering. Date-only documents become eligible the following UTC day.
- Separate direct reads and received passages for each role. A handoff grants access only to its checked quotations.
- Quote containment and selected financial amount, currency, unit and basis checks.
- Factual summaries assembled from accepted claim IDs. Interpretations and scenarios must link to accepted claims; invalid blocks are withheld.
- Default shared budget of 24 model calls, a 180-second soft deadline and at most one revision.
- Source coverage, rejected claims, withheld statements, failures and usage retained in the run record.
- Localhost-only server with request origin checks. New run files and downloaded sources are ignored by Git.

These checks establish provenance and defined constraints, not factual entailment or causal validity. The model verifier can also be wrong. Evidence gaps are model-reported. No stock-price forecasting or trade execution is implemented.

## Data and examples

Four original company PDFs and their source metadata are in [data/sources/](data/sources/). The fixed corpus exposes relevant page-2 text. Optional acquisition can extract additional pages, requiring a Python interpreter with `pypdf`:

```sh
python3 -m pip install -r requirements-pdf.txt
```

Use `PDF_PYTHON` to select an interpreter with the package when needed. PDF extraction is optional for the bundled offline corpus.

Six development cases cover NVDA/AMD export restrictions, a later outcome update and evidence controls. They span two related policy-event groups, not six independent events. HK-listed companies and event-news retrieval are not supported yet.

- [Original pilot](examples/original-pilot/): all 12 observations, source/case snapshots, review notes and original code.
- [Traceability integration](examples/traceability-integration/): two schema-3 DeepSeek integration runs with frozen code and sources. The modes used different cases; this is not a comparative benchmark.
- [Measured pilot report](reports/pilot_report.html): also available at `/pilot` while the server runs.
- [Development history](docs/DEVELOPMENT_NOTES.md): historical changes, limitations and earlier local setup details.

The selected example records contain public-source research material and model outputs. New local runs are saved under `runs/` and are not tracked.

## Verification

```sh
python3 -m unittest discover -s tests -v
python3 lab.py --mode preview --case nvda-h20
python3 evaluate.py --case missing-exposure
```

The 56 automated tests cover orchestration, cutoffs, role contracts, passage access, financial checks, rejected-fact leakage and background jobs. Desktop/mobile browser checks and live DeepSeek integration were also performed during development. Passing tests are not a financial-accuracy score.

`python3 evaluate.py --live --deepseek` runs new paid model requests and preserves their code/data snapshots. Use it only after local configuration. Regenerate the original report with `python3 report_pilot.py`; it reads the archived original pilot in `examples/`.

## Attribution and limitations

This implementation was developed independently, informed by patterns reviewed in [a-stock-data](https://github.com/simonlin1212/a-stock-data), [FinanceBench](https://github.com/patronus-ai/financebench), [Dexter](https://github.com/virattt/dexter) and [FinRobot](https://github.com/AI4Finance-Foundation/FinRobot). Their code and embedded skills were not installed or copied into the runtime.

See [THIRD_PARTY.md](THIRD_PARTY.md) for source-document attribution. No open-source license has been selected for the project code. Public visibility alone does not grant a reuse license.
