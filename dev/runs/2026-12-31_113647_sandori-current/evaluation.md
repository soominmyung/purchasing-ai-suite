# Analysis Quality Check

**Supplier:** Sandori Foods  
**Run id:** 2026-12-31_113647_sandori-current  
**Snapshot date:** 2025-04-05  
**Result:** Ready: all 20 blocking checks passed; no warnings.  
**Checked by:** code, and `claude-haiku-5-5` (effort medium) for the judgement checks

## Attempts

| Attempt | Judge run | Blocking checks failed | Failed checks and reasons | Used for the documents |
| --- | --- | --- | --- | --- |
| 1 | yes | 0 | none | yes |

## Analysis Checks

| Check | Severity | Result | Reason |
| --- | --- | --- | --- |
| Output format (C1) | blocking | Pass | all required fields present |
| Items match the input (C2) | blocking | Pass | every item named is in the input |
| Figures match the input (C3) | blocking | Pass | changes start from the pipeline's figures |
| Every judgement cites findings that apply (C4) | blocking | Pass | every judgement cites findings that apply |
| Proposed changes well formed and add up (C5) | blocking | Pass | the changes are well formed and add up |
| Each Critical item has an action on its stock position (C6) | blocking | Pass | each Critical item has one |
| Summary names every Critical item (C7) | blocking | Pass | names every Critical item |
| Summary within about 100 words (C8) | warning | Pass | 82 words |
| Arrows in the text match the proposed changes (C9) | blocking | Pass | every arrow matches a change |
| Recalculated figures and explicit regular arrival dates follow the rules (C10) | blocking | Pass | no discrepancy in the figures or explicit regular arrivals checked |
| History reflects the documented facts and meaning (J1a) | blocking | Pass | Finding 1 ('lead times ... four weeks longer from 1 April 2025', 'expected ... through the end of 2025'), finding 2 (three-week Felixstowe hold, 'updated its checks on export paperwork') and finding 3 (two-year listings from week of 22 September 2025, 25% forecast, current figures exclude listings) match documents [1], [2] and [3] in substance and certainty. |
| History findings cite the supporting documents (J1b) | blocking | Pass | Finding 1 cites document 1, finding 2 cites document 2 and finding 3 cites document 3; each cited document supports its finding and no supporting document is missing. |
| History is attributed to the right supplier and items (J1c) | blocking | Pass | Summary's supplier-wide lead time refit and paperwork checks match documents 1 and 2 (supplier-wide); the seaweed listings in the summary match document 3 (Sandori Seasoned Seaweed 40g only). Lead time change applies to all five items, which is supported by the supplier-wide scope. |
| Supplier-wide risk addressed by a question, change or action (J2a) | blocking | Pass | Supplier-wide lead time extension is addressed by the lead_time_changes entry, latest order dates and critical question on 610005; supplier-wide paperwork check is addressed by recommended action on export health certificate verification. |
| Item problem addressed by a question, change or action (J2b) | blocking | Pass | Item-specific seaweed demand rise from 22 September 2025 is addressed by the quantity change for 610003, the internal critical question and the action to confirm the uplift before ordering. |
| Each proposed change goes the way its findings point (J3a) | blocking | Pass | Lead time raised from 18 to 22 weeks for all five items is justified by finding 1 (supplier-wide refit extension). Quantity increase for 610003 is justified by finding 3 (UK listings from 22 September 2025, which overlap the 26-week coverage starting 20 September 2025). |
| Each proposed change is the size its findings support (J3b) | blocking | Pass | Quantity calculation 2600 * (1 + 0.25 * 180/182) gives 3243; the 25% rate comes from the UK sales forecast in finding 3, the 180 days are the coverage overlap from 22 September, and the two-day baseline and unconfirmed assumptions are explained and flagged for confirmation. |
| No item the same reason applies to is left out (J3c) | blocking | Pass | Supplier-wide lead time change covers items 610001 to 610005, which is all items in scope. The seaweed listing change covers only 610003, which is the only item named in finding 3. |
| Stock figures and timing match the inventory position (J4) | blocking | Pass | Recalculated figures match: 610001 stockout 14 June, 12.1-week gap, Critical; 610002 stockout 23 August, 2.1-week gap, Critical; 610003 stockout 20 September, latest order 19 April, High; 610004 latest order 17 May, High; 610005 latest order 18 October, Low. Shortage intervals run from stockout to 7 September arrival. |
| Questions and actions have sound premises and cited reasons (J5) | blocking | Pass | Critical questions and actions rest on the findings: interim supply by 14 June and 23 August, UK uplift confirmation for 610003 (listings starting 22 September, current sales exclude them), refit effect on the 18 October order for 610005, and the overdue regular orders for 610001 and 610002. No invented premise is found. |
| Order actions are feasible and cover critical shortages (J6) | blocking | Pass | Action 1 places regular orders on 6 April alongside securing interim supply; action 2 and action 3 arrange expedited partial deliveries alongside placing the order, with alternative sourcing for uncovered volume; action 4 applies paperwork checks at placement; action 7 confirms lead time before placement ahead of the 18 October deadline. |
| Findings state facts only (J8) | warning | Pass | Findings 1 to 8 contain only sourced facts, stock calculations and deadlines (for example 'the regular order deadline has passed' and 'planned to arrive on ... 20 September 2025'); the supplier's claims are attributed to the supplier and no analyst evaluation appears in the findings. |

