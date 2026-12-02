# Quality checks

Every draft the pipeline writes is checked before the buyer sees it: the analysis, the purchase
request and the supplier email. There are 36 checks. They are not 36 separate rules: each one is
a way of testing one of six criteria, set out below. The definitions are in
`services/quality_checks.py`; the email's check in code is in `check_email` in `services/agents.py`.

See [pipeline inputs, responses and prompt safeguards](pipeline_io_and_checks.md)
for the data each model receives and the writing instructions behind each check.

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
| `question` (the sentence) | The judge | Whether it reveals anything internal, and whether it follows from the facts it cites |
| `ask` | Code | Only questions marked `supplier` are passed on to the email |
| `items` (item codes) | Code | Each code is in the stock data the run started from |
| `findings` (fact numbers) | Code | Each number is a fact in the same answer, about the same items or the supplier |

The same holds for the rest of the form. A fact carries the numbers of the documents it comes
from, or a mark that it comes from the stock figures. A proposed change carries its old and new
value. The figures after a change are given as values, which code works out again by its own
rules and compares one by one.

So code never has to understand a sentence. It checks that the fields point at things that
exist, that they agree with each other and that the arithmetic holds. What a sentence says is
left to the judge, a model that did not write it.

The sentences themselves stay free. An analysis of one order may refer to the supplier's other
items when their history says something about the supplier, and it may reason about what a
document leaves unsaid. The form fixes what has to be exact and leaves the reasoning open.

## Three terms

- **Fact:** what a history document or the stock figures say. In the answer these are the
  numbered findings.
- **Judgement:** a proposed change to a lead time or a quantity, a question, or a recommended
  action. Each rests on facts.
- **Assumption:** something a judgement relies on that the documents and the figures do not say.

## The six criteria

Each table lists the checks that test the criterion, in whichever draft they apply to. IDs
beginning with C and J belong to the analysis, P to the purchase request, E to the supplier email.

### 1. Facts are carried over as written

Nothing is invented, made stronger or weaker, or attached to a supplier or item the document does
not name.

| ID | Passes when | By | Severity |
|---|---|---|---|
| J1a | Every statement about supplier or item history is found in the documents given | Judge | Blocking |
| J1b | No statement changes what a document says: a three-week hold stays a three-week hold | Judge | Blocking |
| J1c | No document's content is attached to a supplier or item it does not name | Judge | Blocking |
| J8 | Facts state facts only, with no view of what they mean for the order | Judge | Warning |
| P1a | The purchase request adds no fact, risk or assessment that its input does not give | Judge | Warning |
| P1b | The purchase request quotes figures as given, with no word that judges them | Judge | Warning |
| P1c | Where the purchase request uses other words, the meaning stays the same ("about 60%" is not "60%") | Judge | Warning |
| E2 | The email says nothing about the supplier's past that the questions passed on to it do not say: no problem, cause, date, item or extent added, none made larger or smaller, and none the supplier reports fixed presented as continuing | Judge | Blocking |

### 2. Judgements follow from facts

Every judgement names the facts it rests on, and follows from them. Where it relies on an
assumption, it says so and raises the point for confirmation. A document that forecasts 25% more
sales through the summer says nothing about an order that arrives in September: a larger quantity
resting on it has to say that this is assumed and is to be confirmed.

| ID | Passes when | By | Severity |
|---|---|---|---|
| C2 | Every item code in the answer's code fields is in the stock data | Code | Blocking |
| C4 | Every fact names documents that were given and apply to what it is about, or the stock figures; every judgement cites at least one fact that exists and concerns its items or the supplier | Code | Blocking |
| P3 | The purchase request cites only documents that were given | Code | Blocking |
| J3a | Each proposed change goes the way its facts point: longer or shorter, more or less | Judge | Blocking |
| J3b | Each proposed change is the size its facts support, and its reason explains that size; a size the documents do not give is stated as an estimate to be confirmed | Judge | Blocking |
| J3c | No item the same reason applies to is left without the change, unless the facts support leaving it out | Judge | Blocking |
| J6 | Each question and action follows from the facts it cites | Judge | Warning |
| J2c | No question presumes a problem the inputs do not show | Judge | Warning |

### 3. Figures equal the code's calculation

The pipeline works out every stock figure in code. A figure in the answer, whether in a field or
in a sentence, has to equal it.

| ID | Passes when | By | Severity |
|---|---|---|---|
| C3 | Each quantity change starts from the quantity the pipeline suggested | Code | Blocking |
| C5 | Each change adds up: a lead time above zero, one final lead time per item, the new quantity equal to the old one times the factor, rounded up | Code | Blocking |
| C10 | For each item whose lead time changes, the lead time, risk level, gap and latest order date in the answer equal the code's own recalculation | Code | Blocking |
| C9 | Every "old → new" pair written in a sentence is one of the proposed changes | Code | Blocking |
| J4 | Every stock figure, date and risk level quoted in a sentence matches the item's figures after the changes | Judge | Blocking |

### 4. No Critical item is left without an action

An item is Critical when its stock runs out before a new order can arrive.

