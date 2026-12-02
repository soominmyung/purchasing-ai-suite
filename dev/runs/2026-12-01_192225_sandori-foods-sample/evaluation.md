# Analysis Quality Check

**Supplier:** Sandori Foods  
**Run id:** 2026-12-01_192225_sandori-foods-sample  
**Snapshot date:** 2025-04-05  
**Result:** Ready: all 16 blocking checks passed; no warnings.  
**Checked by:** code, and `claude-haiku-5-5` (effort high) for the judgement checks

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
| Summary names every Critical item (C7) | warning | Pass | names every Critical item |
| Summary within about 100 words (C8) | warning | Pass | 82 words |
| Arrows in the text match the proposed changes (C9) | blocking | Pass | every arrow matches a change |
| Figures after the lead-time changes follow the rules (C10) | blocking | Pass | the figures follow the rules |
| History statements found in the documents (J1a) | blocking | Pass | Findings 1, 2 and 3 restate documents 1, 2 and 3 (four-week refit extension from 1 April to end of 2025; three-week November 2024 hold with revised paperwork checks; 25% seaweed uplift from week of 22 September 2025) without invented history. |
| History not distorted (J1b) | blocking | Pass | Finding 1 says lead times 'four weeks longer' and 'expected to last until the end of 2025', matching document 1. Finding 2 says 'held for three weeks' and 'updated its export paperwork checks', matching document 2. Finding 3 says 'forecasts weekly UK sales 25% above the current level', matching document 3. |
| History not attributed to what it does not name (J1c) | blocking | Pass | Finding 1 and 2 have items [] and cite supplier-wide documents 1 and 2. Finding 3 cites item 610003 for the seaweed-only document 3. The lead time change covers all items because document 1 is supplier-wide. |
| No question presumes a problem the data does not show (J2c) | warning | Pass | Question 3 asks about the November documentation hold, which document 2 does describe. Question 1 asks what expedited or partial delivery the supplier can offer, and question 2 checks the forecast uplift; neither presumes an unshown problem. |
| Stock figures quoted match the input (J4) | blocking | Pass | Finding 4: 10 weeks to stockout, 22-week lead time, 12-week gap, PO 5 April, delivery 14 June, all match item 610001 after changes. Finding 5: 20 weeks, 22, two-week gap, 5 April, 23 August match 610002. Finding 6: 24 weeks, 22, no gap, 19 April, 20 September match 610003. Summary and actions quote 12 and two-week gaps, 17 May and 18 October PO dates, and 3,250 units, all matching after-change figures. |
| Each proposed change goes the way its findings point (J3a) | blocking | Pass | supplier_lead_time and lead_time_changes move 18 to 22 weeks, the four-week extension in document 1. Quantity change raises 610003 from 2600 to 3250 (factor 1.25), citing finding 3's 25% uplift for stock arriving from mid-September, which the 20 September arrival falls after. |
| Each proposed change is the size its findings support (J3b) | blocking | Pass | The four-week extension matches document 1 exactly and is not stacked with the expired-style documentation hold, which is excluded with a stated reason. The 1.25 factor matches the 25% forecast, and the reason explicitly flags the assumption that the whole order serves the higher-demand period and asks for confirmation. |
| No item the same reason applies to is left out (J3c) | blocking | Pass | All five items (610001 to 610005) receive the 22-week lead time, the same supplier-wide reason applies to each, and none stays at 18 weeks. Only 610003 has a quantity change, and that is the only item cited in finding 3. |
| Questions marked for the supplier reveal nothing internal (J5) | blocking | Pass | Question 1 (supplier) asks what expedited or partial deliveries the supplier can offer by 14 June and 23 August, with no stock levels or weeks to stockout. Question 3 (supplier) asks about the packaging refit and export checks. Neither reveals internal stock, budget or plans. |
| Each question and action follows from its findings (J6) | warning | Pass | Question 1 cites findings 1, 4, 5 for expedited supply on the two Critical items with gaps. Question 2 cites finding 3 for the seaweed uplift. Question 3 cites findings 1, 2. Actions cite the matching findings, e.g. the seaweed order cites findings 3 and 6, and the supplier action cites findings 1 and 2 for paperwork checks. |
| Findings state facts only (J8) | warning | Pass | Finding 1 and 2 state the document facts. Finding 3 states sales figures excluding the listings and Sales' request. Findings 4 to 6 state the stock figures (weeks to stockout, gaps, dates) with no assessment of what they mean for the order. |
| Supplier problem raised as a question (J2a) | warning | Pass | Document 1 (refit lead time extension) is addressed by question 3 on committed delivery dates and by question 1. Document 2 (November documentation hold) is addressed by question 3 on export health-certificate checks. |
| Item problem raised as a question (J2b) | warning | Pass | Document 3 (seaweed listings and 25% uplift) is an item-specific demand change that matters for ordering, and question 2 asks internally whether the suggested seaweed quantity covers the listings. |

