# Files

Every file in the repository, by folder. The overview of the system is in [`README.md`](README.md).

## Top level

| File | What it is |
|---|---|
| `README.md` | Overview: how a run works, the quality checks, the model choices, self-hosting, how to run it |
| `FILES.md` | This list |
| `main.py` | The FastAPI app: the routers, access control |
| `config.py` | Settings, read from environment variables (`.env`): models, rewrites, history window, LangSmith, run records; sets up tracing as soon as they are read |
| `tracing.py` | LangSmith tracing, the same for the API server and the scripts: with content hidden, the one client every trace goes through hides inputs and outputs, keeps only fixed metadata keys and sends an error as its type and where it was raised |
| `schemas.py` | Request and response models of the API, validated at the API boundary |
| `requirements.txt` | Python dependencies |
| `requirements-dev.txt` | The same, plus pytest for the tests |
| `pytest.ini` | Where the tests are |
| `Dockerfile` | Container image for Cloud Run |
| `.env.example` | The environment variables to set, with placeholders |
| `.gitignore` | Files kept out of the repository: environments, build files, the history store, generated documents, run records |
| `.gitattributes` | Git LFS patterns for large binary files |

## `.github/workflows/`

| File | What it is |
|---|---|
| `deploy.yml` | Builds the image and deploys the public demo to Cloud Run |

## `routers/`: the API

| File | What it is |
|---|---|
| `pipeline.py` | `POST /api/run` and `/api/run/stream`: stock CSV → grouping → analysis → documents; files returned for download or base64-encoded |
| `ingest.py` | History documents in: PDF uploads, a ZIP, or the shared-folder sync |
| `output.py` | Serves the generated Word files saved on the server, for download |
| `__init__.py` | Package marker |

## `services/`: the pipeline

| File | What it is |
|---|---|
| `agents.py` | The LangGraph graph and the agents: analysis, purchase request, supplier email and its check, the judge node, rewrites |
| `arrival_dates.py` | Recognise explicit regular-order dates in single-item stock findings for C10 |
| `quantity_calculation.py` | Exact arithmetic and final rounding for C5 quantity expressions |
| `quality_checks.py` | The checks: code checks C1–C10, the purchase request's P1a–P3, the judge's checks J1a–J8 and E1–E7, their wording and severity |
| `documents.py` | The documents assembled in code from the analysis: report, purchase request, email; figures after a lead-time change; each agent's input |
| `item_grouping.py` | Stock rows grouped by supplier; risk level, gap, latest order and delivery dates, suggested quantity ([`docs/stock_figures.md`](docs/stock_figures.md)) |
| `vector_store.py` | The history store (Chroma, used as a document store with metadata filters): documents kept whole, retrieved by their supplier, item and date headers; no embeddings |
| `history_folder.py` | Keeps the history store in step with a shared folder (new, changed, deleted files) |
| `prompts.py` | Loads the prompts of the version in use and hashes them for the run record |
| `retries.py` | Waits, then calls again, when a model provider's limit per minute is reached or the connection drops |
| `run_record.py` | One JSON record per run (inputs, history used, outputs, checks, times, tokens) and the run and check statistics in CSV |
| `security.py` | API key check and rate limiting |
| `__init__.py` | Package marker |

## `utils/`

| File | What it is |
|---|---|
| `csv_utils.py` | CSV parsing and validation; the snapshot date from the `SnapshotDate` line or the file name |
| `docx_utils.py` | Markdown to Word, with real tables and the red review notes |
| `pdf_utils.py` | Text extraction from PDF history documents |
| `__init__.py` | Package marker |

## `prompts/`: the prompts in use

| File | Used by |
|---|---|
| `analysis.md` | The analysis agent (system prompt): input, stock rules, history rules, output fields and rules, one example |
| `analysis_revision_request.md` | The rewrite of the analysis and of the purchase request: the failed checks sent back |
| `approval_request.md` | The purchase request writer |
| `email_draft.md` | The supplier email writer |
| `email_revision_request.md` | The email rewrite: the reasons of the failed check sent back |
| `email_revision_system_suffix.md` | Added to the email writer's system prompt on a rewrite |

## `docs/`