| ID | Passes when | By | Severity |
|---|---|---|---|
| C6 | Each item that is Critical after recalculation has an action listing its code and citing a stock fact about it | Code | Blocking |
| C7 | The summary names every Critical item | Code | Warning |
| E6 | For each Critical item the email asks for the earliest dispatch, or a delivery sooner than the standard lead time | Judge | Warning |

### 5. No problem in the history is left out

A problem in the history that affects the lead time, the order date or the quantity is dealt with
in a question, a change or an action, and reaches the supplier where it is the supplier's to answer.

| ID | Passes when | By | Severity |
|---|---|---|---|
| J2a | A supplier problem in the history that matters for ordering is raised in at least one question | Judge | Warning |
| J2b | An item problem in the history that matters for ordering is raised in at least one question | Judge | Warning |
| J7 | No document left unused by every question, change and action describes a problem this order has to deal with | Judge | Warning |
| E4 | The email asks every question passed on for the supplier, and none about an item outside the order | Judge | Warning |

### 6. Text that leaves the company holds nothing only the company knows

Internal means: the company's stock levels or weeks to stockout, how short its stock is, its
budget, and its own analysis or plans. What the supplier itself did or announced is not internal.
The analysis prompt and the check use the same list.

| ID | Passes when | By | Severity |
|---|---|---|---|
| J5 | No question marked for the supplier reveals anything internal; asking what faster or partial delivery it can offer, with quantities and dates, passes | Judge | Blocking |
| E1 | The email holds no internal stock quantity, time to stockout or risk assessment, and no mention of internal analysis, review, logic or tools | Code (listed terms), then the judge | Blocking |
| E3 | The email names no item outside the order, by name, code or description | Code (names and codes), then the judge | Blocking |

The email agent is also given less to begin with: item names, quantities and requested dates, the
questions marked for the supplier, and nothing else. It never receives stock figures, risk levels,
facts or internal questions.

### Form

| ID | Passes when | By | Severity |
|---|---|---|---|
| C1 | The answer parses and every field is present with the right type | Code | Blocking |
| C8 | The summary is at most about 100 words | Code | Warning |
| P2 | The purchase request's Purpose has one or two sentences, its Justification two to four | Code | Warning |
| E5 | The email asks no question twice | Judge | Warning |
| E7 | The email promises no order, does not repeat the item list, and reads as a polite request to a business partner; a past problem, where mentioned, leads to a question about this order, with no blame and no condition on the order | Judge | Warning |

A check applies only when there is something to check: no proposed change, no J3; no question for
the supplier, no J5.

## Severity

- **Blocking:** used as it is, the draft would carry a wrong fact, a wrong figure or an
  unsupported change into a document, or let internal information out.
- **Warning:** something may be missing or could be better. The draft is usable and a person
  decides.

Three lines are drawn on purpose:

- **A proposed change is blocking, a question or an action is a warning.** A change alters the
  figures in the documents. Questions and actions can reasonably differ from one buyer to
  another, and there is no fixed line beyond which one is wrong, so they are left to the reader.
- **For a Critical item, what blocks is the absence of an action.** Code checks that the action is
  there and tied to the item's stock fact (C6). Whether it is the right action is for the judge
  and the buyer (J6).
- **Item codes are checked in their fields, not in the sentences.** A sentence in the analysis may
  name another item when it reports the supplier's history. In the email, where no other item may
  appear, the sentences are checked as well (E3).

A draft is **ready** only if every blocking check that applies passes; otherwise it **needs
review**. Warnings are listed and do not change the verdict. A check the judge could not answer
counts as not passed.

## What happens on a failure

| Draft | Blocking failure | Warning |
|---|---|---|
| Analysis | Sent back to the analysis agent with the reasons, up to two rewrites for the code checks and two for the judge's checks; if it still fails, the attempt with the fewest blocking failures is used and checked again | Shown in the note at the top of the report and the purchase request |
| Purchase request | Shown in the note at the top of the draft (no rewrite) | Same |
| Supplier email | Sent back with the reason, up to two rewrites; a reason left after the last one is shown in the email's note | Shown in the email's note |

Every result, with its reason, also goes into the quality-check document kept for the operator.

## The judge

`claude-haiku-5-5`, answering in the shape of a scoring sheet: for each check its evidence first,
then pass or fail. One call per draft: the analysis and the purchase request with thinking at high
effort (`judge_model` and `judge_effort` in `config.py`), the email at medium effort, all seven of
its checks in the one call (`email_judge` in `services/agents.py`). It is from a different model
family from the writers (`gpt-6.1-sol`), so no draft is judged by a model of its own family.

Before use the high-effort setting was tested on samples with a planted fault, each judged three
times: it caught 92.7%
of the analysis faults (41 samples) and every purchase-request fault (8 samples), and 4.7% and 0%
of its verdicts changed between runs. Against hand scores of six other outputs, 2.3% of the
analysis verdicts a person had passed were false alarms, and 31.4% of the purchase-request ones.
Those were stricter readings of wording (the "only" in "only 5 weeks to stockout" taken as a
judgement); the purchase-request checks are warnings, so a missed error costs more than a second
look by the buyer.