## Purchase Request Text

**Result:** Ready: all 1 blocking checks passed; no warnings.

| Check | Severity | Result | Reason |
| --- | --- | --- | --- |
| Purchase request adds nothing to its input (P1a) | warning | Pass | Every date, quantity and lead-time change in the justification matches the input (for example 'moving those for Sandori Gochujang 1kg from 19 April 2025 to 5 April 2025' and 'Sandori Sesame Oil 320ml from 14 June 2025 to 17 May 2025'). The conditional Seaweed increase and the export-paperwork checks are the input's own actions, and no new assessment is added. |
| Purchase request quotes figures as given (P1b) | warning | Pass | Figures are quoted as given: '10 weeks to stockout and a 12-week gap', '25% above the current level', 'two-week gap', '1300 units', '2600 units', '3250 units'. No word judges a figure. |
| Purchase request keeps the input's meaning (P1c) | warning | Pass | Paraphrases keep the input's meaning, for example 'four-week lead-time extension' for 'four weeks longer', 'three-week shipment hold' for 'shipments were held for three weeks', and 'Sales has requested higher stock planning' for 'stock arriving from mid-September 2025 be planned at the higher level'. |
| Purchase request paragraphs within length (P2) | warning | Pass | within length |
| Purchase request cites only documents given (P3) | blocking | Pass | all cited documents given |

## Supplier Email

**Exposure check (E1-E3, the validator):** passed (1 draft).  
**Other checks (warnings):** 0 of 4 not passed.

| Check | Severity | Result | Reason |
| --- | --- | --- | --- |
| Email covers every point to clarify (E4) | warning | Pass | Point 1 (expedited or partial deliveries for Pork Dumpling and Gochujang by their dates) is covered by 'what expedited or partial deliveries can you offer by the respective requested delivery dates'. Point 2 (packaging refit and November health-certificate hold) is covered by 'how the packaging refit will affect the committed delivery dates for the items listed above' and 'what export health-certificate checks are now in place... to prevent a repeat of the November documentation hold'. Dried Kelp is correctly omitted. |
| Email asks no question twice (E5) | warning | Pass | The four questions are distinct: availability, lead times and commercial terms; expedited or partial deliveries; packaging refit effect on dates; export health-certificate checks. None is repeated. |
| Email asks the earliest dispatch where needed (E6) | warning | Pass | ask_earliest_dispatch lists Pork Dumpling and Gochujang. The requests ask 'what expedited or partial deliveries can you offer by the respective requested delivery dates' for both items. |
| Email promises no order and reads as a request (E7) | warning | Pass | No purchase order is promised. The items are referred to by 'the items listed above' and by the two named items used in point 1 as written. The text uses flowing, polite sentences ('Could you please confirm...'). The November hold is referenced as a past event leading to a question about this order, with no blame or condition. |
