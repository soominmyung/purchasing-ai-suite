# Worked example: Sandori Foods

One supplier, from the stock CSV to the three drafts. The data is synthetic, and the supplier and
item names are invented. The case is [`cases/sandori_foods.json`](cases/sandori_foods.json); the
run shown here is [`runs/2026-12-01_192225_sandori-foods-sample/`](runs/2026-12-01_192225_sandori-foods-sample/).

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

Code works out each item's figures from these rows, at the default lead time of 18 weeks
([`docs/stock_figures.md`](../docs/stock_figures.md)):

| Item | Weeks to stockout | Risk at 18 weeks |
|---|---|---|
| Sandori Pork Dumpling 1kg | 10 | **Critical**: stock runs out 8 weeks before a new order can arrive |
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
<a href="runs/2026-12-01_192225_sandori-foods-sample/analysis_report.pdf"><img src="../docs/images/example_analysis_report.png" width="32%" alt="First page of the analysis report: summary and the item table with the changed lead times, risk levels and order dates highlighted"></a>
<a href="runs/2026-12-01_192225_sandori-foods-sample/purchase_request.pdf"><img src="../docs/images/example_purchase_request.png" width="32%" alt="First page of the purchase request: the note for the buyer with the open questions and recommended actions, above the request itself"></a>
<a href="runs/2026-12-01_192225_sandori-foods-sample/email_draft.pdf"><img src="../docs/images/example_supplier_email.png" width="32%" alt="The supplier email draft: items, quantities, requested delivery dates and the questions"></a>
</p>

| Document | For | To read in the browser | Other formats |
|---|---|---|---|
| Analysis report | The buyer | [PDF](runs/2026-12-01_192225_sandori-foods-sample/analysis_report.pdf) (5 pages) | [Word](runs/2026-12-01_192225_sandori-foods-sample/analysis_report.docx) · [Markdown](runs/2026-12-01_192225_sandori-foods-sample/analysis_report.md) |
| Purchase request | The approvers | [PDF](runs/2026-12-01_192225_sandori-foods-sample/purchase_request.pdf) (4 pages) | [Word](runs/2026-12-01_192225_sandori-foods-sample/purchase_request.docx) · [Markdown](runs/2026-12-01_192225_sandori-foods-sample/purchase_request.md) |
| Supplier email draft | The supplier, after the buyer's review | [PDF](runs/2026-12-01_192225_sandori-foods-sample/email_draft.pdf) (1 page) | [Word](runs/2026-12-01_192225_sandori-foods-sample/email_draft.docx) · [Markdown](runs/2026-12-01_192225_sandori-foods-sample/email_draft.md) |
| Quality checks | The operator | [PDF](runs/2026-12-01_192225_sandori-foods-sample/evaluation.pdf) (4 pages) | [Word](runs/2026-12-01_192225_sandori-foods-sample/evaluation.docx) · [Markdown](runs/2026-12-01_192225_sandori-foods-sample/evaluation.md) |
| Run record | The operator | | [`record.json`](runs/2026-12-01_192225_sandori-foods-sample/record.json): models, efforts, the text of every prompt, outputs, checks, each node's time and tokens |

The pipeline writes the Word and Markdown files; the PDFs are the Word files exported, so that they
can be read here. In the Markdown files `==…==` marks a highlighted change and `[[red]]…[[/red]]`
red text.

### What the run did with the input

- **Document 1, the lead-time notice.** The analysis proposed 22 weeks instead of 18 for all five
  items. Code recalculated every figure at 22 weeks: Sandori Gochujang 1kg went from High to
  Critical (a 2-week gap), Sandori Sesame Oil 320ml from Medium to High, the gap for Sandori Pork
  Dumpling 1kg from 8 to 12 weeks, and every order date moved four weeks earlier, so that the
  Gochujang order, like the Pork Dumpling one, is already overdue.
- **Document 2, the paperwork hold.** Not added to the lead time, since the supplier reports the
  cause fixed; raised as a question for the supplier instead. The email puts it as the analysis
  does: "what export health-certificate checks are now in place for this order to prevent a repeat
  of the November documentation hold".
- **Document 3, the new listings.** The quantity for Sandori Seasoned Seaweed 40g goes from 2,600
  to 3,250 (×1.25), with a question for Sales on whether the forecast covers the whole period the
  order is for.
- **No document about the Critical item itself.** The action for Sandori Pork Dumpling 1kg (order
  now, and secure expedited or partial deliveries) rests on its stock figures and the supplier-wide
  lead-time notice.
- **The Low item.** Sandori Dried Kelp 500g stays Low, so it is in the analysis report only, not
  in the purchase request or the email.

### Checks and time

- Analysis: all 16 blocking checks passed on the first answer, with no warning, so there was no
  rewrite.
- Purchase request: its blocking check passed, with no warning.
- Supplier email: the first draft passed its three blocking checks (internal data, what is said
  about the supplier's past, items outside the order), and none of its four review checks failed.
- 83.8 seconds in all: 35.3 s for the analysis, 25.0 s for its checks, then the purchase request
  and the email written and checked side by side.

## Running it

`python scripts/run_dev_case.py dev/cases/sandori_foods.json --label "…"` runs the case through
the whole pipeline (or the email agent alone on an earlier run's analysis). The snapshot is from
2025, so the case file also gives the day its run is taken to be made on (`run_date`).

Each run is recorded in `dev/runs/`: what was changed before the run, each agent's model and effort
(the three judges included), settings, the exact text of every prompt used (the judges' system
prompt and checks included), inputs, outputs, node times and checks, with each document as `.md`
and `.docx`. One run is committed as a sample: `runs/2026-12-01_192225_sandori-foods-sample/`.

What the case exercises: a supplier-wide notice of lead times four weeks longer, which raises two
items' risk and brings every order date forward; a hold over export paperwork that the supplier
says it has fixed, which the analysis asks about and the supplier email may refer to only as the
analysis does; supermarket listings that start when one item's order arrives, forecast to raise its UK
sales by 25% and not yet in the sales figures, which supports a larger order quantity; no document
about the Critical item itself, so its action rests on its stock figures; one item that stays Low and
is left out of the purchase request and the email.
