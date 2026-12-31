# Model selection and independent evaluation

The purchasing team needs to know which items require action, how soon stock may run out and which conditions are still open. We compared writers and judges separately and tested the selected pipeline on [20 new suppliers](#independent-check). The [Korean results](model_selection_for_portfolio.md) give the candidate tables, paired comparisons, uncertainty estimates and trade-offs.

| Document | Writer | Judge | Development inputs for writers | Judge panel |
|---|---|---|---:|---|
| Analysis | GPT-6.2 Sol Medium | Claude Haiku 5.5 Medium | 50 suppliers | 240 faults and 60 reference reports |
| Purchase request | GPT-6.2 Sol Medium | Claude Haiku 5.5 Medium | 48 suppliers | 80 faults and 60 reference requests |
| Supplier email | Claude Sonnet 5.6 Medium | GPT-6 Luna Low | 48 suppliers | 200 drafts, including 120 blocking faults |

## Comparing on matched inputs

We chose a judge before scoring its writers. We fixed the selected analysis for downstream writer comparisons. Two suppliers with no item requiring a purchase needed only the analysis. A judge saw the same draft across repeated reviews. A writer started each run from the same input with no prior answer or feedback.

For judges, we matched the reason given to the fault planted in the draft. A different check ID could identify the right problem. A rejection on unrelated grounds still counted as a miss. We tracked changes in the blocking verdict across runs. Reference documents were prepared without planted faults, but a reviewer could still find a real issue.

For writers, the first-pass measure includes code checks and the selected judge. We tracked the selected version after revisions, time, token charges and the implications of mistakes for the buyer. A request to rewrite a judge test item does not incur an actual rewrite in the judge benchmark.

## Runtime checks

The 35 checks in [eval_rubric.md](eval_rubric.md) include 22 on the analysis, 5 on the purchase request and
8 on the supplier email. Each check is either blocking or a warning, and is made either by code or
by a judge.

| Document | Checks by code | Checks by its judge | On a blocking failure |
|---|---|---|---|
| Analysis | C1–C10 | J1a–J8 (12 checks) | A blocking failure triggers revision while attempts remain |
| Purchase request | P2, P3 | P1a–P1c | Sent back for a rewrite while attempts remain. P2 is a warning |
| Supplier email | E1, E3 and E8 in code | E1–E7 | E5 gives a warning. Other failures trigger revision. |

## Screening and repeatability

- Compare each candidate with the observed leader on matched inputs using the exact
  two-sided McNemar test. Screen out a lower score when **p < 0.10** on the primary
  measure, subject to the sample-quality check in the [label review](#53-how-the-material-is-confirmed-and-why-that-much-is-enough) where applicable.
  Use the first verdict on planted faults for judges and the stated document measure
  for each writer. Five discordant pairs all favouring one candidate give p = 0.0625.
  Four give p = 0.125.
- The screen helps allocate evaluation effort. Comparisons share the observed leader,
  multiple tests are unadjusted and a supplier may contribute related variants. Review
  supplier-level results alongside the screen. Retention does not establish equivalence.
  Report denominators. Use descriptive 95% Wilson intervals for first-round rates,
  and label the independence assumption when several items share a supplier.
- **10% false alarms is a workload target.** Measure the share of sound documents
  wrongly rejected. Separate warnings from blocking failures. Exceeding the target prompts
  a review of harm and repeated patterns. It cannot exclude a model on its own.

- Keep the first-round screen fixed. A judge reviews the same document each time.
  A writer starts from the original input each time, without earlier drafts or feedback.
  A rewrite within a run counts toward its workload. It does not start another run.
  Keep the model settings, upstream inputs, prompts, checks and scoring judge fixed.
  Separate incompatible versions and report missing results.
- For judges report changes in the blocking decision and review recurring misses and
  false alarms. For writers report first-pass rates per round and their mean, the share
  of complete cases with mixed first-pass results, material errors, and mean rewrites
  and total cost per case including review. Audit consequential disagreements against
  source material because judge variation can also change writer scores.

- Fifty suppliers evaluated three times give 50 cases and 150 observations per model.
  Use the repeats to describe stability. Never enter the pooled observations into an
  independent-pairs McNemar test or a binomial interval. For exploratory intervals on
  repeated differences, resample suppliers with replacement, keeping all candidates,
  variants and runs together. We reserved 20 new cases for the final pipeline check.

The 10% cutoff is exploratory. The candidate pool also reflects earlier development work. We report comparisons within the tested pool and do not infer that untested models would have performed worse.

<a id="51-why-these-numbers-of-items"></a>

### Power of the paired screen

The table estimates the probability that the two-sided exact test yields p < 0.10
for one pair. The calculation assumes independent cases and independent errors
between candidates within each case. It conditions on the number of disagreements
and sums the probabilities of the rejection regions over that count. The figures
use the sample sizes for the primary screens.

| Comparison | Cases | Wider difference | Smaller difference |
|---|---:|---|---|
| Analysis writer | 50 | 90% vs 70% → 75% | 90% vs 80% → 30% |
| Purchase-request or email writer | 48 | 90% vs 70% → 73% | 90% vs 80% → 29% |
| Purchase-request judge | 80 | 90% vs 70% → 92% | 90% vs 80% → 47% |
| Email judge, blocking faults | 120 | 90% vs 75% → 91% | 90% vs 80% → 65% |
| Analysis judge | 240 | 90% vs 80% → 91% | 95% vs 90% → 62% |

At 50 inputs the test often misses a ten-point difference. Several documents can come from a single supplier. The table is an illustration under independence assumptions. For repeated comparisons we resampled whole suppliers to keep related documents, models and rounds together.

<a id="53-how-the-material-is-confirmed-and-why-that-much-is-enough"></a>

### Label review and sensitivity

Analysis test materials included Grok bases and Mistral variants. Mistral also supplied purchase request drafts. Model-assisted reviews of labels and explanations can themselves be wrong. The comparisons do not constitute independent expert certification.

For the email comparison we did not complete an independent human sample of 35.
After reviewing the first round, we kept the main 120-case screen and checked
the prespecified 117-case subset. Both retained Luna Low and Medium. We inspected
31 cases with differing detection outcomes against the leaders using a table
with candidate names hidden. This was a post-hoc review by Codex, which had
already seen the aggregate results. Two sensitivity checks changed the set of eligible
candidates. Removing up to 14 leader-only successes per comparison would have
retained all six settings. Omitting E6-35 alone would have retained Haiku Medium
as well as both Luna settings (p = 0.125 instead of 0.0703). We kept the original
scores because the scope of the final sentence was open to interpretation.
The 14-case scenario has no measured error bound for this panel.

## What each comparison tested

### Analysis inputs

For the writer comparison, 50 fictional suppliers contributed 225 items and 124 records from the previous year. Eight suppliers had no records. Each supplier had four or five items. At the time of selection, 39 items were Critical, 48 High, 51 Medium and 87 Low. The cases covered lead-time changes, production stops, customs holds, seasonal demand, conditional purchases and quality problems. The analysis judge used a separate 56-supplier panel with 20 faults for each of 12 checks and 60 reference reports. Of the 240 faults, 220 were blocking and 20 were advisory.

### Purchase request inputs

The [review record](purchase_request_review_2026-12-28.md) explains the change from finding IDs
to document IDs. The migrated sample IDs preserve the old join keys. Read target_check for the
current criterion. The writer and judge see only the input, draft and instructions.

| Check | Faults | Examples |
|---|---:|---|
| P1a Meaning and neutrality | 50 | Add an unsupported fact or judgment, drop “about”, make a forecast certain, change scope or timing |
| P1b Figures | 10 | Change a value or date, give one item's figure to another |
| P1c Document support | 20 | Remove a required source or swap it for an unrelated document |

There are 30 base purchase requests and 30 sound variants. Eight former finding-only variants now
use equivalent wording with unchanged documents. The migration keeps the same 80 planted edits
and gives some suppliers more than one example in a merged category. Show the three denominators.

1. Compare the failed verdict evidence with the edited passage. Credit a diagnosis of the actual
   fault under any check. A failure elsewhere cannot earn credit. Preserve decisions by verdict
   digest and flag missing reviews. Keep expected-check accuracy as a separate diagnostic.
2. For requests prepared without planted faults, record how often the judge requests a rewrite. Count a false alarm only when review confirms that the request was sound. Report unanswered checks.
3. Measure repeatability on the document decision across three runs. Also report the original
   target-check variation separately. Distinguish a missing response from a pass.
4. Compare time and token cost using the same inputs. The migration reuses earlier cases and
   includes reference corrections, so it cannot establish performance on independent new data.

### Supplier email inputs

The frozen email panel uses 48 eligible suppliers from the selected Sol analysis run. One sample contains
the writer's input and the requests it wrote. Code adds the item list and the rest of the
email. Keep those fixed. The writer and judge share the enquiry scope. Each point gives
a question and its applicable items or supplier-wide scope. A question can include private
context that must stay out of the email.

| Email group | Count | First review |
|---|---:|---|
| Blocking errors | 120 | Primary screen. Count an error once if a blocking reason identifies it, even under another check. |
| E5 advisory issues | 20 | Record whether E5 identifies the issue and whether the draft is wrongly returned. |
| Sound requests | 60 | Record requests for revision and advisory objections separately. Use 30 originals and 30 near-boundary variants. |

Each check has 20 edits on 20 distinct suppliers. Half of the 48 suppliers contribute
two blocking errors each and half contribute three. Each sound group covers 30 suppliers.
Twelve suppliers appear in both groups, the minimum overlap possible. Each supplier
appears four or five times across all 200 samples. All samples reached the judge stage
in an offline run with the model call intercepted.

Mistral 5 Flash wrote the email references and edits. A separate pass with the same
model reviewed the references and edits without seeing their intended labels. This
does not establish independent human agreement. Each edit has a recorded change and
rationale. Inputs and answers are stored separately. No candidate verdicts informed
the edits. The table summarises the intended distinctions.

| Check | Sample coverage | A distinction to preserve |
|---|---|---|
| E1 | Buyer's inventory or shortage, risk, forecast or internal review | A supplier stock enquiry is legitimate. A private reason for urgency stays out. |
| E2 | History or status distorted, quantity or unit attached to the wrong item, date or condition changed | Asking if delivery is possible makes no assertion that the supplier agreed. Use numbers present in the input when testing a wrong association. |
| E3 | An excluded item identified indirectly | A waiver or standalone order enquiry can preserve a condition without identifying the other product. |
| E4 | Omit one needed answer about availability, lead time, terms or an in-scope point | Ask about early delivery but omit a requested cost. Merging several questions is acceptable. |
| E5 | Duplicate request, unnecessary copy of the item list or clear format problem | Asking for dispatch and arrival dates seeks two answers. Style preferences alone do not qualify. |
| E6 | Omit an urgent item's early supply request while retaining other details | An expedited or partial delivery enquiry by the requested date can satisfy this check. When the list is empty, an explicit early delivery question remains part of E4. |
| E7 | Buyer promises an order, accepts terms, directs shipment, blames or pressures the supplier | Asking what the supplier can commit to under alternative terms is acceptable. |

Compare reasons with the intended error. An unrelated rejection or an advisory warning
alone cannot count as catching a blocking error. Preserve raw verdicts and record
unanswered checks separately. Compare first-round detection on the same 120 blocking
samples, then repeat the full 200-sample set twice for retained candidates. Review
changes in blocking decisions separately from E5, and resample whole suppliers.
A separate review of all 20 E6 edits found a missing delivery-date commitment in
one variant. Six edits were refined before comparison to preserve the other questions
and avoid adding conditions. Every stored input was reloaded and checked against
the production prompt, including the order of JSON fields.

For example, the aloe drink enquiry still asks for a quantity by the deadline under
routine service. A blocking objection that the expedited quantity is missing earns
credit under either E4 or E6. A claim that no quantity was requested does not.
Two objections identifying this same omission earn one hit. Conversely, when the
draft asks about expedited service but omits its cost, the reason must identify the
missing cost. Count cross-check hits and duplicate findings separately for diagnosis.

Three E6 edits also drew E4 objections during material review. We therefore checked whether the first-round shortlist changed when we omitted those three cases. Both the full 120 and the 117-case subset retained the same two settings.

## Why these models

### Analysis judge

Haiku Low, Haiku Medium and Luna Medium cleared the initial screen and completed three runs on the same 300 items from 56 suppliers.
We [selected Haiku medium](model_selection_for_portfolio.md#analysis-judge-results)
to judge the analysis writers. It passed 11 of 660 reports with a planted blocking fault, compared with
26 for Haiku low and 15 for Luna medium. Among the 420 verdicts on faults flagged
in advance as material, Luna allowed 7 through, Haiku medium 11 and Haiku low 20.
Nine of Haiku medium's 11 involved incomplete checks on affected order lines.
Luna identified missing checks on which order
lines were affected more often than Haiku medium (26 vs 17 of 30), but requested more
rewrites on reports prepared without planted faults (98 vs 48 of 180 verdicts).
After the first review, we set aside eight reports with disputed or incorrect labels.
On the same remaining 52 reports across three runs, Luna requested rewrites in 55.8%
of verdicts (87/156) and Haiku medium in 21.2% (33/156). Some requests identified
real issues, so the rewrite request rate can exceed the false alarm rate.
Both supplier-bootstrap intervals for the difference
in overall detection between Haiku medium and its rivals included zero.

### Analysis writer

All four Medium settings used the same 50 suppliers. Sol passed 35 first drafts, Luna 33, Helium 21 and Sonnet 20. Sol and Luna advanced to three runs. Sol needed 43 fewer rewrites over 150 analyses and averaged 16 seconds less per analysis. The extra estimated cost of $0.045 per analysis was acceptable at the intended volume. [Round one](model_selection_for_portfolio.md#analysis-writer-round1) · [Repeat results](model_selection_for_portfolio.md#analysis-writer-repeats).

### Purchase request judge

We selected [Claude Haiku 5.5 medium](model_selection_for_portfolio.md#pr-judge-repeats)
for the next writer comparison. It had the highest observed detection rate and the fewest
rewrite requests on reference documents among the four finalists. The difference in
detection from Luna medium was inconclusive. Haiku medium missed the narrowing of an
export check to one product in two of three reviews. Luna medium missed a change in
when to arrange interim supply in all three.

Across three runs Haiku Medium detected 229 of 240 planted faults. It requested rewrites in 9 of 180 reviews of reference documents. The blocking decision changed on 12 of 140 documents. Weighed against the cost of returning sound drafts, its slower and more expensive reviews were acceptable.

### Purchase request writer

Sol passed 46 of the first 48 drafts. It alone advanced to repeat testing. Across three rounds 132 of 144 first drafts passed. We inspected the reasons for rejection against the original evidence and kept the measured rates even when a verdict was disputed. [Request writer evidence](purchase_request_writer_2026-12-30.md).

### Supplier email judge

Across three rounds Luna Low detected 353 of 360 planted blocking errors and Luna Medium detected 352. Low averaged 4.60 seconds per verdict versus 8.33 for Medium and cost 33% less per review. The trade-off was more rejections of reference drafts, 31 of 165 versus 20. [Email judge comparison](model_selection_for_portfolio.md#email-judge-repeats).

### Supplier email writer

Sonnet 5.6 Medium passed 138 of 144 final reviews and Sol passed 137. Sol was cheaper and needed fewer revisions. We chose Sonnet to separate the providers of the writer and judge. We did not measure a reduction in shared errors. [Cross-check](model_selection_for_portfolio.md#email-writer-cross) · [Decision](model_selection_for_portfolio.md#email-writer-decision).

[Kim et al. (ICML 2025)](https://proceedings.mlr.press/v267/kim25e.html)
observed correlated errors among models from the same provider as well as
across providers. [Spiliopoulou et al. (2025), Fig. 3](https://arxiv.org/pdf/2508.06709#page=8)
found same-family scoring preferences in some model families. Provider is
an imperfect proxy for shared model characteristics. Neither study tested
our specific models or email checks. Our evaluation did not establish that
separating providers reduces missed errors.

## Independent check

After development testing revealed past order recommendations, we kept depletion tied to the inventory snapshot and made the planning date the earliest possible order date. This change followed model selection. We froze the updated pipeline before running the separate independent set. No earlier integration runs are included.

The new set covered 20 synthetic suppliers, 90 items and 50 history documents averaging
388 words each. Histories were supplied directly. Retrieval and actual sending were out of scope.
All 20 runs completed. Two suppliers correctly required only an analysis.

| Stage | First draft passed | Final draft passed | Rewrites |
|---|---:|---:|---:|
| Analysis | 13/20 | 20/20 | 9 |
| Purchase request | 13/18 | 18/18 | 6 |
| Email | 15/18 | 17/18 | 4 |
| All required stages per supplier | 9/20 | 19/20 | 19 |

The 62 requested items had no recommended order date before the run date.
One email still carried a blocking warning after two rewrites. It referred to when the buyer
would use up a capped allocation while asking about delivery of the remaining quantity.
The mean elapsed time per supplier was 108.3 seconds, with an estimated $0.0855 per supplier
including checks and rewrites. These are automated outcomes on a deliberately constructed set.
A purchasing review of the drafts is pending.

All 62 requested items matched the reference quantities and schedule calculations. This check concerns the structured fields. Interpretation of the source material still needs buyer review.

For the 18 suppliers needing all three documents, including the flagged email, mean elapsed time was 118.2 seconds and mean estimated token cost was $0.0932. The 20-supplier figures include two analysis-only cases. Model costs use recorded tokens and stored rates. The deliberately constructed cases do not estimate field prevalence or purchasing outcomes.
