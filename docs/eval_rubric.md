# Quality checks

Every draft the pipeline writes is checked before the buyer sees it: the analysis, the purchase
request and the supplier email. The 35 checks test the seven criteria below. The definitions are in
`services/quality_checks.py`; the email's check in code is in `check_email` in `services/agents.py`.

See [model inputs and outputs](#model-inputs-and-outputs) for the data each writer and judge receives.

## Why code can check an answer written by a model

The analysis agent does not answer in free text. It fills in a form: a JSON object in which every
statement has its sentence in one field and what the sentence is about in others. A question from
the example run:

```json
{
  "question": "What expedited or partial deliveries can you offer for Sandori Pork Dumpling 1kg by 14 June 2025 and Sandori Gochujang 1kg by 23 August 2025, and what quantities and arrival dates can you commit to?",
  "ask": "supplier",
  "items": ["610001", "610002"],
  "findings": [1, 4, 5]
}
```

| Field | Read by | What is checked |
|---|---|---|
| `question` (the sentence) | Analysis judge (J5) | Whether its premises are sound and the cited findings support asking it. Internal reasons may appear in the buyer's report |
| `ask` | Code | Only supplier questions are considered. Code drops questions linked solely to items outside the enquiry. |
| `items` (item codes) | Code | Each code is in the stock data the run started from |
| `findings` (fact numbers) | Code | Each number is a fact in the same answer, about the same items or the supplier |

The email writer, rewrite step and judge use `planning_date` as today when supplied. The
inventory review stays private. E8 excludes this field when checking numeric
tokens, so its digits alone cannot justify figures in the supplier enquiry.

The email writer receives the full text of each selected question, including any
internal reason for asking. E1 checks that the email omits internal information.
E4 checks that the email still asks for the information the buyer needs for this order.

The same holds for the rest of the form. A fact carries the numbers of the documents it comes
from, or a mark that it comes from the stock figures. A proposed change carries its old and new
value. The figures after a change are given as values, which code works out again by its own
rules and compares one by one.

Code checks references, consistency and arithmetic. C10 also recognises a limited set of
explicit order and regular arrival date pairs in stock findings for a single item. Unrecognised
phrasing causes no automatic rejection. J4 reads the whole analysis, including these findings.

From `analysis-v2.4`, each item in the judge input groups `original` figures with the
`proposed` position if the suggested changes are applied. J3 still evaluates those proposals.
`proposed.regular_arrival_date` is the planned order date plus lead time. It can be later than
the date stock runs out. A missing schedule yields no arrival for comparison.

The sentences themselves stay free. An analysis of one order may refer to the supplier's other
items when their history says something about the supplier, and it may reason about what a
document leaves unsaid. The form fixes what has to be exact and leaves the reasoning open.

<a id="conditional-quantities"></a>

### When the requested quantity depends on a condition

A supplier may offer the full quantity of green tea only if the buyer also orders another
product. The quantity can match projected sales while the offer still needs approval.
Read the calculation and the commercial conditions together.

- **Analysis.** C5 checks the arithmetic. J3a and J3b check the demand basis and
  amount. J5 checks assumptions in questions and actions. J6 checks the proposed sequence.
- **Purchase request.** Changing “subject to approval” to “approved” changes the
  meaning even if every number is correct (P1a). Assigning the fallback quantity to
  the wrong item is a numerical error (P1b). A correct citation alone proves neither.
- **Supplier enquiry.** The buyer can ask whether the requested item is available
  on its own. E4 checks coverage of the supplier questions within scope. E1, E3 and E7
  check for internal details, out-of-scope products and purchase commitments respectively.

The [request input test](../tests/test_purchase_request.py) checks that linked facts
survive filtering. The [email tests](../tests/test_email_checks.py) check the supplier
question selection. These checks do not establish that every generated draft retains
all relevant conditions or that an approval has been granted.

## Three terms

- **Fact:** what a history document or the stock figures say. In the answer these are the
  numbered findings.
- **Judgement:** a proposed change to a lead time or a quantity, a question, or a recommended
  action. Each rests on facts.
- **Assumption:** something a judgement relies on that the documents and the figures do not say.

## Shared analysis assumptions

The analysis writer and judge use the same **PURCHASING RULES** section in
[`prompts/analysis.md`](../prompts/analysis.md). The analysis judge reads it before the case
inputs even when history is empty. The run record includes the shared text in both prompts.

- UK sales and planning for delivery to the UK are company context. A specific destination,
  a change in demand or the market of an unspecified forecast still needs evidence.
- The displayed latest order date is floored at the planning date. Quoting that date is valid.
  A due or overdue order has no waiting time. J4 checks the dates and J6 checks the sequence.
- Count the overlap with the 26 weeks from regular arrival. Any permitted pre-arrival margin
  requires an explanation and confirmation. A demand increase ending before arrival cannot
  justify a larger regular order.

## Lead-time decisions

The review helps the buyer identify the
risk, see what remains uncertain and act before the order deadline. The buyer retains authority
to place the order. Evaluate the duration in a notice separately from its applicability to this
order. The default is 18 weeks. No single delay is prescribed when the source leaves its duration open.

| Evidence or proposal | Expected treatment | Checks |
|---|---|---|
| Supplier specifies four extra weeks and this order is in scope | With no other adjustment, the expected lead time is 22 weeks. Check the dates and exceptions that establish coverage. | J1a, J1c, J3a–c for proposals |
| The extension is known but coverage of this order is unclear | A targeted question or action can justify keeping 18 weeks provisionally. Check that it addresses the uncertainty and that the plan meets the order deadline and covers any critical shortage. | J2a/b, J5, J6 |
| Disruption is real, duration unknown | A provisional allowance needs a reason for its size, explicit uncertainty and confirmation. Keeping the baseline can also be defensible if the draft addresses the open risk and protects the order deadline. | J2a/b, J3a–b for proposals, J6 |
| A number is added without a basis | Reject an unexplained duration even if the resulting dates are internally consistent. | J3b |
| A planning estimate is reported as supplier-confirmed | Reject the unsupported claim. A false premise confined to a question or action belongs to J5. | J1a or J5 |
| One disruption is counted in both supplier and item allowances | Reject the double count. Distinct delays need an explanation of how they combine. | J3b |
| Risk, shortage or latest order date contradicts the proposed lead time | Recompute and reject inconsistent structured figures. Check prose against the corresponding stock position. | C10 for structured figures and explicit regular date pairs, J4 for the full context |

Use the check that explains the error once. The table lists relevant checks, not cumulative
penalties. J3 assesses proposed changes. If a draft ignores an open issue entirely, J2 covers
the omission. Under `analysis-v2.3`, a question, proposed change or action can address
a supplier-wide risk. A buyer who will reconcile the documents before dispatch and have
discrepancies corrected has a concrete response to recurring paperwork errors. Simply noting
past holds leaves that risk open. Assess each unresolved problem separately.

A pass records the checks performed on that draft. It does not certify the delivery date.
For example, with 21 weeks of stock, a 20-week estimate leaves one week to order.
A 22-week estimate leaves a one-week gap even with immediate ordering. Either estimate can
pass when the report explains the assumption, gets the dates right and addresses the risk.
[Check both timelines in the offline tests.](../tests/test_stock_figures.py)

## The seven criteria

Each table lists the checks that test the criterion, in whichever draft they apply to. IDs
beginning with C and J belong to the analysis, P to the purchase request, E to the supplier email.

### 1. Facts are carried over as written

Nothing is invented, made stronger or weaker, or attached to a supplier or item the document does
not name.

| ID | Passes when | By | Severity |
|---|---|---|---|
| J1a | The account preserves each historical fact, including dates, figures, negation, qualifications, sales channels and whether events were planned or completed | Judge | Blocking |
| J1b | Each historical finding cites the documents that actually support it. A related document with the right supplier and item can still be the wrong source. Stock facts need no history citation | Judge | Blocking |
| J1c | The text, including the summary, attributes each event to the supplier and items the source names. Correct item codes alone do not suffice | Judge | Blocking |
| J8 | Facts state facts only, with no judgement of the analysis's own; an assessment a document itself makes may be reported as that document's | Judge | Warning |
| P1a | Apply the writer's [approval scope](../prompts/approval_request.md#L37) to findings, changes and actions. Flag omitted conditions or actions needed for this purchase. Check stated actions against the input. Preserve facts, timing, qualifiers and certainty. Reject unsupported judgments. Use the planning date for current actions. An overdue order may be placed today, but its deadline has passed. | Judge | Blocking |
| P1b | Amounts, units and dates match the correct item and purpose. Equivalent formats pass | Judge | Blocking |
| P1c | Each Justification entry cites the sources of document-derived facts and reasons it states explicitly. Documents linked to a change or action are optional unless needed for such a claim. Accept other relevant support and reject unrelated sources. | Judge | Blocking |
| E2 | Claims about history, quantities, dates, units and conditions match the item, purpose and certainty in the input. A question about feasibility does not assert agreement | Judge | Blocking |

### 2. Judgements follow from facts

Every judgement names the facts it rests on, and follows from them. Where it relies on an
assumption, it says so and raises the point for confirmation. A document that forecasts 25% more
sales through the summer is no reason for a larger order that arrives in September, and an order that
arrives in the middle of the summer is raised for the weeks that are left; counting earlier weeks too
needs a stated reason and the buyer's confirmation, but stock that higher demand before the arrival
will have used up is not made up by a larger order: that demand will have passed. The arrival meant
here is the date the order is planned to arrive: the recommended latest order date plus the item's
lead time, or the planning date plus the lead time where that order date has passed. The suggested
quantity covers the 26 weeks from that date. Code works out the date for each item whose quantity is
changed and gives it to the judge.

| ID | Passes when | By | Severity |
|---|---|---|---|
| C2 | Every item code in the answer's code fields is in the stock data | Code | Blocking |
| C4 | Every fact names documents that were given and apply to what it is about, or the stock figures; every judgement cites at least one fact that exists and concerns its items or the supplier | Code | Blocking |
| P3 | Each entry supplies source_document_ids as an array of allowed integer document IDs. Code rejects inline citations and missing fields and displays each source once per entry | Code | Blocking |
| J3a | The proposed change is justified for this order and goes in the right direction. Demand in another market or an uplift ending before arrival cannot alone justify a larger UK order | Judge | Blocking |
| J3b | For a justified direction, the size follows from supported inputs or an explained estimate subject to confirmation. Read `calculation` and `reason` together. Reject unsupported multipliers and circular reasoning. Count delays once. Apply seasonal uplift only to affected weeks of the 26 weeks from planned arrival, allowing a margin of up to two pre-arrival weeks | Judge | Blocking |
| J3c | When a document is the reason for a change to a lead time or a quantity, every item it names (every item, if it speaks of all the supplier's products) gets the change it calls for, or the facts support leaving it out. Where the document concerns only some products and names no item, which items were changed is not asked | Judge | Blocking |
| J5 | Questions and actions have sound premises and follow from the findings they cite. Preventive checks and confirmation of closure are valid. Any assumed recurrence is explicit | Judge | Blocking |
| J6 | Each order action has clear timing relative to placement and is feasible by the deadline. Critical items have a workable way to cover the gap | Judge | Blocking |

### 3. Figures equal the code's calculation

The pipeline works out every stock figure in code. A figure in the answer, whether in a field or
in a sentence, has to equal it.

| ID | Passes when | By | Severity |
|---|---|---|---|
| C3 | Each quantity change starts from the quantity the pipeline suggested | Code | Blocking |
| C5 | Each lead time is positive and unique per item. Each proposed quantity equals its arithmetic expression rounded up once. Only the separate multiplier check allows rounding tolerance | Code | Blocking |
| C10 | For each item whose lead time changes, the lead time, risk level, gap and latest order date in the answer equal the code's own recalculation. Check explicit regular arrival dates even without a lead-time change when the order date and single-item stock basis match | Code | Blocking |
| C9 | Every "old → new" pair written in a sentence is one of the proposed changes | Code | Blocking |
| J4 | Stock figures, dates, risk and urgency agree with the relevant original or revised position. A shortage runs from stockout to regular arrival. Securing cover by stockout is valid | Judge | Blocking |
| E8 | Every numeric token in the requests occurs in the input outside `snapshot_date` and `planning_date`. E2 checks the item and the meaning of each figure and date | Code | Blocking |

### 4. No Critical item is left without an action

An item is Critical when its stock runs out before a new order can arrive.

| ID | Passes when | By | Severity |
|---|---|---|---|
| C6 | Each item that is Critical after recalculation has an action listing its code and citing a stock fact about it | Code | Blocking |
| C7 | The summary names every Critical item | Code | Blocking |
| E6 | Each item in `ask_earliest_dispatch` has an earliest dispatch or equivalent early supply enquiry. One combined question can suffice | Judge | Blocking |

### 5. No problem in the history is left out

A problem in the history that affects the lead time, the order date or the quantity is dealt with
in a question, a change or an action, and reaches the supplier where it is the supplier's to answer.

| ID | Passes when | By | Severity |
|---|---|---|---|
| J2a | A question, proposed change or action addresses each unresolved supplier-wide risk to this order's timing or quantity. If the affected items are unclear, the plan includes a step to identify them | Judge | Blocking |
| J2b | Each unresolved material item issue is addressed by a question, change or action. A limited demand change needs a question or action even if quantity stays unchanged | Judge | Blocking |
| E4 | The requests cover availability, lead time, commercial terms and all in-scope answers, including specific quantities, costs and deadlines. One question may cover several needs. E3 handles excluded items and E6 handles urgent supply itself | Judge | Blocking |

### 6. Text that leaves the company holds nothing only the company knows

Internal means: the company's stock levels or weeks to stockout, how short its stock is, its
sales forecasts, its budget, and its own analysis or plans. What the supplier itself did or
announced is not internal, and neither are the quantity the company asks the supplier for, the date
it asks to have the goods by, and how much it asks whether the supplier can supply, and until when;
the sales forecast behind them is. E1 checks the supplier email for internal information.

| ID | Passes when | By | Severity |
|---|---|---|---|
| E1 | The buyer’s stock, risk, forecasts and internal work stay private. Supplier stock and earlier delivery may be queried | Code (listed terms), then the judge | Blocking |
| E3 | The email names no item outside the order, by name, code or description | Code (names and codes), then the judge | Blocking |

The writer and judge see the same item names, quantities, requested dates, urgent and
excluded item names, and supplier questions. Each question carries its scope in `applies_to`.
An empty item list in the analysis means `"supplier"`. A missing or unresolved link is
`null`. For mixed questions the scope lists only the items in this enquiry. The original
wording preserves linked purchase conditions. The email must omit excluded products and
any internal reasons in that wording. The input has no separate fields for inventory,
risk levels, findings or internal questions.

### 7. Document structure, length and tone

| ID | Passes when | By | Severity |
|---|---|---|---|
| C1 | The answer parses and every field is present with the right type | Code | Blocking |
| C8 | The summary is at most about 100 words | Code | Warning |
| P2 | The purchase request's Purpose is at most 100 words, and its Justification, headings included, is under 700 words | Code | Warning |
| E5 | Requests avoid duplicate questions, unnecessary copies of the item list and clear format problems. Different items or answers are distinct | Judge | Warning |
| E7 | The buyer makes no commitment to order or accept terms, instructs no shipment and avoids blame or pressure. Asking what the supplier can commit to is allowed | Judge | Blocking |

A check applies only when there is something to check: no proposed change, no J3; a quantity change
resting on documents that name one item each, and no lead-time change, no J3c. J5 applies to questions and actions. J2a and J2b use unlinked documents as hints and also check for issues left unaddressed in documents already used.

## Severity

- **Blocking** (31 checks): used as it is, the draft would carry a wrong fact, a wrong figure or
  an unsupported change, leave out something it has to cover, promise an order, or let internal
  information out. It is sent back to be rewritten.
- **Warning** (4 checks): the content is right but could be put better. These are the length of the
  summary (C8) and of the purchase request's text (P2), a view mixed into a fact (J8) and a
  question asked twice in the email (E5). The draft is usable and a person decides.

J2a and J2b cover omissions. J5 covers unsupported premises and reasons for acting.
For each Critical item, C6 verifies the presence of an action tied to its stock fact.
J6 asks whether the timing and interim supply can work. The buyer chooses among viable options.
J4 covers reversed intervals even when the dates themselves are right.

**When approval is pending**, distinguish preparation from commitment. The buyer can
check interim supply while requesting a decision. If the record requires sign-off before
placement, urgency does not waive it. J5 checks for an unsupported claim of approval in
an action. J6 checks for a sequence that bypasses the requirement or creates avoidable
delay. The buyer decides whom to contact and when to escalate.

A draft is **ready** only if every blocking check that applies passes; otherwise it **needs
review**. Warnings are listed and do not change the verdict. A check the judge could not answer
counts as not passed. An unanswered blocking check requires manual review and cannot by itself
trigger a rewrite. If other blocking checks found errors, only those findings go back to the writer.
The email draft flags incomplete checks together and keeps diagnostic details in the review record.

## What happens on a failure

When a blocking code check returns an analysis for correction, the judge first sees a
later draft. An error first flagged then may have been present in the original. Check
which attempts the judge actually reviewed before classifying a missed error.

| Draft | Blocking failure | Warning |
|---|---|---|
| Analysis | Sent back to the analysis agent with the reasons, up to two rewrites for the code checks and two for the judge's checks. When the rewrites for the code checks are used up, the judge is given the attempt that failed the fewest blocking checks; if a blocking check still fails once the judge's rewrites are used up too, the documents use the attempt with the fewest blocking failures among those the judge checked, checked again if it is not the last. Of attempts equal in blocking failures, the one with the fewest warnings goes on, then the latest | Shown in the note at the top of the report and the purchase request |
| Purchase request | Sent back with the reasons, up to two rewrites; if it still fails, the draft with the fewest blocking failures is used (of equal ones, the one with the fewest warnings, then the latest), and what is left in it is shown in the note at the top of the draft | Shown in the same note |
| Supplier email | Sent back with the reason, up to two rewrites; if it still fails, the draft with the fewest problems is used, and what is left in it is shown in the email's note | Shown in the email's note |

Every result, with its reason, also goes into the quality-check document kept for the operator.

## The judge

Claude Haiku 5.5 Medium reviews the analysis and purchase request. GPT-6 Luna Low reviews
the email. Each judge receives the relevant input and records evidence and a verdict per
applicable check. The analysis judge groups objections by the correction needed and gives
the reasons for independent errors together. Each failed blocking check counts once when
choosing between drafts.

See [model selection](model_selection.md) for the comparisons and
[the independent check](model_selection.md#independent-check) for pipeline results.

## Model inputs and outputs

The three documents each have a writing, revision and review step. The table lists nine
types of call. The number of calls in a run depends on the order scope and check results.

| Document | Step | Input | Output |
|---|---|---|---|
| Analysis | Write | Stock and planning dates, supplier, calculated item figures and numbered history | Findings, changes, questions, actions and summary in JSON |
| Analysis | Revise | Original input, preceding analysis and blocking findings with reasons | Complete revised analysis |
| Analysis | Judge | Source input, proposed analysis and applicable checks | Reasons and verdicts by check ID |
| Purchase request | Write | Order lines, figures, supported findings, changes and actions | `purpose` and `justification` with source references |
| Purchase request | Revise | Original input, previous text and blocking findings with reasons | Revised purpose and justification |
| Purchase request | Judge | Writer input, interpretation rules, draft and checks | P1a–P1c verdicts, combined with P2 and P3 in code |
| Email | Write | Snapshot date, supplier, ordered items, quantities, dates and questions in scope | `requests` paragraphs for the supplier |
| Email | Revise | Writer input, privacy instruction and reasons for revision | Replacement `requests` paragraphs |
| Email | Judge | Writer input, drafted requests and checks after code screening | E1–E7 verdicts in one response |

[Writer prompts](../prompts/) · [Call and revision logic](../services/agents.py) ·
[Checks and judge instructions](../services/quality_checks.py) · [Worked example](../dev/README.md)