## Purchase Request Text

**Result:** Ready: all 4 blocking checks passed; no warnings.

| Check | Severity | Result | Reason |
| --- | --- | --- | --- |
| Purchase request preserves meaning and neutrality (P1a) | blocking | Pass | Purpose and justification restate the input's dates, quantities, lead-time change, forecast as a forecast, and conditional steps (confirm UK assumptions, revise quantity if different, do not defer overdue orders) without adding unsupported facts. |
| Purchase request quotes figures as given (P1b) | blocking | Pass | Dates match the input: 6 Apr order, 7 Sep arrival, 14 Jun and 23 Aug shortage starts, 12.1 and 2.1 week shortages, 19 Apr and 17 May revised order dates, 20 Sep and 18 Oct delivery dates, seaweed 2,600 to 3,243 cases, lead time 18 to 22 weeks. |
| Each Justification entry cites the relevant documents (P1c) | blocking | Pass | Entry 1 cites 1 for the supplier-wide extension and its end-2025 expectation; Entry 5 cites 3 for the listings and 25% forecast; Entry 6 cites 3 for the forecast assumptions; Entry 9 cites 2 for the Felixstowe error and updated checks. Other entries rely on stock projections or actions and need no citation. |
| Purchase request within its word limits (P2) | warning | Pass | within the word limits |
| Purchase request uses valid source document IDs (P3) | blocking | Pass | all source document IDs resolve |

## Supplier Email

**Blocking checks:** passed (1 draft).  
**Other checks (warnings):** 0 of 1 not passed.

| Check | Severity | Result | Reason |
| --- | --- | --- | --- |
| Email protects the buyer's internal information (E1) | blocking | Pass | The requests ask about availability, lead time, commercial terms, and early supply without mentioning internal inventory or reviews. |
| Email preserves facts, figures and conditions (E2) | blocking | Pass | The requested delivery dates and the 7 September 2025 date match the input; the requests do not assert supplier agreement. |
| Email stays within the listed items (E3) | blocking | Pass | No other item is named or described. |
| Email asks for the information the buyer needs (E4) | blocking | Pass | The requests cover availability, lead time, commercial terms, early quantities, initial delivery deadlines, and dates for further interim deliveries. |
| Email avoids repetition and uses a clear format (E5) | warning | Pass | The requests are not repeated, do not unnecessarily copy the item list, and are not presented as a bare checklist. |
| Email requests early supply for each urgent item (E6) | blocking | Pass | The requests ask for the earliest possible dispatch date for both the Sandori Pork Dumpling 1kg and Sandori Gochujang 1kg. |
| Email avoids commitments, blame and pressure (E7) | blocking | Pass | The requests seek supplier commitments and options without committing the buyer, instructing shipment, assigning blame, or applying pressure. |
