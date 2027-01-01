# Multi-agent Purchasing AI Suite

**Can the buyer wait a week, or does the order need to go out today?**

A supplier has stopped shipments because of a packaging fault. The buyer has 21 weeks of stock
and no confirmed restart date. With a 20-week lead time, the buyer has a week to order.
At 22 weeks, even an order placed today leaves a one-week gap.

The pipeline uses a stock CSV and supplier records to draft an analysis, a purchase request
and a supplier email. Code calculates stock figures, verifies proposed quantities and updates
dates and risks. AI interprets the evidence and suggests actions. **The buyer decides what to
approve, order or send.**

> **Portfolio overview (PDF)** · [English](docs/Purchasing_AI_Suite_en.pdf) · [한국어](docs/Purchasing_AI_Suite_ko.pdf)
>
> **Evaluation** · [Selected models](#model-choice) · [Comparison method and results](docs/model_selection.md) · [Independent check](#independent-check)
>
> **Worked example** · [Sandori Foods](dev/README.md) follows a synthetic supplier from a [stock CSV and three history documents](dev/cases/sandori_foods.json) to the three drafts and their [quality report](dev/runs/2026-12-31_113647_sandori-current/evaluation.md).

| | |
|---|---|
| Code and LLM roles | Code calculates baseline figures, checks proposed quantities and recalculates dates and risks. The model interprets evidence, proposes changes and drafts the text. |
| History retrieval | Metadata-based RAG: documents found by their supplier, item and date headers, given to the model whole; no embeddings or similarity search; a document left out is reported, not silently missed (see [History retrieval](#history-retrieval-metadata-based-rag)) |
| Quality checks | 35 checks across the three documents (code and LLM judge); a blocking failure is sent back with the reasons to be rewritten (the analysis up to twice for the code checks and twice for the judge's, the purchase request and the email up to twice each), and review-only failures are noted in the draft |
| Model choice | Six [model roles](#model-choice) evaluated on matched inputs within each stage. Finalists were tested across three runs. |
| Independent check | [19 of 20 synthetic suppliers](#independent-check) passed all required automated checks after revisions. Two needed only an analysis. |
| Time and cost | For the 18 suppliers needing all three documents, mean elapsed time was 118 seconds and estimated model cost was $0.093 per supplier, including checks and revisions. |

---

## Design decisions and trade-offs

**What if the supplier reports a delay but gives no recovery date?** The buyer still needs
an order plan. The analyst may keep the baseline with a follow-up or propose an allowance,
explain its basis and identify what needs confirmation. A supplier's explicit instruction
takes precedence for the orders it covers. When coverage is unclear, the [review criteria](docs/eval_rubric.md#lead-time-decisions)
ask whether the report helps the buyer see the risk, resolve the uncertainty and act in time.

In the opening example, two drafts used 20 and 22 weeks for the same
packing disruption. Both passed review. Only the longer estimate left a week without stock.
Code can verify the dates and arithmetic under each assumption. Actual receipts would be
needed to measure forecast accuracy. The pipeline produces drafts and leaves approval to people.

**Why check the figures and references first?** Code can catch unknown items, invalid citations
and inconsistent calculations before a judge interprets the proposal. A corrected draft may still
contain a judgement error. Separate rewrite limits for the analysis give the writer a chance to
address both kinds of feedback.

**What if an order is overdue and approval is pending?** The draft should identify
what can start now and which step requires approval. The buyer can seek a decision
or escalate a shortage while checking interim supply. A `ready` draft grants no
authority to commit funds.

**Why keep purchase conditions in prose?** In one example,
demand supported 8,840 cases, but the supplier tied that quantity to a second purchase.
Code can verify the arithmetic. The buyer also needs to see the terms, alternatives and
pending approvals. The analysis keeps those together with their sources, and the purchase
request judge checks whether the wording preserves them.

[Lead-time review criteria](docs/eval_rubric.md#lead-time-decisions) ·
[Reproduce both scenarios offline](tests/test_stock_figures.py)

## Example: one supplier, in and out

**In.** A stock CSV with five items from one supplier, Sandori Foods (synthetic data, invented
names), and three history documents: a notice that lead times are four weeks longer, a hold over
export paperwork that the supplier says it has fixed, and new supermarket listings for one item.

```csv
SnapshotDate,2025-04-05

ItemCode,ItemName,SupplierName,AvailableStock,WksToOOS
610001,Sandori Pork Dumpling 1kg,Sandori Foods,500,10
610002,Sandori Gochujang 1kg,Sandori Foods,2000,20
610003,Sandori Seasoned Seaweed 40g,Sandori Foods,2400,24
610004,Sandori Sesame Oil 320ml,Sandori Foods,2800,28
610005,Sandori Dried Kelp 500g,Sandori Foods,4500,50
```

**Out.** The [recorded run](dev/README.md) produced three Word drafts in 110.7 seconds.
Select an image to open the full analysis, purchase request or supplier email.

<p>
<a href="dev/runs/2026-12-31_113647_sandori-current/analysis_report.pdf"><img src="dev/runs/2026-12-31_113647_sandori-current/preview_analysis_report.png" width="32%" alt="First page of the analysis report: summary and the item table with the changed lead times, risk levels and order dates highlighted"></a>
<a href="dev/runs/2026-12-31_113647_sandori-current/purchase_request.pdf"><img src="dev/runs/2026-12-31_113647_sandori-current/preview_purchase_request.png" width="32%" alt="Purchase request after the removable buyer note, with the revised quantities and dates"></a>
<a href="dev/runs/2026-12-31_113647_sandori-current/email_draft.pdf"><img src="dev/runs/2026-12-31_113647_sandori-current/preview_email_draft.png" width="32%" alt="The supplier email draft: items, quantities, requested delivery dates and the questions"></a>
</p>

A packaging refit extends lead time from 18 to 22 weeks, making a second item Critical.
A past customs hold prompts a certificate check before dispatch. The sales team's projected
uplift applies to 180 of the 182 days covered by the seaweed order, increasing the proposal
from 2,600 to 3,243 cases. [See the evidence, calculation and review results](dev/README.md).

---

## How a run works

<img src="docs/images/pipeline.png" width="100%" alt="The pipeline from the stock CSV to the buyer's drafts: input and retrieval, analysis with code and judge checks and rewrites, documents written and checked in parallel, and the output with run records">

1. **Input.** The buyer exports the stock position from an SAP Business One user query as a CSV and
   uploads it. The pipeline validates every row and groups the items by supplier, since ordering,
   negotiation and enquiries all happen per supplier. Up to three suppliers are then run at the same
   time (`SUPPLIERS_AT_ONCE`). A model call refused because the provider's limit per minute is
   reached, or cut off by a dropped connection, is made again after a wait.
2. **Figures in code.** The stock snapshot sets projected stockout and weekly sales. The run date
   sets the earliest order date. Code checks the time left against the 18-week lead time and
   suggests 26 weeks of sales after arrival ([stock calculations](services/item_grouping.py)).
3. **History in code.** The documents of the 12 months before the snapshot for this supplier,
   matched on their headers (`Supplier:` required; optional `Item:`/`ItemCode:`), the latest five
   in each scope: about the supplier (supplier-wide or its other items), and for each item in the
   order.
4. **Analysis (LLM).** `gpt-6.2-sol` states the facts in the history, each citing its document, and
   proposes lead-time or quantity changes, questions for the supplier and actions, each citing the
   facts it rests on. Code recalculates the effects of lead-time changes and checks each proposed quantity against its expression.
5. **Checks.** Code checks first; then the judge (`claude-haiku-5-5`). A blocking failure sends the
   analysis back with the reasons: up to two rewrites for the code checks and two for the judge's,
   so that rewrites spent on a code check leave what the judge finds its chance to be corrected.
   When the rewrites for the code checks are used up, the judge is given the attempt that failed
   the fewest blocking checks, which need not be the last. If a blocking check still fails once
   the judge's rewrites are used up too, the documents use the attempt with the fewest blocking
   failures among those the judge checked, checked again if it is not the last. Of attempts equal
   in blocking failures, the one with the fewest warnings goes on, then the latest.
6. **Documents.** The analysis report is assembled in code. If anything needs ordering, two
   branches then run side by side, each a graph of its own so that neither waits for the other: the
   purchase request (`gpt-6.2-sol`) and its check, and the supplier email (`claude-sonnet-5-6`) and its
   check. The email is built from the analysis and code's figures, not from the
   purchase request. Each agent gets only what it needs: the email input leaves out the stock and
   risk fields and the questions marked internal.
7. **Document checks.** The purchase request is checked for added or altered facts, figures and
   document numbers; the email is checked in code and then by its judge in one call: for anything
   internal, for anything said about the supplier's past that the analysis's questions do not say,
   for items outside the order, for figures it was not given, and for coverage and tone. A blocking
   failure sends either back to be rewritten, up to twice; if it still fails, the draft with the
   fewest problems is used, with a note. If a reviewer cannot answer a blocking check,
   the buyer must review it. Only confirmed failures trigger rewrites.
8. **Output.** Word drafts for the buyer, each with a note at the top listing what is unresolved.
   The quality-check document and the run record stay on the server for the operator.

### Evidence trail

Source documents are numbered `[1], [2]…`; each fact cites its documents and is numbered
`[F1], [F2]…`; each proposed change, question and action cites the facts behind it. Facts drawn
from the stock figures carry no document number and are listed apart. Code checks that every
citation resolves. In a purchase request the writer selects original document IDs for each
Justification entry. Code prints the inventory date once and appends the selected documents
once per entry, numbered by first use. Each cited file appears once under Supporting Documents.
The judge checks document coverage, meaning and figures. Stock projections alone need no source.


---

## History retrieval: metadata-based RAG

Which history documents an analysis reads is decided by what each document's header says it is
about (supplier, item, date), not by similar wording: another supplier's customs hold reads much
like this supplier's. The design in full: [`docs/history_retrieval.md`](docs/history_retrieval.md).

- **Exact on the supplier.** Only documents whose header names the supplier are used (capitals,
  spacing and punctuation aside), so that no other supplier's history enters an analysis.
- **Nothing left out quietly.** A document filed under a similar name (`Sandori Foods Ltd` for
  `Sandori Foods`, a typing error) is not added, since whether it is the same supplier is for a
  person to say; the report's opening section says how many such documents fall in the period
  searched and under which name. Documents left out by the limit of five are counted in the report
  too.
- **Kept in step with the shared folder nightly**, at 23:00, the hour the stock snapshot is taken,
  so that an analysis has the stock and the history as of the same night. A document saved during
  the day is used from that night's sync.
- **Every sync recorded**, one row per file, in a CSV for the year: what was added, replaced or
  removed, what failed and why, the files that were not read because they are not PDFs, and a
  warning on each document whose supplier is written in the less usual of two similar ways. A file
  with a problem is recorded again every night until it is corrected.

---

## Quality checks

| Document | Checks | By | On failure |
|---|---|---|---|
| Analysis | C1–C10 (format, items, figures, citations, recalculated dates) and J1a–J8 (12 checks covering facts, sources, omissions, proposed changes, stock timing and feasible actions) | Code, LLM judge | Blocking: rewrite (up to 2 for code, 2 for judge). Warnings: note in the draft |
| Purchase request | P1a–c (meaning and neutrality, figures, supporting documents), P2 (length), P3 (citations) | LLM judge, code | Blocking: rewrite (up to 2), then the draft with the fewest problems, with a note. Warnings: note in the draft |
| Supplier email | E1–E3, E8 (buyer privacy, facts and figures, item scope, numeric tokens) | Code first, then one judge call | Rewrite up to twice, then keep the best available draft with a review note |
| | E4–E7 (coverage, repetition and format, urgent supply, commercial commitments and pressure) | Same judge call | E5 is advisory. E4, E6 and E7 trigger revision. |

[Check definitions and severity](docs/eval_rubric.md) · [Inputs and outputs for each model call](docs/eval_rubric.md#model-inputs-and-outputs)

---

## Model choice

The [runtime defaults](services/agents.py) for initial drafts and rewrites are:

| Document | Writer | Judge |
|---|---|---|
| Analysis | GPT-6.2 Sol Medium | Claude Haiku 5.5 Medium |
| Purchase request | GPT-6.2 Sol Medium | Claude Haiku 5.5 Medium |
| Supplier email | Claude Sonnet 5.6 Medium | GPT-6 Luna Low |

The first two judges share the [configuration settings](config.py). For email,
the writer returns one JSON answer. The pipeline extracts the text block before
checking the draft, leaving reasoning blocks out of the email and judge input.

### Independent check

We ran the fixed pipeline once for each of 20 new synthetic suppliers covering 90 items and
50 history documents. Nine suppliers passed on their first drafts and 19 passed after automated
revisions. All 62 requested items matched the reference schedule and quantity calculations.
One email failed the privacy check because it disclosed an internal stock constraint.
The buyer must resolve it before sending.

The mean across all 20 suppliers was 108 seconds and $0.086. The three-document figure above
covers the 18 suppliers who needed all three, including the flagged email. Histories were supplied
directly. These figures exclude retrieval, sending and buyer review. Automated acceptance does
not establish readiness for use without human edits. [Method and results](docs/model_selection.md#independent-check).

### How the models were selected

I compared judges on their ability to identify specific errors and avoid returning sound drafts.
Each writer then received the same inputs as its competitors. The first round used a paired
exact McNemar test (p < 0.10) to focus repeat testing on competitive candidates.

Across three runs I compared consistency, the consequences of missed errors, processing time
and cost. I resampled whole suppliers to estimate uncertainty. For the email, Sonnet and Sol had
similar final pass rates. I chose Sonnet to pair the writer and judge across providers, accepting
a higher cost per email.

[Evaluation design, results and trade-offs](docs/model_selection.md)

---

## Self-hosting and fine-tuning

The analysis writer receives the stock figures and supplier records. I tested whether a
self-hosted model could handle this step while keeping those inputs in-house.

- **[FP8 serving with vLLM](docs/serving_gemma4_vllm.md).** On one RTX 5090, FP8 reduced
  memory for weights and runtime by 44% and delivered 1.84× the BF16 throughput at 16
  concurrent requests. On 25 cases, 13 reports passed all required checks with FP8 and
  14 and 15 passed in two BF16 runs.
- **[QLoRA fine-tuning](docs/sft_gemma4.md).** Gemma 4 12B asked about early deliveries more
  often after training. Order deadlines and the handling of internal stock information remained
  unreliable. All six runs scored below the untuned model on the required checks, so I retained
  the API writer.

---

## MCP servers: built, not used in the pipeline

Two MCP servers were built and tested: one for the history retrieval, one for the stock
figures, each a thin layer over the pipeline's own code. The pipeline does not call them. With a
tool, the model decides what is looked up, and a lookup it leaves out leaves no trace; here code
fixes the order of retrieval and calculation, so no history is skipped.

---

## Data protection

- The email input excludes stock and risk fields and internal questions. E1–E3 check the
  email draft for buyer information, unsupported facts or figures and unrelated items.
- LangSmith: content hiding is on by default (`langsmith_hide_content`) wherever the pipeline runs,
  the scripts included, and is applied in the one client every trace goes through (`tracing.py`).
  Prompt and response text is hidden; metadata keeps only fixed keys (run id, environment, model and
  node names), so no supplier name reaches it, and run names are fixed; an error is sent as the
  exception's type and where it was raised, without its message. Timings, token counts and model
  names are still sent.
- Each run is recorded on the company server as JSON (inputs, history used, outputs, checks, times,
  tokens), with run and check statistics appended to CSV files.
- History documents are stored with their header metadata only (`services/vector_store.py`): no
  embedding is computed, so their text goes to no embedding service, and the store's own usage
  telemetry is off.
- All data in this repository is synthetic.

---

## Running it

**Requirements** · Python 3.11, an OpenAI key and an Anthropic key (`ANTHROPIC_API_KEY` or
`CLAUDE_API_KEY`). The three run endpoints check for configured keys before starting.
The grouping-only endpoint needs no model credentials.

```bash
git clone https://github.com/soominmyung/purchasing-ai-suite.git
cd purchasing-ai-suite
pip install -r requirements.txt
cp .env.example .env        # set OPENAI_API_KEY, ANTHROPIC_API_KEY, API_ACCESS_TOKEN
uvicorn main:app --reload   # API docs at http://localhost:8000/docs
```

Tracing to LangSmith is on in `.env.example`; set `LANGCHAIN_TRACING_V2=false` to run without it. On
synthetic data, `LANGSMITH_HIDE_CONTENT=false` shows the prompt and response text in the traces.

**Access.** Requests carry the `X-API-Key` header, checked against `API_ACCESS_TOKEN`; with no token
set, every request passes, so set one wherever others can reach the API. The calls that run the
models are also limited per client address per day (`RATE_LIMIT_PER_DAY`, default 5, counted in
memory); behind a proxy, `TRUST_FORWARDED_FOR=true` counts each user rather than the proxy.

Or with Docker: `docker build -t purchasing-ai .` then `docker run -p 8080:8080 --env-file .env purchasing-ai`.

**History documents.** Upload PDFs to `POST /api/ingest/history` (or a ZIP to `/api/ingest/history/zip`).
Each document starts with header lines that say what it is about: `Supplier:`, `Item:`,
`ItemCode:`, `Date:`. A supplier only means the whole supplier; supplier and item, that item from
that supplier. So a supplier's analysis gets its own documents, never a document naming another
supplier, even about the same item. Names and codes match whatever their capitals, spacing and
punctuation (`Sandori Foods` and `SANDORI-FOODS` are one supplier). The date is read in the usual
written forms (`2025-04-05`, `5 April 2025`, `5 Apr 2025`, `April 5, 2025`, `05/04/2025`,
`2025.04.05`); figures alone are read day first, as in the UK. On the company server, a shared
folder is kept in sync instead (`/api/ingest/history/folder`), indexing whole PDF text and header
metadata regardless of subfolder layout and updating only new, changed or deleted files via SHA-256
hash comparison, with every run recorded in `history_sync_<year>.csv`
(`python scripts/sync_history_folder.py --root <folder> --api <service>/api/ingest`, scheduled
nightly at 23:00).

**Stock CSV.** Upload to `POST /api/run` (or `/api/run/stream` for progress events), with the `X-API-Key`
header:

```
SnapshotDate,2025-04-05

ItemCode,ItemName,SupplierName,AvailableStock,WksToOOS
100000,ItemA,SupplierA,100,25
```

- `AvailableStock`: on hand + on order − committed (SAP Business One `OITW`).
- `WksToOOS`: available stock ÷ average weekly sales over the previous four months.
- The snapshot date comes from the `SnapshotDate` line, or else from a DDMMYY date in the file name
  (`Urgent_Stock_050425.csv`). A snapshot more than three days old is refused
  (`max_snapshot_age_days`), counted from the actual date of the run. The example case's snapshot is
  from 2025: `scripts/run_dev_case.py` runs it as of the date in the case file, and to upload it
  through the API, set `RUN_DATE=2025-04-06`.

A case with a stock CSV and history documents is in
[`dev/cases/sandori_foods.json`](dev/cases/sandori_foods.json); `python scripts/run_dev_case.py dev/cases/sandori_foods.json --label "…"`
runs it through the whole pipeline and records it under `dev/runs/`; a recorded run of that case:
[`dev/runs/2026-12-31_113647_sandori-current/`](dev/runs/2026-12-31_113647_sandori-current/).

**Tests.** Install with `pip install -r requirements-dev.txt`, then run `python -m pytest`.
The suite runs offline and reports the current count. It covers the
figures code works out from the stock CSV, the code checks (a fault planted for each of C1 to C10),
history retrieval, the shared-folder sync and its log, the check on the supplier email, the values
code puts into the three documents, the layout of the purchase request and of the tables in the Word files, several suppliers run at once, and the
run from CSV to the documents returned ([`tests/`](tests/)).

**Main settings** (`config.py`, overridable by environment variables): `judge_model`,
`judge_effort`, `analysis_rewrites`, `approval_rewrites`, `history_window_months`, `history_docs_per_scope`,
`langsmith_hide_content`, `deliver_evaluation_report`. Agent models and efforts are in
`services/agents.py` (`AGENT_MODELS`, `AGENT_EFFORT`); every run records them with one entry per
agent, the three judges included.

---

## Repository

| Path | Contents |
|---|---|
| `main.py`, `config.py`, `schemas.py` | FastAPI app, settings, request and response models |
| `routers/` | API: `pipeline` (run), `ingest` (history documents), `output` (downloads) |
| `services/` | `agents` (LangGraph graph and agents), `quality_checks` (code checks and judge), `documents` (document assembly), `item_grouping` (risk, dates, quantities), `vector_store` and `history_folder` (history store and shared-folder sync), `run_record`, `security` |
| `utils/` | CSV parsing and validation, PDF reading, Word output |
| `prompts/` | The prompts in use; each run record stores a SHA-256 of every prompt as loaded and a short hash of the whole set (`prompt_version`), and development runs keep the full text |
| `scripts/` | `run_dev_case` (one case through the whole pipeline, recorded) and `sync_history_folder` (keeps the history store in step with the shared folder) |
| `tests/` | Tests of everything code does around the models: figures, code checks, history retrieval, the sync, the API |
| `dev/` | A worked example: one case and its recorded run |
| `docs/` | Portfolios in English and Korean, retrieval, quality checks, model selection, serving and fine-tuning |

## Tech stack

Python · FastAPI · LangGraph · LangSmith · OpenAI and Anthropic APIs · ChromaDB · MCP ·
QLoRA SFT (Unsloth, TRL) · vLLM · Docker · GitHub Actions · GCP Cloud Run
