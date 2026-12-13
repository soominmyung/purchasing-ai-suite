# Multi-agent Purchasing AI Suite

A purchasing-decision pipeline: from a stock CSV and the company's supplier and item history
documents, it writes an **analysis report** for the purchasing officer (buyer), a **purchase
request** for the approvers and a **draft email to the supplier**, one set per supplier. Code does the arithmetic,
retrieval and document assembly; LLMs read the history and write; every draft is checked by code
and by an LLM judge before the buyer sees it.

> **Portfolio (9 pages):** [English](docs/Purchasing_AI_Suite_en.pdf) · [Korean](docs/Purchasing_AI_Suite_ko.pdf)
>
> **One run, end to end:** [what went in and what came out](dev/README.md) for one supplier: the stock CSV and three history documents ([case](dev/cases/sandori_foods.json)), and the analysis report, purchase request and supplier email written from them, as PDF, Word and Markdown, with every check's verdict ([run](dev/runs/2026-12-01_192225_sandori-foods-sample/)).

| | |
|---|---|
| Code and LLM roles | Code: risk, order dates and quantities, history retrieval, document assembly. LLM: reading the history, judgements, wording |
| History retrieval | Metadata-based RAG: documents found by their supplier, item and date headers, given to the model whole; no embeddings or similarity search; a document left out is reported, not silently missed (see [History retrieval](#history-retrieval-metadata-based-rag)) |
| Quality checks | 36 checks across the three documents (code and LLM judge); a blocking failure in the analysis, or internal data in the email, is sent back with the reasons to be rewritten (the analysis up to twice for the code checks and twice for the judge's, the email up to twice), and review-only failures are noted in the draft |
| Model choice | Every agent's model and effort chosen on the same inputs, scored by the checks, with every output reviewed and the final candidates' outputs read side by side (see [Model choice](#model-choice)) |
| Time and cost | About 95 s and $0.05 for one supplier (five items), all checks included: 84–106 s in 13 runs with no rewrite; one analysis rewrite takes it to about 155 s and $0.09 |

---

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

**Out.** Three Word drafts for the buyer, 83.8 seconds later: the analysis report, the purchase
request for the approvers and the email to the supplier. Each picture opens the whole document.

<p>
<a href="dev/runs/2026-12-01_192225_sandori-foods-sample/analysis_report.pdf"><img src="docs/images/example_analysis_report.png" width="32%" alt="First page of the analysis report: summary and the item table with the changed lead times, risk levels and order dates highlighted"></a>
<a href="dev/runs/2026-12-01_192225_sandori-foods-sample/purchase_request.pdf"><img src="docs/images/example_purchase_request.png" width="32%" alt="First page of the purchase request: the note for the buyer with the open questions and recommended actions, above the request itself"></a>
<a href="dev/runs/2026-12-01_192225_sandori-foods-sample/email_draft.pdf"><img src="docs/images/example_supplier_email.png" width="32%" alt="The supplier email draft: items, quantities, requested delivery dates and the questions"></a>
</p>

The lead-time notice became 22 weeks instead of 18 for all five items, which code recalculated
into two Critical items and earlier order dates; the listings became a larger quantity for one
item (2,600 to 3,250); the paperwork hold, which the supplier reports fixed, became a question for
the supplier about the checks now in place for this order. The history documents in full, every output and
the checks' verdicts: [`dev/README.md`](dev/README.md).

---

## How a run works

<img src="docs/images/pipeline.png" width="100%" alt="The pipeline from the stock CSV to the buyer's drafts: input and retrieval, analysis with code and judge checks and rewrites, documents written and checked in parallel, and the output with run records">

1. **Input.** The buyer exports the stock position from an SAP Business One user query as a CSV and
   uploads it. The pipeline validates every row and groups the items by supplier, since ordering,
   negotiation and enquiries all happen per supplier.
2. **Figures in code.** Risk level from weeks to stockout against the 18-week lead time, latest
   order and delivery dates, and the suggested quantity (26 weeks of sales after arrival), all
   counted from the snapshot date ([`docs/stock_figures.md`](docs/stock_figures.md)).
3. **History in code.** The documents of the 12 months before the snapshot for this supplier,
   matched on their headers (`Supplier:` required; optional `Item:`/`ItemCode:`), the latest five
   in each scope: about the supplier (supplier-wide or its other items), and for each item in the
   order.
4. **Analysis (LLM).** `gpt-6.1-sol` states the facts in the history, each citing its document, and
   proposes lead-time or quantity changes, questions for the supplier and actions, each citing the
   facts it rests on. Code recalculates every figure after a proposed change.
5. **Checks.** Code checks first; then the judge (`claude-haiku-5-5`). A blocking failure sends the
   analysis back with the reasons: up to two rewrites for the code checks and two for the judge's,
   so that rewrites spent on a code check leave what the judge finds its chance to be corrected.
   If it still fails, the attempt with the fewest blocking failures is used and re-checked.
6. **Documents.** The analysis report is assembled in code. If anything needs ordering, two
   branches then run side by side, each a graph of its own so that neither waits for the other: the
   purchase request (`gpt-6.1-sol`) and its check, and the supplier email (`gpt-6.1-sol`) and its
   check. The email is built from the analysis and code's figures, not from the
   purchase request. Each agent gets only what it needs: the email input leaves out the stock and
   risk fields and the questions marked internal.
7. **Document checks.** The purchase request is checked for added or altered facts; the email is
   checked in code and then by its judge in one call: for anything internal, for anything said
   about the supplier's past that the analysis's questions do not say, and for items outside the
   order (blocking, rewritten up to twice), and for coverage and tone (warnings).
8. **Output.** Word drafts for the buyer, each with a note at the top listing what is unresolved.
   The quality-check document and the run record stay on the server for the operator.

### Evidence trail

Source documents are numbered `[1], [2]…`; each fact cites its documents and is numbered
`[F1], [F2]…`; each proposed change, question and action cites the facts behind it. Facts drawn
from the stock figures carry no document number and are listed apart. Code checks that every
citation resolves; the judge checks that each one supports what rests on it.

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
| Analysis | C1–C10 (format, items, figures, citations, recalculated dates) and J1a–J8 (history stated, not distorted, applied to the right supplier and item; changes justified and sized; supplier questions free of internal data) | Code, LLM judge | Blocking: rewrite (up to 2 for code, 2 for judge). Warnings: note in the draft |
| Purchase request | P1a–c (nothing added, figures as given, meaning kept), P2 (length), P3 (citations) | LLM judge, code | Note in the draft |
| Supplier email | E1–E3 (no internal data; nothing said about the supplier's past beyond what the questions passed on say; no item outside the order) | Code, LLM judge | Rewrite (up to 2), then note |
| | E4–E7 (every point asked, no repeat, earliest dispatch asked, tone of a request, without blame) | LLM judge, in the same call | Note in the draft |

Definitions: [`docs/eval_rubric.md`](docs/eval_rubric.md) · Model I/O examples and safeguards (Korean): [`docs/pipeline_io_and_checks.md`](docs/pipeline_io_and_checks.md).

**The judge was validated before use:**
on samples with a planted fault, each judged three times, it caught 92.7% of the analysis faults
(41 samples) and every purchase-request fault (8 samples), with 4.7% and 0% of verdicts changing
between runs. Against manual scores of six other outputs it failed 2.3% of the analysis verdicts a
person had passed and 31.4% of the purchase-request ones: those were stricter readings of wording
(the "only" in "only 5 weeks to stockout" taken as a judgement), and the purchase-request checks
are warnings shown to the buyer, where a missed error costs more than a second look.

---

## Model choice

The models that write (analysis, purchase request, supplier email) were chosen in the same order.
The candidates were run on the same inputs and scored by the checks above, with every output
reviewed one by one. Those that could not do the work were ruled out. The outputs of the candidates
left were then read side by side, and the choice made on their quality, together with time and
cost. The two judges were chosen on drafts whose faults are known, by the faults they catch and the
sound drafts they fail.

Each step was run on the inputs its question needs. For the writers of the purchase request and the
email, where settings differ in how often they slip, that is 25 inputs per setting: two settings
that differ by about six outputs or more are told apart on the counts alone, and the candidates
ruled out differed by that much or more, so the comparison was not enlarged further. For the
analysis model the three steps are set out [below the table](#the-analysis-model-three-steps).

| Agent | Chosen | Compared with | Tested on | What it showed |
|---|---|---|---|---|
| Analysis | `gpt-6.1-sol`, medium effort | `claude-sonnet-5-5`, `gpt-6-luna`, `gpt-4o`, Gemini Flash (7 models, 9 settings) | Candidates: two test cases with a known right answer, 2–4 runs per setting. Chosen model: the 25 evaluation cases | Three ruled out on the test cases: wrong figures after a lead-time change, calls over the time limit, calls refused. The three left had every figure right in every run, so their outputs were read side by side: Sol's actions say what to secure and by when, as dates, at a lower cost than Sonnet. On the 25 evaluation cases its first answer passed every blocking check in 24 |
| Judge | `claude-haiku-5-5`, high effort | Haiku medium, `gpt-6-luna`, Gemini Flash-Lite | 51 samples (49 with a fault), each judged 3 times; 89 hand-scored verdicts on 6 other outputs | The only setting meeting both pre-set thresholds (faults caught at least 90%, verdicts changing between runs at most 5%) on both documents: 92.7% and 4.7% on the analysis, 100% and 0% on the purchase request |
| Purchase request | `gpt-6.1-sol`, low effort | `gpt-5.4-mini`, `gpt-4o`, `gpt-6-luna` at several efforts | 25 inputs per setting, every output reviewed | `gpt-5.4-mini` and `gpt-4o` ruled out: 18 and 22 of 25 outputs with an issue, against 7 and 2 for `gpt-6.1-sol` in the same round. In the final round low and medium effort had 1 and 0; with comparable quality on direct review, low was chosen as faster and cheaper |
| Supplier email | `gpt-6.1-sol`, low effort | `gpt-5.4-mini`, `gpt-6-luna` at several efforts | 25 inputs per setting, every output reviewed | Compared on keeping to the prompt: its rules on wording for the supplier, and no internal information. No setting exposed internal information. `gpt-5.4-mini` ruled out: 6–7 of 25 emails broke a wording rule, against 0. `gpt-6-luna` had 0–3 on review (1–4 by the judge); only `gpt-6.1-sol` passed all 25 on both |
| Email judge | `claude-haiku-5-5`, medium effort | `gpt-4o-mini`, Haiku low and high | 13 real and 64 planted faults; 162 clean emails | Clean emails failed: 8 of 162 (4.9%), against 55 (34%) for `gpt-4o-mini`; all 13 real faults caught |

### The analysis model: three steps

1. **Ruling out: can the model do the work at all?** Two test cases written so that the right
   answer is known. In one the history calls for a longer lead time for every item, so each item's
   risk level, gap and latest order date have to be worked out again; in the other it does not (a
   hold the supplier reports fixed), so the lead time has to be left as it is. Three were ruled out
   here: `gpt-4o` for wrong figures after the lead-time change (7–8 of them in every run, found by
   the code checks), `gpt-6-luna` at high effort for calls over the 60-second limit, and Gemini
   Flash for calls the provider refused.
2. **Reading the candidates left: whose analysis is the most use to the buyer?** `gpt-6.1-sol`,
   `claude-sonnet-5-5` and `gpt-6-luna`, each at medium effort, had every figure right in every
   run, so the counts no longer told them apart. Their outputs were read side by side for what the analysis is for: the questions
   and actions it draws from the history. Sol's actions say what to secure and by when, as dates
   ("arriving by 28 June 2025"). Luna's stayed general ("Confirm the revised lead time and delivery
   dates …"). Sonnet asked the broadest questions, at 1.3–1.6 times Sol's cost (at high effort it
   did no better than at medium, and was slower and dearer), and it is of the judge's model family,
   which would leave the analysis judged by a model of its own family.
3. **Checking the choice: does it hold in the other situations the pipeline meets?** The chosen
   model was run on the 25 evaluation cases (no history, a supplier incident, an item incident, a
   document whose subject is ambiguous, missing values and others): its first answer passed every
   blocking check in 24.

---

## Self-hosting: measured, not adopted

Gemma 4 12B was served with vLLM on one RTX 5090 and fine-tuned with QLoRA SFT
([`docs/serving_gemma4_vllm.md`](docs/serving_gemma4_vllm.md),
[`docs/sft_gemma4.md`](docs/sft_gemma4.md): the training data and what one example is):

- **Serving is feasible:** in FP8 it takes 13.3 GiB (fits one L4), with 1.50–1.84× the throughput of
  bf16 across 1 to 16 concurrent requests, and a quality difference within run-to-run variation.
- **The model is not good enough:** on the 25 evaluation cases the untuned model passed every
  blocking check in 14, against 24 for `gpt-6.1-sol`; every fine-tuned adapter did worse (3–10).
  Production stays on `gpt-6.1-sol`.

---

## MCP servers: built, not used in the pipeline

Two MCP servers were built and tested: one for the history retrieval, one for the stock
figures, each a thin layer over the pipeline's own code. The pipeline does not call them. With a
tool, the model decides what is looked up, and a lookup it leaves out leaves no trace; here code
fixes the order of retrieval and calculation, so no history is skipped.

---

## Data protection

- The email input leaves out the stock and risk fields and the questions marked internal; the
  supplier questions it carries were checked for internal data in the analysis (J5), and the email
  itself is checked again before it goes out (E1–E3).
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

**Requirements:** Python 3.11, an OpenAI key, an Anthropic key (the judges).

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
[`dev/runs/2026-12-01_192225_sandori-foods-sample/`](dev/runs/2026-12-01_192225_sandori-foods-sample/).

**Tests.** `pip install -r requirements-dev.txt`, then `python -m pytest`: about 180 tests in under
twenty seconds, with no model call and nothing written outside temporary folders. They cover the
figures code works out from the stock CSV, the code checks (a fault planted for each of C1 to C10),
history retrieval, the shared-folder sync and its log, the check on the supplier email, the layout
of the purchase request and of the tables in the Word files, and the run from CSV to the documents
returned
([`tests/`](tests/)).

**Main settings** (`config.py`, overridable by environment variables): `judge_model`,
`judge_effort`, `analysis_rewrites`, `history_window_months`, `history_docs_per_scope`,
`langsmith_hide_content`, `deliver_evaluation_report`. Agent models and efforts are in
`services/agents.py` (`AGENT_MODELS`, `AGENT_EFFORT`); every run records them with one entry per
agent, the three judges included.

---

## Repository

Every file, folder by folder: [`FILES.md`](FILES.md).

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
| `docs/` | Quality checks, stock figures, history retrieval, model input and output examples, serving and fine-tuning measurements, portfolio (English and Korean PDFs) |

## Tech stack

Python · FastAPI · LangGraph · LangSmith · OpenAI and Anthropic APIs · ChromaDB · MCP ·
QLoRA SFT (Unsloth, TRL) · vLLM · Docker · GitHub Actions · GCP Cloud Run
