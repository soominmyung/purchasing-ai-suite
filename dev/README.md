# Worked example: Sandori Foods

One supplier, from the stock CSV to the three drafts. The data is synthetic, and the supplier and
item names are invented. The case is [`cases/sandori_foods.json`](cases/sandori_foods.json); the
run shown here is [`runs/2026-12-31_113647_sandori-current/`](runs/2026-12-31_113647_sandori-current/).

## What goes in

### 1. The stock CSV

```csv
SnapshotDate,2025-04-05

ItemCode,ItemName,SupplierName,AvailableStock,WksToOOS
610001,Sandori Pork Dumpling 1kg,Sandori Foods,500,10
610002,Sandori Gochujang 1kg,Sandori Foods,2000,20
610003,Sandori Seasoned Seaweed 40g,Sandori Foods,2400,24
610004,Sandori Sesame Oil 320ml,Sandori Foods,2800,28
610005,Sandori Dried Kelp 500g,Sandori Foods,4500,50
```

The stock snapshot is dated 5 April 2025. For a purchase on 6 April, code calculates risk using the remaining days and an 18-week lead time
([`docs/stock_figures.md`](../docs/stock_figures.md)):

| Item | Weeks to stockout | Risk at 18 weeks |
|---|---|---|
| Sandori Pork Dumpling 1kg | 10 | **Critical** with an 8.1-week gap before regular delivery |
| Sandori Gochujang 1kg | 20 | High |
| Sandori Seasoned Seaweed 40g | 24 | High |
| Sandori Sesame Oil 320ml | 28 | Medium |
| Sandori Dried Kelp 500g | 50 | Low |

### 2. Three history documents

Through the API these are PDFs whose first lines say what each is about (`Supplier:`, `Item:`,
`ItemCode:`, `Date:`); the case file gives the same fields directly.

| # | Date | About | Text |
|---|---|---|---|
| 1 | 2025-03-12 | Sandori Foods, the whole supplier | Sandori Foods announced that from 1 April 2025 lead times for all products are four weeks longer while a main packaging line is refitted; the supplier expects this to last until the end of 2025. |
| 2 | 2024-12-02 | Sandori Foods, the whole supplier | Sandori Foods shipments were held for three weeks in November 2024 after an export health-certificate documentation error at Felixstowe; the supplier says it has since updated how its export paperwork is checked. |
| 3 | 2025-03-20 | Sandori Seasoned Seaweed 40g | Two UK supermarket chains have confirmed two-year listings of Sandori Seasoned Seaweed 40g, starting in the week of 22 September 2025. The UK sales team forecasts weekly UK sales of the item 25% above the current level from that week on. Current sales figures do not include these listings, and Sales has asked for stock arriving from mid-September 2025 to be planned at the higher level. |

## What comes out

<p>
<a href="runs/2026-12-31_113647_sandori-current/analysis_report.pdf"><img src="runs/2026-12-31_113647_sandori-current/preview_analysis_report.png" width="32%" alt="First page of the analysis report: summary and the item table with the changed lead times, risk levels and order dates highlighted"></a>
<a href="runs/2026-12-31_113647_sandori-current/purchase_request.pdf"><img src="runs/2026-12-31_113647_sandori-current/preview_purchase_request.png" width="32%" alt="Purchase request after the removable buyer note, with the revised quantities and dates"></a>
<a href="runs/2026-12-31_113647_sandori-current/email_draft.pdf"><img src="runs/2026-12-31_113647_sandori-current/preview_email_draft.png" width="32%" alt="The supplier email draft: items, quantities, requested delivery dates and the questions"></a>
</p>

| Document | For | To read in the browser | Other formats |
|---|---|---|---|
| Analysis report | The buyer | [PDF](runs/2026-12-31_113647_sandori-current/analysis_report.pdf) (6 pages) | [Word](runs/2026-12-31_113647_sandori-current/analysis_report.docx) · [Markdown](runs/2026-12-31_113647_sandori-current/analysis_report.md) |
| Purchase request | The approvers | [PDF](runs/2026-12-31_113647_sandori-current/purchase_request.pdf) (5 pages) | [Word](runs/2026-12-31_113647_sandori-current/purchase_request.docx) · [Markdown](runs/2026-12-31_113647_sandori-current/purchase_request.md) |
| Supplier email draft | The supplier, after the buyer's review | [PDF](runs/2026-12-31_113647_sandori-current/email_draft.pdf) (1 page) | [Word](runs/2026-12-31_113647_sandori-current/email_draft.docx) · [Markdown](runs/2026-12-31_113647_sandori-current/email_draft.md) |
| Quality checks | The operator | [PDF](runs/2026-12-31_113647_sandori-current/evaluation.pdf) (3 pages) | [Word](runs/2026-12-31_113647_sandori-current/evaluation.docx) · [Markdown](runs/2026-12-31_113647_sandori-current/evaluation.md) |
| Run record | The operator | | [`record.json`](runs/2026-12-31_113647_sandori-current/record.json): models, efforts, the text of every prompt, outputs, checks, each node's time and tokens |

The pipeline writes the Word and Markdown files; the PDFs are the Word files exported, so that they
can be read here. In the Markdown files `==…==` marks a highlighted change and `[[red]]…[[/red]]`
red text.

### What the run did with the input

- **Document 1, the lead-time notice.** The packaging refit adds four weeks to the usual 18.
  Gochujang becomes Critical with a 2.1-week gap. Sesame oil moves from Medium to High.
  The dumpling gap grows from 8.1 to 12.1 weeks. The email asks for interim quantities and dates for both Critical items.
- **Document 2, the paperwork hold.** The supplier reported updating its checks. The analysis
  recommends verifying the export health certificate before dispatch, without adding the past
  three-week delay to every order. The email focuses on supply and commercial terms.
- **Document 3, the new listings.** The regular seaweed shipment is due on 20 September.
  The sales team's projected 25% uplift starts on 22 September, covering 180 of the 182 days.
  The proposed quantity is `ceil(2600 × (1 + 0.25 × 180 / 182)) = 3,243` cases. The buyer is asked to
  confirm the forecast assumptions with Sales.
- **No document about the Critical item itself.** The action for Sandori Pork Dumpling 1kg (order
  now, and secure expedited or partial deliveries) rests on its stock figures and the supplier-wide
  lead-time notice.
- **The Low item.** Sandori Dried Kelp 500g stays Low, so it is in the analysis report only, not
  in the purchase request or the email.

### Checks and time

The analysis, purchase request and email all passed on their first drafts, with no warnings.
The [quality report](runs/2026-12-31_113647_sandori-current/evaluation.md) lists 22 analysis checks, five purchase request checks
and seven email judgements. The remaining check in the [35-check rubric](../docs/eval_rubric.md),
E8, runs in code before the email judge. A successful numeric check has no separate row in the report.

The run took 110.7 seconds. The purchase request and email branches ran in parallel.
This case supplies its three documents directly, so that time excludes history retrieval.

## Running it

`python scripts/run_dev_case.py dev/cases/sandori_foods.json --label "…"` runs the case through
the whole pipeline (or the email agent alone using a saved analysis). The snapshot is from
2025, so the case file also gives the day its run is taken to be made on (`run_date`).

Each run is recorded in `dev/runs/`: what was changed before the run, each agent's model and effort
(the three judges included), settings, the exact text of every prompt used (the judges' system
prompt and checks included), inputs, outputs, node times and checks, with each document as `.md`
and `.docx`.