| File | What it is |
|---|---|
| `Purchasing_AI_Suite_en.pdf` | Portfolio, English (16 pages) |
| `Purchasing_AI_Suite_ko.pdf` | Portfolio, Korean (16 pages) |
| `images/pipeline.png` | The pipeline diagram in the README |
| `images/excerpt_*.png` | Excerpts of the three Sandori documents shown in both portfolios |
| `design_decisions.md` | Nine design decisions, including conditional quantities, approval limits and a reproducible lead-time example (English and Korean) |
| `eval_rubric.md` | The seven criteria the 35 checks test, what each check needs to pass, severity, what happens on a failure |
| `pipeline_io_and_checks.md` | Model input and response examples, and the prompt and code safeguards behind all 35 checks (Korean) |
| `purchase_request_review_2026-12-28.md` | Purchase request sources, inventory, validation changes and judge comparison (Korean) |
| `purchase_request_writer_2026-12-30.md` | Four purchase request writers, repeat runs and checks against the source documents (Korean) |
| `model_selection.md` | Current evaluation design, statistical limits, six model choices and an independent pipeline run |
| `model_selection_for_portfolio.md` | Detailed model comparisons, operating costs and independent results (Korean) |
| `stock_figures.md` | How code works out each stock figure from the snapshot date (English and Korean) |
| `history_retrieval.md` | History retrieval as metadata-based RAG: how a document enters the store, which documents an analysis is given, what is not retrieved and where that shows, the sync log (English and Korean) |
| `serving_gemma4_vllm.md` | Gemma 4 12B served with vLLM: bf16 against FP8, memory, throughput, quality |
| `sft_gemma4.md` | Gemma 4 12B fine-tuned with QLoRA SFT: the training data, one example, the result (English and Korean) |

## `scripts/`

| File | What it is |
|---|---|
| `run_dev_case.py` | Runs a development case through the whole pipeline and records it in `dev/runs/` |
| `sync_history_folder.py` | Syncs the history store with the shared folder, and records each run in a CSV for the year, one row per file |

## `tests/`

Run with `python -m pytest`. No model is called, and the history store, the generated files and the
logs go to temporary folders.

| File | What it tests |
|---|---|
| `conftest.py` | Shared set-up: the worked example and its recorded analysis, an empty history store, a stand-in for the judge, a small PDF writer |
| `test_quantity_calculation.py` | Quantity expressions, feedback and report integration |
| `test_stock_figures.py` | Risk level at each boundary, the gap, order and delivery dates, suggested quantity, rows left out, the snapshot date, and every figure again after a proposed lead-time and quantity change |
| `test_code_checks.py` | The recorded analysis passes C1 to C10; a fault planted for each check is caught by it; the evaluation step runs the code checks once and skips the judge when one fails |
| `test_email_checks.py` | The check on the supplier email: what code catches on its own, what the email judge is shown (the requests, the points they were to cover, the items left out), and which of its verdicts send the email back |
| `test_history_retrieval.py` | The header and the date forms, which documents an analysis is given (supplier, period, five per scope), and the note about documents filed under a similar supplier name |
| `test_history_sync.py` | The shared-folder sync and its yearly log: what is added, replaced, removed, failed or not read, and the warnings repeated until corrected |
| `test_purchase_request.py` | The purchase request's Justification set one sentence to a paragraph, in the Markdown and the Word file; where a sentence ends (not after a short form, a decimal point or a date); the Purpose kept as one paragraph; the items requested placed first |
| `test_assembled_documents.py` | What code puts into the three documents: each item's figures in the tables, the findings and documents the numbers lead to, the email's item lines |
| `test_word_tables.py` | Tables in the Word files: as wide as the text on an A4 page, each column's width following what it holds, no date split across lines, a change breaking after its arrow; the approval block high enough to sign in and kept on one page |
| `test_model_preflight.py` | Required credentials for the selected providers before processing starts |
| `test_planning_date.py` | Stock snapshot dates, planning dates and overdue orders |
| `test_retries.py` | Which refusals of a model call are waited out and tried again, and for how long |
| `test_pipeline_api.py` | A run from CSV to the documents returned, in each mode; what is refused; file names; downloads confined to the output folders; the API key; the run date |

## `dev/`: a worked example

| File | What it is |
|---|---|
| `README.md` | The example from input to output: the stock CSV, the three history documents, the drafts written from them, the checks' results, and how to run it |
| `cases/sandori_foods.json` | One supplier's stock CSV and three history documents: a four-week lead-time notice that raises two items' risk, a paperwork hold since fixed that the email may refer to only as the analysis does, and new listings expected to raise one item's sales |

The [Sandori example](dev/runs/2026-12-31_113647_sandori-current/) includes the files below.

| File | What it is |
|---|---|
| `record.json` | The run: settings, models, efforts, the prompt text, the outputs and checks, and each node's time and tokens |
| `analysis_report.md`, `.docx`, `.pdf` | The analysis report |
| `purchase_request.md`, `.docx`, `.pdf` | The purchase request |
| `email_draft.md`, `.docx`, `.pdf` | The supplier email draft |
| `evaluation.md`, `.docx`, `.pdf` | Quality report with the recorded verdicts and reasons |
| `preview_*.png` | Previews from the current example for the README and development guide |

The pipeline writes the `.md` and `.docx` files; each `.pdf` is the Word file exported, to be read in the browser.
